"""Dark / light themes for Apollo LED (Fusion style + palette + stylesheet)."""
import os
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPalette, QPen

DARK = {
    "bg": "#0e1116", "sidebar": "#090c10", "surface": "#151a22", "surface2": "#1c222c",
    "input": "#10141b", "border": "#262d39", "border_strong": "#36404f",
    "text": "#e8ebf1", "muted": "#8b94a5", "faint": "#5d6676",
    "accent": "#ffb020", "accent_hover": "#ffc04d", "accent_text": "#1b1300",
    "accent_soft": "rgba(255,176,32,0.13)", "accent_line": "rgba(255,176,32,0.55)",
    "success": "#3ecf8e", "success_soft": "rgba(62,207,142,0.14)",
    "danger": "#ff6b6b", "danger_soft": "rgba(255,107,107,0.13)",
    "active_row": "#1c3a2e", "led_off": "#2a303b", "popup": "#262e3b", "popup_border": "#4b5566",
}
LIGHT = {
    "bg": "#f2f4f7", "sidebar": "#e7ebf0", "surface": "#ffffff", "surface2": "#f2f4f7",
    "input": "#ffffff", "border": "#d9dee6", "border_strong": "#c3cad5",
    "text": "#151a23", "muted": "#5c6577", "faint": "#8d95a3",
    "accent": "#f0a000", "accent_hover": "#ffb21f", "accent_text": "#1b1300",
    "accent_soft": "rgba(240,160,0,0.14)", "accent_line": "rgba(200,130,0,0.6)",
    "success": "#1b9a59", "success_soft": "rgba(27,154,89,0.12)",
    "danger": "#d64545", "danger_soft": "rgba(214,69,69,0.11)",
    "active_row": "#d5f1e2", "led_off": "#c9ced8", "popup": "#ffffff", "popup_border": "#b3bcc8",
}

_current = dict(DARK)


def colors():
    """The active palette (custom-painted widgets read colours from here)."""
    return _current


QSS = """
QWidget {{ color: {text}; font-size: 10pt; }}
QMainWindow, QWidget#root, QStackedWidget#pages, QWidget#page {{ background: {bg}; }}
QScrollArea {{ background: {bg}; border: none; }}
QScrollArea > QWidget > QWidget {{ background: {bg}; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid {border_strong}; background: {input};
}}
QCheckBox::indicator:hover {{ border-color: {accent_line}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; image: url({check_png}); }}
QCheckBox::indicator:disabled {{ background: {surface2}; border-color: {border}; }}
QToolTip {{ background: {surface2}; color: {text}; border: 1px solid {border}; padding: 6px; }}

/* sidebar */
QWidget#sidebar {{ background: {sidebar}; border-right: 1px solid {border}; }}
QLabel#wordmark {{ font-size: 15pt; font-weight: 800; letter-spacing: 3px; }}
QLabel#wordsub {{ color: {muted}; font-size: 8pt; letter-spacing: 2px; }}
QPushButton#nav {{
    background: transparent; border: none; border-radius: 8px; text-align: left;
    padding: 9px 14px; color: {muted}; font-size: 10.5pt; font-weight: 600;
}}
QPushButton#nav:hover {{ background: {surface}; color: {text}; }}
QPushButton#nav:checked {{ background: {accent_soft}; color: {text}; border-left: 3px solid {accent}; }}

/* text */
QLabel#h1 {{ font-size: 19pt; font-weight: 700; }}
QLabel#subtitle {{ color: {muted}; }}
QLabel#h2 {{ color: {muted}; font-size: 8.5pt; font-weight: 700; letter-spacing: 1.5px; }}
QLabel#muted {{ color: {muted}; }}
QLabel#bigvalue {{ font-size: 22pt; font-weight: 700; }}
QLabel#mono {{ font-family: "Cascadia Mono", "SF Mono", Menlo, Consolas, monospace; color: {muted}; }}
QLabel#error {{ color: {danger}; }}
QLabel#ok {{ color: {success}; }}

/* cards */
QFrame#card {{ background: {surface}; border: 1px solid {border}; border-radius: 14px; }}
QFrame#card QLabel {{ background: transparent; }}

/* pills */
QLabel#pill_ok {{ background: {success_soft}; color: {success}; border-radius: 11px; padding: 3px 12px; font-weight: 600; }}
QLabel#pill_bad {{ background: {danger_soft}; color: {danger}; border-radius: 11px; padding: 3px 12px; font-weight: 600; }}

/* buttons */
QPushButton {{
    background: {surface2}; border: 1px solid {border}; border-radius: 8px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {border_strong}; }}
QPushButton:pressed {{ background: {border}; }}
QPushButton:disabled {{ color: {faint}; }}
QPushButton#primary {{ background: {accent}; color: {accent_text}; border: 1px solid {accent}; }}
QPushButton#primary:hover {{ background: {accent_hover}; }}
QPushButton#primary:disabled {{ background: {surface2}; color: {faint}; border-color: {border}; }}
QPushButton#seg, QPushButton#chip {{
    background: {input}; border: 1px solid {border}; border-radius: 8px; padding: 6px 12px; color: {muted};
}}
QPushButton#chip {{ padding: 4px 9px; font-size: 9pt; }}
QPushButton#seg:hover, QPushButton#chip:hover {{ color: {text}; border-color: {border_strong}; }}
QPushButton#seg:checked, QPushButton#chip:checked {{
    background: {accent_soft}; color: {text}; border: 1px solid {accent_line};
}}
QPushButton#seg:disabled, QPushButton#chip:disabled {{ color: {faint}; border-color: {border}; background: transparent; }}
QPushButton#capture:checked {{ background: {accent}; color: {accent_text}; border-color: {accent}; }}

/* inputs */
QLineEdit, QComboBox, QSpinBox {{
    background: {input}; border: 1px solid {border}; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {accent}; selection-color: {accent_text};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {accent_line}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {faint}; }}
QComboBox, QSpinBox {{ background: {surface2}; border-color: {border_strong}; }}
QComboBox:hover, QSpinBox:hover {{ border-color: {accent_line}; }}
QComboBox:editable {{ background: {input}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding; subcontrol-position: center right; width: 28px;
    border-left: 1px solid {border_strong}; border-top-right-radius: 8px; border-bottom-right-radius: 8px;
    background: {popup};
}}
QComboBox::down-arrow {{ image: url({arrow_down}); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ image: url({arrow_up}); }}
QSpinBox {{ padding-right: 24px; }}
QSpinBox::up-button, QSpinBox::down-button {{
    subcontrol-origin: border; width: 22px; background: {popup}; border-left: 1px solid {border_strong};
}}
QSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 8px; }}
QSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 8px;
                         border-top: 1px solid {border_strong}; }}
QSpinBox::up-button:hover, QSpinBox::down-button:hover, QComboBox::drop-down:hover {{ background: {accent_soft}; }}
QSpinBox::up-arrow {{ image: url({arrow_up}); width: 9px; height: 9px; }}
QSpinBox::down-arrow {{ image: url({arrow_down}); width: 9px; height: 9px; }}
/* dropdown lists (combo popups and type-ahead suggestions) */
QComboBoxPrivateContainer {{ background: {popup}; border: 1px solid {popup_border}; border-radius: 8px; }}
QComboBox QAbstractItemView, QListView {{
    background: {popup}; border: 1px solid {popup_border}; border-radius: 8px; color: {text};
    selection-background-color: {accent_soft}; selection-color: {text}; outline: none; padding: 4px;
}}
QComboBox QAbstractItemView::item, QListView::item {{ padding: 5px 8px; border-radius: 5px; min-height: 20px; }}
QComboBox QAbstractItemView::item:hover, QListView::item:hover {{ background: {accent_soft}; }}
QComboBox QAbstractItemView::item:selected, QListView::item:selected {{
    background: {accent_soft}; color: {text}; border-left: 2px solid {accent};
}}
QCheckBox {{ spacing: 8px; background: transparent; }}

/* table */
QTableWidget {{
    background: {surface}; border: none; gridline-color: transparent; outline: none;
    selection-background-color: {accent_soft}; selection-color: {text};
}}
QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {border}; }}
QHeaderView::section {{
    background: {surface}; color: {muted}; border: none; border-bottom: 1px solid {border};
    padding: 6px 8px; font-size: 8.5pt; font-weight: 700;
}}

/* scrollbars */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border_strong}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* LED triggers */
QFrame#trigger {{ background: {surface2}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#trigger[winner="true"] {{ border: 1px solid {accent_line}; background: {accent_soft}; }}
QFrame#trigger QLabel {{ background: transparent; }}
QLabel#rulename {{ font-weight: 700; }}
QLabel#modetag {{ color: {muted}; border: 1px solid {border_strong}; border-radius: 9px; padding: 1px 9px; font-size: 9pt; }}
QPushButton#small {{ padding: 4px 10px; font-size: 9pt; }}
QPushButton#danger {{ padding: 4px 9px; font-size: 9pt; color: {danger}; }}

QMenu {{ background: {surface2}; border: 1px solid {border}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {accent_soft}; }}
QMessageBox {{ background: {bg}; }}
"""


def system_is_dark():
    hints = QGuiApplication.styleHints()
    return hints.colorScheme() == Qt.ColorScheme.Dark


def apply_theme(app, preference):
    """preference: 'system' | 'dark' | 'light'. Returns the resolved 'dark' / 'light'."""
    hints = app.styleHints()
    # Tell Qt too, so native title bars (Windows 11, macOS) match.
    try:
        hints.setColorScheme({"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}
                             .get(preference, Qt.ColorScheme.Unknown))
    except AttributeError:  # Qt < 6.8
        pass
    dark = system_is_dark() if preference == "system" else preference == "dark"
    c = DARK if dark else LIGHT
    _current.clear()
    _current.update(c)

    app.setStyle("Fusion")
    pal = QPalette()
    for role, key in [(QPalette.Window, "bg"), (QPalette.WindowText, "text"), (QPalette.Base, "input"),
                      (QPalette.AlternateBase, "surface2"), (QPalette.Text, "text"),
                      (QPalette.Button, "surface2"), (QPalette.ButtonText, "text"),
                      (QPalette.ToolTipBase, "surface2"), (QPalette.ToolTipText, "text"),
                      (QPalette.Highlight, "accent"), (QPalette.HighlightedText, "accent_text"),
                      (QPalette.PlaceholderText, "faint"), (QPalette.Mid, "border"),
                      (QPalette.Dark, "border_strong"), (QPalette.Light, "surface")]:
        pal.setColor(role, QColor(c[key]))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(c["faint"]))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(c["faint"]))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c["faint"]))
    app.setPalette(pal)
    app.setStyleSheet(QSS.format(**c, check_png=_check_png(c["accent_text"]),
                                 arrow_down=_arrow_png(c["text"], up=False),
                                 arrow_up=_arrow_png(c["text"], up=True)))
    return "dark" if dark else "light"


def _arrow_png(color, up):
    """Draw a chevron PNG for dropdown / spin box arrows (QSS needs an image file)."""
    path = os.path.join(tempfile.gettempdir(),
                        f"apollo_led_arrow_{'up' if up else 'down'}_{color.lstrip('#')}.png")
    if not os.path.exists(path):
        size = 24  # drawn at 2x for crisp high-DPI rendering
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        pts = [QPointF(5, 9), QPointF(12, 16), QPointF(19, 9)]
        if up:
            pts = [QPointF(x.x(), size - x.y()) for x in pts]
        p.drawPolyline(pts)
        p.end()
        img.save(path)
    return path.replace("\\", "/")


def _check_png(color):
    """Draw a tick mark PNG for checkbox indicators (QSS needs an image file)."""
    path = os.path.join(tempfile.gettempdir(), f"apollo_led_check_{color.lstrip('#')}.png")
    if not os.path.exists(path):
        size = 36  # drawn at 2x for crisp high-DPI rendering
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(color), 4.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(9, 19), QPointF(15.5, 25.5), QPointF(27, 11)])
        p.end()
        img.save(path)
    return path.replace("\\", "/")
