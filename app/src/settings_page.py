"""Settings page: appearance, background running, about."""
import os
import sys

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

import autostart
import logo
from core import config_path
from panels import PANEL_CHOICES, get_model
from widgets import Segmented, card, label, section


class SettingsPage(QWidget):
    def __init__(self, win, version):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 22)
        root.setSpacing(14)
        root.addWidget(label("Settings", "h1"))
        root.addWidget(label("Appearance and how the app runs.", "subtitle"))

        # appearance
        c, lay = card(spacing=10)
        lay.addWidget(section("Appearance"))
        self.theme_seg = Segmented([("system", "Match system"), ("dark", "Dark"), ("light", "Light")])
        self.theme_seg.set_value(win.cfg.get("theme", "system"))
        self.theme_seg.changed.connect(win.set_theme)
        lay.addWidget(self.theme_seg)
        root.addWidget(c)

        # which panel
        c, lay = card(spacing=10)
        lay.addWidget(section("Panel type"))
        lay.addWidget(label("Auto-detect uses whichever panel is plugged in: the full panel or the mini "
                            "(Master Alarm and one switch). Choose one to make the app use only that panel, "
                            "e.g. when both are plugged in.", "muted", wrap=True))
        self.panel_seg = Segmented(PANEL_CHOICES)
        self.panel_seg.set_value(win.cfg.get("panel_model", "auto"))
        self.panel_seg.changed.connect(self.set_panel_model)
        lay.addWidget(self.panel_seg)
        self.panel_info = label("", "muted", wrap=True)
        lay.addWidget(self.panel_info)
        root.addWidget(c)
        self._panel_timer = QTimer(self, interval=500, timeout=self.update_panel_info)
        self._panel_timer.start()
        self.update_panel_info()

        # background
        mac = sys.platform == "darwin"
        c, lay = card(spacing=10)
        lay.addWidget(section("Running in the background"))
        where = "menu bar" if mac else "system tray"
        lay.addWidget(label(f"Closing the window keeps the LED running from the {where} icon. "
                            f"Choose Quit from that icon's menu to exit; the LED turns off when "
                            f"the app quits.", "muted", wrap=True))
        self.login = QCheckBox("Start at login, hidden in the menu bar" if mac
                               else "Start with Windows, hidden in the tray")
        self.login.setChecked(autostart.is_enabled())
        self.login.toggled.connect(self.toggle_login)
        if not autostart.supported():
            self.login.setEnabled(False)
            self.login.setToolTip("Available in the packaged app (.exe / .app).")
        lay.addWidget(self.login)
        self.login_error = label("", "error", wrap=True)
        self.login_error.hide()
        lay.addWidget(self.login_error)
        root.addWidget(c)

        # about
        c, lay = card(spacing=10)
        lay.addWidget(section("About"))
        row = QHBoxLayout()
        row.setSpacing(16)
        mark = QLabel()
        mark.setPixmap(logo.render(logo.APP_ICON_SVG, 64, 64, self.devicePixelRatioF()))
        row.addWidget(mark, 0, Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label("Apollo LED", "bigvalue"))
        text.addWidget(label(f"Version {version}  ·  Adafruit ItsyBitsy 32u4 switch panel", "muted"))
        folder = os.path.basename(os.path.dirname(config_path()))
        self.cfg_label = label(f"Settings file: …/{folder}/config.json", "mono")
        self.cfg_label.setToolTip(config_path())
        text.addWidget(self.cfg_label)
        row.addLayout(text, 1)
        open_btn = QPushButton("Open settings folder")
        open_btn.clicked.connect(self.open_folder)
        row.addWidget(open_btn, 0, Qt.AlignTop)
        lay.addLayout(row)
        root.addWidget(c)
        root.addStretch(1)

    def set_panel_model(self, value):
        self.win.cfg["panel_model"] = value
        self.win.apply_config()
        self.update_panel_info()

    def update_panel_info(self):
        st = self.win.engine.status
        model = get_model(st.get("model"))
        if st.get("connected"):
            text = f"Connected: {model.title.lower()} ({model.buttons} controls)."
        elif st.get("error") and "Panel type" in st["error"]:
            text = st["error"].split("; ")[-1]
        else:
            text = f"No panel plugged in. Showing the {model.title.lower()} layout."
        if text != self.panel_info.text():
            self.panel_info.setText(text)

    def toggle_login(self, enabled):
        try:
            autostart.set_enabled(enabled)
            self.login_error.hide()
        except (OSError, RuntimeError) as err:
            self.login.blockSignals(True)
            self.login.setChecked(autostart.is_enabled())
            self.login.blockSignals(False)
            self.login_error.setText(f"Couldn't change this: {err}")
            self.login_error.show()

    def open_folder(self):
        folder = os.path.dirname(config_path())
        os.makedirs(folder, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
