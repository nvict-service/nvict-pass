# -*- coding: utf-8 -*-
"""Doorgeven aan NVict Secret op dezelfde pc, met een nagebootst NVict Secret."""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from Cryptodome.Cipher import AES

from nvict_pass.core import secret_app


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    (tmp_path / "NVict Secret").mkdir()
    return tmp_path / "NVict Secret"


class Fake:
    """Luistert zoals NVict Secret en bewaart wat er binnenkomt."""

    def __init__(self, folder, monkeypatch):
        self.got, key = [], bytes(range(32))
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                cipher = AES.new(key, AES.MODE_GCM, nonce=body[:12])
                cipher.update(b"nvict-secret link v1")
                outer.got.append(json.loads(cipher.decrypt_and_verify(body[12:-16], body[-16:])))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        monkeypatch.setattr(secret_app, "URL", f"http://127.0.0.1:{self.server.server_port}/share")
        (folder / "link.key").write_text(base64.b64encode(key).decode())
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def test_running_program_gets_the_fields(pc, monkeypatch):
    fake = Fake(pc, monkeypatch)
    secret_app.send("Router", [("Wachtwoord", 'é"€')], "4821")
    fake.server.shutdown()
    assert {k: v for k, v in fake.got[0].items() if k != "at"} == {
        "title": "Router", "code": "4821", "items": [{"n": "Wachtwoord", "v": 'é"€'}]}


def test_program_is_started_when_closed(pc, monkeypatch):
    exe = pc / "NVict Secret.exe"
    exe.write_bytes(b"")
    (pc / "app.path").write_text(str(exe))
    started = []
    monkeypatch.setattr(secret_app, "URL", "http://127.0.0.1:9/share")
    monkeypatch.setattr(secret_app.subprocess, "Popen", lambda args, **_: started.append(args) or Fake(pc, monkeypatch))
    secret_app.send("x", [("n", "v")])
    assert started == [[str(exe)]]


def test_invisible_without_the_program(pc, monkeypatch):
    monkeypatch.setattr(secret_app, "URL", "http://127.0.0.1:9/share")
    assert secret_app.program() is None
    (pc / "app.path").write_text(str(pc / "NVict Secret.exe"))      # verwijderd programma
    assert secret_app.program() is None
    other = pc / "iets anders.exe"
    other.write_bytes(b"")
    (pc / "app.path").write_text(str(other))
    assert secret_app.program() is None
    with pytest.raises(secret_app.SecretAppError):
        secret_app.send("x", [("n", "v")])


def test_size():
    assert secret_app.fits([("n", "v")]) and not secret_app.fits([]) and not secret_app.fits([("n", "x" * 20_001)])
