# -*- coding: utf-8 -*-
"""Tests voor de browserkoppeling: het KeePassXC-Browser-protocol, wat de extensie mag vragen,
en de verbinding tussen NVict_Pass_Browser.exe en het venster."""
from __future__ import annotations

import base64
import json
import os
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from nacl.public import Box, PrivateKey, PublicKey  # noqa: E402

from nvict_pass.browser import protocol  # noqa: E402
from nvict_pass.core.settings import Settings  # noqa: E402
from nvict_pass.core.vault import CustomField, Vault, composite_key  # noqa: E402

PW = "Kerst-Boom-Sluis-2026!"


@pytest.fixture(autouse=True)
def _isolated_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "roaming"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "local"))


class Extension:
    """Doet wat KeePassXC-Browser doet (zelfde versleuteling als background/client.js)."""

    def __init__(self, session: protocol.Session, backend):
        self.session = session
        self.backend = backend
        self.key = PrivateKey.generate()
        self.id_key = base64.b64encode(bytes(PrivateKey.generate().public_key)).decode()
        self.server_key = None

    @staticmethod
    def nonce() -> str:
        return base64.b64encode(os.urandom(24)).decode()

    def change_keys(self):
        nonce = self.nonce()
        reply = self.session.handle({"action": "change-public-keys", "nonce": nonce, "clientID": "x",
                                     "publicKey": base64.b64encode(bytes(self.key.public_key)).decode()}, self.backend)
        assert reply["success"] == "true" and reply["nonce"] == protocol.increment_nonce(nonce)
        self.server_key = PublicKey(base64.b64decode(reply["publicKey"]))

    def send(self, action: str, data: dict) -> dict:
        nonce = self.nonce()
        box = Box(self.key, self.server_key)
        message = box.encrypt(json.dumps(data).encode(), base64.b64decode(nonce)).ciphertext
        reply = self.session.handle({"action": action, "message": base64.b64encode(message).decode(), "nonce": nonce,
                                     "clientID": "x"}, self.backend)
        if "errorCode" in reply:
            return reply
        assert reply["nonce"] == protocol.increment_nonce(nonce)
        plain = json.loads(box.decrypt(base64.b64decode(reply["message"]), base64.b64decode(reply["nonce"])))
        assert plain["nonce"] == reply["nonce"] and plain["success"] == "true"
        return plain


def test_nonce_increment_matches_extension():
    raw = bytes([255, 255, 0] + [0] * 21)
    assert base64.b64decode(protocol.increment_nonce(base64.b64encode(raw).decode()))[:3] == bytes([0, 0, 1])


def test_handshake_and_encryption_roundtrip():
    seen = {}

    def backend(action, data, client_key, trigger):
        seen.update(action=action, data=data)
        return {"hash": "abc"}

    ext = Extension(protocol.Session(), backend)
    ext.change_keys()
    reply = ext.send("get-databasehash", {"action": "get-databasehash"})
    assert reply["hash"] == "abc" and reply["version"] == protocol.PROTOCOL_VERSION
    assert seen["action"] == "get-databasehash"


def test_backend_error_is_sent_unencrypted():
    def backend(*_):
        raise protocol.BackendError(protocol.ERR_DATABASE_NOT_OPENED, "Database not opened")

    ext = Extension(protocol.Session(), backend)
    ext.change_keys()
    reply = ext.send("get-databasehash", {})
    assert reply == {"action": "get-databasehash", "errorCode": "1", "error": "Database not opened"}


def test_garbage_message_cannot_be_decrypted():
    ext = Extension(protocol.Session(), lambda *_: {})
    ext.change_keys()
    reply = ext.session.handle({"action": "get-logins", "message": base64.b64encode(b"x" * 40).decode(),
                                "nonce": Extension.nonce()}, ext.backend)
    assert reply["errorCode"] == str(protocol.ERR_CANNOT_DECRYPT)


# ---------------------------------------------------------------- wat de extensie mag

class FakeWindow:
    def __init__(self, vault, settings, answer="Chrome"):
        self.vault = vault
        self.settings = settings
        self.answer = answer
        self.locked = False
        self.access_asked = []

    def bring_to_front(self):
        pass

    def browser_vault(self):   # zoals MainWindow: de database in beeld, anders de eerste ontgrendelde
        found = self.unlocked_vaults()
        return found[0] if found else None

    def unlocked_vaults(self):
        return [v for v in [self.vault] + self.others if v is not None and not v.locked]

    others: list = []

    def ask_browser_association(self, _name):
        return self.answer

    def ask_browser_update(self, _title, _username):
        return self.update_answer

    update_answer = True

    def ask_browser_access(self, site, items):
        self.access_asked.append((site, [title for _uid, title, _user in items]))
        if self.access_answer is None:
            return None
        return [uid for uid, _title, _user in items], self.access_answer

    access_answer = True       # True = toestaan en onthouden, False = één keer, None = weigeren

    def run_for_browser(self, fn, *args, on_done=None, on_error=None):
        try:
            result = fn(*args)
        except Exception as exc:  # pragma: no cover
            on_error(exc)
            return
        on_done(result)

    def after_browser_save(self):
        pass

    def lock(self):
        self.locked = True


@pytest.fixture()
def bridge_setup(tmp_path):
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    from nvict_pass.browser.server import BrowserBridge

    path = tmp_path / "Wachtwoorden.kdbx"
    vault = Vault.create(path, composite_key(PW), "Test")
    werk = vault.add_group(None, "Werk")
    vault.add("Bank", "piet", "geheim1", "https://www.mijnbank.nl/login")
    vault.add("Portaal", "jan@nvict.nl", "geheim2", "portaal.example.com", group=werk,
              fields=[CustomField("PIN", "1234", True)])
    vault.add("App", "x", "y", "androidapp://com.voorbeeld")
    window = FakeWindow(vault, Settings())
    bridge = BrowserBridge.__new__(BrowserBridge)  # zonder QObject-ouder/server: alleen de logica
    bridge.window = window
    yield app, window, bridge


def _call(bridge, action, data, client_key="ck"):
    out = {}

    def reply(kind, *args):
        out["kind"], out["args"] = kind, args

    try:
        bridge.handle(action, data, client_key, False, reply)
    except protocol.BackendError as exc:
        return "error", exc.code
    return out["kind"], out["args"][0]


def test_associate_then_get_logins(bridge_setup):
    _app, window, bridge = bridge_setup
    kind, result = _call(bridge, "associate", {"key": "ck", "idKey": "ID1"})
    assert kind == "ok" and result["id"] == "Chrome"
    assert _call(bridge, "test-associate", {"id": "Chrome", "key": "ID1"})[0] == "ok"
    assert _call(bridge, "test-associate", {"id": "Chrome", "key": "fout"}) == ("error", protocol.ERR_ASSOCIATION_FAILED)

    keys = [{"id": "Chrome", "key": "ID1"}]
    kind, result = _call(bridge, "get-logins", {"url": "https://login.mijnbank.nl/sso", "keys": keys})
    assert kind == "ok" and [e["login"] for e in result["entries"]] == ["piet"]
    kind, result = _call(bridge, "get-logins", {"url": "https://portaal.example.com/", "keys": keys})
    assert result["entries"][0]["group"] == "Werk" and len(result["entries"][0]["uuid"]) == 32
    assert _call(bridge, "get-logins", {"url": "https://ander.nl", "keys": keys}) == ("error", protocol.ERR_NO_LOGINS)
    # Zonder geldige koppeling niets
    assert _call(bridge, "get-logins", {"url": "https://mijnbank.nl", "keys": [{"id": "x", "key": "y"}]})[0] == "error"


def test_associate_needs_matching_client_key_and_confirmation(bridge_setup):
    _app, window, bridge = bridge_setup
    assert _call(bridge, "associate", {"key": "ander", "idKey": "ID"}) == ("error", protocol.ERR_ASSOCIATION_FAILED)
    window.answer = None
    assert _call(bridge, "associate", {"key": "ck", "idKey": "ID"}) == ("error", protocol.ERR_ACTION_DENIED)


def test_set_login_creates_and_updates(bridge_setup, tmp_path):
    _app, window, bridge = bridge_setup
    _call(bridge, "associate", {"key": "ck", "idKey": "ID1"})
    kind, _ = _call(bridge, "set-login", {"id": "Chrome", "login": "jan", "password": "nieuw!",
                                          "url": "https://shop.voorbeeld.nl/account/login?x=1"})
    assert kind == "ok"
    reopened = Vault.open(tmp_path / "Wachtwoorden.kdbx", composite_key(PW))
    shop = next(e for e in reopened.entries() if e.username == "jan")
    assert shop.title == "Voorbeeld" and shop.url == "https://shop.voorbeeld.nl" and shop.password == "nieuw!"
    # Bijwerken via de uuid zoals de extensie die kreeg
    kind, _ = _call(bridge, "set-login", {"id": "Chrome", "login": "jan", "password": "nog-nieuwer",
                                          "url": "https://shop.voorbeeld.nl", "uuid": shop.uuid.replace("-", "")})
    assert kind == "ok"
    assert Vault.open(tmp_path / "Wachtwoorden.kdbx", composite_key(PW)).get(shop.uuid).password == "nog-nieuwer"
    # Zonder bevestiging in NVict Pass wordt een bestaand wachtwoord niet vervangen
    window.update_answer = False
    kind, code = _call(bridge, "set-login", {"id": "Chrome", "login": "jan", "password": "gekaapt",
                                             "url": "https://shop.voorbeeld.nl", "uuid": shop.uuid.replace("-", "")})[:2]
    assert kind == "error"
    assert Vault.open(tmp_path / "Wachtwoorden.kdbx", composite_key(PW)).get(shop.uuid).password == "nog-nieuwer"


def test_groups_and_create_group(bridge_setup):
    _app, _window, bridge = bridge_setup
    kind, result = _call(bridge, "get-database-groups", {})
    root = result["groups"]["groups"][0]
    assert [c["name"] for c in root["children"]] == ["Werk"]
    kind, result = _call(bridge, "create-new-group", {"groupName": "Werk/Klanten"})
    assert kind == "ok" and result["name"] == "Klanten"
    names = [g.path for g in bridge.window.vault.groups()]
    assert "Werk / Klanten" in names


def test_locked_database_reports_not_opened(bridge_setup):
    _app, window, bridge = bridge_setup
    window.vault = None
    assert _call(bridge, "get-databasehash", {}) == ("error", protocol.ERR_DATABASE_NOT_OPENED)


def test_host_reaches_window_over_local_connection(bridge_setup):
    """NVict_Pass_Browser.exe -> lokale verbinding -> venster, zoals in het echt."""
    app, window, bridge = bridge_setup
    from nvict_pass.browser.server import BrowserServer

    server = BrowserServer(bridge.handle)
    assert server.start()
    result = {}

    def worker():
        try:
            result["ok"] = protocol.ask_window("get-databasehash", {}, "ck", False)
        except Exception as exc:  # pragma: no cover
            result["error"] = exc

    thread = threading.Thread(target=worker)
    thread.start()
    from PySide6.QtCore import QEventLoop, QTimer
    for _ in range(100):
        if not thread.is_alive():
            break
        loop = QEventLoop()
        QTimer.singleShot(30, loop.quit)
        loop.exec()
    thread.join(2)
    server.stop()
    assert "hash" in result.get("ok", {}), result


def test_association_lives_in_the_database(bridge_setup, tmp_path):
    _app, window, bridge = bridge_setup
    _call(bridge, "associate", {"key": "ck", "idKey": "ID1"})
    assert window.settings.browser_keys == {}
    reopened = Vault.open(tmp_path / "Wachtwoorden.kdbx", composite_key(PW))
    assert reopened.browser_keys() == {"Chrome": "ID1"}
    # Een koppeling uit een eerdere versie (instellingenbestand) verhuist naar de database
    from nvict_pass.browser.server import database_hash
    window.settings.browser_keys = {database_hash(window.vault.root_uuid): {"Edge": "ID2"}}
    assert _call(bridge, "test-associate", {"id": "Edge", "key": "ID2"})[0] == "ok"
    assert window.settings.browser_keys == {}
    assert window.vault.browser_keys() == {"Chrome": "ID1", "Edge": "ID2"}
    window.vault.set_browser_key("Edge", None)
    assert _call(bridge, "test-associate", {"id": "Edge", "key": "ID2"})[0] == "error"


def test_logins_need_permission_per_site(bridge_setup, tmp_path):
    _app, window, bridge = bridge_setup
    _call(bridge, "associate", {"key": "ck", "idKey": "ID1"})
    keys = [{"id": "Chrome", "key": "ID1"}]
    ask = {"url": "https://login.mijnbank.nl/sso", "keys": keys}
    # Geweigerd: niets naar de browser, en niet opnieuw vragen zolang de database open is
    window.access_answer = None
    assert _call(bridge, "get-logins", ask) == ("error", protocol.ERR_NO_LOGINS)
    assert _call(bridge, "get-logins", ask) == ("error", protocol.ERR_NO_LOGINS)
    assert window.access_asked == [("login.mijnbank.nl", ["Bank"])]
    # Een andere site van hetzelfde item wordt apart gevraagd; "één keer" wordt niet opgeslagen
    window.access_answer = False
    once = {"url": "https://mijnbank.nl/", "keys": keys}
    assert _call(bridge, "get-logins", once)[0] == "ok"
    assert _call(bridge, "get-logins", once)[0] == "ok"
    assert len(window.access_asked) == 2
    bank = next(e for e in window.vault.entries() if e.title == "Bank")
    assert window.vault.browser_sites(bank.uuid) == set()
    # Toestaan en onthouden: staat in de database en wordt na opnieuw openen niet meer gevraagd
    window.access_answer = True
    kind, result = _call(bridge, "get-logins", {"url": "https://portaal.example.com/", "keys": keys})
    assert kind == "ok" and result["count"] == "1"
    reopened = Vault.open(tmp_path / "Wachtwoorden.kdbx", composite_key(PW))
    portal = next(e for e in reopened.entries() if e.title == "Portaal")
    assert reopened.browser_sites(portal.uuid) == {"portaal.example.com"}
    window.vault = reopened
    asked = len(window.access_asked)
    assert _call(bridge, "get-logins", {"url": "https://portaal.example.com/", "keys": keys})[0] == "ok"
    assert len(window.access_asked) == asked


def test_logins_from_all_connected_databases(bridge_setup, tmp_path):
    """Twee databases open (tabbladen): invullen uit beide, maar alleen uit een database die met deze browser
    gekoppeld is; een vergrendelde database doet niet mee."""
    _app, window, bridge = bridge_setup
    window.access_answer = False
    key = {"id": "Chrome", "key": "ID1"}
    window.vault.set_browser_key("Chrome", "ID1")
    other = Vault.create(tmp_path / "Prive.kdbx", composite_key(PW), "Prive")
    other.add("Bank prive", "kees", "geheim3", "https://mijnbank.nl")
    window.others = [other]
    data = {"url": "https://mijnbank.nl", "keys": [key]}
    kind, result = _call(bridge, "get-logins", data)
    assert kind == "ok" and [e["name"] for e in result["entries"]] == ["Bank"]   # Prive is niet gekoppeld

    other.set_browser_key("Chrome", "ID1")
    kind, result = _call(bridge, "get-logins", data)
    assert kind == "ok" and sorted(e["name"] for e in result["entries"]) == ["Bank", "Bank prive"]
    assert sorted(e["group"] for e in result["entries"]) == ["Prive / ", "Test / "]

    other.lock()
    kind, result = _call(bridge, "get-logins", data)
    assert [e["name"] for e in result["entries"]] == ["Bank"]

    # de database in beeld vergrendeld: de andere ontgrendelde database neemt het over
    third = Vault.create(tmp_path / "Derde.kdbx", composite_key(PW), "Derde")
    third.add("Bank 3", "x", "y", "mijnbank.nl")
    third.set_browser_key("Chrome", "ID1")
    window.others = [third]
    window.vault.lock()
    kind, result = _call(bridge, "get-logins", data)
    assert kind == "ok", result
    assert [e["name"] for e in result["entries"]] == ["Bank 3"]
    window.others = []
