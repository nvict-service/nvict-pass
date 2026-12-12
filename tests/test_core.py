# -*- coding: utf-8 -*-
"""Tests voor de kern: database, sleutelbestand, generator en samenvoegen."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pykeepass import PyKeePass  # noqa: E402
from pykeepass.kdbx_parsing.kdbx4 import kdf_uuids  # noqa: E402

from nvict_pass.core import generator, keyfile, strength  # noqa: E402
from nvict_pass.core.vault import (  # noqa: E402
    CustomField, MasterKeyChangedElsewhere, NotADatabaseError, Vault, WrongKeyError, composite_key,
)

PW = "Kerst-Boom-Sluis-2026!"


@pytest.fixture(autouse=True)
def _isolated_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "roaming"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "local"))


def _new(tmp_path, keyfile_bytes=None, name="Test"):
    path = tmp_path / "cloud" / "Wachtwoorden.kdbx"
    return Vault.create(path, composite_key(PW, keyfile_bytes), name), path


# ---------------------------------------------------------------- database

def test_create_and_reopen(tmp_path):
    vault, path = _new(tmp_path)
    uid = vault.add("Bank", "neil", "geheim123", "https://bank.example")
    reopened = Vault.open(path, composite_key(PW))
    [entry] = reopened.entries()
    assert entry.uuid == uid
    assert (entry.title, entry.username, entry.password, entry.url) == (
        "Bank", "neil", "geheim123", "https://bank.example")
    assert reopened.name == "Test"


def test_new_database_uses_argon2id_and_opens_in_plain_pykeepass(tmp_path):
    vault, path = _new(tmp_path)
    vault.add("Mail", "a@b.nl", "x", "")
    # Een gewone KeePass-lezer moet het bestand met alleen het wachtwoord kunnen openen.
    kp = PyKeePass(str(path), password=PW)
    params = kp.kdbx.header.value.dynamic_header.kdf_parameters.data.dict
    assert params["$UUID"].value == kdf_uuids["argon2id"]
    assert params["M"].value == 64 * 1024 * 1024
    assert kp.version == (4, 0)
    assert [e.title for e in kp.entries] == ["Mail"]


def test_wrong_password(tmp_path):
    _, path = _new(tmp_path)
    with pytest.raises(WrongKeyError):
        Vault.open(path, composite_key("fout"))


def test_not_a_database(tmp_path):
    path = tmp_path / "x.kdbx"
    path.write_bytes(b"dit is geen database")
    with pytest.raises(NotADatabaseError):
        Vault.open(path, composite_key(PW))


def test_keyfile_required(tmp_path):
    key = keyfile.generate_key()
    xml = keyfile.keyfile_xml(key)
    vault, path = _new(tmp_path, xml)
    vault.add("A", "b", "c", "")
    with pytest.raises(WrongKeyError):
        Vault.open(path, composite_key(PW))
    assert len(Vault.open(path, composite_key(PW, xml)).entries()) == 1
    # Standaard KeePass-lezer met hetzelfde sleutelbestand
    keyfile_path = tmp_path / "sleutel.keyx"
    keyfile_path.write_bytes(xml)
    assert len(PyKeePass(str(path), password=PW, keyfile=str(keyfile_path)).entries) == 1


def test_update_keeps_history_and_delete(tmp_path):
    vault, path = _new(tmp_path)
    uid = vault.add("Site", "u", "oud", "")
    vault.update(uid, "Site", "u", "nieuw", "")
    kp = PyKeePass(str(path), password=PW)
    entry = kp.entries[0]
    assert entry.password == "nieuw"
    assert [h.password for h in entry.history] == ["oud"]
    vault.delete(uid)
    assert Vault.open(path, composite_key(PW)).entries() == []


def test_backups_are_kept(tmp_path):
    vault, path = _new(tmp_path)
    for i in range(8):
        vault.add(f"Item {i}", "", "", "")
    backup_root = tmp_path / "local" / "NVict Pass" / "Back-ups"
    files = list(backup_root.rglob("*.kdbx"))
    assert 1 <= len(files) <= 5


def test_change_master_key(tmp_path):
    vault, path = _new(tmp_path)
    vault.add("A", "", "", "")
    vault.change_master_key(composite_key("Nieuw-Wachtwoord-2027!"))
    with pytest.raises(WrongKeyError):
        Vault.open(path, composite_key(PW))
    assert len(Vault.open(path, composite_key("Nieuw-Wachtwoord-2027!")).entries()) == 1


# ---------------------------------------------------------------- samenvoegen

def test_two_devices_merge_additions(tmp_path):
    pc, path = _new(tmp_path)
    pc.add("Bestaand", "", "", "")
    phone = Vault.open(path, composite_key(PW))
    pc.add("Van pc", "", "", "")
    phone.add("Van telefoon", "", "", "")  # slaat op en voegt de pc-wijziging samen
    titles = sorted(e.title for e in Vault.open(path, composite_key(PW)).entries())
    assert titles == ["Bestaand", "Van pc", "Van telefoon"]
    # pc haalt de telefoonwijziging op
    pc.refresh()
    assert sorted(e.title for e in pc.entries()) == titles


def test_merge_newest_edit_wins_and_history(tmp_path):
    pc, path = _new(tmp_path)
    uid = pc.add("Site", "u", "v1", "")
    phone = Vault.open(path, composite_key(PW))
    pc.update(uid, "Site", "u", "pc-versie", "")
    import time
    time.sleep(1.1)  # KDBX-tijden zijn in hele seconden
    phone.update(uid, "Site", "u", "telefoon-versie", "")
    final = Vault.open(path, composite_key(PW))
    assert final.get(uid).password == "telefoon-versie"
    kp = PyKeePass(str(path), password=PW)
    history = [h.password for h in kp.entries[0].history]
    assert "pc-versie" in history


def test_merge_deletion_travels(tmp_path):
    pc, path = _new(tmp_path)
    keep = pc.add("Blijft", "", "", "")
    gone = pc.add("Weg", "", "", "")
    phone = Vault.open(path, composite_key(PW))
    import time
    time.sleep(1.1)  # KDBX-tijden zijn in hele seconden: de verplaatsing naar de prullenbak moet nieuwer zijn
    pc.delete(gone)
    phone.update(keep, "Blijft", "", "nieuw", "")
    final = Vault.open(path, composite_key(PW))
    assert [e.title for e in final.entries()] == ["Blijft"]
    pc.refresh()
    assert [e.title for e in pc.entries()] == ["Blijft"]


def test_master_key_changed_elsewhere_is_not_overwritten(tmp_path):
    pc, path = _new(tmp_path)
    pc.add("A", "", "", "")
    phone = Vault.open(path, composite_key(PW))
    pc.change_master_key(composite_key("Ander-Wachtwoord-2027!"))
    with pytest.raises(MasterKeyChangedElsewhere):
        phone.add("B", "", "", "")
    assert len(Vault.open(path, composite_key("Ander-Wachtwoord-2027!")).entries()) == 1


def test_merge_with_keepassxc_style_groups(tmp_path):
    """Een item in een submap (gemaakt door een ander programma) blijft behouden."""
    pc, path = _new(tmp_path)
    kp = PyKeePass(str(path), password=PW)
    group = kp.add_group(kp.root_group, "Werk")
    kp.add_entry(group, "Intranet", "neil", "pw")
    kp.save()
    pc.add("Thuis", "", "", "")  # pc wist nog niet van de submap: samenvoegen
    final = PyKeePass(str(path), password=PW)
    assert sorted(e.title for e in final.entries) == ["Intranet", "Thuis"]
    assert final.find_entries(title="Intranet", first=True).group.name == "Werk"


def test_groups_fields_and_attachments(tmp_path):
    pc, path = _new(tmp_path)
    werk = pc.add_group(None, "Werk")
    klanten = pc.add_group(werk, "Klanten")
    uid = pc.add("Portaal", "neil", "pw", "https://portaal.example", notes="regel 1",
                 fields=[CustomField("Klantnummer", "123"), CustomField("PIN", "0000", True)], group=klanten)
    pc.add_attachment(uid, "contract.pdf", b"%PDF-test")
    again = Vault.open(path, composite_key(PW))
    item = again.get(uid)
    assert item.group_path == "Werk / Klanten"
    assert [(f.name, f.value, f.protected) for f in item.fields] == [("Klantnummer", "123", False), ("PIN", "0000", True)]
    assert item.notes == "regel 1"
    assert [a.name for a in item.attachments] == ["contract.pdf"]
    assert again.attachment(uid, item.attachments[0].id) == ("contract.pdf", b"%PDF-test")
    paths = [g.path for g in again.groups()]
    assert paths == ["", "Werk", "Werk / Klanten"]
    # Velden wijzigen en verplaatsen naar Werk
    again.update(uid, "Portaal", "neil", "pw", "https://portaal.example", "regel 1",
                 [CustomField("Klantnummer", "456")], group=werk)
    final = Vault.open(path, composite_key(PW)).get(uid)
    assert final.group_path == "Werk"
    assert [(f.name, f.value) for f in final.fields] == [("Klantnummer", "456")]
    assert [a.name for a in final.attachments] == ["contract.pdf"]


def test_recycle_bin_delete_restore_purge(tmp_path):
    pc, path = _new(tmp_path)
    werk = pc.add_group(None, "Werk")
    bank = pc.add("Bank", "neil", "pw", "", group=werk)
    sub = pc.add_group(werk, "Klanten")
    pc.add("Klant A", "", "", "", group=sub)
    pc.delete(bank)
    assert [t.title for t in pc.trash()] == ["Bank"]
    assert all(e.title != "Bank" for e in pc.entries())
    pc.delete_group(sub)
    assert [(t.title, t.is_group) for t in pc.trash()] == [("Klanten", True), ("Bank", False)]
    # Andere apparaten (en KeePass) zien dezelfde prullenbak
    plain = PyKeePass(str(path), password=PW)
    assert plain.recyclebin_group is not None and plain.recyclebin_group.name == "Prullenbak"
    again = Vault.open(path, composite_key(PW))
    again.restore(bank)
    assert again.get(bank).group_path == "Werk"
    again.restore(sub)
    assert "Werk / Klanten" in [g.path for g in again.groups()]
    again.delete(bank)
    again.delete(bank)  # al in de prullenbak: definitief
    assert again.trash() == []
    again.delete_group(sub)
    again.empty_trash()
    final = Vault.open(path, composite_key(PW))
    assert final.trash() == [] and [g.path for g in final.groups()] == ["", "Werk"]


def test_trash_travels_to_other_device(tmp_path):
    pc, path = _new(tmp_path)
    werk = pc.add_group(None, "Werk")
    pc.add("Intranet", "", "", "", group=werk)
    phone = Vault.open(path, composite_key(PW))
    pc.delete_group(werk)
    phone.add("Van telefoon", "", "", "")  # samenvoegen met de verwijdering op de pc
    final = Vault.open(path, composite_key(PW))
    assert [t.title for t in final.trash()] == ["Werk"]
    assert [e.title for e in final.entries()] == ["Van telefoon"]


def test_move_to_group_travels_to_other_device(tmp_path):
    pc, path = _new(tmp_path)
    uid = pc.add("Bank", "", "", "")
    phone = Vault.open(path, composite_key(PW))
    werk = pc.add_group(None, "Werk")
    pc.update(uid, "Bank", "", "", "", group=werk)
    phone.add("Van telefoon", "", "", "")  # samenvoegen met de verplaatsing van de pc
    final = Vault.open(path, composite_key(PW))
    assert final.get(uid).group_path == "Werk"


def test_opens_keepass_database_with_nested_groups(tmp_path):
    """Een database uit KeePass met mappen, extra velden en een bijlage."""
    pc, path = _new(tmp_path)
    kp = PyKeePass(str(path), password=PW)
    a = kp.add_group(kp.root_group, "Privé")
    b = kp.add_group(a, "Bank")
    e = kp.add_entry(b, "ING", "neil", "pw")
    e.set_custom_property("Rekening", "NL00TEST0123456789")
    e.set_custom_property("Pincode", "1234", protect=True)
    bid = kp.add_binary(b"hallo", compressed=True)
    e.add_attachment(bid, "notitie.txt")
    kp.save()
    item = Vault.open(path, composite_key(PW)).entries()[0]
    assert item.group_path == "Privé / Bank"
    assert {f.name: f.protected for f in item.fields} == {"Pincode": True, "Rekening": False}
    assert item.attachments[0].name == "notitie.txt" and item.attachments[0].size == 5


# ---------------------------------------------------------------- sleutelbestand

def test_keyfile_recovery_roundtrip():
    key = keyfile.generate_key()
    xml = keyfile.keyfile_xml(key)
    assert keyfile.key_from_keyfile_xml(xml) == key
    code = " ".join(keyfile.recovery_groups(key))
    assert len(keyfile.recovery_groups(key)) == 16
    restored = keyfile.key_from_recovery_code(code.lower(), keyfile.checksum(key))
    assert restored == key
    assert composite_key(PW, keyfile.keyfile_xml(restored)) == composite_key(PW, xml)


def test_keyfile_recovery_detects_typo():
    key = keyfile.generate_key()
    code = "".join(keyfile.recovery_groups(key))
    wrong = ("1" if code[0] != "1" else "2") + code[1:]
    with pytest.raises(keyfile.KeyfileError):
        keyfile.key_from_recovery_code(wrong, keyfile.checksum(key))


# ---------------------------------------------------------------- generator

def test_generator_contains_all_classes():
    for _ in range(50):
        pw = generator.generate(generator.GeneratorOptions(length=12))
        assert len(pw) == 12
        assert any(c.islower() for c in pw)
        assert any(c.isupper() for c in pw)
        assert any(c.isdigit() for c in pw)
        assert any(c in generator.SYMBOLS for c in pw)
        assert not set(pw) & generator.AMBIGUOUS


def test_generator_is_strong():
    assert strength.evaluate(generator.generate()).score >= 3
    assert strength.evaluate("welkom123").score < strength.MASTER_MIN_SCORE


def test_icons_standard_and_custom(tmp_path):
    import base64 as b64
    import uuid as u
    from lxml import etree
    v, _path = _new(tmp_path)
    uid = v.add("Bank", "neil", "pw", "https://bank.nl", icon=37)
    assert v.get(uid).icon == 37 and v.get(uid).custom_icon == ""
    # eigen pictogram zoals KeePass het opslaat
    png = b"\x89PNG\r\n\x1a\nnep"
    icon_id = b64.b64encode(u.uuid4().bytes).decode()
    meta = v._kp.tree.getroot().find("Meta")
    icons = meta.find("CustomIcons")
    if icons is None:
        icons = etree.SubElement(meta, "CustomIcons")
    el = etree.SubElement(icons, "Icon")
    etree.SubElement(el, "UUID").text = icon_id
    etree.SubElement(el, "Data").text = b64.b64encode(png).decode()
    etree.SubElement(v._kp.find_entries(uuid=u.UUID(uid), first=True)._element, "CustomIconUUID").text = icon_id
    v.save()
    got = v.get(uid)
    assert got.custom_icon == icon_id and v.custom_icon(icon_id) == png
    # ander standaardpictogram kiezen haalt het eigen pictogram weg en komt in de geschiedenis
    v.update(uid, got.title, got.username, got.password, got.url, icon=19)
    got = v.get(uid)
    assert got.icon == 19 and got.custom_icon == ""
    assert v.groups()[0].icon == 48
