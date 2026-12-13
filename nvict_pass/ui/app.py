# -*- coding: utf-8 -*-
"""Start van de Windows-app."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

import version

from ..core.settings import Settings
from . import theme
from .i18n import language, set_language
from .main_window import MainWindow
from .resources import resource_path


def _set_app_user_model_id() -> None:
    """Eigen taakbalkknop en icoon in Windows (in plaats van dat van Python)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NVictService.NVictPass")
        except Exception:
            pass


def main() -> int:
    _set_app_user_model_id()
    app = QApplication(sys.argv)
    app.setApplicationName(version.APP_NAME)
    app.setApplicationVersion(version.APP_VERSION)
    app.setOrganizationName(version.APP_PUBLISHER)
    icon = resource_path("favicon.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    settings = Settings.load()
    set_language(settings.language)
    if language() == "nl":
        translator = QTranslator(app)
        folder = os.path.join(QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
        if translator.load(QLocale("nl_NL"), "qtbase", "_", folder):
            app.installTranslator(translator)
    theme.apply(app, settings.theme, settings.accent, settings.text_size)

    initial = next((a for a in sys.argv[1:] if a.lower().endswith(".kdbx")), None)
    window = MainWindow(settings, initial)
    if "--autostart" in sys.argv[1:]:
        window.showMinimized()   # gestart door Windows bij het aanmelden: niet in de weg staan
    else:
        window.show()
    return app.exec()
