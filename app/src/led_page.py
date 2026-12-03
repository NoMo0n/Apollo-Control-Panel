"""LED page: triggers that decide what the panel's LED does, plus a manual override."""
import sys

import psutil
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                               QLineEdit, QMessageBox, QPushButton, QSizePolicy, QSpinBox, QDoubleSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

import theme
from core import (DEFAULT_RULE, LED_MODE_LABELS, OVERRIDES, SOURCE_LABELS, SOURCES, TRIGGER_MODES,
                  clean_channel, mode_label, normalize_rule, rule_summary)
from logo import LED_COLORS
from notify import IS_MAC, WATCHER
import widgets
from pattern_dialog import PatternDialog, pattern_text
from widgets import LedIndicator, Pill, Segmented, card, label, led_lit, section

SOURCE_SHORT = {"notify": "Notification", "process": "Program", "file": "Text file", "url": "Web URL", "http": "Listener"}
OVERRIDE_LABELS = {"auto": "Auto (triggers)", **LED_MODE_LABELS}

HINTS = {
    "notify": ("Active while the app has unread messages: the red badge on its Dock icon. "
               "Separate several apps with commas. Needs Accessibility permission the first time."
               if IS_MAC else
               "Active while the app has notifications in the Windows notification centre; opening or "
               "dismissing them turns it off. Each new notification is a new event, so it relights after a "
               "Master Alarm reset. Separate several apps with commas. In Discord, turn on "
               "Settings › Notifications › Enable Desktop Notifications."),
    "process": "Active while the program is running. Pick from running programs or type a name "
               "(e.g. notepad.exe, Safari). Separate several with commas.",
    "file": "Active when the file says on / true / 1 (off / false / 0 / empty = inactive). Text "
            "'blink' or 'fast' picks that mode instead. Each save counts as a new event.",
    "url": "Polls the address. Leave the JSON field blank to use the whole response, or use dots "
           "for nested fields (status.armed). Errors count as inactive.",
    "http": "Other apps, scripts or a Stream Deck call this address. Give each listener trigger "
            "its own channel name. Only this computer can reach it.",
}


class TriggerDot(QWidget):
    """Small LED showing what one trigger is asking for right now."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self.mode = "off"
        self.enabled = True
        self.pattern = None
        self._shown = None
        self._timer = QTimer(self, interval=40, timeout=self._tick)
        self._timer.start()

    def set_mode(self, mode, enabled, pattern=None):
        self.mode, self.enabled, self.pattern = mode, enabled, pattern
        self._tick()

    def _tick(self):
        lit = led_lit(self.mode, True, self.pattern)
        if lit != self._shown:
            self._shown = lit
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = theme.colors()
        col = QColor(LED_COLORS[self.mode]) if self._shown else QColor(c["led_off"])
        if not self.enabled:
            col = QColor(c["surface2"])
        p.setPen(QPen(QColor(c["border_strong"]), 1.5))
        p.setBrush(col)
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.end()


class TriggerRow(QFrame):
    def __init__(self, page, index, rule):
        super().__init__()
        self.setObjectName("trigger")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(12)
        self.dot = TriggerDot()
        lay.addWidget(self.dot)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(rule["name"] or SOURCE_LABELS[rule["source"]], "rulename"))
        self.detail = label(rule_summary(rule), "muted")
        self.detail.setMinimumWidth(80)
        text.addWidget(self.detail)
        lay.addLayout(text, 1)
        self.state = label("", "muted")
        lay.addWidget(self.state)
        lay.addWidget(label(mode_label(rule), "modetag"))
        self.enabled = QCheckBox("Enabled")
        self.enabled.setToolTip("Enable or disable this trigger")
        self.enabled.setChecked(rule["enabled"])
        self.enabled.toggled.connect(lambda on: page.set_enabled(index, on))
        lay.addWidget(self.enabled)
        edit = QPushButton("Edit")
        edit.setObjectName("small")
        edit.setCursor(Qt.PointingHandCursor)
        edit.clicked.connect(lambda: page.edit(index))
        lay.addWidget(edit)
        delete = QPushButton("✕")
        delete.setObjectName("danger")
        delete.setToolTip("Delete trigger")
        delete.setCursor(Qt.PointingHandCursor)
        delete.clicked.connect(lambda: page.delete(index))
        lay.addWidget(delete)
        self._winner = None

    def refresh(self, rule, st, winner, reset=False):
        # While a panel button has reset the LED, every dot goes dark like the panel.
        self.dot.set_mode(st["mode"] if st and not reset else "off", rule["enabled"],
                          st.get("pattern") if st else None)
        if not rule["enabled"]:
            state = "disabled"
        elif st and st["error"]:
            state = "error"
        elif st and st["active"] and reset:
            state = "active · reset"
        elif st and st["active"]:
            state = "active" + (f" ({LED_MODE_LABELS[st['mode']]})" if st["mode"] != rule["mode"] else "")
            if rule["mode"] == "pattern" and st["mode"] == "on":
                state = "active (pattern missing)"
        elif st and st.get("expired"):
            state = "timed out"
        else:
            state = "idle"
        self.state.setText(state)
        if st and st["error"]:
            self.state.setToolTip(st["error"])
        if winner != self._winner:
            self._winner = winner
            self.setProperty("winner", winner)
            self.style().unpolish(self)
            self.style().polish(self)


class PatternRow(QFrame):
    def __init__(self, page, index, pat, used):
        super().__init__()
        self.setObjectName("trigger")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(12)
        dot = TriggerDot()
        dot.set_mode("pattern", True, pat["steps"])      # loops the pattern as a preview
        lay.addWidget(dot)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(label(pat["name"], "rulename"))
        detail = pattern_text(pat["steps"])
        detail += f" · used by {used} trigger{'s' if used != 1 else ''}" if used else " · not used yet"
        text.addWidget(label(detail, "muted"))
        lay.addLayout(text, 1)
        edit = QPushButton("Edit")
        edit.setObjectName("small")
        edit.setToolTip("Rename, preview on the panel, or record it again")
        edit.setCursor(Qt.PointingHandCursor)
        edit.clicked.connect(lambda: page.record_pattern(index))
        lay.addWidget(edit)
        delete = QPushButton("✕")
        delete.setObjectName("danger")
        delete.setToolTip("Delete pattern")
        delete.setCursor(Qt.PointingHandCursor)
        delete.clicked.connect(lambda: page.delete_pattern(index))
        lay.addWidget(delete)


class LedPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.editing = None          # None = editor closed, -1 = new trigger, else index
        widgets.BLINK_MS.update(win.cfg["blink_ms"])
        self.rows = []
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 22)
        root.setSpacing(14)
        root.addWidget(label("LED", "h1"))
        root.addWidget(label("Triggers decide what the panel's light does. When several are active, "
                             "the most urgent wins: Fast blink, then Pattern, then Slow blink, then On.",
                             "subtitle", wrap=True))

        # ---- status hero ------------------------------------------------------
        hero, hl = card(margins=(14, 10, 22, 10))
        row = QHBoxLayout()
        row.setSpacing(18)
        hl.addLayout(row)
        self.led = LedIndicator(84)
        row.addWidget(self.led)
        info = QVBoxLayout()
        info.setSpacing(4)
        info.addStretch(1)
        info.addWidget(section("Live status"))
        self.mode_label = label("—", "bigvalue")
        info.addWidget(self.mode_label)
        self.follow_label = label("", "muted", wrap=True)
        info.addWidget(self.follow_label)
        self.reset_label = label("", "muted", wrap=True)
        self.reset_label.hide()
        info.addWidget(self.reset_label)
        self.error_label = label("", "error", wrap=True)
        self.error_label.hide()
        info.addWidget(self.error_label)
        info.addStretch(1)
        row.addLayout(info, 1)
        self.pill = Pill()
        row.addWidget(self.pill, 0, Qt.AlignTop | Qt.AlignRight)
        root.addWidget(hero)

        # ---- manual override ----------------------------------------------------
        c, lay = card(spacing=10)
        lay.addWidget(section("Manual override"))
        self.override_seg = Segmented([(k, OVERRIDE_LABELS[k]) for k in OVERRIDES])
        self.override_seg.set_value(win.cfg.get("override", "auto"))
        self.override_seg.changed.connect(self.set_override)
        lay.addWidget(self.override_seg)
        root.addWidget(c)

        # ---- triggers -------------------------------------------------------------
        c, lay = card(spacing=8)
        head = QHBoxLayout()
        head.addWidget(section("Triggers"))
        head.addStretch(1)
        self.add_btn = QPushButton("+  Add trigger")
        self.add_btn.setObjectName("primary")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(lambda: self.edit(-1))
        head.addWidget(self.add_btn)
        lay.addLayout(head)
        self.rows_box = QVBoxLayout()
        self.rows_box.setSpacing(6)
        lay.addLayout(self.rows_box)
        self.empty_label = label("No triggers yet. Add one to make the LED react to a program, "
                                 "a text file, a web address or another app.", "muted", wrap=True)
        lay.addWidget(self.empty_label)
        root.addWidget(c)

        # ---- editor -------------------------------------------------------------------
        self.editor, el = card(spacing=10)
        self.editor_title = section("New trigger")
        el.addWidget(self.editor_title)
        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Mission alarm")
        self.source_seg = Segmented([(k, SOURCE_SHORT[k]) for k, _ in SOURCES])
        self.source_seg.changed.connect(self.show_source)
        self.stack = QStackedWidget()
        self.pages = {}
        for key, builder in [("notify", self.build_notify), ("process", self.build_process), ("file", self.build_file),
                             ("url", self.build_url), ("http", self.build_http)]:
            w = builder()
            if key in SOURCE_SHORT and key in dict(SOURCES):
                self.pages[key] = self.stack.addWidget(w)
        self.mode_seg = Segmented([(m, LED_MODE_LABELS[m]) for m in TRIGGER_MODES])
        self.mode_seg.changed.connect(self.update_pattern_choice)
        mode_row = QWidget()
        ml = QHBoxLayout(mode_row)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(10)
        ml.addWidget(self.mode_seg)
        self.pattern_box = QComboBox()
        self.pattern_box.setMinimumWidth(170)
        ml.addWidget(self.pattern_box)
        self.pattern_rec = QPushButton("Record new…")
        self.pattern_rec.setCursor(Qt.PointingHandCursor)
        self.pattern_rec.clicked.connect(self.record_for_trigger)
        ml.addWidget(self.pattern_rec)
        ml.addStretch(1)
        # Turn off: a reset button OR a time limit, whichever comes first
        clear = QWidget()
        cl = QHBoxLayout(clear)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)
        self.clear_spin = QSpinBox()
        self.clear_spin.setRange(0, 86400)
        self.clear_spin.setSingleStep(5)
        self.clear_spin.setSuffix(" s")
        self.clear_spin.setSpecialValueText("never")
        self.clear_spin.setMinimumWidth(110)
        self.clear_spin.setToolTip("Seconds after the trigger's last event before the LED goes dark. "
                                   "A new event starts the timer again. 0 = never.")
        cl.addWidget(label("after", "muted"))
        cl.addWidget(self.clear_spin)
        self.clear_note = label("", "muted", wrap=True)
        cl.addWidget(self.clear_note, 1)
        for r, (text, w) in enumerate([("Name", self.name_edit), ("Watch", self.source_seg),
                                       ("", self.stack), ("LED", mode_row), ("Turn off", clear)]):
            form.addWidget(label(text, "muted"), r, 0)
            form.addWidget(w, r, 1)
        form.setColumnStretch(1, 1)
        el.addLayout(form)
        self.hint = label("", "muted", wrap=True)
        el.addWidget(self.hint)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.close_editor)
        btns.addWidget(cancel)
        self.save_btn = QPushButton("Save trigger")
        self.save_btn.setObjectName("primary")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_rule)
        btns.addWidget(self.save_btn)
        el.addLayout(btns)
        self.editor.hide()
        root.addWidget(self.editor)

        # ---- blink speeds -------------------------------------------------------------
        c, lay = card(spacing=10)
        lay.addWidget(section("Blink speed"))
        speeds = QHBoxLayout()
        speeds.setSpacing(12)
        self.speed_boxes = {}
        for key, text in [("blink", "Slow blink"), ("fast", "Fast blink")]:
            speeds.addWidget(label(text, "muted"))
            box = QDoubleSpinBox()
            box.setRange(0.1, 25.0)
            box.setDecimals(1)
            box.setSingleStep(0.5)
            box.setSuffix(" flashes/s")
            box.setMinimumWidth(150)
            box.setValue(500 / win.cfg["blink_ms"][key])
            box.valueChanged.connect(self.set_speeds)
            self.speed_boxes[key] = box
            speeds.addWidget(box)
            speeds.addSpacing(14)
        reset_speed = QPushButton("Defaults")
        reset_speed.setCursor(Qt.PointingHandCursor)
        reset_speed.clicked.connect(lambda: [self.speed_boxes["blink"].setValue(1.0),
                                             self.speed_boxes["fast"].setValue(4.0)])
        speeds.addWidget(reset_speed)
        speeds.addStretch(1)
        lay.addLayout(speeds)
        root.addWidget(c)

        # ---- patterns ------------------------------------------------------------------
        c, lay = card(spacing=8)
        head = QHBoxLayout()
        head.addWidget(section("Light patterns"))
        head.addStretch(1)
        rec = QPushButton("●  Record pattern")
        rec.setObjectName("primary")
        rec.setCursor(Qt.PointingHandCursor)
        rec.clicked.connect(lambda: self.record_pattern())
        head.addWidget(rec)
        lay.addLayout(head)
        self.pattern_rows_box = QVBoxLayout()
        self.pattern_rows_box.setSpacing(6)
        lay.addLayout(self.pattern_rows_box)
        self.pattern_empty = label("Tap out your own flash rhythm with the mouse, then choose it as a "
                                   "trigger's LED mode. Save as many as you like.", "muted", wrap=True)
        lay.addWidget(self.pattern_empty)
        self.pattern_rows = []
        root.addWidget(c)
        root.addStretch(1)

        self.rebuild_rows()
        self.rebuild_patterns()

    # ---- blink speeds & patterns ---------------------------------------------------------
    def set_speeds(self, *_):
        # flashes per second -> half-period in ms (ms on = ms off)
        self.win.cfg["blink_ms"] = {k: int(round(500 / box.value())) for k, box in self.speed_boxes.items()}
        widgets.BLINK_MS.update(self.win.cfg["blink_ms"])
        self.win.apply_config()

    def patterns(self):
        return self.win.cfg.setdefault("patterns", [])

    def rebuild_patterns(self):
        for r in self.pattern_rows:
            r.setParent(None)
            r.deleteLater()
        self.pattern_rows = []
        for i, pat in enumerate(self.patterns()):
            used = sum(1 for r in self.rules() if r["mode"] == "pattern" and r["pattern"] == pat["name"])
            row = PatternRow(self, i, pat, used)
            self.pattern_rows.append(row)
            self.pattern_rows_box.addWidget(row)
        self.pattern_empty.setVisible(not self.pattern_rows)
        self.fill_pattern_box()

    def record_pattern(self, index=None):
        """Record a new pattern (index None) or edit / re-record an existing one. Returns its name."""
        pats = self.patterns()
        old = pats[index] if index is not None else None
        taken = [p["name"] for i, p in enumerate(pats) if i != index]
        dlg = PatternDialog(self.win, old["name"] if old else f"Pattern {len(pats) + 1}",
                            old["steps"] if old else None, taken)
        if not dlg.exec() or not dlg.result_pattern:
            return None
        new = dlg.result_pattern
        if old:
            if old["name"] != new["name"]:            # keep triggers pointing at the renamed pattern
                for r in self.rules():
                    if r["pattern"] == old["name"]:
                        r["pattern"] = new["name"]
            pats[index] = new
        else:
            pats.append(new)
        self.win.apply_config()
        self.rebuild_rows()
        self.rebuild_patterns()
        return new["name"]

    def delete_pattern(self, index):
        pat = self.patterns()[index]
        users = [r["name"] or SOURCE_LABELS[r["source"]] for r in self.rules()
                 if r["mode"] == "pattern" and r["pattern"] == pat["name"]]
        msg = f"Delete the pattern “{pat['name']}”?"
        if users:
            msg += f"\n\nUsed by: {', '.join(users)}. Those triggers will light steadily instead."
        if QMessageBox.question(self, "Delete pattern", msg) != QMessageBox.Yes:
            return
        del self.patterns()[index]
        self.win.apply_config()
        self.rebuild_rows()
        self.rebuild_patterns()

    def fill_pattern_box(self):
        current = self.pattern_box.currentText()
        self.pattern_box.clear()
        self.pattern_box.addItems([p["name"] for p in self.patterns()])
        if current:
            self.pattern_box.setCurrentText(current)
        self.update_pattern_choice()

    def update_pattern_choice(self, *_):
        is_pattern = self.mode_seg.value() == "pattern"
        self.pattern_box.setVisible(is_pattern and self.pattern_box.count() > 0)
        self.pattern_rec.setVisible(is_pattern)

    def record_for_trigger(self):
        name = self.record_pattern()
        if name:
            self.pattern_box.setCurrentText(name)

    # ---- source settings ------------------------------------------------------
    def build_notify(self):
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.notify_box = QComboBox()
        self.notify_box.setEditable(True)
        self.notify_box.setInsertPolicy(QComboBox.NoInsert)
        self.notify_box.lineEdit().setPlaceholderText("App name, e.g. Discord")
        self.notify_box.setToolTip("Apps that have shown notifications are listed here. "
                                   "You can also type any app name.")
        refresh = QPushButton("Refresh list")
        refresh.clicked.connect(self.fill_notify_list)
        grid.addWidget(label("Apps", "muted"), 0, 0)
        grid.addWidget(self.notify_box, 0, 1, 1, 2)
        grid.addWidget(refresh, 0, 3)
        self.clear_on_reset = QCheckBox("Panel reset also clears these notifications")
        self.clear_on_reset.setToolTip(
            "When a panel button with LED reset is pressed, also remove this trigger's notifications "
            "from the Windows notification centre. The messages stay unread in the app itself. "
            "Works while Apollo LED is running.")
        grid.addWidget(self.clear_on_reset, 1, 1, 1, 3)
        if sys.platform == "darwin":          # other apps' Dock badges can't be cleared
            self.clear_on_reset.hide()
        grid.setColumnStretch(2, 1)
        return w

    def fill_notify_list(self):
        WATCHER.start()
        current = self.notify_box.currentText()
        self.notify_box.clear()
        self.notify_box.addItems(WATCHER.app_names())
        self.notify_box.setCurrentText(current)

    def build_process(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.process_box = QComboBox()
        self.process_box.setEditable(True)
        self.process_box.setInsertPolicy(QComboBox.NoInsert)
        self.process_box.lineEdit().setPlaceholderText("Program name, e.g. notepad.exe")
        lay.addWidget(self.process_box, 1)
        refresh = QPushButton("Refresh list")
        refresh.clicked.connect(self.fill_process_list)
        lay.addWidget(refresh)
        return w

    def fill_process_list(self):
        current = self.process_box.currentText()
        names = sorted({p.info["name"] for p in psutil.process_iter(["name"]) if p.info.get("name")},
                       key=str.lower)
        self.process_box.clear()
        self.process_box.addItems(names)
        self.process_box.setCurrentText(current)

    def build_file(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("Choose a text file to watch")
        lay.addWidget(self.file_edit, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_file)
        lay.addWidget(browse)
        return w

    def browse_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file to watch", self.file_edit.text())
        if path:
            self.file_edit.setText(path)

    def build_url(self):
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://…")
        self.url_key_edit = QLineEdit()
        self.url_key_edit.setPlaceholderText("optional, e.g. status.armed")
        self.url_interval = QSpinBox()
        self.url_interval.setRange(1, 3600)
        self.url_interval.setSuffix(" s")
        grid.addWidget(label("URL", "muted"), 0, 0)
        grid.addWidget(self.url_edit, 0, 1, 1, 3)
        grid.addWidget(label("JSON field", "muted"), 1, 0)
        grid.addWidget(self.url_key_edit, 1, 1)
        grid.addWidget(label("Every", "muted"), 1, 2)
        grid.addWidget(self.url_interval, 1, 3)
        grid.setColumnStretch(1, 1)
        return w

    def build_http(self):
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.channel_edit = QLineEdit()
        self.channel_edit.setPlaceholderText("e.g. alarm")
        self.channel_edit.textChanged.connect(self.update_http_example)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setToolTip("Shared by all listener triggers")
        self.port_spin.valueChanged.connect(self.update_http_example)
        self.http_example = label("", "mono")
        self.http_example.setTextInteractionFlags(Qt.TextSelectableByMouse)
        copy = QPushButton("Copy URL")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.http_url("on")))
        grid.addWidget(label("Channel", "muted"), 0, 0)
        grid.addWidget(self.channel_edit, 0, 1)
        grid.addWidget(label("Port", "muted"), 0, 2)
        grid.addWidget(self.port_spin, 0, 3)
        grid.addWidget(self.http_example, 1, 0, 1, 3)
        grid.addWidget(copy, 1, 3)
        grid.setColumnStretch(1, 1)
        return w

    def http_url(self, value):
        return f"http://localhost:{self.port_spin.value()}/{clean_channel(self.channel_edit.text())}/{value}"

    def update_http_example(self, *_):
        self.http_example.setText(f"{self.http_url('on')}   ·   …/off   ·   …/fast")

    def show_source(self, key):
        if key not in self.pages:
            return
        self.stack.setCurrentIndex(self.pages[key])
        # Size the settings area to the shown source, not the tallest one.
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            policy = QSizePolicy.Preferred if i == self.pages[key] else QSizePolicy.Ignored
            w.setSizePolicy(QSizePolicy.Preferred, policy)
        self.stack.adjustSize()
        self.hint.setText(HINTS[key])

    # ---- triggers -------------------------------------------------------------------
    def rules(self):
        return self.win.cfg.setdefault("rules", [])

    def rebuild_rows(self):
        for r in self.rows:
            r.setParent(None)
            r.deleteLater()
        self.rows = [TriggerRow(self, i, rule) for i, rule in enumerate(self.rules())]
        for r in self.rows:
            self.rows_box.addWidget(r)
        self.empty_label.setVisible(not self.rows)

    def commit(self):
        self.win.apply_config()
        self.rebuild_rows()
        self.rebuild_patterns()          # "used by" counts

    def set_override(self, value):
        self.win.cfg["override"] = value
        self.win.apply_config()

    def set_enabled(self, index, on):
        self.rules()[index]["enabled"] = on
        self.win.apply_config()

    def delete(self, index):
        rule = self.rules()[index]
        name = rule["name"] or SOURCE_LABELS[rule["source"]]
        if QMessageBox.question(self, "Delete trigger", f"Delete the trigger “{name}”?") != QMessageBox.Yes:
            return
        del self.rules()[index]
        if self.editing is not None and self.editing >= index:
            self.close_editor()
        self.commit()

    def edit(self, index):
        rule = dict(DEFAULT_RULE) if index < 0 else normalize_rule(self.rules()[index])
        if index < 0:
            rule["source"] = SOURCES[0][0]
            used ={r["channel"] for r in self.rules() if r["source"] == "http"}
            rule["channel"] = "led" if "led" not in used else f"event{len(used) + 1}"
        self.editing = index
        self.editor_title.setText(("New trigger" if index < 0 else "Edit trigger").upper())
        self.name_edit.setText(rule["name"])
        self.source_seg.set_value(rule["source"])
        self.show_source(rule["source"])
        self.fill_process_list()
        self.process_box.setCurrentText(rule["process_names"])
        self.fill_notify_list()
        self.notify_box.setCurrentText(rule["notify_apps"])
        self.clear_on_reset.setChecked(rule["clear_on_reset"])
        self.clear_spin.setValue(int(rule["clear_after"] or 0))
        self.clear_note.setText(self.reset_buttons_text())
        self.file_edit.setText(rule["file_path"])
        self.url_edit.setText(rule["url"])
        self.url_key_edit.setText(rule["url_json_key"])
        self.url_interval.setValue(int(rule["url_interval"]))
        self.channel_edit.setText(rule["channel"])
        self.port_spin.setValue(int(self.win.cfg.get("http_port", 8765)))
        self.mode_seg.set_value(rule["mode"])
        self.fill_pattern_box()
        if rule["pattern"]:
            self.pattern_box.setCurrentText(rule["pattern"])
        self.update_pattern_choice()
        self.editor.show()
        self.name_edit.setFocus()
        QTimer.singleShot(0, lambda: self.parent_scroll_to(self.editor))

    def reset_buttons_text(self):
        """Which panel buttons can reset the LED (set on the Keys page)."""
        kp = self.win.keys_page
        names = [kp.name_of(i) for i, e in enumerate(kp.entries) if e.get("ack")] if kp.loaded else []
        if names:
            return f"…or when {' / '.join(names)} is pressed, whichever comes first."
        if kp.loaded:
            return "…or when a reset button is pressed (none set up yet: tick LED reset on the Keys page)."
        return "…or when a panel button with LED reset is pressed, whichever comes first."

    def parent_scroll_to(self, w):
        scroll = self.parentWidget() and self.parentWidget().parentWidget()
        if hasattr(scroll, "ensureWidgetVisible"):
            scroll.ensureWidgetVisible(w, 0, 20)

    def close_editor(self):
        self.editing = None
        self.editor.hide()

    def save_rule(self):
        rule = normalize_rule({
            "name": self.name_edit.text().strip(),
            "enabled": True if self.editing < 0 else self.rules()[self.editing]["enabled"],
            "source": self.source_seg.value(),
            "mode": self.mode_seg.value() or "on",
            "pattern": self.pattern_box.currentText() if self.mode_seg.value() == "pattern" else "",
            "process_names": self.process_box.currentText().strip(),
            "file_path": self.file_edit.text().strip(),
            "url": self.url_edit.text().strip(),
            "url_json_key": self.url_key_edit.text().strip(),
            "url_interval": self.url_interval.value(),
            "channel": self.channel_edit.text(),
            "notify_apps": self.notify_box.currentText().strip(),
            "clear_on_reset": self.clear_on_reset.isChecked(),
            "clear_after": self.clear_spin.value(),
        })
        if rule["mode"] == "pattern" and not rule["pattern"]:
            QMessageBox.information(self, "Save trigger", "Record a pattern first (Record new…), "
                                    "or pick another LED mode.")
            return
        if rule["source"] == "http":
            self.win.cfg["http_port"] = self.port_spin.value()
        if self.editing < 0:
            self.rules().append(rule)
        else:
            self.rules()[self.editing] = rule
        self.close_editor()
        self.commit()
        if rule["enabled"]:
            self.win.engine.preview(rule)      # show what the trigger looks like right away

    # ---- live status --------------------------------------------------------------
    def refresh(self, st):
        mode = st["mode"]
        reset = st.get("reset", False)
        rules = self.rules()
        self.led.set_state("off" if reset else mode, st["connected"], st.get("pattern"))
        if not st["connected"]:
            self.mode_label.setText("No panel")
        elif reset:
            self.mode_label.setText("Off (reset)")
        elif st.get("preview"):
            self.mode_label.setText(st["preview"]["label"])
        else:
            winner = st.get("winner")
            if mode == "pattern" and winner is not None and winner < len(rules):
                self.mode_label.setText(mode_label(rules[winner]))
            else:
                self.mode_label.setText(LED_MODE_LABELS.get(mode, str(mode)))
        winner = st.get("winner")
        if st.get("preview"):
            follow = f"Preview of “{st['preview']['name']}” on the panel…"
        elif st.get("override", "auto") != "auto":
            follow = "Manual override. Set it back to Auto to let triggers drive the LED."
        elif winner is not None and winner < len(rules):
            r = rules[winner]
            follow = f"Showing: {r['name'] or SOURCE_LABELS[r['source']]}"
        elif rules:
            follow = "No trigger is active."
        else:
            follow = "No triggers set up yet."
        self.follow_label.setText(follow)
        self.reset_label.setText(f"Reset by a panel button. Back to {LED_MODE_LABELS.get(mode, mode)} "
                                 f"on the next event." if reset else "")
        self.reset_label.setVisible(reset)
        self.error_label.setText(st["error"] or "")
        self.error_label.setVisible(bool(st["error"]))
        self.pill.set_state(st["connected"], "Panel connected" if st["connected"] else "Panel not found")
        rule_st = st.get("rules", [])
        if len(rule_st) == len(self.rows) == len(rules):
            for i, row in enumerate(self.rows):
                row.refresh(rules[i], rule_st[i], winner == i, reset)
