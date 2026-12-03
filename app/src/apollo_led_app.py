#!/usr/bin/env python3
"""Apollo LED - companion app for the Apollo switch panel (PySide6).

Pages:  LED      - triggers that drive the panel's LED, blink speeds, light patterns
        Keys     - what each panel button types (stored on the panel) or opens
        Panel    - live digital twin of the hardware, for testing
        Settings - theme, start at login, about

Closing the window hides it to the system tray (Windows) / menu bar (macOS);
Quit from the tray icon exits. A second launch shows the running window.
"""
import getpass
import sys

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMenu, QMessageBox, QPushButton, QScrollArea, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

import logo
import theme
from core import APP_NAME, Engine, load_config, save_config
from launcher import Launcher
from panels import get_model
from keys_page import KeysPage
from led_page import LedPage
from panel_page import PanelPage
from settings_page import SettingsPage
from widgets import Pill, label

APP_VERSION = "2.1"
INSTANCE_NAME = f"apollo-led-{getpass.getuser()}"


class MainWindow(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.quitting = False
        self.cfg = load_config()
        theme.apply_theme(app, self.cfg.get("theme", "system"))
        self.engine = Engine(self.cfg)
        self.engine.start()
        self.launcher = Launcher(self)
        self.launcher.start()

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(logo.app_icon())
        avail = app.primaryScreen().availableGeometry()
        self.resize(min(1020, avail.width() - 40), min(870, avail.height() - 60))
        self.setMinimumSize(860, 560)

        root = QWidget()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self.build_sidebar())
        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.led_page = LedPage(self)
        self.keys_page = KeysPage(self)
        self.panel_page = PanelPage(self)
        self.settings_page = SettingsPage(self, APP_VERSION)
        self.pages = [self.led_page, self.keys_page, self.panel_page, self.settings_page]
        for page in self.pages:
            scroll = QScrollArea()          # pages scroll on small screens
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        h.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.nav_buttons[0].setChecked(True)

        self.build_tray()
        self._tray_state = None
        self._model = None                   # the first refresh lays the pages out for the panel
        self.timer = QTimer(self, interval=250, timeout=self.refresh)
        self.timer.start()
        self.refresh()
        app.styleHints().colorSchemeChanged.connect(self.on_system_scheme_changed)

    # ---- layout -------------------------------------------------------------
    def build_sidebar(self):
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(210)
        v = QVBoxLayout(side)
        v.setContentsMargins(16, 22, 16, 18)
        v.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        self.mark = QLabel()
        brand.addWidget(self.mark)
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addStretch(1)
        words.addWidget(label("APOLLO", "wordmark"))
        words.addWidget(label("SWITCH PANEL", "wordsub"))
        words.addStretch(1)
        brand.addLayout(words, 1)
        v.addLayout(brand)
        v.addSpacing(26)
        self.update_mark()

        self.nav_group = QButtonGroup(self)
        self.nav_buttons = []
        for i, text in enumerate(["LED", "Keys", "Panel", "Settings"]):
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.stack.setCurrentIndex(i))
            self.nav_group.addButton(b)
            self.nav_buttons.append(b)
            v.addWidget(b)
        v.addStretch(1)
        self.side_pill = Pill()
        v.addWidget(self.side_pill, 0, Qt.AlignLeft)
        v.addSpacing(4)
        v.addWidget(label(f"v{APP_VERSION}", "muted"))
        return side

    def update_mark(self):
        dpr = self.devicePixelRatioF()
        self.mark.setPixmap(logo.render(logo.MARK_SVG, 22, 73, dpr))

    def build_tray(self):
        self.tray = QSystemTrayIcon(logo.tray_icon("off", False), self)
        menu = QMenu()
        show = QAction(f"Show {APP_NAME}", menu)
        show.triggered.connect(self.show_window)
        quit_ = QAction("Quit", menu)
        quit_.triggered.connect(self.request_quit)
        menu.addAction(show)
        menu.addSeparator()
        menu.addAction(quit_)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.on_tray_activated)
        self.tray.setToolTip(APP_NAME)
        self.tray.show()

    # ---- behaviour --------------------------------------------------------------
    def refresh(self):
        st = self.engine.status
        model = st.get("model", "full")
        if model != self._model:              # a different kind of panel: re-lay-out the pages
            self._model = model
            self.keys_page.set_model(get_model(model))
            self.panel_page.set_model(model)
            if self.cfg.get("last_model") != model:
                self.cfg["last_model"] = model
                self.save_config()
        self.led_page.refresh(st)
        self.side_pill.set_state(st["connected"], "Connected" if st["connected"] else "No panel")
        reset = st.get("reset", False)
        state = ("off" if reset else st["mode"], st["connected"])
        if state != self._tray_state:
            self._tray_state = state
            self.tray.setIcon(logo.tray_icon(*state))
            if not st["connected"]:
                tip = "panel not connected"
            elif reset:
                tip = "LED reset by panel button"
            else:
                tip = f"LED {st['mode']}"
            self.tray.setToolTip(f"{APP_NAME} - {tip}")

    def apply_config(self):
        self.engine.update_config(self.cfg)
        self.save_config()

    def save_config(self):
        try:
            save_config(self.cfg)
        except OSError:
            pass

    def set_theme(self, pref):
        self.cfg["theme"] = pref
        self.settings_page.theme_seg.set_value(pref)
        self.save_config()
        self.retheme()

    def on_system_scheme_changed(self, *_):
        if self.cfg.get("theme", "system") == "system":
            self.retheme()

    def retheme(self):
        theme.apply_theme(self.app, self.cfg.get("theme", "system"))
        self.keys_page.retheme()
        self.update_mark()
        self.update()

    def on_tray_activated(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.isVisible() and not self.isMinimized() and reason == QSystemTrayIcon.Trigger:
                self.hide()
            else:
                self.show_window()

    def go_to(self, page):
        i = self.pages.index(page)
        self.stack.setCurrentIndex(i)
        self.nav_buttons[i].setChecked(True)

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.quitting:
            event.accept()
            return
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self.cfg.get("tray_hint_shown"):
                where = "menu bar" if sys.platform == "darwin" else "system tray"
                self.tray.showMessage(APP_NAME, f"Still running in the {where}, keeping the LED updated. "
                                                f"Right-click the icon to quit.", logo.app_icon(), 4000)
                self.cfg["tray_hint_shown"] = True
                self.save_config()
        else:
            event.ignore()
            self.request_quit()

    def request_quit(self):
        if self.keys_page.dirty:
            self.show_window()
            self.go_to(self.keys_page)
            answer = QMessageBox.question(
                self, APP_NAME, "You have key changes that aren't saved to the panel.\nSave them now?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
            if answer == QMessageBox.Cancel:
                return
            if answer == QMessageBox.Save and not self.keys_page.save():
                if QMessageBox.question(self, APP_NAME, "Saving failed. Quit anyway?") != QMessageBox.Yes:
                    return
        self.quitting = True
        self.save_config()
        self.timer.stop()
        self.launcher.stop()
        self.engine.shutdown(turn_off=True)
        self.tray.hide()
        self.app.quit()


class QuitFilter(QObject):
    """Route platform quit requests (Cmd+Q, logout) through request_quit()."""

    def __init__(self, window):
        super().__init__()
        self.window = window

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Quit and not self.window.quitting:
            QTimer.singleShot(0, self.window.request_quit)
            return True
        return False


def notify_running_instance():
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(b"show")
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


def main():
    if sys.platform == "win32":
        try:  # own taskbar identity (correct icon when run from source)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ApolloSwitch.ApolloLED")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(logo.app_icon())

    if notify_running_instance():
        return 0
    server = QLocalServer()
    QLocalServer.removeServer(INSTANCE_NAME)   # clear a stale socket after a crash
    server.listen(INSTANCE_NAME)

    win = MainWindow(app)

    def on_connection():
        conn = server.nextPendingConnection()
        conn.readyRead.connect(lambda: b"show" in bytes(conn.readAll()) and win.show_window())
    server.newConnection.connect(on_connection)

    quit_filter = QuitFilter(win)
    app.installEventFilter(quit_filter)

    if "--minimized" in sys.argv and QSystemTrayIcon.isSystemTrayAvailable():
        pass  # start hidden in the tray
    else:
        win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
