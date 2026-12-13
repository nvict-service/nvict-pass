# -*- coding: utf-8 -*-
"""Update-check voor de websiteversie (zelfde version.json-formaat als NVict Reader).

De Store-versie (MSIX) wordt door de Microsoft Store bijgewerkt; daar wordt niets
gecontroleerd of gedownload.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import QMessageBox, QProgressDialog

import version

from .i18n import T

_ALLOWED_HOSTS = ("www.nvict.nl", "nvict.nl")


def is_packaged() -> bool:
    """True als NVict Pass als Microsoft Store-app (MSIX) draait."""
    if sys.platform != "win32":
        return False
    try:
        func = ctypes.windll.kernel32.GetCurrentPackageFamilyName
    except (AttributeError, OSError):
        return False
    length = ctypes.c_uint32(0)
    rc = func(ctypes.byref(length), None)
    return rc == 122  # ERROR_INSUFFICIENT_BUFFER: er is een pakketnaam


def _trusted(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.hostname in _ALLOWED_HOSTS


def _parts(text: str) -> list[int]:
    out = []
    for chunk in str(text).split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return out


def _newer(latest: str, current: str) -> bool:
    a, b = _parts(latest), _parts(current)
    n = max(len(a), len(b))
    return a + [0] * (n - len(a)) > b + [0] * (n - len(b))


class _Check(QThread):
    ok = Signal(dict)
    failed = Signal(str)

    def run(self):
        try:
            with urllib.request.urlopen(version.UPDATE_CHECK_URL, timeout=5) as resp:
                self.ok.emit(json.loads(resp.read().decode("utf-8")))
        except Exception as exc:
            self.failed.emit(str(exc))


class _Download(QThread):
    ok = Signal(str)
    failed = Signal(str)

    def __init__(self, url, ver, sha256, parent=None):
        super().__init__(parent)
        self.url, self.ver, self.sha256 = url, ver, sha256

    def run(self):
        try:
            folder = tempfile.mkdtemp(prefix="NVictPass_update_")
            path = os.path.join(folder, f"NVict_Pass_v{self.ver}_Setup.exe")
            expected = str(self.sha256 or "").strip().lower()
            if len(expected) != 64:
                # Zonder controlesom wordt er niets gedownload of gestart
                raise ValueError(T("De update heeft geen controlesom; er is niets gedownload.",
                                   "The update has no checksum; nothing was downloaded."))
            urllib.request.urlretrieve(self.url, path)
            digest = hashlib.sha256()
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest().lower() != expected:
                os.remove(path)
                raise ValueError(T("De controlesom van de download klopt niet; de download is verwijderd.",
                                   "The checksum of the download is wrong; the download was removed."))
            self.ok.emit(path)
        except Exception as exc:
            self.failed.emit(str(exc))


def check(parent, silent: bool, before_install=None) -> None:
    if is_packaged():
        if not silent:
            QMessageBox.information(parent, "NVict Pass", T("Deze versie wordt bijgewerkt via de Microsoft Store.",
                                                            "This version is updated through the Microsoft Store."))
        return
    thread = _Check(parent)

    def on_ok(data):
        latest = str(data.get("version", "0"))
        url = data.get("download_url", "")
        if url and not _trusted(url):
            return
        if _newer(latest, version.APP_VERSION) and url:
            answer = QMessageBox.question(
                parent, T("Update beschikbaar", "Update available"),
                T(f"NVict Pass {latest} is beschikbaar (je gebruikt {version.APP_VERSION}). Nu bijwerken?",
                  f"NVict Pass {latest} is available (you are using {version.APP_VERSION}). Update now?"))
            if answer == QMessageBox.StandardButton.Yes:
                _download(parent, url, latest, data.get("sha256", ""), before_install)
        elif not silent:
            QMessageBox.information(parent, "NVict Pass", T(f"Je gebruikt de nieuwste versie ({version.APP_VERSION}).",
                                                            f"You are using the latest version ({version.APP_VERSION})."))

    def on_fail(_msg):
        if not silent:
            QMessageBox.warning(parent, "NVict Pass", T("De updateserver is niet bereikbaar.",
                                                        "The update server cannot be reached."))

    thread.ok.connect(on_ok)
    thread.failed.connect(on_fail)
    parent._update_thread = thread
    thread.start()


def _download(parent, url, ver, sha256, before_install):
    progress = QProgressDialog(T("Update downloaden…", "Downloading update…"), "", 0, 0, parent)
    progress.setCancelButton(None)
    progress.setMinimumDuration(0)
    progress.show()
    thread = _Download(url, ver, sha256, parent)

    def on_ok(path):
        progress.close()
        if before_install:
            before_install()
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except OSError as exc:
            QMessageBox.critical(parent, "NVict Pass", str(exc))
            return
        QTimer.singleShot(800, parent.close)

    def on_fail(msg):
        progress.close()
        QMessageBox.critical(parent, "NVict Pass", T(f"Download mislukt: {msg}", f"Download failed: {msg}"))

    thread.ok.connect(on_ok)
    thread.failed.connect(on_fail)
    parent._download_thread = thread
    thread.start()
