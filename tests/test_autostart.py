# -*- coding: utf-8 -*-
import sys

from nvict_pass.core import autostart


def test_command_starts_minimized():
    assert autostart.command() == f'"{sys.executable}" --autostart'
    assert autostart.ARGUMENT in autostart.command()


def test_not_available_from_source():
    # Vanuit de broncode (niet gebouwd) wordt er niets in het register gezet
    assert autostart.available() is False
    if sys.platform != "win32":
        assert autostart.is_enabled() is False
        autostart.set_enabled(True)   # doet niets buiten Windows
