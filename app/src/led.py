#!/usr/bin/env python3
"""Set the LED on the Apollo switch panel (ItsyBitsy 32u4 HID controller).

Usage:
    python led.py on
    python led.py off
    python led.py blink     # slow blink
    python led.py fast      # fast blink
    python led.py 1         # raw mode number 0-255

Requires:  pip install hidapi
Works on Windows and macOS. Import it from your own scripts with:
    from led import set_led; set_led("on")
"""
import sys
import threading
from contextlib import contextmanager

import hid  # pip install hidapi

ADAFRUIT_VID = 0x239A
USAGE_PAGE_GENERIC_DESKTOP = 0x01
USAGE_JOYSTICK = 0x04
MODES = {"off": 0, "on": 1, "blink": 2, "fast": 3, "pattern": 4}
DEFAULT_BLINK_MS = {"blink": 500, "fast": 125}   # half-period: ms on (= ms off)
MAX_PATTERN = 32                                  # steps: ms on, ms off, ms on, ...


def find_panels():
    """HID paths of every panel plugged in (full or mini)."""
    return [dev["path"] for dev in hid.enumerate(ADAFRUIT_VID)
            if dev.get("usage_page") == USAGE_PAGE_GENERIC_DESKTOP and dev.get("usage") == USAGE_JOYSTICK]


def find_panel():
    """Return the HID path of the first panel, or None if none is plugged in."""
    panels = find_panels()
    return panels[0] if panels else None


def mode_value(mode):
    """'off' | 'on' | 'blink' | 'fast' | int 0-255  ->  int."""
    value = MODES[mode] if isinstance(mode, str) and mode in MODES else int(mode)
    if not 0 <= value <= 255:
        raise ValueError("mode must be 0-255")
    return value


# The device is opened only briefly for each operation and closed again right
# away. On macOS, hidapi opens devices exclusively, so keeping it open would
# hide the joystick from games. The lock stops two threads opening it at once.
_device_lock = threading.RLock()


@contextmanager
def open_panel(path):
    with _device_lock:
        dev = hid.device()
        dev.open_path(path)
        try:
            yield dev
        finally:
            dev.close()


def set_led_path(path, mode):
    """Send the LED mode to the panel at a known HID path."""
    value = mode_value(mode)
    with open_panel(path) as dev:
        # First byte is the report ID (0 = this device doesn't use IDs).
        if dev.write([0x00, value]) < 0:
            raise OSError("write to panel failed")


def clean_pattern(steps):
    """Pattern as a list of ms (on, off, on, off...), even length, 10-65535 ms each."""
    steps = [min(65535, max(10, int(s))) for s in steps][:MAX_PATTERN]
    if len(steps) % 2:
        steps.append(steps.pop() if len(steps) >= MAX_PATTERN else 500)   # always end on an off gap
    return steps


def send_led(path, mode, blink_ms=None, pattern=None):
    """Set the LED in one go: blink speeds (half-periods in ms), pattern, then the mode.

    blink_ms: {"blink": ms, "fast": ms} or None to leave the panel's speeds alone.
    pattern:  list of ms for mode "pattern"."""
    value = mode_value(mode)
    with open_panel(path) as dev:
        if blink_ms:
            s, f = int(blink_ms["blink"]), int(blink_ms["fast"])
            _send_feature(dev, [0x04, s & 0xFF, s >> 8, f & 0xFF, f >> 8])
        if value == MODES["pattern"]:
            steps = clean_pattern(pattern or [])
            for i in range(0, max(len(steps), 1), 2):
                a, b = (steps[i:i + 2] + [0, 0])[:2]
                _send_feature(dev, [0x05, i, len(steps), a & 0xFF, a >> 8, b & 0xFF, b >> 8])
        if dev.write([0x00, value]) < 0:
            raise OSError("write to panel failed")


LED_RESET_BIT = 0x8000   # padding bit 15: a button has reset (darkened) the LED


def read_status(path):
    """Return (button bits, led_reset). Bit 0 = button 1."""
    with open_panel(path) as dev:
        r = dev.get_input_report(0, 3)
    data = r[1:] if len(r) == 3 else r
    bits = data[0] | (data[1] << 8)
    return bits & ~LED_RESET_BIT, bool(bits & LED_RESET_BIT)


def read_buttons(path):
    """Return the current button bits (bit 0 = button 1)."""
    return read_status(path)[0]


# ---- Key mapping (stored on the board) --------------------------------------
KEY_NONE, KEY_HOLD, KEY_TAP = 0, 1, 2
MODE_MASK = 0x03
FLAG_ACK_LED = 0x80   # switching the button ON turns the LED off until the next event
FEATURE_LEN = 8
CONFIG_MARKER = 0xA1


class PanelConfigError(RuntimeError):
    pass


def _get_feature(dev):
    r = dev.get_feature_report(0, FEATURE_LEN + 1)
    data = r[1:] if len(r) == FEATURE_LEN + 1 else r
    if len(data) < FEATURE_LEN or data[0] != CONFIG_MARKER:
        raise PanelConfigError("Panel firmware doesn't support key mapping - re-upload the sketch.")
    return data


def _send_feature(dev, data):
    data = (list(data) + [0] * FEATURE_LEN)[:FEATURE_LEN]
    if dev.send_feature_report([0x00] + data) < 0:
        raise OSError("could not send configuration to panel")


def button_count(path):
    """How many buttons the panel's firmware has: 10 = full panel, 2 = mini panel."""
    with open_panel(path) as dev:
        return _get_feature(dev)[7]


def read_key_map(path):
    """Return a list of {'mode', 'ack', 'on': (mods, key), 'off': (mods, key)} per button.

    'ack' = pressing the button turns the LED off until the next event."""
    result = []
    with open_panel(path) as dev:
        count = _get_feature(dev)[7]
        for i in range(count):
            _send_feature(dev, [0x02, i])
            d = _get_feature(dev)
            if d[1] != i:
                raise PanelConfigError(f"panel answered for button {d[1] + 1}, expected {i + 1}")
            result.append({"mode": d[2] & MODE_MASK, "ack": bool(d[2] & FLAG_ACK_LED),
                           "on": (d[3], d[4]), "off": (d[5], d[6])})
    return result


def write_key_map(path, entries, save=True):
    """Send every button's key mapping and (by default) store it in EEPROM."""
    with open_panel(path) as dev:
        for i, e in enumerate(entries):
            mode = e["mode"] | (FLAG_ACK_LED if e.get("ack") else 0)
            _send_feature(dev, [0x01, i, mode, *e["on"], *e["off"]])
        if save:
            _send_feature(dev, [0x03])


def set_led(mode):
    """Find the panel and set its LED. Raises RuntimeError if not plugged in."""
    path = find_panel()
    if path is None:
        raise RuntimeError("Apollo switch panel not found - is it plugged in?")
    set_led_path(path, mode)


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    arg = sys.argv[1].lower()
    try:
        set_led(arg if arg in MODES else int(arg))
    except (RuntimeError, ValueError, OSError) as err:
        print(f"Error: {err}")
        sys.exit(1)
    print(f"LED set to {arg}")


if __name__ == "__main__":
    main()
