"""Reusable widgets for Apollo LED."""
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

import theme
from keynames import KEY_NAMES, MODIFIER_QT_KEYS, MODIFIERS, NAME_TO_USAGE, USAGE_TO_NAME, usage_from_event
from logo import LED_COLORS


def label(text="", obj=None, wrap=False):
    w = QLabel(text)
    if obj:
        w.setObjectName(obj)
    if wrap:
        w.setWordWrap(True)
    return w


def card(spacing=10, margins=(18, 16, 18, 16)):
    """A rounded surface. Returns (frame, layout)."""
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return f, lay


def section(title):
    return label(title.upper(), "h2")


class Pill(QLabel):
    def set_state(self, ok, text):
        self.setObjectName("pill_ok" if ok else "pill_bad")
        self.setText(("●  " if ok else "○  ") + text)
        self.style().unpolish(self)
        self.style().polish(self)


# Blink half-periods in ms (ms on = ms off); the app updates these from its settings.
BLINK_MS = {"blink": 500, "fast": 125}


def pattern_lit(steps, t_ms):
    """Is a pattern (ms on, ms off, ...) lit at t_ms into its loop?"""
    total = sum(steps)
    if not total:
        return False
    t = t_ms % total
    for i, d in enumerate(steps):
        if t < d:
            return i % 2 == 0
        t -= d
    return False


def led_lit(mode, connected, pattern=None):
    """Is the panel LED lit right now? Timing matches the firmware."""
    if not connected:
        return False
    now = time.monotonic() * 1000
    if mode in BLINK_MS:
        return int(now / BLINK_MS[mode]) % 2 == 0
    if mode == "pattern":
        return pattern_lit(pattern or [], now) if pattern else True
    return mode != "off"


class LedIndicator(QWidget):
    """A glowing LED that mirrors the panel: off / on / slow blink / fast blink."""

    def __init__(self, diameter=96, parent=None):
        super().__init__(parent)
        self.mode, self.connected = "off", False
        self.setFixedSize(diameter + 40, diameter + 40)
        self.d = diameter
        self._timer = QTimer(self, interval=40, timeout=self.update)
        self._timer.start()

    def set_state(self, mode, connected, pattern=None):
        self.mode, self.connected, self.pattern = mode, connected, pattern

    def lit(self):
        return led_lit(self.mode, self.connected, getattr(self, "pattern", None))

    def paintEvent(self, _):
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        r = self.d / 2
        color = QColor(LED_COLORS.get(self.mode if self.mode != "off" else "on"))
        if self.lit():
            glow = QRadialGradient(center, r + 20)
            g0 = QColor(color); g0.setAlpha(150)
            g1 = QColor(color); g1.setAlpha(0)
            glow.setColorAt(0.45, g0)
            glow.setColorAt(1.0, g1)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(center, r + 20, r + 20)
            bulb = QRadialGradient(center - QPointF(r * .3, r * .3), r * 1.3)
            bulb.setColorAt(0, QColor("#fffbe8"))
            bulb.setColorAt(0.35, color.lighter(115))
            bulb.setColorAt(1, color.darker(130))
        else:
            base = QColor(c["led_off"])
            bulb = QRadialGradient(center - QPointF(r * .3, r * .3), r * 1.3)
            bulb.setColorAt(0, base.lighter(160))
            bulb.setColorAt(1, base.darker(120))
        # bezel
        p.setPen(QPen(QColor(c["border_strong"]), 3))
        p.setBrush(QColor(c["surface2"]))
        p.drawEllipse(center, r + 6, r + 6)
        p.setPen(Qt.NoPen)
        p.setBrush(bulb)
        p.drawEllipse(center, r, r)
        # highlight
        hl = QColor(255, 255, 255, 70)
        p.setBrush(hl)
        p.drawEllipse(QRectF(center.x() - r * .55, center.y() - r * .7, r * .6, r * .35))
        if not self.connected:
            p.setPen(QPen(QColor(c["danger"]), 4, Qt.SolidLine, Qt.RoundCap))
            m = r * .45
            p.drawLine(center + QPointF(-m, -m), center + QPointF(m, m))
            p.drawLine(center + QPointF(m, -m), center + QPointF(-m, m))
        p.end()


class Segmented(QWidget):
    """Row of exclusive pill buttons. Emits changed(key)."""
    changed = Signal(str)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for key, text in options:
            b = QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
        lay.addStretch(1)

    def value(self):
        for k, b in self.buttons.items():
            if b.isChecked():
                return k
        return None

    def set_value(self, key):
        if key in self.buttons:
            self.buttons[key].setChecked(True)


class KeyCaptureButton(QPushButton):
    """Click, then press a key combo. Emits captured(mods, usage) or failed(text)."""
    captured = Signal(int, int)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__("Capture", parent)
        self.setObjectName("capture")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(self._toggled)

    def _toggled(self, on):
        self.setText("Press a key…" if on else "Capture")
        if on:
            self.setFocus()
            self.grabKeyboard()
        else:
            self.releaseKeyboard()

    def event(self, e):
        # Catch Tab / Backtab before Qt uses them to move focus.
        if self.isChecked() and e.type() == QEvent.KeyPress:
            self.keyPressEvent(e)
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if not self.isChecked():
            return super().keyPressEvent(e)
        if e.key() in MODIFIER_QT_KEYS:
            return  # wait for the real key
        result = usage_from_event(e)
        self.setChecked(False)
        if result is None:
            self.failed.emit(e.text() or f"key {e.key()}")
        else:
            self.captured.emit(*result)

    def focusOutEvent(self, e):
        self.setChecked(False)
        super().focusOutEvent(e)


class ComboEditor(QWidget):
    """Modifier chips + key dropdown + Capture. Emits changed()."""
    changed = Signal()
    capture_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chips = {}
        for bit, text in MODIFIERS:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.toggled.connect(lambda _=False: self.changed.emit())
            self.chips[bit] = b
            lay.addWidget(b)
        self.key_box = QComboBox()
        self.key_box.addItems(KEY_NAMES)
        self.key_box.setMaxVisibleItems(16)
        self.key_box.setMinimumWidth(120)
        self.key_box.currentIndexChanged.connect(lambda _: self.changed.emit())
        lay.addWidget(self.key_box)
        self.capture = KeyCaptureButton()
        self.capture.captured.connect(self._on_captured)
        self.capture.failed.connect(self.capture_failed.emit)
        lay.addWidget(self.capture)
        lay.addStretch(1)

    def _on_captured(self, mods, usage):
        self.set((mods, usage))
        self.changed.emit()

    def get(self):
        mods = sum(bit for bit, b in self.chips.items() if b.isChecked())
        return mods, NAME_TO_USAGE.get(self.key_box.currentText(), 0)

    def set(self, combo):
        mods, key = combo
        for w in [*self.chips.values(), self.key_box]:
            w.blockSignals(True)
        for bit, b in self.chips.items():
            b.setChecked(bool(mods & bit))
        self.key_box.setCurrentText(USAGE_TO_NAME.get(key, "(none)"))
        for w in [*self.chips.values(), self.key_box]:
            w.blockSignals(False)

    def setEnabled(self, enabled):
        super().setEnabled(enabled)
        if not enabled:
            self.capture.setChecked(False)

