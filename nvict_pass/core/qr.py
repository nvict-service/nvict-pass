# -*- coding: utf-8 -*-
"""QR-code van de gegevens van een item, om met een andere telefoon te scannen.

Dezelfde regels als op Android (``data/Qr.kt``; een test controleert dat de grens gelijk is):

* één gekozen veld: alleen de waarde, zodat de andere telefoon hem meteen kan kopiëren of plakken;
* meer velden: per veld een regel "Naam: waarde";
* hooguit ``MAX_BYTES`` bytes (UTF-8): daarboven worden de blokjes te klein om van een scherm te scannen.
"""
from __future__ import annotations

#: grootste tekst (UTF-8) die nog in één goed te scannen code past
MAX_BYTES = 900
#: witte rand rond de code, in blokjes (voorgeschreven door de QR-standaard)
QUIET_ZONE = 4


def text(parts: list[tuple[str, str]]) -> str:
    """De tekst voor in de code; ``parts`` = gekozen velden als (naam, waarde), in de volgorde van het scherm."""
    parts = [(name, value) for name, value in parts if value]
    if len(parts) == 1:
        return parts[0][1]
    return "\n".join(f"{name}: {value}" for name, value in parts)


def fits(content: str) -> bool:
    return 0 < len(content.encode("utf-8")) <= MAX_BYTES


def matrix(content: str) -> list[list[bool]] | None:
    """De blokjes van de code (True = donker), zonder witte rand; None als de tekst leeg of te lang is."""
    if not fits(content):
        return None
    import segno
    from segno import DataOverflowError
    try:
        # Alleen bij tekens buiten ASCII uitdrukkelijk UTF-8; gewone tekst blijft zo voor elke scanner leesbaar
        code = segno.make(content, error="m", micro=False, encoding=None if content.isascii() else "utf-8")
    except (DataOverflowError, ValueError):
        return None
    return [[bool(cell) for cell in row] for row in code.matrix]
