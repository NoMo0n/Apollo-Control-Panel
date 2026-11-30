"""Start Apollo LED at login (hidden in the tray), on Windows and macOS.

Windows: HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run value.
macOS:   ~/Library/LaunchAgents/com.apolloswitch.led.plist (RunAtLoad).
Only offered for the packaged app (.exe / .app); a plain .py script has no
stable thing to launch.
"""
import os
import plistlib
import sys

NAME = "Apollo LED"
MAC_LABEL = "com.apolloswitch.led"
MAC_PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{MAC_LABEL}.plist")
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def supported():
    return bool(getattr(sys, "frozen", False)) and sys.platform in ("win32", "darwin")


def _command():
    # Frozen: sys.executable is the .exe, or .app/Contents/MacOS/<name> on macOS.
    return [sys.executable, "--minimized"]


def is_enabled():
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY) as key:
                winreg.QueryValueEx(key, NAME)
            return True
        except OSError:
            return False
    if sys.platform == "darwin":
        return os.path.exists(MAC_PLIST)
    return False


def set_enabled(enabled):
    if not supported():
        raise RuntimeError("Start at login works only in the packaged app.")
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                exe, arg = _command()
                winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{exe}" {arg}')
            else:
                try:
                    winreg.DeleteValue(key, NAME)
                except FileNotFoundError:
                    pass
    else:
        if enabled:
            os.makedirs(os.path.dirname(MAC_PLIST), exist_ok=True)
            with open(MAC_PLIST, "wb") as f:
                plistlib.dump({"Label": MAC_LABEL, "ProgramArguments": _command(),
                               "RunAtLoad": True, "ProcessType": "Interactive"}, f)
        elif os.path.exists(MAC_PLIST):
            os.remove(MAC_PLIST)
