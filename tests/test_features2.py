# -*- coding: utf-8 -*-
"""Pictogrammen, favorieten, labels, vervaldatum, geschiedenis, groepskleur, importeren/exporteren, back-up, woordenzin."""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nvict_pass.core import autobackup, generator, health, icons, transfer
from nvict_pass.core.vault import Vault, composite_key

PW = "Kerst-Boom-Sluis-2026!"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolated_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "localappdata"))


def _new(tmp_path):
    path = tmp_path / "cloud" / "Wachtwoorden.kdbx"
    return Vault.create(path, composite_key(PW), "Test"), path


def test_icons_same_on_android():
    kotlin = (ROOT / "android/app/src/main/java/nl/nvict/pass/ui/IconData.kt").read_text(encoding="utf-8")
    found = re.findall(r'IconDef\("([a-z0-9_]+)", (\d+), "([^"]+)"\)', kotlin)
    assert [(n, int(f), d) for n, f, d in found] == icons.ICONS
    assert len(icons.ICONS) > icons.KEEPASS_COUNT == 69


def test_words_same_on_android():
    from nvict_pass.core.words_nl import WORDS
    android = (ROOT / "android/app/src/main/assets/words_nl.txt").read_text(encoding="utf-8").split()
    assert list(WORDS) == android and len(set(WORDS)) == 4096


def test_extra_icon_stored_with_keepass_fallback(tmp_path):
    v, path = _new(tmp_path)
    cart = icons.index_of("shopping_cart")
    uid = v.add("Winkel", "jan", "x", "", icon=cart)
    assert v.get(uid).icon == cart
    other = Vault.open(path, composite_key(PW))
    assert other.get(uid).icon == cart
    from pykeepass import PyKeePass
    kp = PyKeePass(str(path), password=PW)
    assert kp.entries[0].icon == str(icons.ICONS[cart][1])   # andere programma's zien het KeePass-pictogram
    v.update(uid, "Winkel", "jan", "x", "", icon=37)
    assert v.get(uid).icon == 37


def test_favorite_tags_expiry_travel(tmp_path):
    v, path = _new(tmp_path)
    uid = v.add("Bank", "jan", "x", "https://bank.nl", tags=["Werk", "bank", "werk"])
    assert v.get(uid).tags == ["Werk", "bank"]
    phone = Vault.open(path, composite_key(PW))
    time.sleep(1.1)
    v.set_favorite(uid, True)
    when = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)
    v.update(uid, "Bank", "jan", "x", "https://bank.nl", tags=["privé"], expires=when)
    phone.refresh()
    got = phone.get(uid)
    assert got.favorite and got.tags == ["privé"] and got.expires == when
    assert v.tags() == ["privé"]
    v.update(uid, "Bank", "jan", "x", "https://bank.nl", expires=None)
    assert v.get(uid).expires is None


def test_history_and_restore(tmp_path):
    v, _ = _new(tmp_path)
    uid = v.add("Site", "u", "eerste", "")
    time.sleep(1.1)
    v.update(uid, "Site", "u", "tweede", "")
    time.sleep(1.1)
    v.update(uid, "Site nieuw", "u", "derde", "")
    versions = v.history(uid)
    assert [h.password for h in versions] == ["tweede", "eerste"]
    v.restore_version(uid, 1)
    got = v.get(uid)
    assert got.password == "eerste" and got.title == "Site"
    assert [h.password for h in v.history(uid)][0] == "derde"


def test_password_changed_from_history(tmp_path):
    v, _ = _new(tmp_path)
    uid = v.add("Site", "u", "zelfde", "")
    created = v.get(uid).password_changed
    time.sleep(1.1)
    v.update(uid, "Andere titel", "u", "zelfde", "")
    assert v.get(uid).password_changed == created     # alleen de titel gewijzigd
    time.sleep(1.1)
    v.update(uid, "Andere titel", "u", "nieuw", "")
    assert v.get(uid).password_changed > created


def test_group_color_travels(tmp_path):
    v, path = _new(tmp_path)
    g = v.add_group(None, "Werk")
    phone = Vault.open(path, composite_key(PW))
    time.sleep(1.1)
    v.set_group_color(g, "#23884c")
    phone.refresh()
    assert next(x for x in phone.groups() if x.uuid == g).color == "#23884c"


def test_health():
    class E:
        def __init__(self, title, password, changed=None, expires=None):
            self.title, self.username, self.password = title, "", password
            self.password_changed, self.expires = changed, expires
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    items = [E("a", "welkom"), E("b", "Fiets-Molen-Zeeland-47"), E("c", "Fiets-Molen-Zeeland-47"),
             E("d", "Xq9!vLm#2pRt$8wZ", now - timedelta(days=400)),
             E("e", "Kq7#vLm!3pRt$9wZ", expires=now - timedelta(days=1)),
             E("f", "Mq7#vLm!3pRt$9wQ", expires=now + timedelta(days=5))]
    h = health.check(items, now)
    assert [e.title for e in h.weak] == ["a"]
    assert [[e.title for e in g] for g in h.reused] == [["b", "c"]]
    assert [e.title for e in h.old] == ["d"]
    assert [e.title for e in h.expired] == ["e"] and [e.title for e in h.expiring] == ["f"]


@pytest.mark.parametrize("text,source,first", [
    ("name,url,username,password,note\nBank,https://bank.nl,jan,geheim,hoi\n", "Chrome / Edge",
     ("Bank", "jan", "geheim", "https://bank.nl", "hoi", "")),
    ("url,username,password,httpRealm,formActionOrigin,guid,timeCreated,timeLastUsed,timePasswordChanged\n"
     "https://www.mail.nl,jan,pw,,https://www.mail.nl,{1},1,1,1\n", "Firefox",
     ("mail.nl", "jan", "pw", "https://www.mail.nl", "", "")),
    ("folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,login_totp\n"
     "Werk,1,login,Portal,,,0,https://portal.nl,jan,pw,\nWerk,,card,Kaart,,,0,,,,\n", "Bitwarden",
     ("Portal", "jan", "pw", "https://portal.nl", "", "Werk")),
    ('"Group","Title","Username","Password","URL","Notes","TOTP","Icon","Last Modified","Created"\n'
     '"Root/Werk/Klant","Mail","jan","pw","https://m.nl","","","0","",""\n', "KeePassXC",
     ("Mail", "jan", "pw", "https://m.nl", "", "Werk/Klant")),
    ("Titel;Gebruikersnaam;Wachtwoord;Website\nRouter;admin;pw;http://192.168.1.1\n", "CSV",
     ("Router", "admin", "pw", "http://192.168.1.1", "", "")),
])
def test_parse_csv(text, source, first):
    result = transfer.parse_csv(text)
    r = result.records[0]
    assert result.source == source and len(result.records) == 1
    assert (r.title, r.username, r.password, r.url, r.notes, r.group) == first


def test_parse_csv_unknown():
    with pytest.raises(transfer.ImportError_):
        transfer.parse_csv("a,b\n1,2\n")


def test_import_and_export_roundtrip(tmp_path):
    v, _ = _new(tmp_path)
    v.add("Bestaat", "jan", "pw", "https://a.nl")
    records = transfer.parse_csv(
        "folder,favorite,type,name,notes,fields,reprompt,login_uri,login_username,login_password,login_totp\n"
        "Werk,1,login,Portal,,,0,https://portal.nl,jan,pw2,\n,,login,Bestaat,,,0,https://a.nl,jan,pw,\n").records
    added, skipped = v.import_records(records, "Geïmporteerd")
    assert (added, skipped) == (1, 1)
    portal = next(e for e in v.entries() if e.title == "Portal")
    assert portal.group_path == "Geïmporteerd / Werk" and portal.favorite
    exported = transfer.parse_csv(v.export_csv()).records
    assert {(r.title, r.group) for r in exported} == {("Bestaat", ""), ("Portal", "Geïmporteerd/Werk")}
    # niets nieuws: geen lege importgroep
    assert v.import_records(records, "Nog eens") == (0, 2)
    assert "Nog eens" not in [g.name for g in v.groups()]


def test_auto_backup_keeps_ten(tmp_path):
    folder = tmp_path / "nas"
    folder.mkdir()
    (folder / "iets anders.kdbx").write_bytes(b"x")
    for day in range(1, 13):
        (folder / autobackup.file_name("Wachtwoorden", datetime(2026, 1, day).date())).write_bytes(b"x")
    v, path = _new(tmp_path)
    v.auto_backup_dir = folder
    v.add("Nieuw", "", "", "")
    names = sorted(p.name for p in folder.iterdir())
    autos = [n for n in names if " auto " in n]
    assert len(autos) == 10 and autobackup.file_name("Wachtwoorden") in autos
    assert "iets anders.kdbx" in names
    assert Vault.open(folder / autobackup.file_name("Wachtwoorden"), composite_key(PW)).entries()[0].title == "Nieuw"


def test_passphrase():
    phrase = generator.passphrase(generator.PassphraseOptions(words=5, separator="-", capitalize=True, number=True))
    parts = phrase.split("-")
    assert len(parts) == 6 and parts[-1].isdigit() and all(p[0].isupper() for p in parts[:-1])


def test_attachments_saved_with_entry(tmp_path):
    """Bijlagen uit het venster Bewerken / Nieuw worden samen met de rest van het item bewaard."""
    from nvict_pass.core.vault import NewAttachment
    v, path = _new(tmp_path)
    uid = v.add("Offerte", "jan", "pw", "", attachments=[NewAttachment("offerte.pdf", data=b"%PDF-1")])
    assert [a.name for a in v.get(uid).attachments] == ["offerte.pdf"]
    first = v.get(uid).attachments[0]

    # niets veranderd: geen nieuwe versie in de geschiedenis
    e = v.get(uid)
    v.update(uid, e.title, e.username, e.password, e.url, e.notes, e.fields,
             attachments=[NewAttachment(first.name, id=first.id)])
    assert v.history(uid) == []

    # één erbij, de oude blijft
    v.update(uid, e.title, e.username, e.password, e.url, e.notes, e.fields,
             attachments=[NewAttachment(first.name, id=first.id), NewAttachment("foto.jpg", data=b"jpg")])
    assert [a.name for a in v.get(uid).attachments] == ["offerte.pdf", "foto.jpg"]
    assert len(v.history(uid)) == 1

    # de eerste weg
    second = v.get(uid).attachments[1]
    v.update(uid, e.title, e.username, e.password, e.url, e.notes, e.fields,
             attachments=[NewAttachment(second.name, id=second.id)])
    again = Vault.open(path, composite_key(PW))
    item = again.get(uid)
    assert [a.name for a in item.attachments] == ["foto.jpg"]
    assert again.attachment(uid, item.attachments[0].id) == ("foto.jpg", b"jpg")
    assert len(again.history(uid)) == 2
