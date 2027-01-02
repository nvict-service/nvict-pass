# -*- coding: utf-8 -*-
"""Eén Qt-toepassing mét vensters voor alle tests: na een QCoreApplication kan er geen venster meer geopend worden."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    _app = None
else:
    _app = QApplication.instance() or QApplication([])
