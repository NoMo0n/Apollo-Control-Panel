"""Record a custom LED pattern by pressing and releasing the mouse (or Space)."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
                               QWidget)

import theme
from led import MAX_PATTERN, clean_pattern, send_led
from logo import LED_COLORS
from widgets import label, pattern_lit

QUANTUM = 10          # ms
FINAL_GAP = (100, 5000)


def pattern_text(steps):
    if not steps:
        return "Nothing recorded yet"
    flashes = (len(steps) + 1) // 2
    loop = sum(steps) / 1000
    return f"{flashes} flash{'es' if flashes != 1 else ''} · {loop:.1f} s loop"


class TapPad(QWidget):
    """Big round light: hold to light it while recording; plays the pattern otherwise."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setFixedSize(190, 190)
        self.setCursor(Qt.PointingHandCursor)
        self.lit = False
        self.timer = QTimer(self, interval=20, timeout=self.tick)
        self.timer.start()

    def tick(self):
        d = self.dialog
        lit = d.pressed if not d.finished else pattern_lit(d.steps, (time.monotonic() - d.play_start) * 1000)
        if lit != self.lit:
            self.lit = lit
            self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.dialog.press()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.dialog.release()

    def paintEvent(self, _):
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        r = 62
        color = QColor(LED_COLORS["pattern"])
        if self.lit:
            glow = QRadialGradient(center, r + 30)
            g0 = QColor(color); g0.setAlpha(160)
            g1 = QColor(color); g1.setAlpha(0)
            glow.setColorAt(0.5, g0)
            glow.setColorAt(1, g1)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(center, r + 30, r + 30)
            bulb = QRadialGradient(center - QPointF(r * .3, r * .3), r * 1.3)
            bulb.setColorAt(0, QColor("#fff3e8"))
            bulb.setColorAt(0.35, color.lighter(115))
            bulb.setColorAt(1, color.darker(130))
        else:
            base = QColor(c["led_off"])
            bulb = QRadialGradient(center - QPointF(r * .3, r * .3), r * 1.3)
            bulb.setColorAt(0, base.lighter(160))
            bulb.setColorAt(1, base.darker(120))
        ring = QColor(c["accent"]) if self.dialog.recording_active() else QColor(c["border_strong"])
        p.setPen(QPen(ring, 3))
        p.setBrush(QColor(c["surface2"]))
        p.drawEllipse(center, r + 7, r + 7)
        p.setPen(Qt.NoPen)
        p.setBrush(bulb)
        p.drawEllipse(center, r, r)
        p.setBrush(QColor(255, 255, 255, 70))
        p.drawEllipse(QRectF(center.x() - r * .55, center.y() - r * .7, r * .6, r * .35))
        if not self.dialog.steps and not self.dialog.pressed and not self.dialog.finished:
            p.setPen(QColor(c["text"]))
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter, "Hold to\nlight")
        p.end()


class Timeline(QWidget):
    """The recorded steps as a strip: lit bars for ON, gaps for OFF, with a play head."""

    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setFixedHeight(34)
        self.setMinimumWidth(380)
        QTimer(self, interval=30, timeout=self.update).start()

    def paintEvent(self, _):
        d, c = self.dialog, theme.colors()
        steps = list(d.steps)
        if d.pressed and d.t_last is not None and not d.finished:     # show the step in progress
            steps.append(int((time.monotonic() - d.t_last) * 1000))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        p.setPen(QPen(QColor(c["border_strong"]), 1))
        p.setBrush(QColor(c["input"]))
        p.drawRoundedRect(rect, 6, 6)
        total = sum(steps)
        if total:
            scale = (rect.width() - 8) / max(total, 1)
            x = rect.left() + 4
            on = QColor(LED_COLORS["pattern"])
            for i, s in enumerate(steps):
                w = s * scale
                if i % 2 == 0:
                    p.setPen(Qt.NoPen)
                    p.setBrush(on)
                    p.drawRoundedRect(QRectF(x, rect.top() + 6, max(w, 2), rect.height() - 12), 3, 3)
                x += w
            if d.finished:
                t = ((time.monotonic() - d.play_start) * 1000) % total
                hx = rect.left() + 4 + t * scale
                p.setPen(QPen(QColor(c["text"]), 2))
                p.drawLine(QPointF(hx, rect.top() + 3), QPointF(hx, rect.bottom() - 3))
        p.end()


class PatternDialog(QDialog):
    def __init__(self, win, name="", steps=None, taken_names=()):
        super().__init__(win)
        self.win = win
        self.taken = {n.lower() for n in taken_names}
        self.setWindowTitle("Record a light pattern")
        self.setModal(True)
        self.steps = clean_pattern(steps) if steps else []
        self.finished = bool(self.steps)
        self.pressed = False
        self.t_last = None
        self.play_start = time.monotonic()
        self.on_panel = False
        self.result_pattern = None

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        v.addWidget(label("Record a light pattern", "h1"))
        v.addWidget(label("Press and hold the light (or the Space bar) to turn it on, release to turn it off. "
                          f"Tap out your rhythm, then click Finish: the pause before Finish becomes the gap "
                          f"before it repeats. Up to {MAX_PATTERN // 2} flashes.", "subtitle", wrap=True))
        row = QHBoxLayout()
        row.addStretch(1)
        self.pad = TapPad(self)
        row.addWidget(self.pad)
        row.addStretch(1)
        v.addLayout(row)
        self.timeline = Timeline(self)
        v.addWidget(self.timeline)
        self.info = label("", "muted")
        v.addWidget(self.info)

        btns = QHBoxLayout()
        self.restart_btn = QPushButton("Start over")
        self.restart_btn.clicked.connect(self.restart)
        btns.addWidget(self.restart_btn)
        self.finish_btn = QPushButton("Finish")
        self.finish_btn.clicked.connect(self.finish)
        btns.addWidget(self.finish_btn)
        self.panel_btn = QPushButton("Play on panel")
        self.panel_btn.setCheckable(True)
        self.panel_btn.setToolTip("Loop this pattern on the real LED while this window is open")
        self.panel_btn.toggled.connect(self.toggle_panel)
        btns.addWidget(self.panel_btn)
        btns.addStretch(1)
        v.addLayout(btns)

        name_row = QHBoxLayout()
        name_row.addWidget(label("Name", "muted"))
        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("e.g. SOS, Heartbeat, Morse A")
        name_row.addWidget(self.name_edit, 1)
        v.addLayout(name_row)

        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        foot.addWidget(cancel)
        self.save_btn = QPushButton("Save pattern")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self.save)
        foot.addWidget(self.save_btn)
        v.addLayout(foot)

        for b in (self.restart_btn, self.finish_btn, self.panel_btn, cancel, self.save_btn):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)      # keep Space for the light
        self.resize(560, 0)
        self.pad.setFocusPolicy(Qt.StrongFocus)   # Space presses go to the light, not the name box
        self.pad.setFocus()
        self.update_ui()

    # ---- recording ------------------------------------------------------------------
    def recording_active(self):
        return not self.finished and (self.pressed or bool(self.steps))

    def _ms(self):
        return max(QUANTUM, int(round((time.monotonic() - self.t_last) * 1000 / QUANTUM)) * QUANTUM)

    def press(self):
        if self.finished or self.pressed:
            return
        if self.t_last is not None:
            self.steps.append(self._ms())          # the OFF gap that just ended
        self.t_last = time.monotonic()
        self.pressed = True
        self.update_ui()

    def release(self):
        if not self.pressed:
            return
        self.steps.append(self._ms())              # the ON flash that just ended
        self.t_last = time.monotonic()
        self.pressed = False
        if len(self.steps) >= MAX_PATTERN - 1:
            self.finish()
        self.update_ui()

    def finish(self):
        if self.finished:
            return
        if self.pressed:
            self.release()
            if self.finished:
                return
        if not self.steps:
            return
        if len(self.steps) % 2:                    # closing gap before the loop repeats
            gap = self._ms() if self.t_last else 500
            self.steps.append(min(FINAL_GAP[1], max(FINAL_GAP[0], gap)))
        self.finished = True
        self.play_start = time.monotonic()
        self.update_ui()
        if self.on_panel:
            self.send_to_panel()

    def restart(self):
        self.steps, self.finished, self.pressed, self.t_last = [], False, False, None
        self.update_ui()

    def update_ui(self):
        if self.finished:
            self.info.setText(f"{pattern_text(self.steps)} · playing")
        elif self.steps or self.pressed:
            self.info.setText(f"Recording… {len(self.steps)} of {MAX_PATTERN} steps")
        else:
            self.info.setText("Press and hold the light to start.")
        self.finish_btn.setEnabled(not self.finished and bool(self.steps or self.pressed))
        self.panel_btn.setEnabled(self.finished)
        self.save_btn.setEnabled(self.finished)
        self.pad.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.press()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.finish()
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat():
            self.release()
        else:
            super().keyReleaseEvent(e)

    # ---- panel preview ---------------------------------------------------------------
    def send_to_panel(self):
        path = self.win.engine.path
        if not path:
            QMessageBox.information(self, "Play on panel", "The panel isn't connected.")
            self.panel_btn.setChecked(False)
            return
        try:
            send_led(path, "pattern", blink_ms=self.win.cfg.get("blink_ms"), pattern=self.steps)
        except Exception as err:
            QMessageBox.warning(self, "Play on panel", f"Couldn't reach the panel: {err}")
            self.panel_btn.setChecked(False)

    def toggle_panel(self, on):
        self.on_panel = on
        if on and self.finished:
            self.send_to_panel()
        elif not on:
            self.win.engine.resend()               # give the LED back to the triggers

    def done(self, result):
        if self.on_panel:
            self.win.engine.resend()
        super().done(result)

    # ---- save -------------------------------------------------------------------------
    def save(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.information(self, "Save pattern", "Give the pattern a name.")
            self.name_edit.setFocus()
            return
        if name.lower() in self.taken:
            QMessageBox.information(self, "Save pattern", f"There's already a pattern called “{name}”.")
            self.name_edit.setFocus()
            return
        self.result_pattern = {"name": name, "steps": clean_pattern(self.steps)}
        self.accept()
