"""Smoke test: the whole window builds and every page draws, without a panel attached."""
import core


def test_main_window_builds(qapp, monkeypatch):
    monkeypatch.setattr(core, "find_panel", lambda: None)
    from apollo_led_app import MainWindow
    win = MainWindow(qapp)
    try:
        for page in win.pages:
            win.go_to(page)
            assert not page.grab().isNull()
        assert win.keys_page.table.columnCount() == 6
    finally:
        win.launcher.stop()
        win.engine.shutdown(turn_off=False)
        win.tray.hide()
