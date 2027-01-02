# -*- coding: utf-8 -*-
"""Passkeys (WebAuthn): maken en gebruiken, opgeslagen in de kluis zoals KeePassXC en KeePassDX dat doen.

Een passkey staat in een item als extra velden (KPEX_PASSKEY_*): de privésleutel (PEM), de credential-ID, de
relying party (de website, bv. "github.com"), de gebruikersnaam en de user handle. Daardoor werkt een passkey
die hier gemaakt is ook in KeePassXC, KeePassDX en NVict Pass op Android, en andersom.

Zelfde regels als android/.../data/Passkeys.kt.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import struct
from dataclasses import dataclass
from urllib.parse import urlsplit

from Cryptodome.Hash import SHA256
from Cryptodome.PublicKey import ECC, RSA
from Cryptodome.Signature import DSS, eddsa, pkcs1_15

# Veldnamen (gelijk aan KeePassXC/KeePassDX)
USERNAME = "KPEX_PASSKEY_USERNAME"
CREDENTIAL_ID = "KPEX_PASSKEY_CREDENTIAL_ID"
PRIVATE_KEY = "KPEX_PASSKEY_PRIVATE_KEY_PEM"
RELYING_PARTY = "KPEX_PASSKEY_RELYING_PARTY"
USER_HANDLE = "KPEX_PASSKEY_USER_HANDLE"
FLAG_BE = "KPEX_PASSKEY_FLAG_BE"
FLAG_BS = "KPEX_PASSKEY_FLAG_BS"
GENERATED_USER_ID = "KPEX_PASSKEY_GENERATED_USER_ID"   # oudere KeePassXC-versies
KPXC_USERNAME = "KPXC_PASSKEY_USERNAME"                # oudere KeePassXC-versies
#: welke velden beschermd (versleuteld in het geheugen) worden opgeslagen
PROTECTED = {CREDENTIAL_ID, PRIVATE_KEY, USER_HANDLE}
#: alles wat bij een passkey hoort; deze velden toont en bewerkt NVict Pass niet als gewone extra velden
PREFIXES = ("KPEX_PASSKEY_", "KPXC_PASSKEY_")
TAG = "Passkey"
GROUP = "Passkeys"

ES256, EDDSA, RS256 = -7, -8, -257
ID_BYTES = 32
FLAG_UP, FLAG_UV, FLAG_BE_BIT, FLAG_BS_BIT, FLAG_AT, FLAG_ED = 0x01, 0x04, 0x08, 0x10, 0x40, 0x80


class PasskeyError(ValueError):
    """Ongeldig verzoek; ``code`` = foutcode van KeePassXC-Browser."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


# Foutcodes van KeePassXC-Browser
ERR_EXCLUDED = 21
ERR_CANCELED = 22
ERR_EMPTY = 24
ERR_INVALID_URL = 25
ERR_ORIGIN = 26
ERR_DOMAIN = 27
ERR_RPID = 28
ERR_ALGORITHMS = 29
ERR_UNKNOWN = 31
ERR_CHALLENGE = 32
ERR_USER_ID = 33


def is_passkey_field(name: str) -> bool:
    return name.upper().startswith(PREFIXES)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    text = (text or "").strip().replace("+", "-").replace("/", "_").rstrip("=")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


# ------------------------------------------------------------------ CBOR (alleen wat WebAuthn nodig heeft)

def _cbor_head(major: int, value: int) -> bytes:
    if value < 24:
        return bytes([(major << 5) | value])
    if value < 0x100:
        return bytes([(major << 5) | 24, value])
    if value < 0x10000:
        return bytes([(major << 5) | 25]) + struct.pack(">H", value)
    if value < 0x100000000:
        return bytes([(major << 5) | 26]) + struct.pack(">I", value)
    return bytes([(major << 5) | 27]) + struct.pack(">Q", value)


def cbor(value) -> bytes:
    if isinstance(value, bool):
        return bytes([0xF5 if value else 0xF4])
    if isinstance(value, int):
        return _cbor_head(0, value) if value >= 0 else _cbor_head(1, -1 - value)
    if isinstance(value, bytes):
        return _cbor_head(2, len(value)) + value
    if isinstance(value, str):
        raw = value.encode("utf-8")
        return _cbor_head(3, len(raw)) + raw
    if isinstance(value, dict):
        out = _cbor_head(5, len(value))
        for k, v in value.items():
            out += cbor(k) + cbor(v)
        return out
    raise TypeError(type(value))


# ------------------------------------------------------------------ sleutels

@dataclass
class NewKey:
    private_pem: str
    cose: bytes          # publieke sleutel als COSE (CBOR)
    spki: bytes          # publieke sleutel als SubjectPublicKeyInfo (DER)
    alg: int


def new_key(allowed_algs: list[int]) -> NewKey:
    """Nieuwe sleutel; voorkeur ES256 (P-256), anders EdDSA, anders RS256."""
    algs = allowed_algs or [ES256, RS256]
    if ES256 in algs:
        key = ECC.generate(curve="P-256")
        x = int(key.pointQ.x).to_bytes(32, "big")
        y = int(key.pointQ.y).to_bytes(32, "big")
        cose = cbor({1: 2, 3: ES256, -1: 1, -2: x, -3: y})
        return NewKey(key.export_key(format="PEM", use_pkcs8=True), cose, key.public_key().export_key(format="DER"), ES256)
    if EDDSA in algs:
        key = ECC.generate(curve="Ed25519")
        raw = key.public_key().export_key(format="raw")
        cose = cbor({1: 1, 3: EDDSA, -1: 6, -2: raw})
        return NewKey(key.export_key(format="PEM"), cose, key.public_key().export_key(format="DER"), EDDSA)
    if RS256 in algs:
        key = RSA.generate(2048)
        n = key.n.to_bytes((key.n.bit_length() + 7) // 8, "big")
        e = key.e.to_bytes((key.e.bit_length() + 7) // 8, "big")
        cose = cbor({1: 3, 3: RS256, -1: n, -2: e})
        return NewKey(key.export_key(format="PEM", pkcs=8).decode("ascii"), cose,
                      key.public_key().export_key(format="DER"), RS256)
    raise PasskeyError(ERR_ALGORITHMS, "No supported algorithm")


def sign(private_pem: str, data: bytes) -> bytes:
    """Handtekening met de privésleutel (ES256 = DER, zoals WebAuthn vraagt)."""
    pem = private_pem.strip()
    try:
        key = ECC.import_key(pem)
    except ValueError:
        key = None
    if key is not None:
        if key.curve in ("Ed25519", "ed25519"):
            return eddsa.new(key, "rfc8032").sign(data)
        return DSS.new(key, "fips-186-3", encoding="der").sign(SHA256.new(data))
    rsa = RSA.import_key(pem)
    return pkcs1_15.new(rsa).sign(SHA256.new(data))


# ------------------------------------------------------------------ domeinen

def effective_domain(origin: str) -> str:
    parts = urlsplit(origin or "")
    if parts.scheme != "https" or not parts.hostname:
        raise PasskeyError(ERR_INVALID_URL, "Only https origins are allowed")
    host = parts.hostname.lower().rstrip(".")
    if not host or all(ch.isdigit() or ch in ".:" for ch in host) or "." not in host:
        raise PasskeyError(ERR_DOMAIN, "Origin is not a valid domain")
    return host


def check_rp_id(rp_id: str | None, origin: str) -> str:
    """De relying party moet het domein van de site zijn of een hoger domein ervan (nooit een ander domein)."""
    host = effective_domain(origin)
    if not rp_id:
        return host
    rp = rp_id.lower().rstrip(".")
    if rp == host or (host.endswith("." + rp) and "." in rp):
        return rp
    raise PasskeyError(ERR_RPID, "Relying party does not match the origin")


def client_data(kind: str, challenge: str, origin: str) -> bytes:
    """clientDataJSON zoals een browser hem maakt (type, challenge, origin, crossOrigin)."""
    return json.dumps({"type": kind, "challenge": challenge, "origin": origin, "crossOrigin": False},
                      separators=(",", ":")).encode("utf-8")


def _flags(attested: bool, be: bool = True, bs: bool = True) -> int:
    flags = FLAG_UP | FLAG_UV
    if be:
        flags |= FLAG_BE_BIT
    if bs:
        flags |= FLAG_BS_BIT
    if attested:
        flags |= FLAG_AT
    return flags


# ------------------------------------------------------------------ registreren en aanmelden

@dataclass
class Registration:
    """Een nieuwe passkey: wat in de kluis komt en het antwoord voor de site."""
    rp_id: str
    rp_name: str
    username: str
    user_handle: str         # base64url
    credential_id: str       # base64url
    private_pem: str
    response: dict           # PublicKeyCredential (JSON, binaire velden base64url)

    def fields(self) -> dict[str, str]:
        return {USERNAME: self.username, CREDENTIAL_ID: self.credential_id, PRIVATE_KEY: self.private_pem,
                RELYING_PARTY: self.rp_id, USER_HANDLE: self.user_handle, FLAG_BE: "1", FLAG_BS: "1"}


@dataclass
class StoredPasskey:
    """Een passkey uit de kluis (uit de extra velden van een item)."""
    entry_uuid: str
    title: str
    rp_id: str
    username: str
    credential_id: str
    user_handle: str
    private_pem: str
    be: bool = True
    bs: bool = True


def from_fields(entry_uuid: str, title: str, fields: dict[str, str]) -> StoredPasskey | None:
    pem = fields.get(PRIVATE_KEY, "")
    rp = fields.get(RELYING_PARTY, "")
    cred = fields.get(GENERATED_USER_ID) or fields.get(CREDENTIAL_ID, "")
    if not pem or not rp or not cred:
        return None

    def flag(name):
        value = fields.get(name)
        return True if value is None else value.strip().lower() in ("1", "true")

    return StoredPasskey(entry_uuid, title, rp, fields.get(KPXC_USERNAME) or fields.get(USERNAME, ""), cred,
                         fields.get(USER_HANDLE, ""), pem, flag(FLAG_BE), flag(FLAG_BS))


def register(options: dict, origin: str) -> Registration:
    """Nieuwe passkey maken voor ``options`` (PublicKeyCredentialCreationOptions, binair als base64url)."""
    if not options:
        raise PasskeyError(ERR_EMPTY, "Empty public key")
    challenge = str(options.get("challenge") or "")
    if len(challenge) < 16:
        raise PasskeyError(ERR_CHALLENGE, "Invalid challenge")
    user = options.get("user") or {}
    try:
        user_id = b64url_decode(str(user.get("id") or ""))
    except (ValueError, TypeError):
        user_id = b""
    if not 1 <= len(user_id) <= 64:
        raise PasskeyError(ERR_USER_ID, "Invalid user id")
    rp = options.get("rp") or {}
    rp_id = check_rp_id(rp.get("id"), origin)
    params = options.get("pubKeyCredParams") or []
    algs = [int(p.get("alg")) for p in params if isinstance(p, dict) and p.get("type", "public-key") == "public-key"
            and isinstance(p.get("alg"), int)]
    if params and not any(a in (ES256, EDDSA, RS256) for a in algs):
        raise PasskeyError(ERR_ALGORITHMS, "No supported algorithm")
    key = new_key(algs)
    credential = secrets.token_bytes(ID_BYTES)

    auth_data = (hashlib.sha256(rp_id.encode("utf-8")).digest() + bytes([_flags(True)]) + b"\x00\x00\x00\x00"
                 + b"\x00" * 16 + struct.pack(">H", len(credential)) + credential + key.cose)
    attestation = cbor({"fmt": "none", "attStmt": {}, "authData": auth_data})
    client = client_data("webauthn.create", challenge, origin)
    extensions = options.get("extensions") or {}
    client_ext = {"credProps": {"rk": True}} if extensions.get("credProps") else {}
    response = {
        "authenticatorAttachment": "platform",
        "id": b64url(credential),
        "rawId": b64url(credential),
        "type": "public-key",
        "response": {
            "attestationObject": b64url(attestation),
            "clientDataJSON": b64url(client),
            "authenticatorData": b64url(auth_data),
            "publicKey": b64url(key.spki),
            "publicKeyAlgorithm": key.alg,
            "transports": ["internal", "hybrid"],
        },
        "clientExtensionResults": client_ext,
    }
    return Registration(rp_id, str(rp.get("name") or rp_id), str(user.get("name") or user.get("displayName") or ""),
                        b64url(user_id), b64url(credential), key.private_pem, response)


def excluded(options: dict, stored: list[StoredPasskey]) -> bool:
    """Staat een van de passkeys uit excludeCredentials al in de kluis (zelfde site)?"""
    ids = {_norm_id(c.get("id")) for c in options.get("excludeCredentials") or [] if isinstance(c, dict)}
    return any(_norm_id(p.credential_id) in ids for p in stored)


def _norm_id(value) -> str:
    try:
        return b64url(b64url_decode(str(value or "")))
    except (ValueError, TypeError):
        return ""


def matching(options: dict, origin: str, stored: list[StoredPasskey]) -> tuple[str, list[StoredPasskey]]:
    """De relying party en de passkeys uit de kluis die bij een aanmeldverzoek passen."""
    if not options:
        raise PasskeyError(ERR_EMPTY, "Empty public key")
    rp_id = check_rp_id(options.get("rpId"), origin)
    allowed = {_norm_id(c.get("id")) for c in options.get("allowCredentials") or []
               if isinstance(c, dict) and c.get("type", "public-key") == "public-key"}
    found = [p for p in stored if p.rp_id.lower() == rp_id
             and (not allowed or _norm_id(p.credential_id) in allowed)
             and (allowed or p.user_handle)]
    return rp_id, found


def assertion(options: dict, origin: str, rp_id: str, passkey: StoredPasskey,
              client_data_hash: bytes | None = None) -> dict:
    """Aanmelden met een passkey: het antwoord voor de site (PublicKeyCredential)."""
    challenge = str(options.get("challenge") or "")
    if len(challenge) < 16 and client_data_hash is None:
        raise PasskeyError(ERR_CHALLENGE, "Invalid challenge")
    auth_data = hashlib.sha256(rp_id.encode("utf-8")).digest() + bytes([_flags(False, passkey.be, passkey.bs)]) + b"\x00\x00\x00\x00"
    client = client_data("webauthn.get", challenge, origin)
    digest = client_data_hash if client_data_hash is not None else hashlib.sha256(client).digest()
    signature = sign(passkey.private_pem, auth_data + digest)
    credential = b64url(b64url_decode(passkey.credential_id))
    return {
        "authenticatorAttachment": "platform",
        "id": credential,
        "rawId": credential,
        "type": "public-key",
        "response": {
            "authenticatorData": b64url(auth_data),
            "clientDataJSON": b64url(client),
            "signature": b64url(signature),
            "userHandle": passkey.user_handle,
        },
        "clientExtensionResults": {},
    }
