# -*- coding: utf-8 -*-
"""Tweetalig (Nederlands/Engels): teksten staan direct in de code als T("nl", "en")."""
from __future__ import annotations

from PySide6.QtCore import QLocale

_language = "nl"


def set_language(setting: str) -> None:
    global _language
    if setting in ("nl", "en"):
        _language = setting
    else:
        _language = "nl" if QLocale.system().name().lower().startswith("nl") else "en"


def language() -> str:
    return _language


def T(nl: str, en: str | None = None) -> str:
    return en if (_language == "en" and en) else nl
