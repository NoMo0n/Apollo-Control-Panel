import json
import os
import time

import core
from core import (Engine, classify, clean_blink, format_seconds, load_config, normalize_rule,
                  rule_mode, rule_summary, save_config)


def test_classify():
    assert classify(None) == "unavailable"
    assert classify(True) == "on" and classify(0) == "off"
    for text, want in [("on", "on"), ("TRUE", "on"), ("1", "on"), ("off", "off"), ("", "off"),
                       ("blink", "blink"), ("fast", "fast"), ("armed", "on")]:
        assert classify(text) == want, text


def test_rule_mode_uses_trigger_mode_unless_source_says_blink():
    rule = normalize_rule({"mode": "on"})
    assert rule_mode("yes", rule) == "on"
    assert rule_mode("fast", rule) == "fast"
    assert rule_mode("off", rule) == "off"


def test_normalize_rule_fixes_bad_values_and_migrates_minutes():
    r = normalize_rule({"source": "bogus", "mode": "nope", "channel": "My Alarm!", "clear_after": "x"})
    assert (r["source"], r["mode"], r["channel"], r["clear_after"]) == ("process", "on", "myalarm", 0)
    assert normalize_rule({"notify_timeout": 2})["clear_after"] == 120


def test_format_seconds_and_summary():
    assert format_seconds(45) == "45 s"
    assert format_seconds(90) == "1 min 30 s"
    assert format_seconds(3600) == "1 h"
    r = normalize_rule({"source": "http", "channel": "alarm", "clear_after": 30})
    assert rule_summary(r) == "Local listener · /alarm/on · off after 30 s"


def test_clean_blink_clamps():
    assert clean_blink({"blink": 1, "fast": "x"}) == {"blink": 20, "fast": 125}


def test_config_round_trip(config_dir):
    cfg = load_config()
    cfg["rules"] = [normalize_rule({"name": "Test", "source": "file", "file_path": "x.txt"})]
    cfg["launch"] = {"3": "notepad.exe", "4": "   "}
    save_config(cfg)
    again = load_config()
    assert again["rules"][0]["name"] == "Test"
    assert again["launch"] == {"3": "notepad.exe"}          # blank targets dropped


def test_old_single_source_config_is_migrated(config_dir):
    with open(core.config_path(), "w", encoding="utf-8") as f:
        json.dump({"source": "file", "file_path": "led.txt", "when_on": "blink",
                   "process_names": "game.exe"}, f)
    cfg = load_config()
    by_source = {r["source"]: r for r in cfg["rules"]}
    assert by_source["file"]["enabled"] and by_source["file"]["mode"] == "blink"
    assert not by_source["process"]["enabled"]
    os.remove(core.config_path())


def _engine(tmp_path, *rules, override="auto"):
    cfg = load_config()
    cfg["override"] = override
    cfg["rules"] = [normalize_rule(r) for r in rules]
    return Engine(cfg)


def _file(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


def test_most_urgent_trigger_wins(tmp_path):
    eng = _engine(tmp_path,
                  {"name": "A", "source": "file", "file_path": _file(tmp_path, "a", "on"), "mode": "on"},
                  {"name": "B", "source": "file", "file_path": _file(tmp_path, "b", "on"), "mode": "fast"},
                  {"name": "C", "source": "file", "file_path": _file(tmp_path, "c", "off"), "mode": "blink"})
    mode, pattern, events, rules_st, winner, override, error = eng._evaluate()
    assert (mode, winner, error) == ("fast", 1, None)
    assert [s["active"] for s in rules_st] == [True, True, False]


def test_manual_override_beats_triggers(tmp_path):
    eng = _engine(tmp_path, {"source": "file", "file_path": _file(tmp_path, "a", "on"), "mode": "fast"},
                  override="on")
    assert eng._evaluate()[0] == "on"


def test_pattern_trigger_sends_its_steps_and_falls_back_to_on(tmp_path):
    eng = _engine(tmp_path, {"source": "file", "file_path": _file(tmp_path, "a", "on"),
                             "mode": "pattern", "pattern": "SOS"})
    eng.cfg["patterns"] = [{"name": "SOS", "steps": [100, 100]}]
    mode, pattern, *_ = eng._evaluate()
    assert (mode, pattern) == ("pattern", [100, 100])
    eng.cfg["patterns"] = []                                   # pattern deleted
    assert eng._evaluate()[0] == "on"


def test_turn_off_after_timer(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(core.time, "monotonic", lambda: clock[0])
    eng = _engine(tmp_path, {"source": "file", "file_path": _file(tmp_path, "a", "on"), "clear_after": 5})
    assert eng._evaluate()[0] == "on"
    clock[0] += 6
    mode, _, _, rules_st, *_ = eng._evaluate()
    assert mode == "off" and rules_st[0]["expired"]


def test_missing_file_is_inactive_not_an_error(tmp_path):
    eng = _engine(tmp_path, {"source": "file", "file_path": str(tmp_path / "missing.txt")})
    mode, *_, error = eng._evaluate()
    assert mode == "off" and error is None


def test_preview_shows_a_trigger_then_returns_to_normal(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(core, "find_panels", lambda: [b"panel"])
    monkeypatch.setattr(core, "button_count", lambda path: 10)
    monkeypatch.setattr(core, "read_status", lambda path: (0, False))
    monkeypatch.setattr(core, "send_led", lambda path, mode, **kw: sent.append((mode, kw.get("pattern"))))
    eng = _engine(tmp_path)
    eng.cfg["patterns"] = [{"name": "SOS", "steps": [100, 100]}]
    eng.TICK = 0.02
    eng.start()
    try:
        time.sleep(0.15)
        eng.preview({"name": "Chrome", "mode": "pattern", "pattern": "SOS"}, seconds=0.3)
        time.sleep(0.1)
        assert eng.status["preview"] == {"name": "Chrome", "label": "Pattern: SOS"}
        assert eng.status["mode"] == "pattern"
        time.sleep(0.5)
        assert eng.status["preview"] is None and eng.status["mode"] == "off"
    finally:
        eng.shutdown(turn_off=False)
    assert sent == [("off", None), ("pattern", [100, 100]), ("off", None)]


def test_panel_reset_clears_only_opted_in_active_notification_triggers(tmp_path):
    eng = _engine(tmp_path,
                  {"name": "Chrome", "source": "notify", "notify_apps": "Google Chrome", "clear_on_reset": True},
                  {"name": "Discord", "source": "notify", "notify_apps": "Discord"},
                  {"name": "Idle", "source": "notify", "notify_apps": "Teams", "clear_on_reset": True})
    cleared = []

    class FakeSource:
        def clear(self, rule):
            cleared.append(rule["name"])
            return 1
    eng.sources = [FakeSource(), FakeSource(), FakeSource()]
    eng._on_panel_reset([{"active": True}, {"active": True}, {"active": False}])
    assert cleared == ["Chrome"]          # Discord didn't opt in; Teams had nothing showing


def test_clear_on_reset_defaults_off():
    assert normalize_rule({})["clear_on_reset"] is False
    assert normalize_rule({"clear_on_reset": 1})["clear_on_reset"] is True
