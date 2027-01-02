# -*- coding: utf-8 -*-
"""Automatische back-up naar een zelf gekozen map (bv. op de NAS): na elke wijziging een kopie van de database.

Eén bestand per dag ("<naam> auto jjjj-mm-dd.kdbx"; een latere wijziging op dezelfde dag vervangt het), de laatste
10 blijven staan. Het is gewoon het versleutelde databasebestand: openen met hetzelfde hoofdwachtwoord. Andere
bestanden in de map blijven ongemoeid. Zelfde regels als op Android (data/AutoBackup.kt).
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

KEEP = 10
SUFFIX = ".kdbx"


def _safe(database_name: str) -> str:
    return re.sub(r"[^\w\- ]", "_", database_name).strip() or "database"


def file_name(database_name: str, day: date | None = None) -> str:
    return f"{_safe(database_name)} auto {(day or date.today()).isoformat()}{SUFFIX}"


def _pattern(database_name: str) -> re.Pattern:
    return re.compile(re.escape(_safe(database_name)) + r" auto \d{4}-\d{2}-\d{2}" + re.escape(SUFFIX) + "$")


def to_delete(database_name: str, names: list[str]) -> list[str]:
    """Welke automatische back-ups van deze database weg mogen (alles behalve de nieuwste KEEP)."""
    pattern = _pattern(database_name)
    mine = sorted((n for n in names if pattern.match(n)), reverse=True)
    return mine[KEEP:]


def write(folder: Path, database_name: str, data: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / file_name(database_name)
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)
    for name in to_delete(database_name, [p.name for p in folder.iterdir() if p.is_file()]):
        try:
            (folder / name).unlink()
        except OSError:
            pass
    return target
