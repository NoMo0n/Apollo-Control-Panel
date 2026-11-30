"""Saturn V artwork for Apollo LED (SVG, rendered with QtSvg).

APP_ICON_SVG - rocket on a night-sky rounded square (app / tray icon)
MARK_SVG     - rocket only, transparent background (sidebar logo)
"""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtSvg import QSvgRenderer

CX = 256  # rocket centre line

_DEFS = """
<defs>
  <linearGradient id="body" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#aeb8c6"/><stop offset="0.38" stop-color="#ffffff"/>
    <stop offset="0.62" stop-color="#f1f3f6"/><stop offset="1" stop-color="#8f99a8"/>
  </linearGradient>
  <linearGradient id="black" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#030508"/><stop offset="0.4" stop-color="#2c333d"/>
    <stop offset="1" stop-color="#030508"/>
  </linearGradient>
  <linearGradient id="metal" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#7d8693"/><stop offset="0.4" stop-color="#e9ecf0"/>
    <stop offset="1" stop-color="#6f7884"/>
  </linearGradient>
  <linearGradient id="bell" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#1a1d22"/><stop offset="0.45" stop-color="#5b626c"/>
    <stop offset="1" stop-color="#15181c"/>
  </linearGradient>
  <linearGradient id="flame" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#fff4c2"/><stop offset="0.35" stop-color="#ffb020"/>
    <stop offset="1" stop-color="#ff5a1f" stop-opacity="0"/>
  </linearGradient>
  <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5">
    <stop offset="0" stop-color="#ffb020" stop-opacity="0.55"/>
    <stop offset="1" stop-color="#ffb020" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="#16305a"/><stop offset="1" stop-color="#060b16"/>
  </linearGradient>
</defs>
"""


def _rect(y0, y1, half, fill, x_off=0):
    return (f'<rect x="{CX - half + x_off}" y="{y0}" width="{2 * half - x_off}" '
            f'height="{y1 - y0}" fill="{fill}"/>')


def _trap(y0, y1, h0, h1, fill):
    return (f'<polygon points="{CX - h0},{y0} {CX + h0},{y0} {CX + h1},{y1} {CX - h1},{y1}" '
            f'fill="{fill}"/>')


def _rocket():
    p = []
    # exhaust glow + flame (behind everything)
    p.append(f'<ellipse cx="{CX}" cy="478" rx="96" ry="44" fill="url(#glow)"/>')
    p.append(f'<path d="M{CX - 40},466 C{CX - 34},492 {CX - 12},508 {CX},512 '
             f'C{CX + 12},508 {CX + 34},492 {CX + 40},466 Z" fill="url(#flame)"/>')
    # F-1 engine bells
    for dx in (-33, -11, 11, 33):
        x = CX + dx
        p.append(f'<polygon points="{x - 7},450 {x + 7},450 {x + 11},474 {x - 11},474" fill="url(#bell)"/>')
    # fins
    p.append(f'<polygon points="{CX - 46},400 {CX - 68},438 {CX - 68},466 {CX - 46},452" fill="url(#black)"/>')
    p.append(f'<polygon points="{CX + 46},400 {CX + 68},438 {CX + 68},466 {CX + 46},452" fill="url(#black)"/>')
    # S-IC first stage
    p.append(_rect(322, 452, 46, "url(#body)"))
    p.append(f'<rect x="{CX - 46}" y="326" width="46" height="26" fill="url(#black)"/>')   # roll pattern
    p.append(f'<rect x="{CX}" y="352" width="46" height="22" fill="url(#black)"/>')
    p.append(_rect(426, 452, 46, "url(#black)"))
    p.append(f'<rect x="{CX - 3}" y="428" width="6" height="38" fill="url(#black)"/>')   # front fin
    # S-II / S-IC interstage
    p.append(_rect(306, 322, 46, "url(#body)"))
    p.append(_rect(306, 310, 46, "url(#black)"))
    # S-II second stage, with seams
    p.append(_rect(222, 306, 46, "url(#body)"))
    for y in (246, 280):
        p.append(f'<rect x="{CX - 46}" y="{y}" width="92" height="2" fill="#000" fill-opacity="0.18"/>')
    # S-IVB / S-II interstage taper
    p.append(_trap(205, 222, 30, 46, "url(#body)"))
    # S-IVB third stage (black aft roll pattern)
    p.append(_rect(151, 205, 30, "url(#body)"))
    p.append(f'<rect x="{CX - 30}" y="186" width="30" height="19" fill="url(#black)"/>')
    # instrument unit
    p.append(_rect(146, 151, 30, "url(#black)"))
    # spacecraft-LM adapter, service module, command module
    p.append(_trap(118, 146, 18, 30, "url(#body)"))
    p.append(_rect(94, 118, 18, "url(#metal)"))
    p.append(_trap(80, 94, 6, 18, "url(#metal)"))
    # launch escape tower + motor + needle
    p.append(_trap(68, 80, 4, 9, "url(#black)"))
    p.append(_rect(54, 68, 5, "url(#body)"))
    p.append(f'<polygon points="{CX - 5},54 {CX + 5},54 {CX},38" fill="url(#black)"/>')
    p.append(f'<rect x="{CX - 1}" y="26" width="2" height="14" fill="#c9d1dc"/>')
    return "\n".join(p)


_STARS = "".join(
    f'<circle cx="{x}" cy="{y}" r="{r}" fill="#ffffff" fill-opacity="{o}"/>'
    for x, y, r, o in [(92, 96, 3, .9), (140, 196, 2, .6), (410, 120, 3, .8), (372, 64, 2, .5),
                       (430, 270, 2, .6), (78, 330, 2, .5), (118, 420, 2.5, .7), (420, 400, 2, .5),
                       (330, 160, 1.6, .5), (186, 70, 1.6, .5)])

APP_ICON_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
{_DEFS}
<rect x="0" y="0" width="512" height="512" rx="112" fill="url(#sky)"/>
{_STARS}
<ellipse cx="256" cy="300" rx="230" ry="70" fill="none" stroke="#ffffff" stroke-opacity="0.09" stroke-width="3"/>
<g transform="translate(256 252) scale(0.88) translate(-256 -270)">
{_rocket()}
</g>
</svg>"""

# Tiny sizes (16-20 px tray): no stars, rocket enlarged and only slightly
# widened so it stays a Saturn V shape but doesn't vanish into 2 pixels.
SMALL_ICON_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
{_DEFS}
<rect x="0" y="0" width="512" height="512" rx="112" fill="url(#sky)"/>
<g transform="translate(256 256) scale(1.3 0.97) translate(-256 -272)">
{_rocket()}
</g>
</svg>"""

MARK_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="{CX - 74} 22 148 492">
{_DEFS}
{_rocket()}
</svg>"""


def render(svg, width, height, dpr=1.0):
    """Render SVG text to a transparent QPixmap of the given logical size."""
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(int(width * dpr), int(height * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, width, height))
    painter.end()
    return pm


def app_icon():
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        icon.addPixmap(render(_svg_for(size), size, size))
    return icon


def _svg_for(size):
    return SMALL_ICON_SVG if size <= 20 else APP_ICON_SVG


LED_COLORS = {"off": "#5b6270", "on": "#ffb020", "blink": "#ff8a1f", "fast": "#ff4d2e", "pattern": "#ff6f3c"}


def tray_icon(mode, connected):
    """App icon with a status dot: grey off, amber on, ring = blinking, red X = unplugged."""
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64):
        pm = render(_svg_for(size), size, size)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        d = size * 0.46
        r = QRectF(size - d - size * 0.02, size - d - size * 0.02, d, d)
        p.setPen(QPen(QColor("#060b16"), max(1.0, size * 0.06)))
        if not connected:
            p.setBrush(QColor("#2a2f38"))
            p.drawEllipse(r)
            p.setPen(QPen(QColor("#ff5c5c"), max(1.5, size * 0.08)))
            m = d * 0.28
            p.drawLine(r.left() + m, r.top() + m, r.right() - m, r.bottom() - m)
            p.drawLine(r.right() - m, r.top() + m, r.left() + m, r.bottom() - m)
        else:
            color = QColor(LED_COLORS.get(mode, LED_COLORS["on"]))
            g = QRadialGradient(r.center(), d / 2)
            g.setColorAt(0, color.lighter(150) if mode != "off" else color)
            g.setColorAt(1, color)
            p.setBrush(g)
            p.drawEllipse(r)
            if mode in ("blink", "fast", "pattern"):
                p.setPen(QPen(QColor("#ffffff"), max(1.0, size * 0.05)))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(r.adjusted(d * .28, d * .28, -d * .28, -d * .28))
        p.end()
        icon.addPixmap(pm)
    return icon
