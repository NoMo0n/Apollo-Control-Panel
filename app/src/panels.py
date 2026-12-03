"""The panels this app supports, and settings kept separately for each one.

Full panel: 3 ON-OFF switches, 3 ON-OFF-ON switches and Master Alarm (10 buttons).
Mini panel: 1 ON-OFF switch and Master Alarm (2 buttons).

The firmware reports its button count, so the app can tell which one is plugged in.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class PanelModel:
    key: str
    title: str
    buttons: int
    names: tuple        # default name per button
    pins: tuple         # default ItsyBitsy pin per button
    alarm: int          # Master Alarm's button index


FULL = PanelModel(
    "full", "Full panel", 10,
    ("Bottom 1", "Bottom 2", "Bottom 3", "Top 1 up", "Top 1 down",
     "Top 2 up", "Top 2 down", "Top 3 up", "Top 3 down", "Master Alarm"),
    ("pin 7", "pin 9", "pin 10", "pin A0", "pin A1", "pin A2", "pin A3", "pin A4", "pin A5", "pin 11"),
    alarm=9)

MINI = PanelModel(
    "mini", "Mini panel", 2,
    ("Switch", "Master Alarm"),
    ("pin 7", "pin 11"),
    alarm=1)

MODELS = {m.key: m for m in (FULL, MINI)}
PANEL_CHOICES = [("auto", "Auto-detect"), ("full", "Full panel"), ("mini", "Mini panel")]


def model_for_buttons(count):
    """Which panel reports this many buttons (unknown counts are treated as the full panel)."""
    return MINI if count == MINI.buttons else FULL


def get_model(key):
    return MODELS.get(key, FULL)


def section(cfg, key, model):
    """A per-panel settings dict, e.g. button names or launch targets.

    The full panel uses cfg[key] (as older versions did); the mini panel uses cfg[key + "_mini"],
    so its button 2 (Master Alarm) never picks up the full panel's button 2 settings."""
    name = key if get_model(getattr(model, "key", model)).key == "full" else f"{key}_mini"
    value = cfg.get(name)
    if not isinstance(value, dict):
        value = cfg[name] = {}
    return value
