# -*- coding: utf-8 -*-
import re
from pathlib import Path

from nvict_pass.core import qr


def test_one_field_is_only_the_value():
    assert qr.text([("Wachtwoord", "Geheim-47")]) == "Geheim-47"
    assert qr.text([("Gebruikersnaam", ""), ("Wachtwoord", "Geheim-47")]) == "Geheim-47"


def test_more_fields_get_a_line_each():
    assert qr.text([("Gebruikersnaam", "voorbeeld@example.com"), ("Wachtwoord", "Geheim-47"), ("Website", "")]) == \
        "Gebruikersnaam: voorbeeld@example.com\nWachtwoord: Geheim-47"
    assert qr.text([]) == ""


def test_matrix_is_a_square_code():
    cells = qr.matrix("Gebruikersnaam: voorbeeld@example.com\nWachtwoord: Geheim-47")
    assert cells and all(len(row) == len(cells) for row in cells)
    assert (len(cells) - 17) % 4 == 0                      # versie 1-40: 21, 25, 29 ... blokjes
    # het vaste zoekpatroon linksboven: een donkere rand van 7 blokjes
    assert all(cells[0][:7]) and all(row[0] for row in cells[:7]) and not cells[1][1]


def test_other_characters():
    assert qr.matrix("Wachtwoord: café-€-密码")


def test_empty_or_too_long_gives_no_code():
    assert qr.matrix("") is None
    assert qr.matrix("a" * qr.MAX_BYTES)
    assert qr.matrix("a" * (qr.MAX_BYTES + 1)) is None
    assert qr.matrix("é" * (qr.MAX_BYTES // 2 + 1)) is None   # de grens telt bytes, niet tekens


def test_same_rules_on_android():
    kotlin = (Path(__file__).parent.parent / "android/app/src/main/java/nl/nvict/pass/data/Qr.kt").read_text("utf-8")
    assert int(re.search(r"const val MAX_BYTES = (\d+)", kotlin).group(1)) == qr.MAX_BYTES
    assert int(re.search(r"const val QUIET_ZONE = (\d+)", kotlin).group(1)) == qr.QUIET_ZONE
