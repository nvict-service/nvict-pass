# -*- coding: utf-8 -*-
"""De 69 standaardpictogrammen van KeePass (zelfde nummers), als symbool.

Dezelfde lijst staat in android/.../ui/EntryIcons.kt, zodat Windows en Android hetzelfde tonen.
"""
from __future__ import annotations

KEEPASS_ICONS = [
    "🔑", "🌐", "⚠️", "🗄️", "📂", "💬", "🧩", "📝", "🔌", "👤",
    "📄", "📷", "📡", "🗝️", "⚡", "📠", "🌟", "💿", "🖥️", "✉️",
    "⚙️", "📋", "📃", "📺", "🔋", "📬", "💾", "🗃️", "❓", "🔐",
    "⌨️", "🖨️", "🗂️", "▶️", "🛠️", "💻", "🗜️", "🏦", "💽", "🕒",
    "🔎", "🚩", "🧠", "🗑️", "🗒️", "⛔", "ℹ️", "📦", "📁", "📂",
    "🗃️", "🔓", "🔒", "✅", "🖊️", "🖼️", "📖", "📜", "👤", "🔧",
    "🏠", "⭐", "🐧", "✒️", "🍎", "📚", "💶", "🏅", "📱",
]
FOLDER_ICON = 48


def symbol(index: int) -> str:
    return KEEPASS_ICONS[index] if 0 <= index < len(KEEPASS_ICONS) else KEEPASS_ICONS[0]
