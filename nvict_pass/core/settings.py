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
    favorite: bool = False     # vast op het beginscherm en in "Andere database"


@dataclass
class Settings:
    language: str = "auto"       # auto / nl / en
    theme: str = "system"        # system / light / dark / black (echt zwart)
    accent: str = "blue"         # blue / purple / green / orange / red / graphite (zelfde als Android)
    text_size: str = "normal"    # small / normal / large / xlarge
    density: str = "normal"      # compact / normal / comfortable (hoogte van de regels in de lijst)
    list_details: str = "both"   # welke kolommen naast de titel: both / username / website / none
    icon_style: str = "letter"   # letter (gekleurd rondje) / keepass (eenvoudig pictogram, kiezen bij Bewerken)
    sort: str = "name"           # name / modified / used / created
    favorites_top: bool = True   # vastgezette items bovenaan
    detail_position: str = "right"  # gegevens van het gekozen item: right / bottom / hidden
    readable_passwords: bool = True  # cijfers en tekens gekleurd, vaste letterbreedte
    #: laatst gebruikt (gekopieerd, geopend) per item-UUID, alleen op deze pc: {uuid: unix-tijd}
    used_at: dict = field(default_factory=dict)
    auto_backup_dir: str = ""    # map voor de automatische back-up; leeg = uit
    allow_screenshots: bool = False  # vensters zichtbaar in schermafbeeldingen/-opnames en bij schermdelen
    keep_screen_on: bool = True  # scherm aan houden zolang er een wachtwoord getoond wordt
    qr_codes: bool = False       # knop om de gegevens van een item als QR-code te tonen (voor een andere telefoon)
    autolock_minutes: int = 5    # 0 = nooit
    clipboard_seconds: int = 30
    hello_days: int = 7          # 0 = nooit meer om het hoofdwachtwoord vragen
    hello_days_last: int = 7     # om terug te zetten als "nooit" weer uit gaat
    browser_integration: bool = False  # koppeling met de browserextensie KeePassXC-Browser
    #: gekoppelde browsers per database: {databasehash: {naam: publieke id-sleutel}} (geen geheimen)
    browser_keys: dict = field(default_factory=dict)  # alleen nog om oude koppelingen naar de database te verhuizen
    current_group: str = ""      # laatst geopende groep (per sessie, niet per database)
    lock_on_minimize: bool = False
    close_to_tray: bool = True   # het kruisje verbergt het venster (systeemvak); het programma blijft actief
    unlock_on_autostart: bool = True   # gestart door Windows: meteen om ontgrendelen vragen
    check_updates: bool = True
    #: databases die als tabblad open stonden (paden, in volgorde) en welk tabblad vooraan stond
    open_tabs: list = field(default_factory=list)
    active_tab: int = 0
    #: laatste grootte en plaats van het hoofdvenster op deze pc: {w, h, x, y, max}
    window: dict = field(default_factory=dict)
    recent: list[RecentDatabase] = field(default_factory=list)

    def mark_used(self, uid: str) -> None:
        import time
        self.used_at[uid] = int(time.time())
        if len(self.used_at) > 500:
            for old in sorted(self.used_at, key=self.used_at.get)[: len(self.used_at) - 500]:
                del self.used_at[old]
        self.save()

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
        others = [r for r in self.recent if r is not item]
        # Favorieten vallen nooit uit de lijst; van de rest blijven er MAX_RECENT staan
        keep = {id(r) for r in [r for r in others if r.favorite] + [r for r in others if not r.favorite][:MAX_RECENT]}
        self.recent = [item] + [r for r in others if id(r) in keep]
        self.save()
        return item

    def set_favorite(self, path: str, favorite: bool) -> None:
        item = self.find_recent(path)
        if item:
            item.favorite = favorite
            self.save()

    def forget(self, path: str) -> None:
        item = self.find_recent(path)
        if item:
            self.recent.remove(item)
            self.save()
