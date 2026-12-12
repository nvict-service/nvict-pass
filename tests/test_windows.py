# -*- coding: utf-8 -*-
"""Windows-specifieke controles (draaien in GitHub Actions op windows-latest).

Een build-server heeft geen Windows Hello, maar wel de WinRT-API's. Deze tests
controleren dat alle namen die hello.py gebruikt echt bestaan, dat DPAPI werkt
en dat het omzetten van bytes naar een WinRT-buffer en terug klopt.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="alleen op Windows")


def test_winrt_names_exist():
    from winrt.windows.security.credentials import (
        KeyCredentialCreationOption, KeyCredentialManager, KeyCredentialStatus,
    )
    from winrt.windows.security.cryptography import CryptographicBuffer

    for name in ("is_supported_async", "open_async", "request_create_async"):
        assert hasattr(KeyCredentialManager, name), name
    for name in ("SUCCESS", "NOT_FOUND", "USER_CANCELED", "USER_PREFERS_PASSWORD", "SECURITY_DEVICE_LOCKED"):
        assert hasattr(KeyCredentialStatus, name), name
    assert hasattr(KeyCredentialCreationOption, "FAIL_IF_EXISTS")
    data = bytes(range(32))
    buffer = CryptographicBuffer.decode_from_hex_string(data.hex())
    assert bytes.fromhex(CryptographicBuffer.encode_to_hex_string(buffer)) == data


def test_is_available_does_not_crash():
    from nvict_pass.core import hello
    assert hello.is_available() in (True, False)


def test_dpapi_roundtrip():
    from nvict_pass.core import hello
    secret = b"geheim \x00\x01\x02" * 10
    assert hello._dpapi_unprotect(hello._dpapi_protect(secret)) == secret


def test_cloud_detection_runs():
    from nvict_pass.core import cloud
    cloud.find_cloud_folders()
    assert cloud.documents_folder().name == "NVict Pass"
