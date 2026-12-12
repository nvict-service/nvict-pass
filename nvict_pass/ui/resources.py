# -*- coding: utf-8 -*-
"""Pad naar meegeleverde bestanden (logo, icoon), ook in de PyInstaller-build."""
from __future__ import annotations

import sys
from pathlib import Path


def resource_path(name: str) -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / name
    return Path(__file__).resolve().parents[2] / name
