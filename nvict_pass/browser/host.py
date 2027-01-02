# -*- coding: utf-8 -*-
"""Native-messaging-host voor KeePassXC-Browser: de browser start dit programma en praat er via
stdin/stdout mee (4 bytes lengte + JSON). Draait als NVict_Pass_Browser.exe naast NVict Pass."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import protocol


def _start_window() -> None:
    """NVict Pass openen als de extensie om ontgrendelen vraagt en het venster nog niet draait."""
    folder = Path(sys.executable).resolve().parent
    for name in ("NVict Pass.exe", "NVict_Pass.exe"):
        exe = folder / name
        if exe.exists():
            try:
                flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                subprocess.Popen([str(exe)], creationflags=flags, close_fds=True)
            except OSError:
                pass
            return


def _backend(action, data, client_key, trigger_unlock):
    try:
        return protocol.ask_window(action, data, client_key, trigger_unlock)
    except protocol.BackendError as exc:
        if exc.code == protocol.ERR_DATABASE_NOT_OPENED and trigger_unlock:
            _start_window()
        raise


def main() -> int:
    if "--unregister" in sys.argv:
        from . import register
        register.unregister()
        return 0
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    if sys.platform == "win32":
        import msvcrt
        msvcrt.setmode(stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(stdout.fileno(), os.O_BINARY)
    session = protocol.Session()
    while True:
        try:
            request = protocol.read_frame(stdin)
        except ValueError:
            return 1
        if request is None:
            return 0  # browser heeft de verbinding gesloten
        try:
            reply = session.handle(request, _backend)
        except Exception as exc:  # nooit vastlopen: de extensie wacht anders eindeloos
            reply = protocol.error(str(request.get("action", "")), protocol.ERR_UNKNOWN, str(exc))
        protocol.write_frame(stdout, reply)


if __name__ == "__main__":
    sys.exit(main())
