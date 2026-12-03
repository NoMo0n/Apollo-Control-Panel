"""Panel page: a live "digital twin" of the switch panel for testing the hardware.

Layout matches the physical faceplate. Full panel:
  top row    - three ON-OFF-ON switches   (buttons 4/5, 6/7, 8/9 = up/down)
  bottom row - three ON-OFF switches      (buttons 1, 2, 3)
  right      - MASTER ALARM push button   (button 10), lit by the panel LED
Mini panel (stacked):
  top        - MASTER ALARM push button   (button 2), lit by the panel LED
  bottom     - one ON-OFF switch          (button 1)
"""
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSizePolicy, QToolTip, QVBoxLayout, QWidget

import theme
from keynames import combo_text
from led import KEY_HOLD, KEY_TAP, read_buttons
from panels import FULL, MINI, get_model
from widgets import card, label, led_lit, section

ALARM_LIGHT = QColor("#ff4a2e")

# Faceplate geometry per panel, in design units.
#   top:    (up bit, down bit) per ON-OFF-ON switch, drawn at TOP_Y
#   bottom: bit per ON-OFF switch (bit = ON, lever up), drawn at BOTTOM_Y
LAYOUTS = {
    "full": {"size": (640, 470), "top": [(3, 4), (5, 6), (7, 8)], "bottom": [0, 1, 2],
             "xs": [140, 250, 360], "top_y": 148, "bottom_y": 345, "alarm": FULL.alarm,
             "alarm_rect": QRectF(481, 142, 120, 96)},
    # mini: Master Alarm on top, the ON-OFF switch stacked below it
    "mini": {"size": (300, 480), "top": [], "bottom": [0],
             "xs": [150], "top_y": 0, "bottom_y": 350, "alarm": MINI.alarm,
             "alarm_rect": QRectF(90, 74, 120, 96)},
}


def switch_name(bit, model="full"):
    lay = LAYOUTS[get_model(model).key]
    for n, (up, down) in enumerate(lay["top"], 1):
        if bit in (up, down):
            return f"Top {n}", "up" if bit == up else "down"
    if bit in lay["bottom"]:
        if len(lay["bottom"]) == 1:
            return "Switch", "on"
        return f"Bottom {lay['bottom'].index(bit) + 1}", "on"
    return "Master Alarm", "pressed"


class PanelTwin(QWidget):
    """Custom-painted replica of the faceplate."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.bits = 0
        self.connected = False
        self.led_mode = "off"
        self.describe = lambda bit: ""
        self.set_model("full")
        sp = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self.setMinimumWidth(420)
        self.setMouseTracking(True)
        self._timer = QTimer(self, interval=40, timeout=self._tick)   # blink animation
        self._timer.start()
        self._lit = False

    def set_model(self, model):
        self.model = get_model(model).key
        self.lay = LAYOUTS[self.model]
        self.W, self.H = self.lay["size"]
        self.updateGeometry()
        self.update()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return int(min(w, 760 if self.model == "full" else 340) * self.H / self.W)

    def sizeHint(self):
        return QSize(self.W, self.H)

    def set_state(self, bits, connected, led_mode, pattern=None):
        self.pattern = pattern
        changed = (bits, connected, led_mode) != (self.bits, self.connected, self.led_mode)
        self.bits, self.connected, self.led_mode = bits, connected, led_mode
        if changed:
            self.update()

    def _tick(self):
        lit = led_lit(self.led_mode, self.connected, getattr(self, "pattern", None))
        if lit != self._lit:
            self._lit = lit
            self.update()

    def on(self, bit):
        return self.connected and bool(self.bits & (1 << bit))

    # ---- geometry ------------------------------------------------------------
    def _transform(self):
        s = min(self.width() / self.W, self.height() / self.H)
        return s, (self.width() - self.W * s) / 2, (self.height() - self.H * s) / 2

    def _to_design(self, pos):
        s, ox, oy = self._transform()
        return QPointF((pos.x() - ox) / s, (pos.y() - oy) / s)

    def _hit(self, pt):
        lay = self.lay
        for n, (up, down) in enumerate(lay["top"]):
            if QRectF(lay["xs"][n] - 50, lay["top_y"] - 70, 100, 140).contains(pt):
                return [up, down]
        for n, bit in enumerate(lay["bottom"]):
            if QRectF(lay["xs"][n] - 50, lay["bottom_y"] - 70, 100, 140).contains(pt):
                return [bit]
        if lay["alarm_rect"].contains(pt):
            return [lay["alarm"]]
        return None

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            bits = self._hit(self._to_design(e.position() if hasattr(e, "position") else e.pos()))
            if bits:
                name = switch_name(bits[0], self.model)[0]
                lines = [f"<b>{name}</b>"]
                for b in bits:
                    pos = switch_name(b, self.model)[1]
                    lines.append(f"{pos}: button {b + 1} · {self.describe(b)}")
                QToolTip.showText(e.globalPos(), "<br>".join(lines), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(e)

    # ---- painting ------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s, ox, oy = self._transform()
        p.translate(ox, oy)
        p.scale(s, s)
        lay, W, H = self.lay, self.W, self.H
        if self.model == "mini":
            self._plate_mini(p)
            self._labels_mini(p)
        else:
            self._plate(p)
            self._labels(p)
        for n, (up, down) in enumerate(lay["top"]):
            state = "up" if self.on(up) else "down" if self.on(down) else "center"
            self._switch(p, lay["xs"][n], lay["top_y"], state)
        for n, bit in enumerate(lay["bottom"]):
            self._switch(p, lay["xs"][n], lay["bottom_y"], "up" if self.on(bit) else "down", two_pos=True)
        self._alarm(p)
        if not self.connected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(10, 12, 16, 150))
            p.drawRoundedRect(QRectF(8, 8, W - 16, H - 16), 26, 26)
            p.setBrush(QColor(14, 17, 22, 235))
            p.drawRoundedRect(QRectF(W / 2 - 150, H / 2 - 30, 300, 60), 30, 30)
            p.setPen(QColor("#ffffff"))
            f = QFont(self.font())
            f.setPointSizeF(15)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter, "Panel not connected")
        p.end()

    def _base_plate(self, p):
        W, H = self.W, self.H
        plate = QRectF(8, 8, W - 16, H - 16)
        g = QLinearGradient(0, 8, 0, H - 8)
        g.setColorAt(0, QColor("#d9dbd8"))
        g.setColorAt(1, QColor("#b8bbb8"))
        p.setPen(QPen(QColor("#8f938f"), 2))
        p.setBrush(g)
        p.drawRoundedRect(plate, 26, 26)

    def _block(self, p, left, right, top, bottom, chamfer):
        """Raised block on the right with a chamfered top-left corner (Master Alarm sits on it)."""
        block = QPolygonF([QPointF(left + chamfer, top), QPointF(right, top), QPointF(right, bottom),
                           QPointF(left, bottom), QPointF(left, top + chamfer)])
        g2 = QLinearGradient(left, 0, right, 0)
        g2.setColorAt(0, QColor("#cfd1ce"))
        g2.setColorAt(1, QColor("#c3c6c3"))
        p.setPen(QPen(QColor("#9da19d"), 1.5))
        p.setBrush(g2)
        p.drawPolygon(block)
        p.setPen(QPen(QColor(255, 255, 255, 140), 1.5))
        p.drawLine(QPointF(left + 1, top + chamfer + 1), QPointF(left + chamfer + 1, top + 1))

    def _plate(self, p):
        self._base_plate(p)
        self._block(p, 458, 608, 62, 412, 62)
        for x, y in [(36, 36), (604, 36), (36, 434), (604, 434), (72, 247), (428, 247),
                     (541, 98), (541, 290), (566, 372)]:
            self._screw(p, x, y)

    def _plate_mini(self, p):
        self._base_plate(p)
        self._block(p, 58, 242, 38, 212, 34)
        for x, y in [(32, 32), (268, 32), (32, 448), (268, 448), (150, 192)]:
            self._screw(p, x, y)

    def _labels_mini(self, p):
        x = self.lay["xs"][0]
        self._text(p, x, 262, "ON")
        self._text(p, x, 438, "OFF")

    def _screw(self, p, x, y, r=11):
        g = QRadialGradient(QPointF(x - r * .35, y - r * .35), r * 1.4)
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(1, QColor("#8c9096"))
        p.setPen(QPen(QColor("#6e7277"), 1.2))
        p.setBrush(g)
        p.drawEllipse(QPointF(x, y), r, r)
        p.setPen(QPen(QColor("#555a60"), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x - r * .55, y), QPointF(x + r * .55, y))
        p.drawLine(QPointF(x, y - r * .55), QPointF(x, y + r * .55))

    def _text(self, p, x, y, text, size=10.5, bold=False, spacing=1.5):
        f = QFont(self.font())
        f.setPointSizeF(size)
        f.setBold(bold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        p.setFont(f)
        p.setPen(QColor("#2a2c2e"))
        p.drawText(QRectF(x - 150, y - 12, 300, 24), Qt.AlignCenter, text)

    def _dashed_title(self, p, y, text, half):
        self._text(p, 250, y, text)
        p.setPen(QPen(QColor("#2a2c2e"), 1.4))
        p.drawLine(QPointF(250 - half - 26, y), QPointF(250 - half - 6, y))
        p.drawLine(QPointF(250 + half + 6, y), QPointF(250 + half + 26, y))

    def _labels(self, p):
        for n, x in enumerate(self.lay["xs"], 1):
            self._text(p, x, 34, str(n))
            self._text(p, x, 432, str(n))
        self._dashed_title(p, 56, "NORMAL", 38)
        self._dashed_title(p, 236, "EMER BYPASS", 62)
        self._text(p, 250, 259, "FUEL CELL HEATERS")
        self._dashed_title(p, 450, "OFF", 20)

    def _switch(self, p, cx, cy, state, two_pos=False):
        engaged = state != "center" and not (state == "down" and two_pos)
        accent = QColor(theme.colors()["accent"])
        # guard loops
        for dx in (-45, 45):
            r = QRectF(cx + dx - 8, cy - 64, 16, 112)
            g = QLinearGradient(r.left(), 0, r.right(), 0)
            g.setColorAt(0, QColor("#f2f3f1"))
            g.setColorAt(1, QColor("#a9aca9"))
            p.setPen(QPen(QColor("#8a8e8a"), 1.2))
            p.setBrush(g)
            p.drawRoundedRect(r, 8, 8)
        # engaged glow
        if engaged:
            tip_y = cy - 40 if state == "up" else cy + 40
            glow = QRadialGradient(QPointF(cx, tip_y), 62)
            c0 = QColor(accent); c0.setAlpha(170)
            c1 = QColor(accent); c1.setAlpha(0)
            glow.setColorAt(0, c0)
            glow.setColorAt(1, c1)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(cx, tip_y), 62, 62)
        # red collar + nut
        g = QRadialGradient(QPointF(cx - 8, cy - 8), 36)
        g.setColorAt(0, QColor("#ff5a5f"))
        g.setColorAt(0.6, QColor("#c81e2a"))
        g.setColorAt(1, QColor("#7c0d16"))
        p.setPen(QPen(QColor("#5a0a10"), 1.5))
        p.setBrush(g)
        p.drawEllipse(QPointF(cx, cy), 30, 30)
        p.setBrush(QColor("#9e1320"))
        p.drawEllipse(QPointF(cx, cy), 17, 17)
        p.setBrush(QColor("#2a0b0e"))
        p.drawEllipse(QPointF(cx, cy), 8, 8)
        # lever paddle
        if state == "center":
            self._paddle(p, QRectF(cx - 21, cy - 18, 42, 36), engaged=False, face=True)
        else:
            sign = -1 if state == "up" else 1
            stem = QPolygonF([QPointF(cx - 7, cy), QPointF(cx + 7, cy),
                              QPointF(cx + 11, cy + sign * 24), QPointF(cx - 11, cy + sign * 24)])
            p.setPen(QPen(QColor("#7d817d"), 1.2))
            p.setBrush(QColor("#c9cac5"))
            p.drawPolygon(stem)
            top = cy - 66 if state == "up" else cy + 22
            self._paddle(p, QRectF(cx - 21, top, 42, 44), engaged)

    def _paddle(self, p, r, engaged, face=False):
        g = QLinearGradient(r.left(), 0, r.right(), 0)
        g.setColorAt(0, QColor("#f6f6f1"))
        g.setColorAt(0.55, QColor("#e3e3dd"))
        g.setColorAt(1, QColor("#b3b4ae"))
        p.setPen(QPen(QColor(theme.colors()["accent"]) if engaged else QColor("#7d817d"),
                      2.4 if engaged else 1.2))
        p.setBrush(g)
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QPen(QColor(0, 0, 0, 45), 1.2))
        n = 3 if face else 4
        for i in range(1, n + 1):
            y = r.top() + r.height() * i / (n + 1)
            p.drawLine(QPointF(r.left() + 6, y), QPointF(r.right() - 6, y))

    def _alarm(self, p):
        pressed = self.on(self.lay["alarm"])
        lit = self._lit
        bez = self.lay["alarm_rect"]
        if pressed:
            accent = QColor(theme.colors()["accent"])
            p.setPen(QPen(accent, 4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(bez.adjusted(-7, -7, 7, 7), 10, 10)
        if lit:
            glow = QRadialGradient(bez.center(), 110)
            c0 = QColor(ALARM_LIGHT); c0.setAlpha(150)
            c1 = QColor(ALARM_LIGHT); c1.setAlpha(0)
            glow.setColorAt(0.35, c0)
            glow.setColorAt(1, c1)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(bez.center(), 110, 110)
        p.setPen(QPen(QColor("#000000"), 1))
        p.setBrush(QColor("#17191c"))
        p.drawRoundedRect(bez, 7, 7)
        face = bez.adjusted(12, 12, -12, -12)
        if pressed:
            face.translate(0, 2)
            face.adjust(2, 2, -2, -2)
        if lit:
            g = QRadialGradient(face.center(), face.width() * .7)
            g.setColorAt(0, QColor("#ffe2d6"))
            g.setColorAt(0.5, ALARM_LIGHT.lighter(120))
            g.setColorAt(1, ALARM_LIGHT.darker(120))
            text_color = QColor("#ffffff")
        else:
            g = QLinearGradient(0, face.top(), 0, face.bottom())
            g.setColorAt(0, QColor("#eeece5") if not pressed else QColor("#d6d4cd"))
            g.setColorAt(1, QColor("#cfcdc6") if not pressed else QColor("#bdbbb4"))
            text_color = QColor("#1e1f21")
        p.setPen(QPen(QColor("#5c5d60"), 1))
        p.setBrush(g)
        p.drawRect(face)
        f = QFont(self.font())
        f.setPointSizeF(11.5)
        f.setBold(lit)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        p.setFont(f)
        p.setPen(text_color)
        p.drawText(face, Qt.AlignCenter, "MASTER\nALARM")


class PanelPage(QWidget):
    POLL_MS = 80

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        self.last_bits = None
        self.log = []

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 26, 32, 22)
        root.setSpacing(14)
        root.addWidget(label("Panel", "h1"))
        root.addWidget(label("A live twin of the hardware (full or mini panel, whichever is plugged in). "
                             "Flip a switch or press Master Alarm to test it: "
                             "engaged controls glow, and Master Alarm lights up with the panel LED. "
                             "Hover a control to see what it's bound to.", "subtitle", wrap=True))

        c, lay = card(margins=(14, 14, 14, 14))
        self.twin = PanelTwin()
        self.twin.describe = self.describe
        self.twin.set_model(win.engine.status.get("model", "full"))
        lay.addWidget(self.twin)
        root.addWidget(c)

        c, lay = card(spacing=6)
        head = QHBoxLayout()
        head.addWidget(section("Activity"))
        head.addStretch(1)
        clear = QPushButton("Clear")
        clear.setCursor(Qt.PointingHandCursor)
        clear.clicked.connect(self.clear_log)
        head.addWidget(clear)
        lay.addLayout(head)
        self.log_label = label("", "mono", wrap=True)
        self.log_label.setTextFormat(Qt.PlainText)
        lay.addWidget(self.log_label)
        root.addWidget(c)
        root.addStretch(1)
        self.render_log()

        self.timer = QTimer(self, interval=self.POLL_MS, timeout=self.poll)
        self.timer.start()

    # ---- what a button does ----------------------------------------------------
    def describe(self, bit, switching_on=True):
        kp = self.win.keys_page
        if not kp.loaded or bit >= len(kp.entries):
            return "joystick button"
        e = kp.entries[bit]
        parts = []
        if e["mode"] == KEY_TAP:
            combo = e["on"] if switching_on else e["off"]
            if combo != (0, 0):
                parts.append(f"taps {combo_text(*combo)}")
        elif e["mode"] == KEY_HOLD and e["on"] != (0, 0):
            parts.append(f"holds {combo_text(*e['on'])}")
        if e.get("ack") and switching_on:
            parts.append("resets the LED")
        return ", ".join(parts) or "joystick button"

    # ---- live state --------------------------------------------------------------
    def poll(self):
        st = self.win.engine.status
        mode = "off" if st.get("reset") else st["mode"]
        path = self.win.engine.path
        if not (self.isVisible() and self.window().isVisible()):
            return
        bits, connected = self.twin.bits, bool(path) and st["connected"]
        if connected:
            try:
                bits = read_buttons(path)
            except (OSError, ValueError):
                connected = False
        self.twin.set_state(bits, connected, mode, st.get("pattern"))
        if not connected:
            self.last_bits = None
            return
        if self.last_bits is not None and bits != self.last_bits:
            changed = bits ^ self.last_bits
            for bit in range(get_model(self.twin.model).buttons):
                if changed & (1 << bit):
                    self.log_change(bit, bool(bits & (1 << bit)), bits)
        self.last_bits = bits

    def log_change(self, bit, now_on, bits):
        name, pos = switch_name(bit, self.twin.model)
        if not now_on:
            # a 3-position switch moving to its other side is logged by that side
            for up, down in self.twin.lay["top"]:
                other = down if bit == up else up if bit == down else None
                if other is not None and bits & (1 << other):
                    return
            pos = {"up": "center", "down": "center", "on": "off", "pressed": "released"}[pos]
        detail = self.describe(bit, now_on)
        if not now_on and detail == "joystick button":
            detail = ""
        line = f"{time.strftime('%H:%M:%S')}  {name:<13} {pos:<9} btn {bit + 1:<3} {detail}"
        self.log.insert(0, line)
        del self.log[8:]
        self.render_log()

    def set_model(self, model):
        if get_model(model).key != self.twin.model:
            self.twin.set_model(model)
            self.last_bits = None
            self.clear_log()

    def render_log(self):
        self.log_label.setText("\n".join(self.log) if self.log else "Flip a switch to see it here.")

    def clear_log(self):
        self.log.clear()
        self.render_log()
