# -*- coding: utf-8 -*-
"""Vaste mappen voor instellingen, back-ups en Windows Hello-gegevens."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "NVict Pass"


def _base(env_var: str, fallback: Path) -> Path:
    value = os.environ.get(env_var)
    return Path(value) if value else fallback


def roaming_dir() -> Path:
    """Instellingen (%APPDATA%\\NVict Pass)."""
    if sys.platform == "win32":
        base = _base("APPDATA", Path.home() / "AppData" / "Roaming")
    else:
        base = _base("XDG_CONFIG_HOME", Path.home() / ".config")
    path = base / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def local_dir() -> Path:
    """Gegevens die op deze pc moeten blijven (%LOCALAPPDATA%\\NVict Pass):
    back-ups en de Windows Hello-koppeling. Die horen niet mee te reizen
    met een zwervend profiel."""
    if sys.platform == "win32":
        base = _base("LOCALAPPDATA", Path.home() / "AppData" / "Local")
    else:
        base = _base("XDG_DATA_HOME", Path.home() / ".local" / "share")
    path = base / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def backups_dir() -> Path:
    path = local_dir() / "Back-ups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def hello_dir() -> Path:
    path = local_dir() / "Hello"
    path.mkdir(parents=True, exist_ok=True)
    return path
