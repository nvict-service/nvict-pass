# -*- coding: utf-8 -*-
"""NVict Pass laten starten bij het aanmelden in Windows.

Eén regel in het register van de gebruiker (HKCU ...\\Run), geen beheerdersrechten nodig. Het programma start dan
geminimaliseerd en vergrendeld (parameter ``--autostart``). Werkt alleen in de geïnstalleerde versie van nvict.nl:
in de versie uit de Microsoft Store schermt Windows het register af.
"""
from __future__ import annotations

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "NVict Pass"
ARGUMENT = "--autostart"


def available() -> bool:
    """Alleen in het gebouwde programma op Windows (niet bij starten vanuit de broncode)."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def command() -> str:
    return f'"{sys.executable}" {ARGUMENT}'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE)
            return bool(value)
    except OSError:
        return False


def set_enabled(on: bool) -> None:
    """Zet de regel in het register of haalt hem weg. Gooit OSError als dat niet lukt."""
    if sys.platform != "win32":
        return
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(key, VALUE)
            except FileNotFoundError:
                pass
