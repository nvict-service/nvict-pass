# -*- coding: utf-8 -*-
"""Bijlagen openen, opslaan en inlezen (hoofdvenster en het venster Bewerken)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QMessageBox

from ..core.paths import local_dir
from .i18n import T

#: groter dan dit wordt een database traag om te synchroniseren
MAX_SIZE = 20 * 1024 * 1024


def temp_dir() -> Path:
    return local_dir() / "Bijlagen (tijdelijk)"


def clear_temp() -> None:
    shutil.rmtree(temp_dir(), ignore_errors=True)


def safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "bijlage"


def size_text(size: int) -> str:
    if size <= 0:
        return ""
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size / 1024 / 1024:.1f} MB"


def open_bytes(parent, folder: str, name: str, data: bytes) -> bool:
    """Tijdelijke kopie maken en openen met het standaardprogramma; gewist bij het vergrendelen."""
    target_dir = temp_dir() / safe_filename(folder or "nieuw")
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / safe_filename(name)
        target.write_bytes(data)
    except OSError as exc:
        QMessageBox.critical(parent, "NVict Pass", str(exc))
        return False
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
    return True


def save_bytes(parent, name: str, data: bytes) -> bool:
    path, _ = QFileDialog.getSaveFileName(parent, T("Bijlage opslaan", "Save attachment"), name)
    if not path:
        return False
    try:
        Path(path).write_bytes(data)
    except OSError as exc:
        QMessageBox.critical(parent, "NVict Pass", str(exc))
        return False
    return True


def read_file(parent, path: str) -> bytes | None:
    """Bestand inlezen als bijlage; None bij een fout of als het te groot is (met een melding)."""
    try:
        if Path(path).stat().st_size > MAX_SIZE:
            QMessageBox.warning(parent, "NVict Pass", T(
                f"'{Path(path).name}' is groter dan 20 MB. Grote bijlagen maken de database traag om te synchroniseren.",
                f"'{Path(path).name}' is larger than 20 MB. Large attachments make the database slow to sync."))
            return None
        return Path(path).read_bytes()
    except OSError as exc:
        QMessageBox.critical(parent, "NVict Pass", str(exc))
        return None


def choose_files(parent) -> list[str]:
    paths, _ = QFileDialog.getOpenFileNames(parent, T("Bijlage toevoegen", "Add attachment"))
    return paths
