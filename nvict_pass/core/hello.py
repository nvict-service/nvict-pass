# -*- coding: utf-8 -*-
"""Windows Hello: snel ontgrendelen zonder het hoofdwachtwoord te typen.

Werking
-------
1. NVict Pass maakt één Hello-sleutel aan ("NVictPass") via KeyCredentialManager.
   Het geheime deel zit in de TPM-chip en is alleen te gebruiken na vingerafdruk,
   gezicht of Hello-pincode.
2. Per database wordt een willekeurige uitdaging (32 bytes) door die sleutel
   ondertekend. Een RSA-handtekening (PKCS#1 v1.5) is voor dezelfde uitdaging
   altijd gelijk, dus SHA-256 van de handtekening geeft steeds dezelfde AES-sleutel.
3. Met die AES-sleutel (AES-GCM) wordt de samengestelde databasesleutel versleuteld.
   Het resultaat wordt daarna nog met DPAPI aan de Windows-gebruiker gekoppeld en
   in %LOCALAPPDATA%\\NVict Pass\\Hello opgeslagen.
4. Na het ingestelde aantal dagen is de koppeling verlopen en vraagt NVict Pass
   weer het hoofdwachtwoord, zodat de gebruiker dat niet vergeet.

Het hoofdwachtwoord zelf wordt nooit opgeslagen, alleen de afgeleide sleutel.
"""
from __future__ import annotations

import asyncio
import ctypes
import hashlib
import json
import secrets
import sys
import threading
import time
from pathlib import Path

from Cryptodome.Cipher import AES

from .paths import hello_dir

KEY_NAME = "NVictPass"
_DPAPI_ENTROPY = b"NVict Pass - Windows Hello v1"
_AAD = b"nvict-pass-hello-v1"


class HelloError(Exception):
    """Windows Hello is niet gelukt (geannuleerd, niet ingesteld, ...)."""


class HelloCanceled(HelloError):
    pass


# ------------------------------------------------------------------ opslag

def _record_path(db_path: str | Path) -> Path:
    key = str(Path(db_path).resolve()).lower().encode("utf-8")
    return hello_dir() / f"{hashlib.sha256(key).hexdigest()[:32]}.bin"


def status(db_path: str | Path, max_days: int) -> str:
    """'none' (niet gekoppeld), 'valid' of 'expired'."""
    record = _read_record(db_path)
    if record is None:
        return "none"
    if max_days <= 0:  # "nooit": het hoofdwachtwoord wordt niet meer gevraagd
        return "valid"
    age_days = (time.time() - float(record.get("created", 0))) / 86400
    return "expired" if age_days > max_days else "valid"


def forget(db_path: str | Path) -> None:
    try:
        _record_path(db_path).unlink()
    except FileNotFoundError:
        pass


def _read_record(db_path) -> dict | None:
    path = _record_path(db_path)
    if not path.exists():
        return None
    try:
        return json.loads(_dpapi_unprotect(path.read_bytes()).decode("utf-8"))
    except Exception:
        # Onleesbaar (andere Windows-gebruiker, beschadigd): opnieuw koppelen
        return None


def _write_record(db_path, record: dict) -> None:
    data = _dpapi_protect(json.dumps(record).encode("utf-8"))
    path = _record_path(db_path)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ------------------------------------------------------------------ publiek

def is_available() -> bool:
    """Is Windows Hello op deze pc ingesteld en bruikbaar?"""
    if sys.platform != "win32":
        return False
    try:
        return bool(_run(_is_supported()))
    except Exception:
        return False


def enroll(db_path: str | Path, composite: bytes) -> None:
    """Koppel de database aan Windows Hello (vraagt om vingerafdruk/gezicht/pincode)."""
    challenge = secrets.token_bytes(32)
    signature = _run(_sign(challenge, create=True))
    key = hashlib.sha256(signature + _AAD).digest()
    nonce = secrets.token_bytes(12)
    cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
    cipher.update(_AAD)
    ciphertext, tag = cipher.encrypt_and_digest(composite)
    _write_record(db_path, {
        "v": 1,
        "created": time.time(),
        "challenge": challenge.hex(),
        "nonce": nonce.hex(),
        "ct": ciphertext.hex(),
        "tag": tag.hex(),
    })


def unlock(db_path: str | Path) -> bytes:
    """Geef de samengestelde sleutel terug na een geslaagde Hello-controle."""
    record = _read_record(db_path)
    if record is None:
        raise HelloError("Deze database is niet aan Windows Hello gekoppeld.")
    signature = _run(_sign(bytes.fromhex(record["challenge"]), create=False))
    key = hashlib.sha256(signature + _AAD).digest()
    cipher = AES.new(key, AES.MODE_GCM, nonce=bytes.fromhex(record["nonce"]))
    cipher.update(_AAD)
    try:
        return cipher.decrypt_and_verify(bytes.fromhex(record["ct"]), bytes.fromhex(record["tag"]))
    except ValueError as exc:
        # De Hello-sleutel is vervangen (bv. Windows opnieuw ingesteld): koppeling ongeldig
        forget(db_path)
        raise HelloError("De Windows Hello-koppeling is niet meer geldig. Ontgrendel met je hoofdwachtwoord.") from exc


# ------------------------------------------------------------------ WinRT

def _run(coro):
    """Draai een WinRT-aanroep in een eigen event loop (vanuit een werkthread)."""
    try:
        from winrt import _winrt  # type: ignore
        _winrt.init_apartment(_winrt.MTA)
    except Exception:
        pass  # al geïnitialiseerd of nieuwere pywinrt die dit zelf doet
    return asyncio.run(coro)


async def _is_supported() -> bool:
    from winrt.windows.security.credentials import KeyCredentialManager
    return await KeyCredentialManager.is_supported_async()


async def _sign(challenge: bytes, create: bool) -> bytes:
    from winrt.windows.security.credentials import (
        KeyCredentialCreationOption, KeyCredentialManager, KeyCredentialStatus,
    )
    from winrt.windows.security.cryptography import CryptographicBuffer

    _bring_prompt_to_front()
    opened = await KeyCredentialManager.open_async(KEY_NAME)
    if opened.status == KeyCredentialStatus.NOT_FOUND and create:
        opened = await KeyCredentialManager.request_create_async(
            KEY_NAME, KeyCredentialCreationOption.FAIL_IF_EXISTS
        )
    _raise_for_status(opened.status, KeyCredentialStatus)

    _bring_prompt_to_front()
    buffer = CryptographicBuffer.decode_from_hex_string(challenge.hex())
    signed = await opened.credential.request_sign_async(buffer)
    _raise_for_status(signed.status, KeyCredentialStatus)
    return bytes.fromhex(CryptographicBuffer.encode_to_hex_string(signed.result))


def _raise_for_status(status, statuses) -> None:
    if status == statuses.SUCCESS:
        return
    if status in (statuses.USER_CANCELED, statuses.USER_PREFERS_PASSWORD):
        raise HelloCanceled("Windows Hello is geannuleerd.")
    if status == statuses.NOT_FOUND:
        raise HelloError("De Windows Hello-sleutel van NVict Pass bestaat niet meer. Ontgrendel met je hoofdwachtwoord.")
    if status == statuses.SECURITY_DEVICE_LOCKED:
        raise HelloError("Windows Hello is tijdelijk geblokkeerd na te veel pogingen.")
    raise HelloError(f"Windows Hello is niet gelukt ({getattr(status, 'name', status)}).")


def _bring_prompt_to_front() -> None:
    """Het Hello-venster verschijnt bij desktop-apps soms achter het eigen venster.
    Een korte hulpthread zoekt het venster en haalt het naar voren."""
    if sys.platform != "win32":
        return

    def worker():
        user32 = ctypes.windll.user32
        for _ in range(40):  # maximaal 4 seconden
            hwnd = user32.FindWindowW("Credential Dialog Xaml Host", None)
            if hwnd:
                user32.SetForegroundWindow(hwnd)
                return
            time.sleep(0.1)

    threading.Thread(target=worker, daemon=True).start()


# ------------------------------------------------------------------ DPAPI

def _dpapi_protect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise HelloError("Windows Hello werkt alleen op Windows.")
    return _dpapi(data, protect=True)


def _dpapi_unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise HelloError("Windows Hello werkt alleen op Windows.")
    return _dpapi(data, protect=False)


def _dpapi(data: bytes, protect: bool) -> bytes:
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(raw: bytes):
        buf = ctypes.create_string_buffer(raw, len(raw))
        return DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    in_blob, _in_buf = blob(data)
    entropy, _ent_buf = blob(_DPAPI_ENTROPY)
    out_blob = DATA_BLOB()
    CRYPTPROTECT_UI_FORBIDDEN = 0x1
    if protect:
        ok = crypt32.CryptProtectData(
            ctypes.byref(in_blob), "NVict Pass", ctypes.byref(entropy), None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out_blob),
        )
    else:
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, ctypes.byref(entropy), None, None,
            CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(out_blob),
        )
    if not ok:
        raise HelloError("Windows-beveiliging (DPAPI) is niet gelukt.")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        kernel32.LocalFree(out_blob.pbData)
