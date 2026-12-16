# -*- coding: utf-8 -*-
"""NVict-huisstijl: dezelfde kleuren als NVict Reader (accent #10a2dd)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

LIGHT = {
    "BG": "#f3f3f3", "CARD": "#ffffff", "TEXT": "#1c1c1c", "MUTED": "#737373",
    "BORDER": "#dadada", "ACCENT": "#10a2dd", "ACCENT_DARK": "#0b86b8", "PURPLE": "#8559a5",
    "SUCCESS": "#28a745", "WARNING": "#ff8c00", "ERROR": "#d13438", "HOVER": "#eaf6fb",
}
DARK = {
    "BG": "#1e1e1e", "CARD": "#2d2d2d", "TEXT": "#f0f0f0", "MUTED": "#a0a0a0",
    "BORDER": "#3f3f3f", "ACCENT": "#10a2dd", "ACCENT_DARK": "#0b86b8", "PURPLE": "#a77fc6",
    "SUCCESS": "#3ccf5e", "WARNING": "#ffa53a", "ERROR": "#ff6b6e", "HOVER": "#203640",
}

BLACK = dict(DARK, BG="#000000", CARD="#121212", BORDER="#2a2a2a", MUTED="#9a9a9a")

#: accentkleuren, gelijk aan Android: (naam NL, naam EN, licht, donker = op een donkere achtergrond)
ACCENTS = {
    "blue": ("Blauw", "Blue", "#10a2dd", "#10a2dd"),
    "indigo": ("Indigo", "Indigo", "#4755c9", "#8490f2"),
    "purple": ("Paars", "Purple", "#8559a5", "#a77fc6"),
    "pink": ("Roze", "Pink", "#c2407e", "#f277ad"),
    "red": ("Rood", "Red", "#d13438", "#ff6b6e"),
    "orange": ("Oranje", "Orange", "#d2690a", "#f28c28"),
    "yellow": ("Geel", "Yellow", "#a67800", "#f2c230"),
    "green": ("Groen", "Green", "#23884c", "#3cbf72"),
    "teal": ("Zeegroen", "Teal", "#0f8a80", "#2cc4b6"),
    "brown": ("Bruin", "Brown", "#8a5a3c", "#c08f6e"),
    "graphite": ("Grafiet", "Graphite", "#5f6b7a", "#9aa6b4"),
    "mono": ("Zwart-wit", "Black and white", "#2b2b2b", "#e6e6e6"),
}
TEXT_SCALE = {"small": 0.9, "normal": 1.0, "large": 1.15, "xlarge": 1.3}

FONT_FAMILY = "Segoe UI Variable"
_current = LIGHT
_scale = 1.0


def colors() -> dict:
    return _current


def scale() -> float:
    return _scale


def _system_is_dark() -> bool:
    try:
        return QApplication.instance().styleHints().colorScheme().name == "Dark"
    except Exception:
        return False


def _mix(a: str, b: str, amount: float) -> str:
    """Kleur ``a`` voor ``amount`` (0-1) richting ``b``."""
    ca, cb = QColor(a), QColor(b)
    r = round(ca.red() + (cb.red() - ca.red()) * amount)
    g = round(ca.green() + (cb.green() - ca.green()) * amount)
    bl = round(ca.blue() + (cb.blue() - ca.blue()) * amount)
    return QColor(r, g, bl).name()


def _luminance(color: str) -> float:
    """Relatieve helderheid (WCAG), gelijk aan `Color.luminance()` op Android."""
    c = QColor(color)

    def channel(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(c.redF()) + 0.7152 * channel(c.greenF()) + 0.0722 * channel(c.blueF())


def palette_for(mode: str, accent: str = "blue") -> dict:
    """De kleuren voor een thema (system / light / dark / black) en accentkleur."""
    dark = mode in ("dark", "black") or (mode not in ("light",) and _system_is_dark())
    base = BLACK if mode == "black" else (DARK if dark else LIGHT)
    _nl, _en, light_color, dark_color = ACCENTS.get(accent, ACCENTS["blue"])
    c = dict(base)
    if dark:
        c["ACCENT"] = dark_color
        c["ACCENT_DARK"] = _mix(dark_color, "#000000", 0.2)
        c["HOVER"] = _mix(base["BG"], dark_color, 0.22)
    else:
        c["ACCENT"] = light_color
        c["ACCENT_DARK"] = _mix(light_color, "#000000", 0.2)
        c["HOVER"] = _mix("#ffffff", light_color, 0.10)
    # tekst op een accentvlak: donker bij een lichte accentkleur (grafiet in donker thema)
    c["ON_ACCENT"] = "#14181d" if (accent == "graphite" and dark) or _luminance(c["ACCENT"]) > 0.40 else "#ffffff"
    if accent == "purple":
        c["PURPLE"] = "#10a2dd"
    return c


def apply(app: QApplication, mode: str, accent: str = "blue", text_size: str = "normal") -> None:
    global _current, _scale
    _current = palette_for(mode, accent)
    _scale = TEXT_SCALE.get(text_size, 1.0)
    c = _current
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(c["BG"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(c["TEXT"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(c["CARD"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(c["BG"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(c["TEXT"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(c["CARD"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(c["TEXT"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(c["ACCENT"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(c["ON_ACCENT"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["MUTED"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["CARD"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(c["TEXT"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(c["ACCENT"]))
    app.setPalette(pal)
    font = app.font()
    font.setPointSizeF(10 * _scale)
    app.setFont(font)
    app.setStyleSheet(stylesheet(c, _scale))


def _arrow_files(c: dict) -> dict:
    """Pijltjes voor keuzelijsten en getalvelden als kleine afbeeldingen in de tekstkleur van het thema.
    (Met een eigen rand tekent Qt ze niet meer zelf, daarom waren ze bijna onzichtbaar.)"""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPainter, QPen, QPixmap, QPolygonF

    from ..core.paths import local_dir
    out = {"up": "", "down": "", "check": ""}
    try:
        folder = local_dir() / "Thema"
        folder.mkdir(parents=True, exist_ok=True)
        for name, points in (("up", ((5, 15), (12, 8), (19, 15))), ("down", ((5, 9), (12, 16), (19, 9))),
                             ("check", ((5, 12), (10, 17), (19, 7)))):
            # het vinkje staat op een vlak in de accentkleur
            color = QColor(c["ON_ACCENT"] if name == "check" else c["TEXT"])
            path = folder / f"{name}_{color.name()[1:]}.png"
            if not path.exists():
                pix = QPixmap(24, 24)
                pix.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pix)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                pen = QPen(color, 3)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
                painter.end()
                pix.save(str(path), "PNG")
            out[name] = path.as_posix()
    except Exception:
        pass  # zonder afbeeldingen blijven de standaardpijltjes van Qt staan
    return out


def stylesheet(c: dict, k: float = 1.0) -> str:
    arrows = _arrow_files(c)
    def pt(size: float) -> str:
        return f"{size * k:.1f}pt"

    return f"""
    QWidget {{
        font-family: "{FONT_FAMILY}", "Segoe UI";
        font-size: {pt(10)};
        color: {c["TEXT"]};
    }}
    QMainWindow, QDialog, QWizard, QWizardPage, QStackedWidget > QWidget {{
        background-color: {c["BG"]};
    }}
    QFrame#card {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 10px;
    }}
    QLabel#title {{ font-size: {pt(18)}; font-weight: 600; }}
    QLabel#subtitle {{ font-size: {pt(12)}; font-weight: 600; }}
    QLabel#muted {{ color: {c["MUTED"]}; }}
    QLabel#error {{ color: {c["ERROR"]}; }}
    QLabel#warning {{ color: {c["WARNING"]}; }}
    QLabel#notice {{
        background-color: {c["HOVER"]};
        border-left: 3px solid {c["ACCENT"]};
        padding: 8px 10px;
        border-radius: 4px;
    }}
    QLabel#danger {{
        background-color: transparent;
        border-left: 3px solid {c["ERROR"]};
        padding: 8px 10px;
    }}
    QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 6px;
        padding: 6px 8px;
        selection-background-color: {c["ACCENT"]};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border: 1px solid {c["ACCENT"]};
    }}
    QSpinBox {{ padding-right: 26px; }}
    QSpinBox::up-button, QSpinBox::down-button {{
        subcontrol-origin: border;
        width: 24px;
        background-color: {c["HOVER"]};
        border-left: 1px solid {c["BORDER"]};
    }}
    QSpinBox::up-button {{ subcontrol-position: top right; border-top-right-radius: 5px; border-bottom: 1px solid {c["BORDER"]}; }}
    QSpinBox::down-button {{ subcontrol-position: bottom right; border-bottom-right-radius: 5px; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{ background-color: {c["ACCENT"]}; }}
    QSpinBox::up-arrow {{ image: url("{arrows["up"]}"); width: 12px; height: 12px; }}
    QSpinBox::down-arrow {{ image: url("{arrows["down"]}"); width: 12px; height: 12px; }}
    QComboBox {{ padding-right: 28px; }}
    QComboBox::drop-down {{
        subcontrol-origin: border;
        subcontrol-position: center right;
        width: 26px;
        border-left: 1px solid {c["BORDER"]};
        border-top-right-radius: 5px;
        border-bottom-right-radius: 5px;
        background-color: {c["HOVER"]};
    }}
    QComboBox::down-arrow {{ image: url("{arrows["down"]}"); width: 12px; height: 12px; }}
    QCheckBox, QRadioButton {{ spacing: 8px; }}
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 16px; height: 16px;
        border: 2px solid {c["MUTED"]};
        background-color: {c["CARD"]};
    }}
    QCheckBox::indicator {{ border-radius: 4px; }}
    QRadioButton::indicator {{ border-radius: 10px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {c["ACCENT"]}; }}
    QCheckBox::indicator:checked {{
        border-color: {c["ACCENT"]}; background-color: {c["ACCENT"]};
        image: url("{arrows["check"]}");
    }}
    QRadioButton::indicator:checked {{
        width: 8px; height: 8px;
        border: 6px solid {c["ACCENT"]}; background-color: {c["ON_ACCENT"]};
    }}
    QCheckBox::indicator:disabled, QRadioButton::indicator:disabled {{ border-color: {c["BORDER"]}; }}
    QToolButton[ribbon="true"] {{ padding: 4px 8px; font-size: {pt(9)}; }}
    QFrame#ribbonline {{ color: {c["BORDER"]}; margin: 6px 6px; }}
    QWidget#ribbon {{ background-color: {c["CARD"]}; border-bottom: 1px solid {c["BORDER"]}; }}
    QWidget#tabstrip {{ border-bottom: 1px solid {c["BORDER"]}; }}
    QTabBar#dbtabs::tab {{
        background-color: transparent;
        color: {c["MUTED"]};
        border: 1px solid transparent;
        border-bottom: none;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        padding: 7px 6px 7px 12px;
        margin-right: 3px;
        min-width: 60px;
    }}
    QTabBar#dbtabs::tab:selected {{
        background-color: {c["CARD"]};
        color: {c["TEXT"]};
        border-color: {c["BORDER"]};
        border-top: 2px solid {c["ACCENT"]};
        font-weight: 600;
    }}
    QTabBar#dbtabs::tab:hover:!selected {{ background-color: {c["HOVER"]}; }}
    QToolButton#tabclose {{ padding: 0px 4px; border-radius: 4px; color: {c["MUTED"]}; }}
    QToolButton#tabclose:hover {{ color: {c["TEXT"]}; background-color: {c["BORDER"]}; }}
    QToolButton#tabplus {{ padding: 4px; }}
    QTabWidget#settingstabs::pane {{ border: none; border-top: 1px solid {c["BORDER"]}; }}
    QTabWidget#settingstabs > QTabBar::tab {{
        background-color: transparent;
        color: {c["MUTED"]};
        border: none;
        border-bottom: 3px solid transparent;
        padding: 9px 16px;
        margin-left: 12px;
        margin-right: -8px;
    }}
    QTabWidget#settingstabs > QTabBar::tab:selected {{ color: {c["ACCENT"]}; border-bottom-color: {c["ACCENT"]}; font-weight: 600; }}
    QTabWidget#settingstabs > QTabBar::tab:hover:!selected {{ color: {c["TEXT"]}; }}
    QFrame#dropzone {{ border: 1px dashed {c["MUTED"]}; border-radius: 8px; }}
    QToolButton[ribbon="true"]:disabled {{ color: {c["BORDER"]}; }}
    QToolButton[ribbon="true"]:checked {{ background-color: {c["HOVER"]}; border-color: {c["BORDER"]}; }}
    QLineEdit[mono="true"], QPlainTextEdit[mono="true"] {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: {pt(11)};
    }}
    QPushButton {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 6px;
        padding: 7px 14px;
    }}
    QPushButton:hover {{ background-color: {c["HOVER"]}; border-color: {c["ACCENT"]}; }}
    QPushButton:disabled {{ color: {c["MUTED"]}; }}
    QPushButton[primary="true"] {{
        background-color: {c["ACCENT"]};
        border: 1px solid {c["ACCENT"]};
        color: {c["ON_ACCENT"]};
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{ background-color: {c["ACCENT_DARK"]}; }}
    QPushButton[primary="true"]:disabled {{ background-color: {c["BORDER"]}; border-color: {c["BORDER"]}; }}
    QPushButton[big="true"] {{ padding: 14px 18px; font-size: {pt(11)}; text-align: left; }}
    QToolButton {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 8px;
    }}
    QToolButton:hover {{ background-color: {c["HOVER"]}; border-color: {c["BORDER"]}; }}
    QToolButton::menu-indicator {{ image: none; width: 0px; }}
    QTreeWidget {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 8px;
        outline: 0;
        padding: 4px;
    }}
    QTreeWidget::item {{ padding: 5px 4px; border-radius: 5px; }}
    QTreeWidget::item:hover {{ background-color: {c["HOVER"]}; }}
    QTreeWidget::item:selected {{ background-color: {c["ACCENT"]}; color: {c["ON_ACCENT"]}; }}
    QTableView#entries {{ alternate-background-color: {c["BG"]}; }}
    QFrame#field {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 8px;
    }}
    QLabel#fieldname {{ color: {c["ACCENT"]}; font-size: {pt(8.5)}; font-weight: 600; }}
    QLabel#section {{ color: {c["ACCENT"]}; font-weight: 600; margin-top: 6px; }}
    QLabel#purple {{ color: {c["PURPLE"]}; }}
    QToolButton#dbbutton {{ font-size: {pt(13)}; font-weight: 600; padding: 4px 8px; }}
    QTableView, QListWidget {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 8px;
        gridline-color: transparent;
        selection-background-color: {c["ACCENT"]};
        selection-color: {c["ON_ACCENT"]};
        outline: 0;
    }}
    QTableView::item, QListWidget::item {{ padding: 6px; }}
    QListWidget::item:hover {{ background-color: {c["HOVER"]}; }}
    QListWidget::item:selected {{ background-color: {c["ACCENT"]}; color: {c["ON_ACCENT"]}; }}
    QHeaderView::section {{
        background-color: {c["CARD"]};
        color: {c["MUTED"]};
        border: none;
        border-bottom: 1px solid {c["BORDER"]};
        padding: 6px;
        font-weight: 600;
    }}
    QProgressBar {{
        border: none;
        border-radius: 3px;
        background-color: {c["BORDER"]};
        max-height: 6px;
        text-align: center;
    }}
    QCheckBox, QRadioButton {{ spacing: 8px; }}
    QMenu {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        padding: 4px;
    }}
    QMenu::item {{ padding: 6px 22px; border-radius: 4px; }}
    QMenu::item:selected {{ background-color: {c["ACCENT"]}; color: {c["ON_ACCENT"]}; }}
    QStatusBar {{ color: {c["MUTED"]}; }}
    """
