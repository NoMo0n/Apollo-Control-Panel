import sys
import time
import types

import launcher
from panels import FULL, MINI


def test_target_label():
    assert launcher.target_label("https://discord.com/app") == "discord.com"
    assert launcher.target_label("steam://rungameid/223750") == "Steam"
    assert launcher.target_label("") == ""
    if sys.platform == "win32":
        assert launcher.target_label(r"notepad.exe C:\notes.txt") == "notepad"


def test_launch_rejects_empty():
    import pytest
    with pytest.raises(ValueError):
        launcher.launch("  ")


def test_fires_on_switch_on_edges_only(monkeypatch):
    """Switches already ON at start don't fire; repeat presses within the cooldown count once."""
    fired = []
    monkeypatch.setattr(launcher, "launch", fired.append)
    states = iter([0b10, 0b10, 0b11, 0b11, 0b10, 0b11] + [0b11] * 10000)
    monkeypatch.setattr(launcher, "read_buttons", lambda path: next(states))
    win = types.SimpleNamespace(cfg={"launch": {"0": "A", "1": "B"}},
                                engine=types.SimpleNamespace(path=b"panel", model=FULL))
    lt = launcher.Launcher(win)
    lt.POLL = 0.005
    lt.start()
    time.sleep(0.3)
    lt.stop()
    lt.join(1)
    assert fired == ["A"]


def test_mini_panel_uses_its_own_launch_targets(monkeypatch):
    fired = []
    monkeypatch.setattr(launcher, "launch", fired.append)
    states = iter([0b00, 0b10] + [0b10] * 10000)        # mini: Master Alarm is button 2
    monkeypatch.setattr(launcher, "read_buttons", lambda path: next(states))
    win = types.SimpleNamespace(cfg={"launch": {"1": "full-panel target"}, "launch_mini": {"1": "mini target"}},
                                engine=types.SimpleNamespace(path=b"panel", model=MINI))
    lt = launcher.Launcher(win)
    lt.POLL = 0.005
    lt.start()
    time.sleep(0.2)
    lt.stop()
    lt.join(1)
    assert fired == ["mini target"]
