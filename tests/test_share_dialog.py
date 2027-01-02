# -*- coding: utf-8 -*-
"""Het venster Eenmalig delen, zonder scherm."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
widgets = pytest.importorskip("PySide6.QtWidgets")

from nvict_pass.core.vault import EntryData  # noqa: E402
from nvict_pass.ui import dialogs  # noqa: E402
from nvict_pass.ui.pages import DetailPanel  # noqa: E402

ENTRY = EntryData("u", "Router", "beheer", "Geheim-47", "https://router.example.com")


@pytest.fixture(scope="module")
def app():
    return widgets.QApplication.instance() or widgets.QApplication([])


def test_choose_fields(app):
    dialog = dialogs.ShareOnceDialog(None, ENTRY)
    assert [value for _, value in dialog.chosen()] == ["beheer", "Geheim-47"]   # de website alleen na aanvinken
    for box, _, _ in dialog._boxes:
        box.setChecked(False)
    assert not dialog.share_button.isEnabled()


def test_button_only_with_the_program(app):
    def buttons(can_share):
        pane = DetailPanel()
        pane.can_share = can_share
        pane.show_entry(ENTRY)
        return [b.text() for b in pane.scroll.widget().findChildren(widgets.QPushButton)]

    assert len(buttons(True)) == len(buttons(False)) + 1
