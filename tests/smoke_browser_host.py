# -*- coding: utf-8 -*-
"""Rooktest voor de gebouwde NVict_Pass_Browser.exe: sleutels uitwisselen zoals KeePassXC-Browser doet,
en een verzoek zonder open venster moet netjes "database niet geopend" geven.

    python tests/smoke_browser_host.py dist/NVict_Pass/NVict_Pass_Browser.exe
"""
import base64
import json
import os
import struct
import subprocess
import sys

from nacl.public import Box, PrivateKey, PublicKey


def frame(obj):
    data = json.dumps(obj).encode()
    return struct.pack("<I", len(data)) + data


def read(proc):
    (length,) = struct.unpack("<I", proc.stdout.read(4))
    return json.loads(proc.stdout.read(length))


def main(exe):
    proc = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    key = PrivateKey.generate()
    nonce = base64.b64encode(os.urandom(24)).decode()
    proc.stdin.write(frame({"action": "change-public-keys", "nonce": nonce, "clientID": "smoke",
                            "publicKey": base64.b64encode(bytes(key.public_key)).decode()}))
    proc.stdin.flush()
    reply = read(proc)
    assert reply.get("success") == "true" and reply.get("publicKey"), reply
    box = Box(key, PublicKey(base64.b64decode(reply["publicKey"])))
    nonce = base64.b64encode(os.urandom(24)).decode()
    message = box.encrypt(json.dumps({"action": "get-databasehash"}).encode(), base64.b64decode(nonce)).ciphertext
    proc.stdin.write(frame({"action": "get-databasehash", "message": base64.b64encode(message).decode(),
                            "nonce": nonce, "clientID": "smoke"}))
    proc.stdin.flush()
    reply = read(proc)
    assert reply.get("errorCode") == "1", reply
    proc.stdin.close()
    proc.wait(timeout=10)
    print("browserkoppeling OK")


if __name__ == "__main__":
    main(sys.argv[1])
