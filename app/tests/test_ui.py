"""Smoke tests: the whole window builds and every page draws, for both panels, without hardware."""
import pytest

import core


@pytest.mark.parametrize("model, rows", [("full", 10), ("mini", 2)])
def test_main_window_builds(qapp, monkeypatch, model, rows):
    monkeypatch.setattr(core, "find_panels", lambda: [])
    from apollo_led_app import MainWindow
    from core import load_config, save_config
    cfg = load_config()
    cfg["panel_model"] = model
    save_config(cfg)
    win = MainWindow(qapp)
    try:
        for page in win.pages:
            win.go_to(page)
            assert not page.grab().isNull()
        assert win.keys_page.table.rowCount() == rows
        assert win.keys_page.table.columnCount() == 6
        assert win.panel_page.twin.model == model
    finally:
        win.launcher.stop()
        win.engine.shutdown(turn_off=False)
        win.tray.hide()
        cfg["panel_model"] = "auto"
        save_config(cfg)


def test_saving_a_trigger_previews_it_but_deleting_does_not(qapp, monkeypatch):
    monkeypatch.setattr(core, "find_panels", lambda: [])
    import led_page
    from apollo_led_app import MainWindow
    win = MainWindow(qapp)
    previews = []
    monkeypatch.setattr(win.engine, "preview", lambda rule, seconds=None: previews.append(rule["mode"]))
    monkeypatch.setattr(led_page.QMessageBox, "question", lambda *a, **k: led_page.QMessageBox.Yes)
    try:
        lp = win.led_page
        lp.edit(-1)
        lp.source_seg.set_value("http")
        lp.show_source("http")
        lp.mode_seg.set_value("fast")
        lp.save_rule()
        assert previews == ["fast"]
        lp.delete(len(lp.rules()) - 1)
        assert previews == ["fast"]
    finally:
        win.launcher.stop()
        win.engine.shutdown(turn_off=False)
        win.tray.hide()
