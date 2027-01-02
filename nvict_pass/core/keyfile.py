# -*- coding: utf-8 -*-
"""Sleutelbestand in het KeePass 2.0-formaat (XML met 32 bytes als hex + controlegetal).

Het formaat is hetzelfde als dat van KeePass, KeePassXC en KeePassDX, zodat een
sleutelbestand van NVict Pass ook daar werkt en andersom.

Op het noodblad komt de sleutel als herstelcode: 64 hex-tekens in 16 blokken
van 4, plus het controlegetal (eerste 4 bytes van SHA-256, 8 hex-tekens).
Met die code kan het sleutelbestand exact opnieuw worden aangemaakt.
"""
from __future__ import annotations

import hashlib
import re
import secrets

KEY_LENGTH = 32


class KeyfileError(ValueError):
    """Ongeldig sleutelbestand of ongeldige herstelcode."""


def generate_key() -> bytes:
    """32 cryptografisch willekeurige bytes."""
    return secrets.token_bytes(KEY_LENGTH)


def checksum(key: bytes) -> str:
    """Controlegetal zoals KeePass het in het Hash-attribuut zet (8 hex-tekens)."""
    return hashlib.sha256(key).digest()[:4].hex().upper()


def keyfile_xml(key: bytes) -> bytes:
    """Bouw de inhoud van een .keyx-bestand (KeePass 2.0-formaat)."""
    if len(key) != KEY_LENGTH:
        raise KeyfileError("Sleutel moet 32 bytes zijn")
    hex_key = key.hex().upper()
    groups = [hex_key[i:i + 8] for i in range(0, len(hex_key), 8)]
    data = "\n\t\t\t" + " ".join(groups[:4]) + "\n\t\t\t" + " ".join(groups[4:]) + "\n\t\t"
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<KeyFile>\n"
        "\t<Meta>\n"
        "\t\t<Version>2.0</Version>\n"
        "\t</Meta>\n"
        "\t<Key>\n"
        f'\t\t<Data Hash="{checksum(key)}">{data}</Data>\n'
        "\t</Key>\n"
        "</KeyFile>\n"
    )
    return xml.encode("utf-8")


def key_from_keyfile_xml(data: bytes) -> bytes | None:
    """Lees de 32-byte sleutel uit een KeePass 2.0-sleutelbestand.

    Geeft None voor andere soorten sleutelbestanden (1.0, binair, willekeurig
    bestand): die werken wel om te ontgrendelen, maar hebben geen herstelcode.
    """
    text = data.decode("utf-8", errors="ignore")
    if "<KeyFile>" not in text or "<Version>2.0</Version>" not in text:
        return None
    m = re.search(r'<Data\s+Hash="([0-9A-Fa-f]{8})"\s*>([^<]*)</Data>', text)
    if not m:
        return None
    hex_key = re.sub(r"\s+", "", m.group(2))
    try:
        key = bytes.fromhex(hex_key)
    except ValueError:
        return None
    if len(key) != KEY_LENGTH or checksum(key) != m.group(1).upper():
        return None
    return key


def recovery_groups(key: bytes) -> list[str]:
    """Herstelcode in 16 blokken van 4 hex-tekens (voor het noodblad)."""
    hex_key = key.hex().upper()
    return [hex_key[i:i + 4] for i in range(0, len(hex_key), 4)]


def key_from_recovery_code(code: str, check: str) -> bytes:
    """Zet een overgetypte herstelcode terug om naar de sleutel.

    Spaties, streepjes en hoofdletters maken niet uit. De letter O en de cijfers
    worden niet verwisseld: een hex-code bevat alleen 0-9 en A-F, dus een O is
    altijd een typfout en wordt als 0 gelezen (net als een kleine l of I als 1
    zou zijn, maar die komen in hex niet voor en worden geweigerd).
    """
    clean = re.sub(r"[\s\-]", "", code).upper().replace("O", "0")
    clean_check = re.sub(r"[\s\-]", "", check).upper().replace("O", "0")
    if not re.fullmatch(r"[0-9A-F]{64}", clean):
        raise KeyfileError("De herstelcode moet 64 tekens zijn (0-9 en A-F).")
    if not re.fullmatch(r"[0-9A-F]{8}", clean_check):
        raise KeyfileError("Het controlegetal moet 8 tekens zijn (0-9 en A-F).")
    key = bytes.fromhex(clean)
    if checksum(key) != clean_check:
        raise KeyfileError("De herstelcode klopt niet met het controlegetal. Controleer de code op typfouten.")
    return key
