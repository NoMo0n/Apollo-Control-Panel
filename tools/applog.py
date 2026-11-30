"""Tiny log file next to the settings (ApolloLED/apollo_led.log), for diagnosing
problems that happen while the app runs hidden in the tray."""
import os
import sys
import threading
import time

MAX_BYTES = 256 * 1024
_lock = threading.Lock()


def log_path():
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "ApolloLED", "apollo_led.log")


def log(message):
    try:
        path = log_path()
        with _lock:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
                os.replace(path, path + ".old")
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {message}\n")
    except OSError:
        pass
