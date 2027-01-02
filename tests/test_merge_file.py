# -*- coding: utf-8 -*-
"""Samenvoegen met een ander databasebestand en het herkennen van conflictkopieën."""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nvict_pass.core import conflicts, vault as vaultmod  # noqa: E402
from nvict_pass.core.vault import Vault, VaultError, WrongKeyError, composite_key  # noqa: E402

PW = "Test-Wachtwoord-2026!"
COPY = "KP_SM-X000_Jan-02-1136-2027_1.kdbx"


@pytest.fixture(autouse=True)
def _own_folders(tmp_path, monkeypatch):
    monkeypatch.setattr(vaultmod, "backups_dir", lambda: tmp_path / "backups")


def _pair(tmp_path):
    """Een database en een kopie die los van elkaar gewijzigd zijn (zoals na een fout in de sync)."""
    pc = Vault.create(tmp_path / "KP.kdbx", composite_key(PW), "KP")
    bank = pc.add("Bank", "jan", "oud", "")
    pc.add("Oud item", "", "", "")
    copy = tmp_path / COPY
    shutil.copy(pc.path, copy)
    time.sleep(1.1)  # KDBX-tijden zijn in hele seconden
    phone = Vault.open(copy, composite_key(PW))
    group = phone.add_group(None, "Werk")
    phone.add("Van telefoon", "", "", "", group=group, attachments=[vaultmod.NewAttachment("a.txt", data=b"bijlage")])
    phone.update(bank, "Bank", "jan", "nieuw", "")
    phone.delete(next(e.uuid for e in phone.entries() if e.title == "Oud item"))
    pc.add("Van pc", "", "", "")
    return pc, copy, bank


def test_preview_changes_nothing_then_merge(tmp_path):
    pc, copy, bank = _pair(tmp_path)
    before, before_copy = pc.path.read_bytes(), copy.read_bytes()
    preview = pc.preview_merge(copy)
    assert (preview.added, preview.changed, preview.removed, preview.groups) == (
        ["Van telefoon"], ["Bank"], ["Oud item"], ["Werk"])
    assert preview.same_database and not preview.empty
    assert pc.path.read_bytes() == before
    assert sorted(e.title for e in pc.entries()) == ["Bank", "Oud item", "Van pc"]

    pc.merge_file(preview)
    for vault in (pc, Vault.open(pc.path, composite_key(PW))):
        assert sorted(e.title for e in vault.entries()) == ["Bank", "Van pc", "Van telefoon"]
        assert vault.get(bank).password == "nieuw"
        assert "oud" in [h.password for h in vault.history(bank)]
        entry = next(e for e in vault.entries() if e.title == "Van telefoon")
        assert entry.group_path == "Werk"
        assert vault.attachment(entry.uuid, entry.attachments[0].id) == ("a.txt", b"bijlage")
    assert copy.read_bytes() == before_copy and preview.unchanged()
    assert any(f.read_bytes() == before for f in (tmp_path / "backups").rglob("*.kdbx"))
    assert not pc.has_changed_on_disk()
    assert pc.preview_merge(copy).empty          # nog een keer: niets nieuws


def test_other_password_and_other_database(tmp_path):
    pc, _copy, _bank = _pair(tmp_path)
    other = Vault.create(tmp_path / "anders.kdbx", composite_key("Ander-Wachtwoord-2027!", b"sleutel" * 10), "Anders")
    other.add("Los item", "", "", "")
    with pytest.raises(WrongKeyError):
        pc.preview_merge(other.path)
    preview = pc.preview_merge(other.path, composite_key("Ander-Wachtwoord-2027!", b"sleutel" * 10))
    assert preview.added == ["Los item"] and not preview.removed and not preview.same_database
    pc.merge_file(preview)
    # het eigen hoofdwachtwoord blijft
    assert "Los item" in [e.title for e in Vault.open(pc.path, composite_key(PW)).entries()]


def test_change_by_other_device_between_preview_and_merge_is_kept(tmp_path):
    pc, copy, _bank = _pair(tmp_path)
    preview = pc.preview_merge(copy)
    Vault.open(pc.path, composite_key(PW)).add("Tussendoor", "", "", "")
    pc.merge_file(preview)
    assert {"Tussendoor", "Van telefoon", "Van pc"} <= {e.title for e in pc.entries()}


def test_failed_save_leaves_everything_as_it_was(tmp_path, monkeypatch):
    pc, copy, _bank = _pair(tmp_path)
    before = pc.path.read_bytes()
    preview = pc.preview_merge(copy)

    def fail(_path, _data):
        raise VaultError("in gebruik")
    monkeypatch.setattr(vaultmod, "_atomic_write", fail)
    with pytest.raises(VaultError):
        pc.merge_file(preview)
    assert pc.path.read_bytes() == before
    assert sorted(e.title for e in pc.entries()) == ["Bank", "Oud item", "Van pc"]


def test_copy_names():
    yes = [COPY, "KP_PC-KANTOOR_Dec-31-2359-2026_Conflict.kdbx", "kp_Mijn PC_Jan-02-1136-2027.KDBX",
           "KP (conflicted copy 2027-01-02 113600).kdbx", "KP (Conflicterende kopie van jan 2027-01-02).kdbx",
           "KP.sync-conflict-20270102-113600-ABCDEFG.kdbx", "KP-MIJNPC.kdbx", "KP-MIJNPC-2.kdbx"]
    no = ["KP.kdbx", "KP (1).kdbx", "KP oud.kdbx", "KP_werk.kdbx", "KP auto 2027-01-02.kdbx", "KP-ANDERS.kdbx",
          "Ander_SM-X000_Jan-02-1136-2027_1.kdbx", COPY + ".tmp"]
    assert [n for n in yes if not conflicts.is_copy_name("KP.kdbx", n, "MIJNPC")] == []
    assert [n for n in no if conflicts.is_copy_name("KP.kdbx", n, "MIJNPC")] == []


def test_window_offers_merge_and_trash(tmp_path, monkeypatch):
    """De melding boven de lijst, het overzicht, samenvoegen en daarna het weggooien van de kopie."""
    from PySide6.QtCore import QEventLoop, QThreadPool, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from nvict_pass.core.settings import Settings
    from nvict_pass.ui import dialogs, main_window
    monkeypatch.setattr(Settings, "save", lambda self: None)
    monkeypatch.setattr(main_window.hello, "is_available", lambda: False)
    _pc, copy, _bank = _pair(tmp_path)
    window = main_window.MainWindow(Settings(check_updates=False, close_to_tray=False), str(tmp_path / "KP.kdbx"))

    def wait(until):
        loop = QEventLoop()
        timer = QTimer()
        timer.timeout.connect(lambda: loop.quit() if until() else None)
        timer.start(20)
        QTimer.singleShot(20000, loop.quit)
        loop.exec()
        timer.stop()
        assert until()

    shown, trashed = [], []
    monkeypatch.setattr(dialogs.MergeDialog, "exec", lambda self: shown.append(self.tree.topLevelItemCount()) or 1)
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))

    class Trash:
        def __init__(self, path):
            self.path = Path(path)

        def moveToTrash(self):  # noqa: N802 (Qt-naam)
            trashed.append(self.path)
            self.path.unlink()
            return True
    monkeypatch.setattr(main_window, "QFile", Trash)
    try:
        window._unlock_with_password(PW, "", False)
        wait(lambda: window.vault is not None and not window._busy)
        notice = window.vault_page.copy_notice
        assert not notice.isHidden() and COPY in notice.text()
        notice.linkActivated.emit("hide_copies")
        assert notice.isHidden()
        window.tab.ignored_copies.clear()
        window._show_copies()
        notice.linkActivated.emit("merge_copy")
        wait(lambda: bool(trashed) and not window._busy)
        assert shown == [4] and trashed == [copy]
        assert notice.isHidden()
        assert sorted(e.title for e in window.vault.entries()) == ["Bank", "Van pc", "Van telefoon"]
    finally:
        QThreadPool.globalInstance().waitForDone(5000)
        window._quitting = True
        monkeypatch.setattr(QApplication, "quit", staticmethod(lambda: None))
        window.close()
