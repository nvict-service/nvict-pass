# -*- coding: utf-8 -*-
"""Schermafbeeldingen van NVict Pass voor de Microsoft Store en de website.

Start het echte programma (zonder zichtbaar venster) met een testdatabase vol verzonnen items en bewaart het venster
als png. Er komen nooit echte wachtwoorden of gegevens van klanten in: alles hieronder is verzonnen.

    python tools/make_screenshots.py <uitvoermap> [nl|en]

Instellingen en de testdatabase staan in een tijdelijke map; de eigen instellingen van de pc blijven ongemoeid.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tmp = tempfile.mkdtemp(prefix="nvpass-shots-")
for _name in ("APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):
    os.environ[_name] = _tmp
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    # Zonder zichtbaar venster kent Qt de lettertypen van Windows niet (alle tekst wordt dan een blokje)
    os.environ.setdefault("QT_QPA_FONTDIR", str(Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from nvict_pass.core.settings import Settings  # noqa: E402
from nvict_pass.core.vault import CustomField, Vault, composite_key  # noqa: E402
from nvict_pass.ui import theme  # noqa: E402
from nvict_pass.ui.i18n import set_language  # noqa: E402

SIZE = (1440, 900)

# (groep, titel, gebruikersnaam, website, notitie, labels, vastgezet) - alles verzonnen
ITEMS = {
    "nl": [
        ("Privé", "Webwinkel De Hoek", "sanne@voorbeeld.nl", "https://www.webwinkel-dehoek.example", "", ["winkelen"], True),
        ("Privé", "Streaming Filmhuis", "sanne@voorbeeld.nl", "https://filmhuis.example", "Gezinsabonnement", [], False),
        ("Privé", "Sportschool Noord", "s.devries", "https://sportschoolnoord.example", "", [], False),
        ("Privé", "Bibliotheek", "20417733", "https://bibliotheek.example", "Pasnummer staat achterop de pas", [], False),
        ("Privé", "Fotoalbum online", "sanne@voorbeeld.nl", "https://fotoalbum.example", "", [], False),
        ("Privé", "Reisplanner", "sanne.devries", "https://reisplanner.example", "", ["reizen"], False),
        ("Privé", "Wifi thuis", "Thuisnetwerk", "", "Staat ook op de sticker onder de router", [], False),
        ("Geldzaken", "Bank", "sanne.devries", "https://mijn.bank.example", "", ["belangrijk"], True),
        ("Geldzaken", "Energieleverancier", "klant-58213", "https://mijn.energie.example", "", [], False),
        ("Geldzaken", "Zorgverzekering", "sanne@voorbeeld.nl", "https://mijn.zorg.example", "", [], False),
        ("Werk", "E-mail werk", "s.devries@bedrijf.example", "https://mail.bedrijf.example", "", ["werk"], False),
        ("Werk", "Urenregistratie", "s.devries", "https://uren.bedrijf.example", "", ["werk"], False),
        ("Werk", "Wifi kantoor", "Kantoor-gasten", "", "Wachtwoord wisselt elk kwartaal", ["werk"], False),
    ],
    "en": [
        ("Personal", "Corner Web Shop", "sam@example.com", "https://www.cornershop.example", "", ["shopping"], True),
        ("Personal", "Movie Streaming", "sam@example.com", "https://movies.example", "Family plan", [], False),
        ("Personal", "Northside Gym", "s.miller", "https://northsidegym.example", "", [], False),
        ("Personal", "Library", "20417733", "https://library.example", "Card number is on the back of the card", [], False),
        ("Personal", "Online photo album", "sam@example.com", "https://photoalbum.example", "", [], False),
        ("Personal", "Trip planner", "sam.miller", "https://tripplanner.example", "", ["travel"], False),
        ("Personal", "Home Wi-Fi", "Home network", "", "Also on the sticker under the router", [], False),
        ("Money", "Bank", "sam.miller", "https://my.bank.example", "", ["important"], True),
        ("Money", "Energy supplier", "customer-58213", "https://my.energy.example", "", [], False),
        ("Money", "Health insurance", "sam@example.com", "https://my.health.example", "", [], False),
        ("Work", "Work e-mail", "s.miller@company.example", "https://mail.company.example", "", ["work"], False),
        ("Work", "Time sheets", "s.miller", "https://hours.company.example", "", ["work"], False),
        ("Work", "Office Wi-Fi", "Office-guests", "", "Password changes every quarter", ["work"], False),
    ],
}
PASSWORDS = ["Tulp-Fiets-Regen-48", "kV7#pLm2!qRz9wXc", "Maan-Koffie-Brug-17", "x9$Hd3!nPq7&Lw2Z", "Zomer-Kaas-Trein-63"]


def build_vault(folder: Path, lang: str) -> tuple[Vault, dict[str, str]]:
    name = "Voorbeeld" if lang == "nl" else "Example"
    vault = Vault.create(folder / f"{name}.kdbx", composite_key("alleen-voor-schermafbeeldingen"), name)
    groups: dict[str, str] = {}
    ids: dict[str, str] = {}
    for i, (group, title, user, url, notes, tags, pinned) in enumerate(ITEMS[lang]):
        if group not in groups:
            groups[group] = vault.add_group(None, group)
        fields = [CustomField("PIN" if lang == "en" else "Pincode", "4071", True)] if title == "Bank" else None
        uid = vault.add(title, user, PASSWORDS[i % len(PASSWORDS)], url, notes, fields=fields, group=groups[group], tags=tags)
        if pinned:
            vault.set_favorite(uid, True)
        ids[title] = uid
        ids["group:" + title] = groups[group]
    return vault, ids


def grab(widget, target: Path) -> QPixmap:
    QApplication.processEvents()
    QApplication.processEvents()
    pixmap = widget.grab()
    pixmap.save(str(target), "PNG")
    print("gemaakt:", target.name, f"{pixmap.width()}x{pixmap.height()}")
    return pixmap


def with_dialog(window, dialog, target: Path, min_width: int = 0) -> None:
    """Het venster met een dialoogvenster erboven, zoals het op het scherm staat."""
    QApplication.processEvents()
    base = window.grab()
    dialog.ensurePolished()
    dialog.adjustSize()
    hint = dialog.sizeHint()
    dialog.resize(max(hint.width(), min_width), hint.height())
    QApplication.processEvents()
    top = dialog.grab()
    painter = QPainter(base)
    painter.fillRect(base.rect(), QColor(0, 0, 0, 110))
    x, y = (base.width() - top.width()) // 2, (base.height() - top.height()) // 2
    painter.drawPixmap(QPoint(x, y), top)
    painter.setPen(QColor(128, 128, 128, 160))        # dunne rand, zoals het vensterkader
    painter.drawRect(x - 1, y - 1, top.width() + 1, top.height() + 1)
    painter.end()
    base.save(str(target), "PNG")
    print("gemaakt:", target.name, f"{base.width()}x{base.height()}")


def run(out: Path, lang: str) -> None:
    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    set_language(lang)
    from nvict_pass.ui import dialogs
    from nvict_pass.ui.main_window import MainWindow

    work = Path(tempfile.mkdtemp(prefix="db-", dir=_tmp))
    vault, ids = build_vault(work, lang)

    def window_for(mode: str, accent: str) -> "MainWindow":
        settings = Settings(theme=mode, accent=accent, language=lang, check_updates=False, close_to_tray=False,
                            allow_screenshots=True, autolock_minutes=0)
        theme.apply(app, mode, accent)
        w = MainWindow(settings)
        w.resize(*SIZE)
        w.show()
        tab = w.open_tab(str(vault.path))
        w._unlocked(tab, vault if not vault.locked else Vault.open(vault.path, vault.composite), "", False, False)
        w.resize(*SIZE)
        return w

    first = "Webwinkel De Hoek" if lang == "nl" else "Corner Web Shop"
    w = window_for("dark", "blue")
    w._show_vault(select=ids[first], group=ids["group:" + first])
    grab(w, out / "1-kluis-donker.png")

    entry = vault.get(ids[first])
    dialog = dialogs.EntryDialog(w, entry=entry, groups=vault.groups())
    with_dialog(w, dialog, out / "3-item-bewerken.png", 1100)
    dialog.deleteLater()

    generator = dialogs.GeneratorDialog(w)
    with_dialog(w, generator, out / "4-generator.png")
    generator.deleteLater()

    w.open_settings()
    grab(w, out / "5-instellingen.png")
    w.close_settings()
    w._quitting = True
    w.hide()

    w2 = window_for("light", "blue")
    w2._show_vault(select=ids["Bank"], group=ids["group:Bank"])
    grab(w2, out / "2-kluis-licht.png")
    w2._quitting = True
    w2.hide()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "nl")
