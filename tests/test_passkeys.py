# -*- coding: utf-8 -*-
"""Passkeys: maken, opslaan zoals KeePassXC, aanmelden met een geldige handtekening, en de browserkoppeling."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from Cryptodome.Hash import SHA256  # noqa: E402
from Cryptodome.PublicKey import ECC  # noqa: E402
from Cryptodome.Signature import DSS  # noqa: E402

from nvict_pass.core import passkeys  # noqa: E402
from nvict_pass.core.settings import Settings  # noqa: E402
from nvict_pass.core.vault import Vault, composite_key  # noqa: E402

PW = "Kerst-Boom-Sluis-2026!"
ORIGIN = "https://login.voorbeeld.nl"


@pytest.fixture(autouse=True)
def _isolated_appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))


def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def creation_options(rp_id="voorbeeld.nl", algs=(-7, -257), exclude=()):
    return {"rp": {"id": rp_id, "name": "Voorbeeld"}, "user": {"id": b64u(b"user-123"), "name": "jan@voorbeeld.nl",
            "displayName": "Neil"}, "challenge": b64u(os.urandom(32)),
            "pubKeyCredParams": [{"type": "public-key", "alg": a} for a in algs],
            "excludeCredentials": [{"type": "public-key", "id": i} for i in exclude],
            "authenticatorSelection": {"residentKey": "required", "userVerification": "preferred"},
            "extensions": {"credProps": True}}


def _cbor_cose_es256(auth_data: bytes):
    """Leest de publieke sleutel (x, y) uit de attested credential data, onafhankelijk van onze encoder."""
    cred_len = int.from_bytes(auth_data[53:55], "big")
    cose = auth_data[55 + cred_len:]
    assert cose[0] == 0xA5  # map met 5 sleutels
    x = cose[cose.index(bytes([0x21, 0x58, 0x20])) + 3:][:32]
    y = cose[cose.index(bytes([0x22, 0x58, 0x20])) + 3:][:32]
    return auth_data[55:55 + cred_len], x, y


def test_register_and_assert_signature_is_valid():
    options = creation_options()
    reg = passkeys.register(options, ORIGIN)
    auth = passkeys.b64url_decode(reg.response["response"]["authenticatorData"])
    assert auth[:32] == hashlib.sha256(b"voorbeeld.nl").digest()
    assert auth[32] & 0x45 == 0x45                          # UP, UV, AT
    credential, x, y = _cbor_cose_es256(auth)
    assert b64u(credential) == reg.credential_id == reg.response["id"]
    client = json.loads(passkeys.b64url_decode(reg.response["response"]["clientDataJSON"]))
    assert client == {"type": "webauthn.create", "challenge": options["challenge"], "origin": ORIGIN, "crossOrigin": False}
    assert reg.private_pem.startswith("-----BEGIN PRIVATE KEY-----")
    assert reg.response["clientExtensionResults"] == {"credProps": {"rk": True}}

    stored = passkeys.from_fields("u", "Voorbeeld", reg.fields())
    request = {"challenge": b64u(os.urandom(32)), "rpId": "voorbeeld.nl", "allowCredentials": []}
    rp_id, found = passkeys.matching(request, ORIGIN, [stored])
    assert rp_id == "voorbeeld.nl" and found == [stored]
    answer = passkeys.assertion(request, ORIGIN, rp_id, stored)
    auth_data = passkeys.b64url_decode(answer["response"]["authenticatorData"])
    client_json = passkeys.b64url_decode(answer["response"]["clientDataJSON"])
    signature = passkeys.b64url_decode(answer["response"]["signature"])
    public = ECC.construct(curve="P-256", point_x=int.from_bytes(x, "big"), point_y=int.from_bytes(y, "big"))
    DSS.new(public, "fips-186-3", encoding="der").verify(SHA256.new(auth_data + hashlib.sha256(client_json).digest()), signature)
    assert answer["response"]["userHandle"] == b64u(b"user-123")


def test_rsa_and_eddsa_keys_sign():
    for alg in (-257, -8):
        reg = passkeys.register(creation_options(algs=(alg,)), ORIGIN)
        assert passkeys.sign(reg.private_pem, b"data")


def test_rp_id_must_belong_to_the_origin():
    with pytest.raises(passkeys.PasskeyError) as err:
        passkeys.register(creation_options(rp_id="google.com"), ORIGIN)
    assert err.value.code == passkeys.ERR_RPID
    with pytest.raises(passkeys.PasskeyError) as err:
        passkeys.register(creation_options(), "http://login.voorbeeld.nl")
    assert err.value.code == passkeys.ERR_INVALID_URL
    assert passkeys.check_rp_id(None, ORIGIN) == "login.voorbeeld.nl"


def test_keepassxc_entry_is_used(tmp_path):
    # Een passkey zoals KeePassXC hem opslaat (andere app, zelfde velden)
    key = ECC.generate(curve="P-256")
    fields = {passkeys.USERNAME: "jan", passkeys.CREDENTIAL_ID: b64u(b"x" * 32),
              passkeys.PRIVATE_KEY: key.export_key(format="PEM", use_pkcs8=True),
              passkeys.RELYING_PARTY: "github.com", passkeys.USER_HANDLE: b64u(b"gh-user")}
    v = Vault.create(tmp_path / "a.kdbx", composite_key(PW), "T")
    uid = v.add("GitHub", "jan", "pw", "https://github.com")
    entry = v._kp.find_entries(uuid=__import__("uuid").UUID(uid), first=True)
    for k, val in fields.items():
        entry.set_custom_property(k, val, protect=k in passkeys.PROTECTED)
    v.save()
    got = v.get(uid)
    assert got.passkey_rp == "github.com" and all(not passkeys.is_passkey_field(f.name) for f in got.fields)
    # Bewerken laat de passkey staan
    v.update(uid, "GitHub", "jan", "nieuw", "https://github.com", fields=[])
    assert [p.rp_id for p in v.passkeys()] == ["github.com"]
    request = {"challenge": b64u(os.urandom(32)), "rpId": "github.com", "allowCredentials": [{"type": "public-key", "id": b64u(b"x" * 32)}]}
    rp_id, found = passkeys.matching(request, "https://github.com", v.passkeys())
    assert len(found) == 1
    v.remove_passkey(uid)
    assert v.passkeys() == [] and v.get(uid).passkey_rp == ""


class FakeWindow:
    def __init__(self, vault):
        self.vault = vault
        self.settings = Settings()
        self.register_answer = ""
        self.login_answer = "first"

    def bring_to_front(self):
        pass

    def browser_vault(self):
        return self.vault

    def unlocked_vaults(self):
        return [self.vault]

    def ask_browser_association(self, _name):
        return "Chrome"

    def ask_passkey_register(self, rp_id, username, candidates):
        self.candidates = candidates
        return self.register_answer

    def ask_passkey_login(self, rp_id, found):
        return found[0] if self.login_answer == "first" else None

    def run_for_browser(self, fn, *args, on_done=None, on_error=None):
        on_done(fn(*args))

    def after_browser_save(self):
        pass


def _call(bridge, action, data):
    out = {}
    bridge.handle(action, data, "ck", False, lambda kind, *args: out.update(kind=kind, args=args))
    return out["kind"], out["args"][0]


def test_bridge_register_then_login(tmp_path):
    from PySide6.QtCore import QCoreApplication
    QCoreApplication.instance() or QCoreApplication([])
    from nvict_pass.browser.server import BrowserBridge
    vault = Vault.create(tmp_path / "a.kdbx", composite_key(PW), "T")
    login = vault.add("Voorbeeld", "jan@voorbeeld.nl", "pw", "https://www.voorbeeld.nl")
    window = FakeWindow(vault)
    bridge = BrowserBridge.__new__(BrowserBridge)
    bridge.window = window
    _call(bridge, "associate", {"key": "ck", "idKey": "ID1"})
    keys = [{"id": "Chrome", "key": "ID1"}]

    window.register_answer = login     # bij het bestaande item
    kind, result = _call(bridge, "passkeys-register", {"publicKey": creation_options(), "origin": ORIGIN, "keys": keys})
    assert kind == "ok" and "id" in result["response"] and [c.uuid for c in window.candidates] == [login]
    assert vault.get(login).passkey_rp == "voorbeeld.nl" and "Passkey" in vault.get(login).tags
    reopened = Vault.open(tmp_path / "a.kdbx", composite_key(PW))
    assert [p.entry_uuid for p in reopened.passkeys()] == [login]

    # Nog een keer met dezelfde credential in excludeCredentials: weigeren
    again = creation_options(exclude=[result["response"]["id"]])
    assert _call(bridge, "passkeys-register", {"publicKey": again, "origin": ORIGIN, "keys": keys})[1] == \
        {"response": {"errorCode": passkeys.ERR_EXCLUDED}}

    request = {"challenge": b64u(os.urandom(32)), "rpId": "voorbeeld.nl"}
    kind, result = _call(bridge, "passkeys-get", {"publicKey": request, "origin": ORIGIN, "keys": keys})
    assert kind == "ok" and result["response"]["response"]["signature"]
    # Andere site: geen passkeys
    other = {"challenge": b64u(os.urandom(32)), "rpId": "ander.nl"}
    assert _call(bridge, "passkeys-get", {"publicKey": other, "origin": "https://ander.nl", "keys": keys})[1] == \
        {"response": {"errorCode": 15}}
    window.login_answer = None
    assert _call(bridge, "passkeys-get", {"publicKey": request, "origin": ORIGIN, "keys": keys})[1] == \
        {"response": {"errorCode": passkeys.ERR_CANCELED}}

    # Nieuw item in de groep Passkeys
    window.register_answer = ""
    opts = creation_options()
    opts["user"]["id"] = b64u(b"ander")
    _call(bridge, "passkeys-register", {"publicKey": opts, "origin": ORIGIN, "keys": keys})
    assert any(e.group_path == "Passkeys" and e.passkey_rp for e in vault.entries())
