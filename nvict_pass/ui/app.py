# -*- coding: utf-8 -*-
"""Start van de Windows-app."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

import version

from ..browser.protocol import pipe_name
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
    autostart = "--autostart" in sys.argv[1:]

    # Draait NVict Pass al (bijvoorbeeld verborgen in het systeemvak)? Dan dat venster tonen in plaats van een tweede.
    name = "nvict-pass-venster-" + pipe_name().rsplit("-", 1)[-1]
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(300):
        if not autostart:
            probe.write(b"show")
            probe.waitForBytesWritten(500)
        probe.disconnectFromServer()
        return 0
    QLocalServer.removeServer(name)
    server = QLocalServer(app)
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    server.listen(name)

    app.setQuitOnLastWindowClosed(False)   # het venster mag dicht terwijl het programma in het systeemvak blijft
    window = MainWindow(settings, initial)

    def second_start():
        while server.hasPendingConnections():
            server.nextPendingConnection().deleteLater()
        window.bring_to_front()

    server.newConnection.connect(second_start)
    app.commitDataRequest.connect(lambda _manager: setattr(window, "_quitting", True))   # Windows sluit af of meldt af
    if autostart and window.stays_in_tray():
        pass                      # gestart door Windows bij het aanmelden: alleen het pictogram in het systeemvak
    elif autostart:
        window.showMinimized()
    else:
        window.show()
    return app.exec()
