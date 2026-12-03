import core
from core import Engine, load_config
from panels import FULL, MINI, model_for_buttons, section


def test_button_count_identifies_the_panel():
    assert model_for_buttons(10) is FULL
    assert model_for_buttons(2) is MINI
    assert model_for_buttons(None) is FULL          # very old firmware


def test_settings_are_kept_per_panel():
    cfg = {"launch": {"1": "a"}}
    assert section(cfg, "launch", FULL) == {"1": "a"}
    section(cfg, "launch", MINI)["1"] = "b"
    assert cfg["launch_mini"] == {"1": "b"} and cfg["launch"] == {"1": "a"}


def _engine(monkeypatch, panels, want="auto"):
    """An engine that sees `panels` ({path: button count}) plugged in."""
    monkeypatch.setattr(core, "find_panels", lambda: list(panels))
    monkeypatch.setattr(core, "button_count", lambda path: panels[path])
    cfg = load_config()
    cfg["panel_model"] = want
    return Engine(cfg)


def test_auto_detects_mini(monkeypatch):
    path, model, note = _engine(monkeypatch, {b"m": 2}).pick_panel()
    assert (path, model, note) == (b"m", MINI, None)


def test_choosing_a_panel_ignores_the_other(monkeypatch):
    panels = {b"full": 10, b"mini": 2}
    assert _engine(monkeypatch, panels, "mini").pick_panel()[:2] == (b"mini", MINI)
    assert _engine(monkeypatch, panels, "full").pick_panel()[:2] == (b"full", FULL)


def test_wrong_panel_plugged_in_explains_why(monkeypatch):
    path, model, note = _engine(monkeypatch, {b"full": 10}, "mini").pick_panel()
    assert path is None and "Mini panel" in note


def test_engine_shows_chosen_layout_while_unplugged(monkeypatch):
    assert _engine(monkeypatch, {}, "mini").model is MINI
