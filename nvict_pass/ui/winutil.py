# -*- coding: utf-8 -*-
"""Kleine Windows-functies: vensters verbergen voor schermopnames en het scherm aan houden."""
from __future__ import annotations

import sys

WDA_NONE = 0x0
WDA_MONITOR = 0x1
WDA_EXCLUDEFROMCAPTURE = 0x11     # Windows 10 2004 en nieuwer: venster helemaal weg uit opnames

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

_display_kept = False


def set_capture_hidden(widget, hidden: bool) -> None:
    """Venster niet laten vastleggen door schermafbeeldingen, schermopnames en schermdelen (of weer wel)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(widget.winId())
        user32 = ctypes.windll.user32
        if not hidden:
            user32.SetWindowDisplayAffinity(hwnd, WDA_NONE)
        elif not user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE):
            user32.SetWindowDisplayAffinity(hwnd, WDA_MONITOR)  # oudere Windows: zwart in opnames
    except Exception:
        pass


def keep_display_on(on: bool) -> None:
    """Scherm aan houden (geen slaapstand of screensaver) zolang `on`; daarna weer gewoon."""
    global _display_kept
    if on == _display_kept:
        return
    _display_kept = on
    if sys.platform != "win32":
        return
    try:
        import ctypes
        flags = ES_CONTINUOUS | ((ES_DISPLAY_REQUIRED | ES_SYSTEM_REQUIRED) if on else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except Exception:
        pass


def display_kept() -> bool:
    return _display_kept
