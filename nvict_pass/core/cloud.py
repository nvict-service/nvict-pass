# -*- coding: utf-8 -*-
"""Cloudmappen op deze pc vinden, zodat de gebruiker er met één klik voor kiest.

De database is één versleuteld bestand. Staat het in een map die door een
cloudprogramma wordt gesynchroniseerd, dan kan de Android-app (of een andere pc)
hetzelfde bestand openen via de app van die cloud. NVict Pass voegt wijzigingen
van verschillende apparaten zelf samen.
"""
from __future__ import annotations

import json
import os
import string
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CloudFolder:
    name: str       # bv. "OneDrive"
    path: Path      # map waarin de database komt (submap "NVict Pass")
    hint_nl: str    # hoe je hem op Android opent
    hint_en: str


def _existing(path) -> Path | None:
    if not path:
        return None
    p = Path(path)
    return p if p.is_dir() else None


def find_cloud_folders() -> list[CloudFolder]:
    found: list[CloudFolder] = []
    seen: set[str] = set()

    def add(name, base, hint_nl, hint_en):
        base = _existing(base)
        if base is None:
            return
        key = str(base).lower()
        if key in seen:
            return
        seen.add(key)
        found.append(CloudFolder(name, base / "NVict Pass", hint_nl, hint_en))

    home = Path.home()

    # OneDrive (persoonlijk en werk/school)
    add("OneDrive", os.environ.get("OneDriveConsumer"),
        "Open op Android de OneDrive-app één keer, daarna kies je het bestand in NVict Pass.",
        "Open the OneDrive app on Android once, then pick the file in NVict Pass.")
    commercial = os.environ.get("OneDriveCommercial")
    if commercial:
        add(f"OneDrive - {Path(commercial).name.replace('OneDrive - ', '')}", commercial,
            "Werkt via de OneDrive-app op Android (zelfde account).",
            "Works through the OneDrive app on Android (same account).")
    add("OneDrive", os.environ.get("OneDrive"),
        "Open op Android de OneDrive-app één keer, daarna kies je het bestand in NVict Pass.",
        "Open the OneDrive app on Android once, then pick the file in NVict Pass.")

    # Google Drive voor desktop: virtuele schijf met "Mijn Drive" / "My Drive"
    if sys.platform == "win32":
        for letter in string.ascii_uppercase[3:]:
            for sub in ("Mijn Drive", "My Drive"):
                add("Google Drive", f"{letter}:\\{sub}",
                    "Kies op Android het bestand via Google Drive.",
                    "On Android, pick the file through Google Drive.")

    # Dropbox: pad staat in info.json
    for env in ("LOCALAPPDATA", "APPDATA"):
        base = os.environ.get(env)
        if not base:
            continue
        info = Path(base) / "Dropbox" / "info.json"
        if info.exists():
            try:
                data = json.loads(info.read_text(encoding="utf-8"))
                for account in data.values():
                    add("Dropbox", account.get("path"),
                        "Installeer de Dropbox-app op Android, daarna kies je het bestand in NVict Pass.",
                        "Install the Dropbox app on Android, then pick the file in NVict Pass.")
            except (ValueError, AttributeError, OSError):
                pass
    add("Dropbox", home / "Dropbox",
        "Installeer de Dropbox-app op Android, daarna kies je het bestand in NVict Pass.",
        "Install the Dropbox app on Android, then pick the file in NVict Pass.")

    # Synology Drive, Nextcloud, iCloud
    add("Synology Drive", home / "SynologyDrive",
        "Kies op Android het bestand via de Synology Drive-app.",
        "On Android, pick the file through the Synology Drive app.")
    add("Nextcloud", home / "Nextcloud",
        "Kies op Android het bestand via de Nextcloud-app.",
        "On Android, pick the file through the Nextcloud app.")
    add("iCloud Drive", home / "iCloudDrive",
        "Let op: iCloud werkt niet met Android. Alleen geschikt voor Windows en iPhone/Mac.",
        "Note: iCloud does not work with Android. Only for Windows and iPhone/Mac.")
    return found


def documents_folder() -> Path:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # CSIDL_PERSONAL = 5 (Documenten, ook als die is verplaatst)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:
                return Path(buf.value) / "NVict Pass"
        except Exception:
            pass
    return Path.home() / "Documents" / "NVict Pass"
