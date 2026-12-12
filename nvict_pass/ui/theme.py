# -*- coding: utf-8 -*-
"""NVict-huisstijl: dezelfde kleuren als NVict Reader (accent #10a2dd)."""
from __future__ import annotations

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

FONT_FAMILY = "Segoe UI Variable"
_current = LIGHT


def colors() -> dict:
    return _current


def _system_is_dark() -> bool:
    try:
        return QApplication.instance().styleHints().colorScheme().name == "Dark"
    except Exception:
        return False


def apply(app: QApplication, mode: str) -> None:
    global _current
    if mode == "light":
        _current = LIGHT
    elif mode == "dark":
        _current = DARK
    else:
        _current = DARK if _system_is_dark() else LIGHT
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
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["MUTED"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["CARD"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(c["TEXT"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(c["ACCENT"]))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(c))


def stylesheet(c: dict) -> str:
    return f"""
    QWidget {{
        font-family: "{FONT_FAMILY}", "Segoe UI";
        font-size: 10pt;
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
    QLabel#title {{ font-size: 18pt; font-weight: 600; }}
    QLabel#subtitle {{ font-size: 12pt; font-weight: 600; }}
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
    QLineEdit[mono="true"], QPlainTextEdit[mono="true"] {{
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 11pt;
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
        color: #ffffff;
        font-weight: 600;
    }}
    QPushButton[primary="true"]:hover {{ background-color: {c["ACCENT_DARK"]}; }}
    QPushButton[primary="true"]:disabled {{ background-color: {c["BORDER"]}; border-color: {c["BORDER"]}; }}
    QPushButton[big="true"] {{ padding: 14px 18px; font-size: 11pt; text-align: left; }}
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
    QTreeWidget::item:selected {{ background-color: {c["ACCENT"]}; color: #ffffff; }}
    QTableView#entries {{ alternate-background-color: {c["BG"]}; }}
    QFrame#field {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 8px;
    }}
    QLabel#fieldname {{ color: {c["ACCENT"]}; font-size: 8.5pt; font-weight: 600; }}
    QLabel#section {{ color: {c["ACCENT"]}; font-weight: 600; margin-top: 6px; }}
    QLabel#purple {{ color: {c["PURPLE"]}; }}
    QToolButton#dbbutton {{ font-size: 13pt; font-weight: 600; padding: 4px 8px; }}
    QTableView, QListWidget {{
        background-color: {c["CARD"]};
        border: 1px solid {c["BORDER"]};
        border-radius: 8px;
        gridline-color: transparent;
        selection-background-color: {c["ACCENT"]};
        selection-color: #ffffff;
        outline: 0;
    }}
    QTableView::item, QListWidget::item {{ padding: 6px; }}
    QListWidget::item:hover {{ background-color: {c["HOVER"]}; }}
    QListWidget::item:selected {{ background-color: {c["ACCENT"]}; color: #ffffff; }}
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
    QMenu::item:selected {{ background-color: {c["ACCENT"]}; color: #ffffff; }}
    QStatusBar {{ color: {c["MUTED"]}; }}
    """
