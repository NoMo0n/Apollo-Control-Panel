"""Open a program, file or web page when a panel switch turns ON.

Bindings live in the app config ("launch" / "launch_mini": {"<button index>": "<target>"}), so they
only work while Apollo LED is running (in the window or the tray). A target can be:
  - a program, shortcut or document:  C:\\Games\\DCS\\bin\\DCS.exe,  notes.txt
  - a web page or app link:           https://discord.com/app,  steam://rungameid/223750
  - a command line:                   notepad.exe C:\\notes\\checklist.txt
  - macOS: an app name:               Safari
"""
import os
import shlex
import subprocess
import sys
import threading
import time

from applog import log
from led import read_buttons
from panels import section as panel_section

IS_MAC = sys.platform == "darwin"


def target_label(target):
    """Short name for a target, for the Keys table."""
    t = (target or "").strip().strip('"')
    if not t:
        return ""
    if "://" in t:
        scheme, rest = t.split("://", 1)
        if scheme.lower() not in ("http", "https"):
            return scheme.capitalize()            # steam://... -> Steam
        return rest.split("/")[0] or t
    if os.path.exists(t):
        return os.path.splitext(os.path.basename(t.rstrip("\\/")))[0] or t
    first = t.split()[0] if not IS_MAC else t
    return os.path.splitext(os.path.basename(first))[0] or t


def launch(target):
    """Open `target`. Raises OSError / ValueError with a readable message on failure."""
    t = (target or "").strip()
    if not t:
        raise ValueError("Nothing to launch.")
    plain = t.strip('"')
    if IS_MAC:
        if os.path.exists(plain) or "://" in plain:
            subprocess.Popen(["open", plain])
        elif subprocess.run(["open", "-a", plain], capture_output=True).returncode != 0:
            subprocess.Popen(shlex.split(t), start_new_session=True)
        return
    if os.path.exists(plain) or "://" in plain:
        os.startfile(plain)                     # programs, shortcuts, documents, links
        return
    # A command line, e.g. "notepad.exe C:\notes.txt" or a program on the PATH.
    subprocess.Popen(t, shell=True, cwd=os.path.expanduser("~"),
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)


class Launcher(threading.Thread):
    """Watches the panel's switches and launches a switch's target when it turns ON."""
    POLL = 0.04          # seconds; short enough to catch a quick button press
    COOLDOWN = 1.0       # ignore repeat presses of the same button within this time

    def __init__(self, win):
        super().__init__(daemon=True)
        self.win = win
        self.error = None
        self._last_bits = None
        self._last_fire = {}
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        while not self._stop_event.is_set():
            launches = panel_section(self.win.cfg, "launch", self.win.engine.model)
            targets = {k: v for k, v in launches.items() if str(v).strip()}
            path = self.win.engine.path
            if not targets or not path:
                self._last_bits = None            # re-prime: don't fire for switches already ON
                self._stop_event.wait(0.5)
                continue
            try:
                bits = read_buttons(path)
            except Exception:
                self._last_bits = None
                self._stop_event.wait(0.5)
                continue
            if self._last_bits is not None:
                newly_on = bits & ~self._last_bits
                for key, target in targets.items():
                    try:
                        i = int(key)
                    except ValueError:
                        continue
                    if newly_on & (1 << i) and time.monotonic() - self._last_fire.get(i, 0) >= self.COOLDOWN:
                        self._last_fire[i] = time.monotonic()
                        self.fire(i, target)
            self._last_bits = bits
            self._stop_event.wait(self.POLL)

    def fire(self, i, target):
        try:
            launch(target)
            self.error = None
            log(f"button {i + 1} launched {target}")
        except Exception as err:
            self.error = f"Couldn't open {target}: {err}"
            log(f"button {i + 1}: {self.error}")
