# -*- coding: utf-8 -*-
"""Het KeePassXC-Browser-protocol (versleuteling) en de verbinding met het NVict Pass-venster.

Elk verzoek van de extensie is versleuteld met NaCl box (X25519 + XSalsa20-Poly1305): de extensie
gebruikt haar eigen sleutel en de publieke sleutel van ons (`change-public-keys`); wij antwoorden
met de opgehoogde nonce. Zie keepassxc-protocol.md in de broncode van KeePassXC-Browser.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import struct
import sys
import tempfile
import time

from nacl.exceptions import CryptoError
from nacl.public import Box, PrivateKey, PublicKey

#: Wij doen ons voor als deze KeePassXC-versie: de extensie kiest hiermee welke functies ze gebruikt.
#: Vanaf 2.7.7 vraagt ze ook passkeys (passkeys-register / passkeys-get); nieuwere functies laten we uit.
PROTOCOL_VERSION = "2.7.7"
HOST_NAME = "org.keepassxc.keepassxc_browser"

# Foutcodes van de extensie (kpErrors)
ERR_UNKNOWN = 0
ERR_DATABASE_NOT_OPENED = 1
ERR_CANNOT_DECRYPT = 4
ERR_ACTION_DENIED = 6
ERR_PUBLIC_KEY_NOT_FOUND = 7
ERR_ASSOCIATION_FAILED = 8
ERR_INCORRECT_ACTION = 12
ERR_EMPTY_MESSAGE = 13
ERR_NO_URL = 14
ERR_NO_LOGINS = 15
ERR_NO_GROUPS = 16
ERR_CANNOT_CREATE_GROUP = 17
ERR_NO_VALID_UUID = 18


class BackendError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def pipe_name() -> str:
    """Naam van de lokale verbinding met het venster (per Windows-gebruiker)."""
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return "nvict-pass-browser-" + hashlib.sha256(user.lower().encode("utf-8")).hexdigest()[:12]


def increment_nonce(nonce_b64: str) -> str:
    """Nonce + 1 (little-endian), zoals sodium_increment."""
    data = bytearray(base64.b64decode(nonce_b64))
    carry = 1
    for i in range(len(data)):
        carry += data[i]
        data[i] = carry & 0xFF
        carry >>= 8
    return base64.b64encode(bytes(data)).decode("ascii")


def error(action: str, code: int, message: str) -> dict:
    """Onversleuteld foutbericht (zo verwacht de extensie fouten)."""
    return {"action": action, "errorCode": str(code), "error": message}


class Session:
    """Versleuteling voor één browser (één host-proces = één browser)."""

    def __init__(self):
        self._key = PrivateKey.generate()
        self.client_key: bytes | None = None

    @property
    def public_key(self) -> str:
        return base64.b64encode(bytes(self._key.public_key)).decode("ascii")

    def handle(self, request: dict, backend) -> dict:
        """Eén verzoek van de extensie afhandelen. `backend(action, data, client_key, trigger_unlock)`
        geeft een dict terug of gooit BackendError."""
        action = str(request.get("action") or "")
        nonce = request.get("nonce") or ""
        if action == "change-public-keys":
            key = request.get("publicKey")
            if not key or not nonce:
                return error(action, ERR_PUBLIC_KEY_NOT_FOUND, "Public key not received")
            try:
                self.client_key = base64.b64decode(key)
                PublicKey(self.client_key)
            except Exception:
                self.client_key = None
                return error(action, ERR_PUBLIC_KEY_NOT_FOUND, "Invalid public key")
            return {"action": action, "version": PROTOCOL_VERSION, "publicKey": self.public_key,
                    "nonce": increment_nonce(nonce), "success": "true"}
        if self.client_key is None:
            return error(action, ERR_PUBLIC_KEY_NOT_FOUND, "Public key not found")
        if not nonce:
            return error(action, ERR_EMPTY_MESSAGE, "Empty message received")
        data: dict = {}
        if request.get("message"):
            try:
                plain = self._box().decrypt(base64.b64decode(request["message"]), base64.b64decode(nonce))
                data = json.loads(plain.decode("utf-8"))
            except (CryptoError, ValueError):
                return error(action, ERR_CANNOT_DECRYPT, "Cannot decrypt message")
        elif action != "generate-password":
            return error(action, ERR_EMPTY_MESSAGE, "Empty message received")
        try:
            result = backend(action, data, base64.b64encode(self.client_key).decode("ascii"),
                             str(request.get("triggerUnlock", "")) == "true")
        except BackendError as exc:
            return error(action, exc.code, str(exc))
        return self.encrypt_response(action, result, nonce)

    def encrypt_response(self, action: str, result: dict, nonce: str) -> dict:
        reply_nonce = increment_nonce(nonce)
        body = dict(result)
        body.setdefault("version", PROTOCOL_VERSION)
        body.setdefault("success", "true")
        body["nonce"] = reply_nonce
        cipher = self._box().encrypt(json.dumps(body).encode("utf-8"), base64.b64decode(reply_nonce))
        return {"action": action, "message": base64.b64encode(cipher.ciphertext).decode("ascii"), "nonce": reply_nonce}

    def _box(self) -> Box:
        return Box(self._key, PublicKey(self.client_key))


# ------------------------------------------------------------------ berichten met lengte ervoor

def write_frame(stream, payload: dict) -> None:
    data = json.dumps(payload).encode("utf-8")
    stream.write(struct.pack("<I", len(data)) + data)
    stream.flush()


def read_frame(stream) -> dict | None:
    header = _read_exact(stream, 4)
    if header is None:
        return None
    (length,) = struct.unpack("<I", header)
    if length > 64 * 1024 * 1024:
        raise ValueError("Bericht te groot")
    body = _read_exact(stream, length)
    if body is None:
        return None
    return json.loads(body.decode("utf-8"))


def _read_exact(stream, size: int) -> bytes | None:
    chunks = b""
    while len(chunks) < size:
        part = stream.read(size - len(chunks))
        if not part:
            return None
        chunks += part
    return chunks


# ------------------------------------------------------------------ naar het venster

class _SocketStream:
    """Bestandachtige laag om een socket (alleen buiten Windows, voor de tests)."""

    def __init__(self, sock):
        self._sock = sock

    def read(self, size):
        return self._sock.recv(size)

    def write(self, data):
        self._sock.sendall(data)

    def flush(self):
        pass

    def close(self):
        self._sock.close()


def connect_window(timeout: float = 2.0):
    """Verbinding met het open NVict Pass-venster, of None als het niet draait."""
    name = pipe_name()
    deadline = time.monotonic() + timeout
    while True:
        try:
            if sys.platform == "win32":
                return open(r"\\.\pipe" + "\\" + name, "r+b", buffering=0)
            import socket
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.connect(os.path.join(tempfile.gettempdir(), name))
            return _SocketStream(sock)
        except OSError:
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.1)


def ask_window(action: str, data: dict, client_key: str, trigger_unlock: bool, connect=connect_window) -> dict:
    """Verzoek doorgeven aan het venster en het antwoord teruggeven (of BackendError)."""
    stream = connect(0.3)
    if stream is None:
        raise BackendError(ERR_DATABASE_NOT_OPENED, "NVict Pass is not running")
    try:
        write_frame(stream, {"action": action, "data": data, "client_key": client_key, "trigger_unlock": trigger_unlock})
        reply = read_frame(stream)
    finally:
        try:
            stream.close()
        except Exception:
            pass
    if reply is None:
        raise BackendError(ERR_UNKNOWN, "No answer from NVict Pass")
    if not reply.get("ok"):
        raise BackendError(int(reply.get("code", ERR_UNKNOWN)), str(reply.get("error", "")))
    return reply.get("data") or {}
