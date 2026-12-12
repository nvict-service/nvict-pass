# -*- coding: utf-8 -*-
"""Instellingen van NVict Pass (JSON in %APPDATA%\\NVict Pass)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .paths import roaming_dir

MAX_RECENT = 8


@dataclass
class RecentDatabase:
    path: str
    keyfile: str = ""          # pad naar het sleutelbestand (nooit de inhoud)
    use_hello: bool = False


@dataclass
class Settings:
    language: str = "auto"       # auto / nl / en
    theme: str = "system"        # system / light / dark
    autolock_minutes: int = 5    # 0 = nooit
    clipboard_seconds: int = 30
    hello_days: int = 7
    lock_on_minimize: bool = False
    check_updates: bool = True
    recent: list[RecentDatabase] = field(default_factory=list)

    # ---------------------------------------------------------------- opslag

    @staticmethod
    def _file() -> Path:
        return roaming_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(cls._file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        settings = cls()
        for key, value in data.items():
            if key == "recent":
                settings.recent = [
                    RecentDatabase(**{k: v for k, v in item.items() if k in RecentDatabase.__dataclass_fields__})
                    for item in value if isinstance(item, dict) and item.get("path")
                ]
            elif key in cls.__dataclass_fields__:
                setattr(settings, key, value)
        return settings

    def save(self) -> None:
        path = self._file()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    # ---------------------------------------------------------------- recent

    def find_recent(self, path: str) -> RecentDatabase | None:
        key = str(Path(path)).lower()
        for item in self.recent:
            if str(Path(item.path)).lower() == key:
                return item
        return None

    def remember(self, path: str, keyfile: str | None = None, use_hello: bool | None = None) -> RecentDatabase:
        item = self.find_recent(path) or RecentDatabase(path=str(Path(path)))
        if keyfile is not None:
            item.keyfile = keyfile
        if use_hello is not None:
            item.use_hello = use_hello
        self.recent = [r for r in self.recent if r is not item]
        self.recent.insert(0, item)
        del self.recent[MAX_RECENT:]
        self.save()
        return item

    def forget(self, path: str) -> None:
        item = self.find_recent(path)
        if item:
            self.recent.remove(item)
            self.save()
