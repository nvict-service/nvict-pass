# -*- coding: utf-8 -*-
"""Conflictkopieën herkennen.

Wijzigen twee apparaten de database voordat de cloud klaar is met bijwerken, dan bewaart de cloud beide versies:
de tweede komt met een langere naam naast de eerste te staan. Hier worden die namen herkend, zodat NVict Pass kan
aanbieden om de twee weer samen te voegen. Alleen namen die een cloudprogramma zelf maakt tellen mee; een eigen kopie
("KP (1)", "KP oud") niet.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

#: wat er achter de naam van de database staat (zonder .kdbx)
_PATTERNS = (
    # Synology Drive: KP_SM-S938B_Jan-02-1136-2027_1, KP_PC_Jan-02-1136-2027_Conflict
    re.compile(r"_.+_[^\W\d_]{3,4}\.?-\d{1,2}-\d{4}-\d{4}(_\w+)?", re.I),
    # Syncthing: KP.sync-conflict-20270102-113600-ABCDEFG
    re.compile(r"\.sync-conflict-.+", re.I),
    # Dropbox, Nextcloud en ownCloud: KP (conflicted copy 2027-01-02 113600)
    re.compile(r"[ _]?\(.*conflict.*\)", re.I),
)


def is_copy_name(database: str, other: str, computer: str = "") -> bool:
    """Is ``other`` (bestandsnaam) een conflictkopie van ``database`` (bestandsnaam)?"""
    base, name = Path(database), Path(other)
    if name.suffix.lower() != ".kdbx" or base.name.lower() == name.name.lower():
        return False
    stem = base.stem.lower()
    if not name.stem.lower().startswith(stem):
        return False
    rest = name.stem[len(stem):]
    if any(pattern.fullmatch(rest) for pattern in _PATTERNS):
        return True
    # OneDrive zet de naam van de computer erachter: KP-MIJNPC
    return bool(computer) and re.fullmatch(rf"-{re.escape(computer)}(-\d+)?", rest, re.I) is not None


def find_copies(path: str | Path) -> list[Path]:
    """Conflictkopieën naast deze database, oudste eerst (leeg als de map niet te lezen is)."""
    path = Path(path)
    computer = os.environ.get("COMPUTERNAME", "")
    found = []
    try:
        for name in os.listdir(path.parent):
            if is_copy_name(path.name, name, computer):
                file = path.parent / name
                if file.is_file():
                    found.append((file.stat().st_mtime, file))
    except OSError:
        return []
    return [file for _time, file in sorted(found)]
