# -*- coding: utf-8 -*-
"""Gegevens van een item doorgeven aan het programma NVict Secret op dezelfde pc, dat er een eenmalige link van maakt.

NVict Secret is voor eigen gebruik; staat het niet op de pc, dan merkt niemand iets van deze functie. NVict Pass maakt zelf
geen verbinding met internet: het bericht gaat naar 127.0.0.1, versleuteld (AES-256-GCM) met de sleutel die NVict Secret bij
elke start in zijn eigen map zet. Alleen een programma onder hetzelfde Windows-account kan die lezen.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "http://127.0.0.1:47841/share"
AAD = b"nvict-secret link v1"
MAX_CHARS = 20_000
START_SECONDS = 40


class SecretAppError(Exception):
    """NVict Secret is niet te bereiken."""


def folder() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home()) / "NVict Secret"


def program() -> Path | None:
    """Het programma NVict Secret op deze pc, of None als het er niet is."""
    try:
        path = Path((folder() / "app.path").read_text("utf-8").strip())
        return path if path.name.lower() == "nvict secret.exe" and path.is_file() else None
    except (OSError, ValueError):
        return None


def fits(items: list[tuple[str, str]]) -> bool:
    return bool(items) and sum(len(n) + len(v) for n, v in items) <= MAX_CHARS


def _post(title: str, items: list[tuple[str, str]], code: str) -> bool:
    from Cryptodome.Cipher import AES

    try:
        key = base64.b64decode((folder() / "link.key").read_text("ascii"))
        text = json.dumps({"at": int(time.time() * 1000), "title": title, "code": code,
                           "items": [{"n": n, "v": v} for n, v in items]}, ensure_ascii=False)
        cipher = AES.new(key, AES.MODE_GCM, nonce=os.urandom(12))
        cipher.update(AAD)
        sealed, tag = cipher.encrypt_and_digest(text.encode("utf-8"))
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(urllib.request.Request(URL, data=cipher.nonce + sealed + tag, method="POST"), timeout=5) as answer:
            return answer.status == 204
    except (OSError, ValueError):   # niet gestart, nog bezig met starten, of een sleutel van de vorige keer
        return False


def send(title: str, items: list[tuple[str, str]], code: str = "") -> None:
    """Geeft de gegevens door en start NVict Secret zo nodig. Kan even duren: niet op de hoofdthread aanroepen."""
    if _post(title, items, code):
        return
    exe = program()
    if exe is None:
        raise SecretAppError()
    try:
        subprocess.Popen([str(exe)], cwd=exe.parent, close_fds=True)
    except OSError as exc:
        raise SecretAppError() from exc
    end = time.monotonic() + START_SECONDS
    while time.monotonic() < end:
        time.sleep(0.5)
        if _post(title, items, code):
            return
    raise SecretAppError()
