# -*- coding: utf-8 -*-
"""NVict Pass aanmelden als native-messaging-host voor KeePassXC-Browser.

Per browser een sleutel in HKEY_CURRENT_USER die naar een manifest (JSON) wijst; het manifest
wijst naar NVict_Pass_Browser.exe. Geen beheerdersrechten nodig.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from ..core.paths import local_dir
from .protocol import HOST_NAME

#: Extensie-ID's van KeePassXC-Browser in de Chrome Web Store en bij Microsoft Edge Add-ons.
CHROME_ORIGINS = [
    "chrome-extension://oboonakemofpalcgghocfoadofidjkkk/",
    "chrome-extension://pdffhmdngciaglkoonimfcmckehcpafo/",
]
FIREFOX_EXTENSIONS = ["keepassxc-browser@keepassxc.org"]

#: (naam, registersleutel, soort manifest)
BROWSERS = [
    ("Google Chrome", r"Software\Google\Chrome\NativeMessagingHosts", "chrome"),
    ("Microsoft Edge", r"Software\Microsoft\Edge\NativeMessagingHosts", "chrome"),
    ("Brave", r"Software\BraveSoftware\Brave-Browser\NativeMessagingHosts", "chrome"),
    ("Chromium", r"Software\Chromium\NativeMessagingHosts", "chrome"),
    ("Vivaldi", r"Software\Vivaldi\NativeMessagingHosts", "chrome"),
    ("Firefox", r"Software\Mozilla\NativeMessagingHosts", "firefox"),
]


def host_exe() -> Path:
    """Pad van NVict_Pass_Browser.exe (naast het programma)."""
    folder = Path(sys.executable).resolve().parent
    return folder / "NVict_Pass_Browser.exe"


def _manifest_dir() -> Path:
    path = local_dir() / "Browser"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _manifest_path(kind: str) -> Path:
    return _manifest_dir() / f"{HOST_NAME}.{kind}.json"


def _write_manifests(exe: Path) -> None:
    base = {"name": HOST_NAME, "description": "NVict Pass", "path": str(exe), "type": "stdio"}
    _manifest_path("chrome").write_text(json.dumps({**base, "allowed_origins": CHROME_ORIGINS}, indent=2), encoding="utf-8")
    _manifest_path("firefox").write_text(json.dumps({**base, "allowed_extensions": FIREFOX_EXTENSIONS}, indent=2),
                                         encoding="utf-8")


def _read_value(subkey: str) -> str | None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{subkey}\\{HOST_NAME}") as key:
            value, _ = winreg.QueryValueEx(key, "")
            return str(value)
    except OSError:
        return None


def other_owner() -> str | None:
    """Pad van een ander programma (bv. KeePassXC) dat nu als host staat, of None."""
    if sys.platform != "win32":
        return None
    ours = str(_manifest_dir()).lower()
    for _name, subkey, _kind in BROWSERS:
        value = _read_value(subkey)
        if value and not value.lower().startswith(ours):
            return value
    return None


def is_registered() -> bool:
    if sys.platform != "win32":
        return False
    ours = str(_manifest_dir()).lower()
    return any((_read_value(subkey) or "").lower().startswith(ours) for _n, subkey, _k in BROWSERS)


def register() -> None:
    """Aanmelden bij alle browsers (ook als ze nog niet geïnstalleerd zijn: dat kan geen kwaad)."""
    if sys.platform != "win32":
        raise OSError("Alleen op Windows")
    exe = host_exe()
    if not exe.exists():
        raise OSError(f"{exe.name} ontbreekt naast NVict Pass. Installeer NVict Pass opnieuw.")
    _write_manifests(exe)
    import winreg
    for _name, subkey, kind in BROWSERS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{subkey}\\{HOST_NAME}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(_manifest_path(kind)))


def unregister() -> None:
    """Afmelden; laat een registratie van een ander programma (KeePassXC) staan."""
    if sys.platform != "win32":
        return
    import winreg
    ours = str(_manifest_dir()).lower()
    for _name, subkey, _kind in BROWSERS:
        value = _read_value(subkey)
        if value and value.lower().startswith(ours):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, f"{subkey}\\{HOST_NAME}")
            except OSError:
                pass
