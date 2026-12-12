# -*- coding: utf-8 -*-
"""Kleine herbruikbare onderdelen: wachtwoordveld, sterktemeter, achtergrondtaken."""
from __future__ import annotations

import sys
import traceback

from PySide6.QtCore import QByteArray, QMimeData, QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QToolButton, QVBoxLayout, QWidget,
)

from ..core import strength
from . import theme
from .i18n import T


def primary(button: QPushButton) -> QPushButton:
    button.setProperty("primary", True)
    return button


def label(text: str, name: str | None = None, wrap: bool = True) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    lbl.setTextFormat(Qt.TextFormat.RichText if "<" in text else Qt.TextFormat.PlainText)
    lbl.setOpenExternalLinks(True)
    return lbl


def card() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    return frame


class PasswordEdit(QWidget):
    """Wachtwoordveld met tonen/verbergen en (optioneel) een genereerknop."""

    textChanged = Signal(str)
    returnPressed = Signal()
    generateRequested = Signal()

    def __init__(self, placeholder: str = "", with_generate: bool = False, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setPlaceholderText(placeholder)
        self.edit.setProperty("mono", True)
        self.edit.textChanged.connect(self.textChanged)
        self.edit.returnPressed.connect(self.returnPressed)
        row.addWidget(self.edit, 1)
        self.toggle = QToolButton()
        self.toggle.setText(T("Toon", "Show"))
        self.toggle.setCheckable(True)
        self.toggle.setToolTip(T("Wachtwoord tonen of verbergen", "Show or hide password"))
        self.toggle.toggled.connect(self._toggled)
        row.addWidget(self.toggle)
        if with_generate:
            gen = QToolButton()
            gen.setText(T("Genereer", "Generate"))
            gen.setToolTip(T("Maak een sterk wachtwoord", "Create a strong password"))
            gen.clicked.connect(self.generateRequested)
            row.addWidget(gen)

    def _toggled(self, shown: bool) -> None:
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.toggle.setText(T("Verberg", "Hide") if shown else T("Toon", "Show"))

    def text(self) -> str:
        return self.edit.text()

    def setText(self, text: str) -> None:
        self.edit.setText(text)

    def setFocus(self) -> None:  # noqa: N802 (Qt-naam)
        self.edit.setFocus()

    def clear(self) -> None:
        self.edit.clear()


class StrengthBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(3)
        self.bar = QProgressBar()
        self.bar.setRange(0, 5)
        self.bar.setTextVisible(False)
        col.addWidget(self.bar)
        self.text = QLabel()
        self.text.setObjectName("muted")
        col.addWidget(self.text)
        self.score = 0
        self.update_for("")

    def update_for(self, password: str) -> None:
        result = strength.evaluate(password)
        self.score = result.score if password else -1
        self.bar.setValue(result.score + 1 if password else 0)
        color = result.color if password else theme.colors()["BORDER"]
        self.bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {color}; border-radius: 3px; }}")
        self.text.setText(
            (T("Sterkte: ", "Strength: ") + T(result.label_nl, result.label_en)) if password else ""
        )


# ------------------------------------------------------------------ achtergrondtaken

class _Signals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn, args, kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # doorgeven aan de UI-thread
            if not getattr(exc, "__traceback_printed__", False):
                traceback.print_exc(file=sys.stderr)
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(result)


_running: set = set()


def run_task(fn, *args, on_done=None, on_error=None, **kwargs) -> None:
    """Voer `fn` uit in een werkthread; callbacks komen terug op de UI-thread."""
    task = _Task(fn, args, kwargs)
    _running.add(task)

    def finish(callback, value):
        _running.discard(task)
        if callback:
            callback(value)

    task.signals.done.connect(lambda value: finish(on_done, value), Qt.ConnectionType.QueuedConnection)
    task.signals.failed.connect(lambda exc: finish(on_error, exc), Qt.ConnectionType.QueuedConnection)
    task.setAutoDelete(False)
    QThreadPool.globalInstance().start(task)


# ------------------------------------------------------------------ klembord

_WINDOWS_PRIVATE_FORMATS = {
    # Niet in de klembordgeschiedenis (Win+V), niet naar de cloud, niet door klembordmonitors
    'application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"': b"\x00",
    'application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"': b"\x00\x00\x00\x00",
    'application/x-qt-windows-mime;value="CanUploadToCloudClipboard"': b"\x00\x00\x00\x00",
}


class ClipboardGuard(QObject):
    """Kopieert naar het klembord en wist het na een ingesteld aantal seconden."""

    cleared = Signal()

    def __init__(self, seconds_getter, parent=None):
        super().__init__(parent)
        self._seconds = seconds_getter
        self._last: str | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.clear)

    def copy(self, text: str, secret: bool = True) -> int:
        data = QMimeData()
        data.setText(text)
        if secret and sys.platform == "win32":
            for fmt, value in _WINDOWS_PRIVATE_FORMATS.items():
                data.setData(fmt, QByteArray(value))
        QGuiApplication.clipboard().setMimeData(data)
        self._last = text
        seconds = int(self._seconds())
        if seconds > 0:
            self._timer.start(seconds * 1000)
        return seconds

    def clear(self) -> None:
        self._timer.stop()
        if self._last is not None and QGuiApplication.clipboard().text() == self._last:
            QGuiApplication.clipboard().clear()
            self.cleared.emit()
        self._last = None
