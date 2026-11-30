"""Regenerate the README screenshots in docs/images/.

    python scripts/screenshots.py            (from the app folder, in its venv)

Uses sample settings in a temporary folder (your real settings are untouched)
and never changes the real LED. If the panel is plugged in, the Panel and Keys
pages show its live switches and saved keys.
"""
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
OUT = os.path.join(os.path.dirname(APP_DIR), "docs", "images")
sys.path.insert(0, os.path.join(APP_DIR, "src"))

_tmp = tempfile.mkdtemp(prefix="apollo-led-shots-")
for var in ("APPDATA", "XDG_CONFIG_HOME"):
    os.environ[var] = _tmp
if sys.platform == "darwin":
    os.environ["HOME"] = _tmp

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402

core.send_led = lambda *a, **k: None          # never touch the real LED
core.set_led_path = lambda *a, **k: None

SOS = [150, 150, 150, 150, 150, 450, 450, 150, 450, 150, 450, 450, 150, 150, 150, 150, 150, 1400]
SAMPLE = {
    "theme": "dark",
    "override": "auto",
    "http_port": 8765,
    "tray_hint_shown": True,
    "patterns": [{"name": "SOS", "steps": SOS},
                 {"name": "Heartbeat", "steps": [120, 140, 120, 900]}],
    "rules": [
        {"name": "Discord messages", "source": "notify", "notify_apps": "Discord", "mode": "blink",
         "clear_after": 300},
        {"name": "Master alarm", "source": "http", "channel": "alarm", "mode": "pattern", "pattern": "SOS"},
        {"name": "Flight sim running", "source": "process", "process_names": "DCS.exe", "mode": "on"},
        {"name": "Build status", "source": "url", "url": "https://ci.example.com/status.json",
         "url_json_key": "failed", "mode": "fast", "enabled": False},
    ],
    "launch": {"9": "steam://rungameid/220200"},
}


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


def wait_until_lit(app):
    """Pump events until the SOS pattern is in a long flash, so the LED glows in the picture."""
    from widgets import pattern_lit
    end = time.monotonic() + 10
    while time.monotonic() < end:
        app.processEvents()
        t = time.monotonic() * 1000
        if all(pattern_lit(SOS, t + dt) for dt in range(0, 300, 10)):   # inside a long flash
            pump(app, 0.08)
            return
        time.sleep(0.01)


def save(widget, name):
    path = os.path.join(OUT, name)
    widget.grab().save(path)
    print(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    cfg = core.load_config()
    cfg.update({k: v for k, v in SAMPLE.items() if k != "rules"})
    cfg["rules"] = [core.normalize_rule(r) for r in SAMPLE["rules"]]
    core.save_config(cfg)

    app = QApplication(sys.argv[:1])
    from apollo_led_app import MainWindow
    from pattern_dialog import PatternDialog

    win = MainWindow(app)
    win.launcher.stop()                       # no launching while taking pictures
    win.resize(QSize(1020, 820))
    win.move(-4000, 40)                       # off screen; grab() still renders it
    win.show()
    win.engine.http.set_value("alarm", "on")  # the "Master alarm" trigger is active
    pump(app, 2.5)

    win.go_to(win.led_page)
    pump(app, 0.6)
    wait_until_lit(app)
    save(win, "led-page.png")

    win.led_page.edit(1)                      # the trigger editor, open on "Master alarm"
    pump(app, 0.6)
    save(win.led_page.editor, "trigger-editor.png")
    win.led_page.close_editor()

    win.go_to(win.keys_page)
    win.keys_page.table.selectRow(9)
    pump(app, 0.8)
    save(win, "keys-page.png")

    win.go_to(win.panel_page)
    pump(app, 1.0)
    wait_until_lit(app)
    save(win, "panel-page.png")

    dlg = PatternDialog(win, "SOS", SOS)
    dlg.move(-4000, 40)
    dlg.show()
    pump(app, 0.7)
    save(dlg, "pattern-recorder.png")
    dlg.reject()

    win.engine.shutdown(turn_off=False)
    win.tray.hide()


if __name__ == "__main__":
    main()
