"""Keys page: what each panel button types. Stored on the panel (EEPROM)."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QHeaderView, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

import theme
import os
import re

from launcher import IS_MAC, launch, target_label
from keynames import MODE_LABELS, action_text, combo_text
from panels import get_model, section as panel_section
from led import KEY_HOLD, KEY_NONE, KEY_TAP, PanelConfigError, read_buttons, read_key_map, write_key_map
from widgets import ComboEditor, Segmented, card, label, section

HINTS = {
    KEY_NONE: "Joystick button only. No keys are typed.",
    KEY_TAP: "Taps the ON combo when switched on and the OFF combo when switched off "
             "(leave OFF empty to do nothing). Best for toggle switches.",
    KEY_HOLD: "Holds the ON combo down the whole time the switch is on. Best for push buttons; "
              "on a toggle switch it acts like a stuck key.",
}


def blank_entry():
    return {"mode": KEY_NONE, "ack": False, "on": (0, 0), "off": (0, 0)}


class KeysPage(QWidget):
    POLL_MS = 250

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.model = get_model(win.engine.status.get("model"))
        self.entries = [blank_entry() for _ in range(self.model.buttons)]
        self.loaded = False
        self.dirty = False
        self.selected = 0
        self.last_bits = 0
        self._populating = False

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 22)
        root.setSpacing(14)
        root.addWidget(label("Keys", "h1"))
        root.addWidget(label("Flip a switch to select it, then choose what it types. Saved bindings "
                             "live on the panel and work without this app.", "subtitle", wrap=True))

        # ---- table ------------------------------------------------------------
        tcard, tl = card(margins=(4, 4, 4, 4))
        self.table = QTableWidget(len(self.entries), 6)
        self.table.setHorizontalHeaderLabels(["#", "NAME", "ACTION", "WHEN ON", "WHEN OFF", "OPENS"])
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setFocusPolicy(Qt.NoFocus)
        hh = self.table.horizontalHeader()
        hh.setHighlightSections(False)
        hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for col, mode in enumerate([QHeaderView.ResizeToContents, QHeaderView.Stretch,
                                    QHeaderView.ResizeToContents, QHeaderView.ResizeToContents,
                                    QHeaderView.ResizeToContents, QHeaderView.ResizeToContents]):
            hh.setSectionResizeMode(col, mode)
        self.table.verticalHeader().setDefaultSectionSize(31)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.itemSelectionChanged.connect(self.on_select)
        tl.addWidget(self.table)
        root.addWidget(tcard)

        # ---- editor ---------------------------------------------------------
        ecard, el = card(spacing=12)
        el.addWidget(section("Edit button"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        self.name_edit = QLineEdit()
        self.name_edit.textEdited.connect(self.on_edit)
        self.mode_seg = Segmented([(str(m), MODE_LABELS[m]) for m in (KEY_NONE, KEY_TAP, KEY_HOLD)])
        self.mode_seg.changed.connect(lambda _: self.on_edit())
        self.on_editor = ComboEditor()
        self.off_editor = ComboEditor()
        for ed in (self.on_editor, self.off_editor):
            ed.changed.connect(self.on_edit)
            ed.capture_failed.connect(lambda t: self.set_status(f"Can't type '{t}' - pick it from the list."))
        self.ack_check = QCheckBox("Also turn the LED off until the next event (LED reset)")
        self.ack_check.toggled.connect(lambda _: self.on_edit())
        # Open a program when switched ON (handled by this app, saved right away).
        launch_row = QHBoxLayout()
        launch_row.setSpacing(8)
        self.launch_edit = QLineEdit()
        self.launch_edit.setPlaceholderText("Program, file or link to open when switched ON (optional)")
        self.launch_edit.setToolTip(r"e.g. C:\Games\game.exe, a shortcut (.lnk), https://discord.com/app, "
                                    r"steam://rungameid/…, or a command like  notepad.exe C:\notes.txt")
        self.launch_edit.textEdited.connect(self.on_launch_edit)
        launch_row.addWidget(self.launch_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_launch)
        launch_row.addWidget(browse)
        self.test_launch_btn = QPushButton("Test")
        self.test_launch_btn.setToolTip("Open it now")
        self.test_launch_btn.clicked.connect(self.test_launch)
        launch_row.addWidget(self.test_launch_btn)
        launch_w = QWidget()
        launch_w.setLayout(launch_row)
        launch_row.setContentsMargins(0, 0, 0, 0)
        rows = [("Name", self.name_edit), ("Action", self.mode_seg), ("When ON", self.on_editor),
                ("When OFF", self.off_editor), ("", self.ack_check), ("Also open", launch_w)]
        for r, (text, w) in enumerate(rows):
            grid.addWidget(label(text, "muted"), r, 0)
            grid.addWidget(w, r, 1)
        grid.setColumnStretch(1, 1)
        el.addLayout(grid)
        self.hint = label("", "muted", wrap=True)
        el.addWidget(self.hint)
        root.addWidget(ecard)
        root.addStretch(1)

        # ---- footer ---------------------------------------------------------
        foot = QHBoxLayout()
        self.status = label("", "muted", wrap=True)
        foot.addWidget(self.status, 1)
        reload_btn = QPushButton("Reload from panel")
        reload_btn.clicked.connect(self.load)
        foot.addWidget(reload_btn)
        self.save_btn = QPushButton("Save to panel")
        self.save_btn.setObjectName("primary")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save)
        foot.addWidget(self.save_btn)
        root.addLayout(foot)

        self.refresh_table()
        self.table.selectRow(0)
        self.timer = QTimer(self, interval=self.POLL_MS, timeout=self.poll)
        self.timer.start()

    # ---- helpers ----------------------------------------------------------------
    def default_name(self, i):
        names = self.model.names
        return names[i] if i < len(names) else f"Button {i + 1}"

    def set_model(self, model):
        """A different kind of panel was plugged in (or chosen in Settings): start over."""
        if model == self.model:
            return
        self.model = model
        self.entries = [blank_entry() for _ in range(model.buttons)]
        self.loaded = self.dirty = False
        self.selected, self.last_bits = 0, 0
        self.refresh_table()
        self.table.selectRow(0)
        self.on_select()
        self.set_status("")

    def name_of(self, i):
        """Custom name if the user set one, else the faceplate name."""
        name = panel_section(self.win.cfg, "button_names", self.model).get(str(i), "").strip()
        # Older versions saved their "Button 4 (pin A0)" default as if it were custom.
        if not name or re.fullmatch(r"Button \d+( \(pin \w+\))?", name):
            return self.default_name(i)
        return name

    def set_status(self, text, ok=False):
        self.status.setObjectName("ok" if ok else "muted")
        self.status.setText(text)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def row_values(self, i):
        e = self.entries[i]
        mode = e["mode"]
        return [str(i + 1), self.name_of(i), action_text(e),
                combo_text(*e["on"]) if mode != KEY_NONE else "—",
                combo_text(*e["off"]) if mode == KEY_TAP else "—",
                target_label(self.launch_target(i)) or "—"]

    def update_row(self, i):
        active = bool(self.last_bits & (1 << i))
        bg = QBrush(QColor(theme.colors()["active_row"])) if active else QBrush()
        for col, text in enumerate(self.row_values(i)):
            item = self.table.item(i, col)
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(i, col, item)
            item.setText(text)
            item.setBackground(bg)
            if col == 1:
                hint = self.model.pins[i] if i < len(self.model.pins) else ""
                item.setToolTip(f"Button {i + 1}" + (f", {hint}" if hint else ""))
            if col == 5:
                item.setToolTip(self.launch_target(i))
            if col == 0:
                item.setForeground(QBrush(QColor(theme.colors()["muted"])))

    def refresh_table(self):
        self.table.setRowCount(len(self.entries))
        for i in range(len(self.entries)):
            self.update_row(i)
        # Show every row without an inner scrollbar.
        rows_h = self.table.verticalHeader().defaultSectionSize() * len(self.entries)
        self.table.setFixedHeight(rows_h + self.table.horizontalHeader().sizeHint().height() + 4)

    def on_select(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        self.selected = rows[0].row()
        e = self.entries[self.selected]
        self._populating = True
        self.name_edit.setText(self.name_of(self.selected))
        self.name_edit.setPlaceholderText(self.default_name(self.selected))
        self.mode_seg.set_value(str(e["mode"]))
        self.on_editor.set(e["on"])
        self.off_editor.set(e["off"])
        self.ack_check.setChecked(bool(e.get("ack")))
        self.launch_edit.setText(self.launch_target(self.selected))
        self._populating = False
        self.update_enabled()

    # ---- launch a program (app-side, not stored on the panel) ---------------------
    def launch_target(self, i):
        return panel_section(self.win.cfg, "launch", self.model).get(str(i), "")

    def set_launch_target(self, i, target):
        launches = panel_section(self.win.cfg, "launch", self.model)
        if target.strip():
            launches[str(i)] = target.strip()
        else:
            launches.pop(str(i), None)
        self.win.save_config()
        self.update_row(i)

    def on_launch_edit(self, text):
        if not self._populating:
            self.set_launch_target(self.selected, text)
            if text.strip():
                self.set_status("✓  Saved. Opens while Apollo LED is running (window or tray).", ok=True)

    def browse_launch(self):
        if IS_MAC:
            path, _ = QFileDialog.getOpenFileName(self, "Choose what to open", "/Applications")
        else:
            start = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs")
            path, _ = QFileDialog.getOpenFileName(self, "Choose what to open", start,
                                                  "Programs and shortcuts (*.exe *.lnk *.url *.bat *.cmd);;All files (*)")
        if path:
            path = os.path.normpath(path)
            self.launch_edit.setText(path)
            self.on_launch_edit(path)

    def test_launch(self):
        target = self.launch_edit.text().strip()
        if not target:
            self.set_status("Type or browse for something to open first.")
            return
        try:
            launch(target)
            self.set_status(f"Opened {target_label(target)}.", ok=True)
        except Exception as err:
            self.set_status(f"Couldn't open it: {err}")

    def update_enabled(self):
        mode = int(self.mode_seg.value() or KEY_NONE)
        self.on_editor.setEnabled(mode != KEY_NONE)
        self.off_editor.setEnabled(mode == KEY_TAP)
        self.hint.setText(HINTS[mode])

    def on_edit(self, *_):
        if self._populating:
            return
        i = self.selected
        names = panel_section(self.win.cfg, "button_names", self.model)
        text = self.name_edit.text().strip()
        if text and text != self.default_name(i):
            names[str(i)] = text
        else:
            names.pop(str(i), None)
        new = {"mode": int(self.mode_seg.value() or KEY_NONE), "ack": self.ack_check.isChecked(),
               "on": self.on_editor.get(), "off": self.off_editor.get()}
        if new != self.entries[i]:
            self.entries[i] = new
            self.dirty = True
            self.set_status("Unsaved changes. Click Save to panel.")
        self.update_enabled()
        self.update_row(i)

    # ---- panel I/O ----------------------------------------------------------------
    def load(self):
        path = self.win.engine.path
        if not path:
            self.set_status("Panel not connected.")
            return
        try:
            entries = read_key_map(path)
        except (PanelConfigError, OSError, ValueError) as err:
            self.loaded = True   # don't retry every poll; Reload retries
            self.set_status(f"Couldn't read the panel: {err}")
            return
        self.entries, self.loaded, self.dirty = entries, True, False
        self.refresh_table()
        self.table.selectRow(min(self.selected, len(entries) - 1))
        self.on_select()
        self.set_status("Loaded from the panel.")

    def save(self):
        self.win.save_config()   # button names live in the app config
        path = self.win.engine.path
        if not path:
            self.set_status("Panel not connected. Plug it in and try again.")
            return False
        try:
            write_key_map(path, self.entries, save=True)
            ok = read_key_map(path) == self.entries
        except (PanelConfigError, OSError, ValueError) as err:
            self.set_status(f"Couldn't save: {err}")
            return False
        if not ok:
            self.set_status("The panel read back different values. Try again.")
            return False
        self.dirty = False
        self.set_status("✓  Saved to the panel. Works without this app.", ok=True)
        return True

    def poll(self):
        """Highlight pressed buttons and select the one just switched on."""
        path = self.win.engine.path
        if not path:
            self.loaded = False
            return
        if not self.loaded and not self.dirty:
            self.load()
        if not (self.isVisible() and self.window().isVisible()):
            return
        if self.on_editor.capture.isChecked() or self.off_editor.capture.isChecked():
            return
        try:
            bits = read_buttons(path)
        except (OSError, ValueError):
            return
        if bits != self.last_bits:
            newly_on = bits & ~self.last_bits
            self.last_bits = bits
            for i in range(len(self.entries)):
                self.update_row(i)
            for i in range(len(self.entries)):
                if newly_on & (1 << i):
                    self.table.selectRow(i)
                    break

    def retheme(self):
        self.refresh_table()
