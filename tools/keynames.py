"""Keyboard tables for the Keys page: HID usage IDs, display names, and
mapping Qt key events to what the panel should type."""
import sys

from PySide6.QtCore import Qt

from led import KEY_HOLD, KEY_NONE, KEY_TAP

IS_MAC = sys.platform == "darwin"

# ---- HID keyboard usage table: (display name, usage ID) ---------------------
_KEYS = [("(none)", 0x00)]
_KEYS += [(c, 0x04 + i) for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")]
_KEYS += [(str((i + 1) % 10), 0x1E + i) for i in range(10)]
_KEYS += [("Enter", 0x28), ("Esc", 0x29), ("Backspace", 0x2A), ("Tab", 0x2B), ("Space", 0x2C),
          ("-", 0x2D), ("=", 0x2E), ("[", 0x2F), ("]", 0x30), ("\\", 0x31), (";", 0x33),
          ("'", 0x34), ("`", 0x35), (",", 0x36), (".", 0x37), ("/", 0x38), ("Caps Lock", 0x39)]
_KEYS += [(f"F{n}", 0x3A + n - 1) for n in range(1, 13)]
_KEYS += [("Print Screen", 0x46), ("Scroll Lock", 0x47), ("Pause", 0x48), ("Insert", 0x49),
          ("Home", 0x4A), ("Page Up", 0x4B), ("Delete", 0x4C), ("End", 0x4D), ("Page Down", 0x4E),
          ("Right", 0x4F), ("Left", 0x50), ("Down", 0x51), ("Up", 0x52), ("Num Lock", 0x53),
          ("Num /", 0x54), ("Num *", 0x55), ("Num -", 0x56), ("Num +", 0x57), ("Num Enter", 0x58)]
_KEYS += [(f"Num {n}", 0x59 + n - 1) for n in range(1, 10)]
_KEYS += [("Num 0", 0x62), ("Num .", 0x63)]
_KEYS += [(f"F{n}", 0x68 + n - 13) for n in range(13, 25)]

KEY_NAMES = [name for name, _ in _KEYS]
NAME_TO_USAGE = dict(_KEYS)
USAGE_TO_NAME = {usage: name for name, usage in _KEYS}

MOD_CTRL, MOD_SHIFT, MOD_ALT, MOD_GUI = 0x01, 0x02, 0x04, 0x08
MODIFIERS = [(MOD_CTRL, "Ctrl"), (MOD_SHIFT, "Shift"),
             (MOD_ALT, "Option" if IS_MAC else "Alt"), (MOD_GUI, "Cmd" if IS_MAC else "Win")]

MODE_LABELS = {KEY_NONE: "Nothing", KEY_TAP: "Tap on change", KEY_HOLD: "Hold while ON"}

DEFAULT_PIN_HINTS = ["pin 7", "pin 9", "pin 10", "pin A0", "pin A1",
                     "pin A2", "pin A3", "pin A4", "pin A5", "pin 11"]

# Names matching the faceplate (see panel_page.py): top row = 3-position
# switches (two buttons each), bottom row = 2-position switches.
DEFAULT_NAMES = ["Bottom 1", "Bottom 2", "Bottom 3", "Top 1 up", "Top 1 down",
                 "Top 2 up", "Top 2 down", "Top 3 up", "Top 3 down", "Master Alarm"]


def combo_text(mods, key):
    parts = [label for bit, label in MODIFIERS if mods & bit]
    if key:
        parts.append(USAGE_TO_NAME.get(key, f"0x{key:02X}"))
    return " + ".join(parts) if parts else "—"


def action_text(e):
    text = MODE_LABELS[e["mode"]] if e["mode"] != KEY_NONE else ""
    if e.get("ack"):
        text = f"{text} · LED reset" if text else "LED reset"
    return text or "—"


# ---- Qt key event -> HID usage ------------------------------------------------
def _k(name):
    return getattr(Qt.Key, name).value


_QT_TO_NAME = {}
for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    _QT_TO_NAME[_k(f"Key_{c}")] = c
for d in range(10):
    _QT_TO_NAME[_k(f"Key_{d}")] = str(d)
for n in range(1, 25):
    _QT_TO_NAME[_k(f"Key_F{n}")] = f"F{n}"
for qt_name, name in {
    # shifted symbols -> the key they live on (US layout)
    "Exclam": "1", "At": "2", "NumberSign": "3", "Dollar": "4", "Percent": "5",
    "AsciiCircum": "6", "Ampersand": "7", "Asterisk": "8", "ParenLeft": "9", "ParenRight": "0",
    "Underscore": "-", "Plus": "=", "BraceLeft": "[", "BraceRight": "]", "Bar": "\\",
    "Colon": ";", "QuoteDbl": "'", "AsciiTilde": "`", "Less": ",", "Greater": ".", "Question": "/",
    # unshifted
    "Minus": "-", "Equal": "=", "BracketLeft": "[", "BracketRight": "]", "Backslash": "\\",
    "Semicolon": ";", "Apostrophe": "'", "QuoteLeft": "`", "Comma": ",", "Period": ".", "Slash": "/",
    # specials
    "Return": "Enter", "Enter": "Num Enter", "Escape": "Esc", "Backspace": "Backspace",
    "Tab": "Tab", "Backtab": "Tab", "Space": "Space", "CapsLock": "Caps Lock",
    "Print": "Print Screen", "ScrollLock": "Scroll Lock", "Pause": "Pause", "Insert": "Insert",
    "Home": "Home", "PageUp": "Page Up", "Delete": "Delete", "End": "End", "PageDown": "Page Down",
    "Right": "Right", "Left": "Left", "Down": "Down", "Up": "Up", "NumLock": "Num Lock",
}.items():
    _QT_TO_NAME[_k(f"Key_{qt_name}")] = name

_KEYPAD = {_k(f"Key_{d}"): f"Num {d}" for d in range(10)}
_KEYPAD.update({_k(f"Key_{q}"): name for q, name in {
    "Period": "Num .", "Slash": "Num /", "Asterisk": "Num *", "Minus": "Num -", "Plus": "Num +",
    "Enter": "Num Enter", "Return": "Num Enter", "Comma": "Num .",
    # Num Lock off
    "Insert": "Num 0", "End": "Num 1", "Down": "Num 2", "PageDown": "Num 3", "Left": "Num 4",
    "Clear": "Num 5", "Right": "Num 6", "Home": "Num 7", "Up": "Num 8", "PageUp": "Num 9",
    "Delete": "Num .",
}.items()})

MODIFIER_QT_KEYS = {_k(n) for n in ("Key_Shift", "Key_Control", "Key_Alt", "Key_Meta",
                                     "Key_AltGr", "Key_Super_L", "Key_Super_R")}


def usage_from_event(event):
    """(mods, usage) for a QKeyEvent, or None if the key isn't supported."""
    key = event.key()
    qmods = event.modifiers()
    name = _KEYPAD.get(key) if qmods & Qt.KeyboardModifier.KeypadModifier else None
    name = name or _QT_TO_NAME.get(key)
    if name is None:
        return None
    mods = 0
    if qmods & Qt.KeyboardModifier.ShiftModifier:
        mods |= MOD_SHIFT
    if qmods & Qt.KeyboardModifier.AltModifier:
        mods |= MOD_ALT
    ctrl = bool(qmods & Qt.KeyboardModifier.ControlModifier)
    meta = bool(qmods & Qt.KeyboardModifier.MetaModifier)
    if IS_MAC:          # Qt on macOS: Control = Cmd key, Meta = Ctrl key
        ctrl, meta = meta, ctrl
    if ctrl:
        mods |= MOD_CTRL
    if meta:
        mods |= MOD_GUI
    return mods, NAME_TO_USAGE[name]
