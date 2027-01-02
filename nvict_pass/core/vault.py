# -*- coding: utf-8 -*-
"""De versleutelde database (KDBX 4, KeePass-formaat).

Belangrijkste keuzes:
- Nieuwe databases: AES-256 met Argon2id (64 MiB, 5 rondes, 2 threads). Die
  instellingen zijn bewust vast, zodat ontgrendelen op een telefoon ook vlot gaat.
- Ontgrendelen gaat altijd via de samengestelde sleutel (wachtwoord + sleutelbestand).
  Zo kan Windows Hello die sleutel bewaren in plaats van het wachtwoord zelf.
- Opslaan is veilig: eerst controleren of het bestand intussen door een ander
  apparaat is gewijzigd (dan samenvoegen), daarna naar een tijdelijk bestand
  schrijven, dat controleren en pas dan het origineel vervangen. De vorige
  versie gaat naar de lokale back-upmap (laatste 5).
"""
from __future__ import annotations

import json
import base64
from copy import deepcopy
import hashlib
import io
import os
import re
import secrets
import time
import uuid as uuidlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import argon2
from lxml import etree
from pykeepass import PyKeePass
from pykeepass.exceptions import CredentialsError, HeaderChecksumError, PayloadChecksumError
from pykeepass.kdbx_parsing import KDBX
from pykeepass.kdbx_parsing.common import aes_kdf, compute_key_composite
from pykeepass.kdbx_parsing.kdbx4 import kdf_uuids
from pykeepass.pykeepass import BLANK_DATABASE_LOCATION, BLANK_DATABASE_PASSWORD

from . import autobackup, merge as mergemod, transfer
from . import icons as iconsmod
from . import passkeys as passkeysmod
from .paths import backups_dir

ARGON2_MEMORY = 64 * 1024 * 1024
ARGON2_ITERATIONS = 5
ARGON2_PARALLELISM = 2
BACKUPS_TO_KEEP = 5


class VaultError(Exception):
    """Algemene fout bij openen of opslaan."""


class WrongKeyError(VaultError):
    """Hoofdwachtwoord of sleutelbestand klopt niet."""


class NotADatabaseError(VaultError):
    """Het bestand is geen (leesbare) KeePass-database."""


class MasterKeyChangedElsewhere(VaultError):
    """Het bestand is op een ander apparaat met een andere sleutel opgeslagen."""


@dataclass
class CustomField:
    """Extra veld zoals KeePass dat kent (alles behalve titel, gebruikersnaam, wachtwoord, URL en notities)."""
    name: str
    value: str
    protected: bool = False


@dataclass
class AttachmentInfo:
    name: str
    size: int
    id: int


@dataclass
class NewAttachment:
    """Bijlage zoals hij na het bewerken moet zijn: een bestaande (``id``, ``data`` None) of een nieuwe (``data``)."""
    name: str
    id: int | None = None
    data: bytes | None = None


@dataclass
class EntryData:
    uuid: str
    title: str
    username: str
    password: str
    url: str
    modified: datetime | None = None
    notes: str = ""
    fields: list[CustomField] = field(default_factory=list)
    attachments: list[AttachmentInfo] = field(default_factory=list)
    group_uuid: str = ""
    #: pad van de groep zonder de hoofdgroep, bv. "Werk / Klanten"; leeg = hoofdgroep
    group_path: str = ""
    #: pictogram: plaats in icons.ICONS (0-68 = de nummers van KeePass, daarna de extra pictogrammen)
    icon: int = 0
    #: eigen pictogram uit de database (UUID zoals in het bestand); gaat voor ``icon``
    custom_icon: str = ""
    favorite: bool = False
    #: passkey in dit item: de website (relying party) en gebruikersnaam; "" = geen passkey
    passkey_rp: str = ""
    passkey_user: str = ""
    tags: list[str] = field(default_factory=list)
    #: verloopdatum (None = verloopt niet)
    expires: datetime | None = None
    created: datetime | None = None
    #: wanneer het huidige wachtwoord is ingesteld (uit de geschiedenis)
    password_changed: datetime | None = None
    history_count: int = 0


@dataclass
class TrashItem:
    uuid: str
    title: str
    subtitle: str
    is_group: bool


@dataclass
class GroupData:
    uuid: str
    name: str
    parent: str | None
    #: volledig pad zonder de hoofdgroep; leeg voor de hoofdgroep zelf
    path: str
    depth: int
    entry_count: int
    group_count: int
    icon: int = 48
    custom_icon: str = ""
    #: eigen kleur van de groep (#rrggbb) of ""
    color: str = ""


@dataclass
class HistoryVersion:
    """Een eerdere versie van een item; ``index`` 0 = de meest recente eerdere versie."""
    index: int
    modified: datetime | None
    title: str
    username: str
    password: str
    url: str
    notes: str


#: "niet wijzigen" voor update(expires=...)
KEEP = object()


@dataclass
class SaveResult:
    merged: bool = False
    merge: mergemod.MergeResult | None = None


@dataclass
class MergePreview:
    """Wat samenvoegen met een ander bestand oplevert; er is dan nog niets gewijzigd (zie Vault.preview_merge)."""
    path: Path
    #: titels van items die erbij komen, een nieuwere versie (of andere groep) krijgen of uit de lijst verdwijnen
    added: list[str]
    changed: list[str]
    removed: list[str]
    #: nieuwe groepen (volledig pad)
    groups: list[str]
    #: False = geen kopie van deze database maar een andere database
    same_database: bool
    fingerprint: str
    _data: bytes = field(repr=False, default=b"")
    _composite: bytes = field(repr=False, default=b"")

    @property
    def empty(self) -> bool:
        return not (self.added or self.changed or self.removed or self.groups)

    def unchanged(self) -> bool:
        """Is het andere bestand nog precies wat er is samengevoegd? (controle vóór het weggooien)"""
        try:
            return _digest(self.path.read_bytes()) == self.fingerprint
        except OSError:
            return False


# ------------------------------------------------------------------ sleutels

def composite_key(password: str, keyfile_bytes: bytes | None = None) -> bytes:
    """De samengestelde sleutel zoals KeePass hem berekent."""
    keyfile = io.BytesIO(keyfile_bytes) if keyfile_bytes else None
    # Leeg wachtwoord met sleutelbestand = alleen sleutelbestand (zoals KeePass en KeePassXC)
    return compute_key_composite(password=password if (password or not keyfile) else None, keyfile=keyfile)


def _transform(kdbx, composite: bytes) -> bytes:
    header = kdbx.header.value
    if header.major_version >= 4:
        params = header.dynamic_header.kdf_parameters.data.dict
        kdf = params["$UUID"].value
        if kdf in (kdf_uuids["argon2"], kdf_uuids["argon2id"]):
            return argon2.low_level.hash_secret_raw(
                secret=composite,
                salt=params["S"].value,
                hash_len=32,
                type=argon2.low_level.Type.ID if kdf == kdf_uuids["argon2id"] else argon2.low_level.Type.D,
                time_cost=params["I"].value,
                memory_cost=params["M"].value // 1024,
                parallelism=params["P"].value,
                version=params["V"].value,
            )
        if kdf == kdf_uuids["aeskdf"]:
            return aes_kdf(params["S"].value, params["R"].value, composite)
        raise VaultError("Onbekende sleutelafleiding in dit bestand.")
    dyn = header.dynamic_header
    return aes_kdf(dyn.transform_seed.data, dyn.transform_rounds.data, composite)


def _load(data: bytes, composite: bytes) -> PyKeePass:
    try:
        header_only = KDBX.parse_stream(
            io.BytesIO(data), password=None, keyfile=None, transformed_key=None, decrypt=False
        )
    except Exception as exc:  # construct geeft diverse fouten bij een vreemd bestand
        raise NotADatabaseError("Dit bestand is geen KeePass-database.") from exc
    transformed = _transform(header_only, composite)
    try:
        return PyKeePass(io.BytesIO(data), transformed_key=transformed)
    except CredentialsError as exc:
        raise WrongKeyError("Het hoofdwachtwoord of het sleutelbestand klopt niet.") from exc
    except (HeaderChecksumError, PayloadChecksumError) as exc:
        raise NotADatabaseError("Het bestand is beschadigd of geen KeePass-database.") from exc


def _build(kp: PyKeePass, composite: bytes) -> bytes:
    """Versleutel de database met verse zouten en IV's."""
    header = kp.kdbx.header.value
    if header.major_version >= 4:
        header.dynamic_header.kdf_parameters.data.dict["S"].value = secrets.token_bytes(32)
    else:
        header.dynamic_header.transform_seed.data = secrets.token_bytes(32)
    transformed = _transform(kp.kdbx, composite)
    buffer = io.BytesIO()
    kp.save(buffer, transformed_key=transformed)  # pykeepass vernieuwt master seed en IV's
    return buffer.getvalue()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ bestanden

def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    # Een sync-programma (OneDrive, Google Drive, ...) kan het bestand heel even
    # vasthouden. Dan een paar keer opnieuw proberen.
    last_error: Exception | None = None
    for _ in range(10):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.3)
    try:
        os.remove(tmp)
    except OSError:
        pass
    raise VaultError(f"Kan {path.name} niet opslaan: het bestand is in gebruik.") from last_error


def _backup(path: Path, data: bytes) -> None:
    tag = hashlib.sha256(str(path.resolve()).lower().encode("utf-8")).hexdigest()[:8]
    folder = backups_dir() / f"{_safe_name(path.stem)}-{tag}"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
    (folder / f"{_safe_name(path.stem)} {stamp}.kdbx").write_bytes(data)
    backups = sorted(folder.glob("*.kdbx"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[BACKUPS_TO_KEEP:]:
        try:
            old.unlink()
        except OSError:
            pass


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w\- ]", "_", name).strip() or "database"


# ------------------------------------------------------------------ Vault

class Vault:
    #: map voor de automatische back-up (zie autobackup.py); None = uit
    auto_backup_dir: Path | None = None
    #: tijd en fout van de laatste automatische back-up (voor de instellingen)
    auto_backup_error: str = ""

    def __init__(self, path: Path, kp: PyKeePass, composite: bytes, fingerprint: str):
        self.path = Path(path)
        self._kp = kp
        self._composite = bytearray(composite)
        self._fingerprint = fingerprint

    # --- openen en aanmaken ------------------------------------------------

    @classmethod
    def open(cls, path: str | Path, composite: bytes) -> "Vault":
        path = Path(path)
        try:
            data = path.read_bytes()
        except FileNotFoundError as exc:
            raise VaultError(f"Het bestand {path} bestaat niet (meer).") from exc
        kp = _load(data, composite)
        return cls(path, kp, composite, _digest(data))

    @classmethod
    def create(cls, path: str | Path, composite: bytes, name: str) -> "Vault":
        path = Path(path)
        kp = PyKeePass(BLANK_DATABASE_LOCATION, password=BLANK_DATABASE_PASSWORD)
        params = kp.kdbx.header.value.dynamic_header.kdf_parameters.data.dict
        params["$UUID"].value = kdf_uuids["argon2id"]
        params["M"].value = ARGON2_MEMORY
        params["I"].value = ARGON2_ITERATIONS
        params["P"].value = ARGON2_PARALLELISM
        params["V"].value = 0x13
        kp.database_name = name
        kp.root_group.name = name
        meta = kp.tree.getroot().find("Meta")
        recycle = meta.find("RecycleBinEnabled")
        if recycle is not None:
            recycle.text = "False"
        generator = meta.find("Generator")
        if generator is not None:
            generator.text = "NVict Pass"
        data = _build(kp, composite)
        _load(data, composite)  # controle: is het resultaat te openen?
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write(path, data)
        return cls(path, _load(data, composite), composite, _digest(data))

    # --- eigenschappen -----------------------------------------------------

    @property
    def name(self) -> str:
        return self._kp.database_name or self.path.stem

    def composite(self) -> bytes:
        return bytes(self._composite)

    def lock(self) -> None:
        """Sleutel uit het geheugen wissen (zo goed als Python dat toelaat)."""
        for i in range(len(self._composite)):
            self._composite[i] = 0
        self._kp = None

    @property
    def locked(self) -> bool:
        return self._kp is None

    # --- browserkoppelingen -------------------------------------------------

    def browser_keys(self) -> dict[str, str]:
        """Gekoppelde browsers (naam → sleutel). Staan zoals bij KeePassXC versleuteld in de database zelf
        (Meta/CustomData "KPXC_BROWSER_<naam>"), niet in een instellingenbestand dat andere programma's kunnen lezen."""
        out: dict[str, str] = {}
        data = self._kp.tree.getroot().find("Meta/CustomData")
        if data is not None:
            for item in data.findall("Item"):
                key = item.findtext("Key") or ""
                if key.startswith(BROWSER_PREFIX):
                    out[key[len(BROWSER_PREFIX):]] = item.findtext("Value") or ""
        return out

    def set_browser_key(self, name: str, key: str | None) -> None:
        """Browserkoppeling opslaan of (met None) weghalen."""
        _set_custom_data(self._kp.tree.getroot().find("Meta"), BROWSER_PREFIX + name, key)
        self.save()

    def browser_sites(self, uid: str) -> set[str]:
        """Websites waarvoor de browser de gegevens van dit item mag opvragen (door de gebruiker toegestaan).
        Opgeslagen zoals KeePassXC dat doet: CustomData "KeePassXC-Browser Settings" met een lijst "Allow"."""
        raw = _custom_data(self._find(uid)._element, BROWSER_SETTINGS)
        try:
            allowed = json.loads(raw or "{}").get("Allow") or []
        except (ValueError, AttributeError):
            allowed = []
        return {str(host).lower() for host in allowed if host}

    def allow_browser_site(self, uids: list[str], site: str) -> None:
        """Onthouden dat de browser deze items voor `site` mag opvragen. Eén keer opslaan voor alle items."""
        changed = False
        for uid in uids:
            entry = self._find(uid)
            raw = _custom_data(entry._element, BROWSER_SETTINGS)
            try:
                settings = json.loads(raw or "{}")
                if not isinstance(settings, dict):
                    settings = {}
            except ValueError:
                settings = {}
            allowed = [str(h) for h in (settings.get("Allow") or []) if h]
            if site.lower() in (h.lower() for h in allowed):
                continue
            settings["Allow"] = allowed + [site.lower()]
            settings.setdefault("Deny", [])
            settings.setdefault("Realm", "")
            _set_custom_data(entry._element, BROWSER_SETTINGS, json.dumps(settings))
            entry.touch(modify=True)
            changed = True
        if changed:
            self.save()

    # --- lezen -------------------------------------------------------------

    def _bin(self):
        group = self._kp.recyclebin_group
        if group is None or group.uuid == self._kp.root_group.uuid:
            return None
        return group

    def _bin_enabled(self) -> bool:
        el = self._kp.tree.getroot().find("Meta/RecycleBinEnabled")
        return el is not None and (el.text or "").strip().lower() == "true"

    def _walk(self):
        """(groep, pad, diepte) in boomvolgorde, zonder de prullenbak."""
        bin_group = self._bin()
        bin_uuid = bin_group.uuid if bin_group is not None else None

        def go(group, path, depth):
            if bin_uuid is not None and group.uuid == bin_uuid:
                return
            yield group, path, depth
            for child in sorted(group.subgroups, key=lambda g: (g.name or "").lower()):
                child_path = (child.name or "") if not path else f"{path} / {child.name or ''}"
                yield from go(child, child_path, depth + 1)

        yield from go(self._kp.root_group, "", 0)

    @property
    def root_uuid(self) -> str:
        return str(self._kp.root_group.uuid)

    def groups(self) -> list[GroupData]:
        bin_group = self._bin()
        bin_uuid = bin_group.uuid if bin_group is not None else None
        result = []
        ids = self._icon_ids()
        for group, path, depth in self._walk():
            parent = group.parentgroup
            result.append(GroupData(
                uuid=str(group.uuid), name=group.name or "", path=path, depth=depth,
                parent=str(parent.uuid) if parent is not None else None,
                entry_count=len(group.entries),
                group_count=sum(1 for g in group.subgroups if g.uuid != bin_uuid),
                icon=iconsmod.resolve(_icon_of(group._element, 48), _custom_data(group._element, iconsmod.ICON_KEY) or ""),
                custom_icon=self._custom_icon_id(group._element, ids),
                color=_custom_data(group._element, GROUP_COLOR) or "",
            ))
        return result

    def entries(self) -> list[EntryData]:
        result = []
        ids = self._icon_ids()
        for group, path, _depth in self._walk():
            result.extend(self._with_icon(_to_data(e, str(group.uuid), path), e, ids) for e in group.entries)
        result.sort(key=lambda e: (e.title or "").lower())
        return result

    def _find(self, uid: str):
        entry = self._kp.find_entries(uuid=uuidlib.UUID(uid), first=True)
        if entry is None:
            raise VaultError("Dit item bestaat niet meer (misschien verwijderd op een ander apparaat).")
        return entry

    def _find_group(self, uid: str | None):
        if not uid:
            return self._kp.root_group
        group = self._kp.find_groups(uuid=uuidlib.UUID(uid), first=True)
        if group is None:
            raise VaultError("Deze groep bestaat niet meer (misschien verwijderd op een ander apparaat).")
        return group

    def get(self, uid: str) -> EntryData:
        entry = self._find(uid)
        paths = {str(g.uuid): p for g, p, _d in self._walk()}
        group_uuid = str(entry.group.uuid)
        return self._with_icon(_to_data(entry, group_uuid, paths.get(group_uuid, "")), entry)

    # --- pictogrammen --------------------------------------------------------

    def _icons(self) -> dict[str, bytes]:
        """Eigen pictogrammen uit Meta/CustomIcons: {UUID-tekst: afbeelding}."""
        root = self._kp.tree.getroot()
        icons = {}
        for el in root.findall("Meta/CustomIcons/Icon"):
            uid = (el.findtext("UUID") or "").strip()
            data = (el.findtext("Data") or "").strip()
            if uid and data:
                try:
                    icons[uid] = base64.b64decode(data)
                except ValueError:
                    pass
        return icons

    def custom_icon(self, icon_id: str) -> bytes | None:
        """De afbeelding (meestal PNG) van een eigen pictogram, of None."""
        if not icon_id:
            return None
        return self._icons().get(icon_id)

    def _icon_ids(self) -> set[str]:
        root = self._kp.tree.getroot()
        return {(el.findtext("UUID") or "").strip() for el in root.findall("Meta/CustomIcons/Icon")} - {""}

    def _custom_icon_id(self, element, ids: set[str] | None = None) -> str:
        uid = (element.findtext("CustomIconUUID") or "").strip()
        if not uid:
            return ""
        return uid if uid in (self._icon_ids() if ids is None else ids) else ""

    def _with_icon(self, data: EntryData, entry, ids: set[str] | None = None) -> EntryData:
        data.icon = iconsmod.resolve(_icon_of(entry._element, 0), _custom_data(entry._element, iconsmod.ICON_KEY) or "")
        data.custom_icon = self._custom_icon_id(entry._element, ids)
        return data

    def attachment(self, uid: str, attachment_id: int) -> tuple[str, bytes]:
        for att in self._find(uid).attachments:
            if att.id == attachment_id:
                return att.filename or "bijlage", att.data or b""
        raise VaultError("Deze bijlage bestaat niet meer.")

    # --- items -------------------------------------------------------------

    def add(self, title: str, username: str, password: str, url: str, notes: str = "",
            fields: list[CustomField] | None = None, group: str | None = None, icon: int = 0,
            tags: list[str] | None = None, expires: datetime | None = None,
            attachments: list[NewAttachment] | None = None) -> str:
        entry = self._kp.add_entry(
            self._find_group(group), title or "", username or "", password or "", url=url or None,
            notes=notes or None, force_creation=True,
        )
        _set_icon(entry._element, icon)
        if tags:
            entry.tags = _clean_tags(tags)
        _set_expiry(entry, expires)
        for f in fields or []:
            if f.name and f.name not in _RESERVED:
                entry.set_custom_property(f.name, f.value or "", protect=f.protected)
        if attachments:
            self._set_attachments(entry, attachments)
        self.save()
        return str(entry.uuid)

    def update(self, uid: str, title: str, username: str, password: str, url: str,
               notes: str | None = None, fields: list[CustomField] | None = None,
               group: str | None = None, icon: int | None = None, tags: list[str] | None = None,
               expires=KEEP, attachments: list[NewAttachment] | None = None) -> None:
        """``icon`` = nieuw pictogram (plaats in icons.ICONS; vervangt ook een eigen pictogram); None = ongewijzigd.
        ``tags`` None = ongewijzigd; ``expires`` KEEP = ongewijzigd, None = verloopt niet.
        ``attachments`` = alle bijlagen zoals ze moeten worden (bestaande met id, nieuwe met data); None = ongewijzigd."""
        entry = self._find(uid)
        current = self._with_icon(_to_data(entry), entry)
        icon_changed = icon is not None and 0 <= icon < len(iconsmod.ICONS) and (icon != current.icon or bool(current.custom_icon))
        new_tags = current.tags if tags is None else _clean_tags(tags)
        expires_changed = expires is not KEEP and _minute(expires) != _minute(current.expires)
        new_notes = current.notes if notes is None else notes
        new_fields = current.fields if fields is None else [f for f in fields if f.name and f.name not in _RESERVED]
        changed = (current.title, current.username, current.password, current.url, current.notes) != (
            title or "", username or "", password or "", url or "", new_notes or ""
        ) or _field_key(current.fields) != _field_key(new_fields) or icon_changed or new_tags != current.tags \
            or expires_changed or (attachments is not None and _attachment_key(entry) != [(a.id, a.name) for a in attachments]
                                   or any(a.data is not None for a in attachments or []))
        target = self._find_group(group) if group else None
        moved = target is not None and target.uuid != entry.group.uuid
        if not changed and not moved:
            return
        if changed:
            entry.save_history()
            entry.title = title or ""
            entry.username = username or ""
            entry.password = password or ""
            entry.url = url or ""
            entry.notes = new_notes or ""
            for name in list(entry.custom_properties):
                if not passkeysmod.is_passkey_field(name):   # een passkey blijft bij bewerken gewoon staan
                    entry.delete_custom_property(name)
            for f in new_fields:
                entry.set_custom_property(f.name, f.value or "", protect=f.protected)
            if icon_changed:
                _set_icon(entry._element, icon)
            if new_tags != current.tags:
                entry.tags = new_tags
            if expires_changed:
                _set_expiry(entry, expires)
            if attachments is not None:
                self._set_attachments(entry, attachments)
            entry.touch(modify=True)
        if moved:
            _move(self._kp, entry._element, target._element)
        self.save()

    def set_favorite(self, uid: str, favorite: bool) -> None:
        """Vastzetten bovenaan de lijst; reist mee naar andere apparaten (zonder geschiedenis)."""
        entry = self._find(uid)
        if bool(_custom_data(entry._element, FAVORITE)) == favorite:
            return
        _set_custom_data(entry._element, FAVORITE, "1" if favorite else None)
        entry.touch(modify=True)
        self.save()

    # --- passkeys --------------------------------------------------------------

    def passkeys(self) -> list:
        """Alle passkeys in de kluis (zonder de prullenbak)."""
        found = []
        for _group, _path, _depth in self._walk():
            for e in _group.entries:
                p = passkeysmod.from_fields(str(e.uuid), e.title or "", {k: v or "" for k, v in e.custom_properties.items()})
                if p is not None:
                    found.append(p)
        return found

    def add_passkey(self, reg, origin: str, entry_uid: str | None = None) -> str:
        """Nieuwe passkey opslaan: in een bestaand item (``entry_uid``) of als nieuw item in de groep "Passkeys"."""
        if entry_uid:
            entry = self._find(entry_uid)
            entry.save_history()
        else:
            group = next((g for g in self._kp.root_group.subgroups if g.name == passkeysmod.GROUP), None)
            if group is None:
                group = self._kp.add_group(self._kp.root_group, passkeysmod.GROUP)
                _set_icon(group._element, iconsmod.index_of("vpn_key") or 13)
            entry = self._kp.add_entry(group, reg.rp_name or reg.rp_id, reg.username, "", url=origin or None,
                                       force_creation=True)
            _set_icon(entry._element, iconsmod.index_of("key") or 0)
        for name in [n for n in entry.custom_properties if passkeysmod.is_passkey_field(n)]:
            entry.delete_custom_property(name)
        for name, value in reg.fields().items():
            entry.set_custom_property(name, value, protect=name in passkeysmod.PROTECTED)
        tags = _clean_tags(entry.tags or [])
        if passkeysmod.TAG.lower() not in (t.lower() for t in tags):
            entry.tags = tags + [passkeysmod.TAG]
        if not entry.username and reg.username:
            entry.username = reg.username
        entry.touch(modify=True)
        self.save()
        return str(entry.uuid)

    def remove_passkey(self, uid: str) -> None:
        """De passkey uit een item halen (de rest van het item blijft); de oude versie gaat naar de geschiedenis."""
        entry = self._find(uid)
        names = [n for n in entry.custom_properties if passkeysmod.is_passkey_field(n)]
        if not names:
            return
        entry.save_history()
        for name in names:
            entry.delete_custom_property(name)
        entry.tags = [t for t in _clean_tags(entry.tags or []) if t.lower() != passkeysmod.TAG.lower()]
        entry.touch(modify=True)
        self.save()

    def tags(self) -> list[str]:
        """Alle labels die in de database voorkomen (zonder de prullenbak), op naam."""
        found: dict[str, str] = {}
        for e in self.entries():
            for tag in e.tags:
                found.setdefault(tag.lower(), tag)
        return sorted(found.values(), key=str.lower)

    def history(self, uid: str) -> list[HistoryVersion]:
        """Eerdere versies van een item, nieuwste eerst."""
        entry = self._find(uid)
        versions = sorted(entry.history, key=lambda h: _aware(h.mtime) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        return [HistoryVersion(i, _aware(h.mtime), h.title or "", h.username or "", h.password or "", h.url or "", h.notes or "")
                for i, h in enumerate(versions)]

    def restore_version(self, uid: str, index: int) -> None:
        """Een eerdere versie terugzetten; de huidige versie gaat eerst naar de geschiedenis."""
        entry = self._find(uid)
        versions = sorted(entry.history, key=lambda h: _aware(h.mtime) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        if not 0 <= index < len(versions):
            raise VaultError("Deze versie bestaat niet meer.")
        old = deepcopy(versions[index]._element)
        entry.save_history()
        el = entry._element
        for child in el.findall("String") + el.findall("Binary"):
            el.remove(child)
        anchor = next((i for i, child in enumerate(el) if child.tag in ("AutoType", "History")), len(el))
        for offset, child in enumerate(old.findall("String") + old.findall("Binary")):
            el.insert(anchor + offset, child)
        for tag in ("IconID", "Tags"):
            source, target = old.find(tag), el.find(tag)
            if source is not None and target is not None:
                target.text = source.text
        custom_old, custom_new = old.find("CustomIconUUID"), el.find("CustomIconUUID")
        if custom_new is not None:
            el.remove(custom_new)
        if custom_old is not None:
            el.insert(list(el).index(el.find("IconID")) + 1 if el.find("IconID") is not None else 1, custom_old)
        _set_custom_data(el, iconsmod.ICON_KEY, _custom_data(old, iconsmod.ICON_KEY))
        entry.touch(modify=True)
        self.save()

    def set_group_color(self, uid: str, color: str) -> None:
        group = self._find_group(uid)
        _set_custom_data(group._element, GROUP_COLOR, color or None)
        group.touch(modify=True)
        self.save()

    # --- importeren en exporteren ---------------------------------------------

    def import_records(self, records: list[transfer.Record], group_name: str) -> tuple[int, int]:
        """Records in een nieuwe groep zetten (met de mappen uit het bestand). Geeft (toegevoegd, overgeslagen):
        een item dat precies zo al bestaat (titel, gebruikersnaam, wachtwoord, website) wordt overgeslagen."""
        existing = {(e.title, e.username, e.password, e.url) for e in self.entries()}
        top = self._kp.add_group(self._kp.root_group, group_name)
        groups = {"": top}

        def group_for(path: str):
            parts = [p.strip() for p in (path or "").replace("\\", "/").split("/") if p.strip()]
            key = ""
            parent = top
            for part in parts:
                key = f"{key}/{part}"
                if key not in groups:
                    groups[key] = self._kp.add_group(parent, part)
                parent = groups[key]
            return parent

        added = skipped = 0
        for r in records:
            fingerprint = (r.title, r.username, r.password, r.url)
            if fingerprint in existing:
                skipped += 1
                continue
            entry = self._kp.add_entry(group_for(r.group), r.title or "", r.username or "", r.password or "",
                                       url=r.url or None, notes=r.notes or None, force_creation=True)
            if r.favorite:
                _set_custom_data(entry._element, FAVORITE, "1")
            if r.tags:
                entry.tags = _clean_tags(r.tags)
            existing.add(fingerprint)
            added += 1
        if added:
            self.save()
        else:
            top._element.getparent().remove(top._element)
        return added, skipped

    def export_csv(self) -> str:
        """Alle items (zonder de prullenbak) als CSV met de kolommen van KeePassXC. Niet versleuteld!"""
        root_name = self._kp.root_group.name or "Root"
        rows = []
        for group, path, _depth in self._walk():
            group_path = root_name if not path else f"{root_name}/{path.replace(' / ', '/')}"
            for e in group.entries:
                created, modified = _aware(e.ctime), _aware(e.mtime)
                rows.append([
                    group_path, e.title or "", e.username or "", e.password or "", e.url or "", e.notes or "",
                    e.otp or "", str(_icon_of(e._element, 0)),
                    modified.strftime("%Y-%m-%dT%H:%M:%SZ") if modified else "",
                    created.strftime("%Y-%m-%dT%H:%M:%SZ") if created else "",
                ])
        return transfer.export_csv(rows)

    def add_attachment(self, uid: str, filename: str, data: bytes) -> None:
        entry = self._find(uid)
        entry.save_history()
        binary_id = self._kp.add_binary(data, compressed=True, protected=False)
        entry.add_attachment(binary_id, filename)
        entry.touch(modify=True)
        self.save()

    def _set_attachments(self, entry, attachments: list[NewAttachment]) -> None:
        """Bijlagen van een item vervangen: bestaande (id) blijven naar dezelfde gegevens wijzen, nieuwe (data) komen erbij."""
        known = {att.id for att in entry.attachments}
        for att in list(entry.attachments):
            entry.delete_attachment(att)
        for a in attachments:
            if a.data is not None:
                entry.add_attachment(self._kp.add_binary(a.data, compressed=True, protected=False), a.name or "bijlage")
            elif a.id in known:
                entry.add_attachment(a.id, a.name or "bijlage")

    def delete_attachment(self, uid: str, attachment_id: int) -> None:
        entry = self._find(uid)
        for att in entry.attachments:
            if att.id == attachment_id:
                entry.save_history()
                entry.delete_attachment(att)
                entry.touch(modify=True)
                self.save()
                return

    def delete(self, uid: str) -> None:
        """Naar de prullenbak (zoals KeePass); staat het item al in de prullenbak, dan definitief weg."""
        entry = self._find(uid)
        if self._in_bin(entry.group):
            self._kp.delete_entry(entry)
            mergemod.record_deletion(self._kp, mergemod.uuid_text(entry.uuid))
        else:
            self._to_bin(entry._element, entry.group)
        self.save()

    # --- groepen -----------------------------------------------------------

    def add_group(self, parent: str | None, name: str) -> str:
        group = self._kp.add_group(self._find_group(parent), name)
        self.save()
        return str(group.uuid)

    def rename_group(self, uid: str, name: str) -> None:
        group = self._find_group(uid)
        group.name = name
        if group.uuid == self._kp.root_group.uuid:
            self._kp.database_name = name
        group.touch(modify=True)
        self.save()

    def move_group(self, uid: str, parent: str) -> None:
        group = self._find_group(uid)
        target = self._find_group(parent)
        if group.uuid == self._kp.root_group.uuid or group.uuid == target.uuid:
            return
        cursor = target
        while cursor is not None:  # niet in een eigen subgroep zetten
            if cursor.uuid == group.uuid:
                return
            cursor = cursor.parentgroup
        _move(self._kp, group._element, target._element)
        self.save()

    def delete_group(self, uid: str) -> bool:
        """Groep met alles erin naar de prullenbak; staat hij al in de prullenbak, dan definitief weg."""
        group = self._find_group(uid)
        bin_group = self._bin()
        if group.uuid == self._kp.root_group.uuid or (bin_group is not None and group.uuid == bin_group.uuid):
            return False
        if self._in_bin(group.parentgroup):
            self._purge_group(group)
        else:
            self._to_bin(group._element, group.parentgroup)
        self.save()
        return True

    # --- prullenbak --------------------------------------------------------

    def trash(self) -> list[TrashItem]:
        """Wat er direct in de prullenbak staat (groepen eerst)."""
        bin_group = self._bin()
        if bin_group is None:
            return []
        result = []
        for g in sorted(bin_group.subgroups, key=lambda x: (x.name or "").lower()):
            count = len(g.entries) + sum(len(sub.entries) for sub in _all_subgroups(g))
            result.append(TrashItem(str(g.uuid), g.name or "", f"groep met {count} item" + ("" if count == 1 else "s"), True))
        for e in sorted(bin_group.entries, key=lambda x: (x.title or "").lower()):
            result.append(TrashItem(str(e.uuid), e.title or "", e.username or "", False))
        return result

    def restore(self, uid: str) -> None:
        """Terugzetten naar de groep waar het vandaan kwam (of de hoofdgroep als die er niet meer is)."""
        u = uuidlib.UUID(uid)
        element = None
        entry = self._kp.find_entries(uuid=u, first=True)
        if entry is not None:
            element = entry._element
        else:
            group = self._kp.find_groups(uuid=u, first=True)
            if group is not None:
                element = group._element
        if element is None:
            raise VaultError("Dit staat niet meer in de prullenbak (misschien al teruggezet op een ander apparaat).")
        target = self._kp.root_group
        previous = _previous_parent(element)
        if previous:
            found = self._kp.find_groups(uuid=uuidlib.UUID(previous), first=True)
            if found is not None and not self._in_bin(found):
                target = found
        _set_custom_data(element, PREVIOUS_PARENT, None)
        _move(self._kp, element, target._element)
        self.save()

    def purge(self, uid: str) -> None:
        """Eén ding uit de prullenbak definitief verwijderen."""
        u = uuidlib.UUID(uid)
        entry = self._kp.find_entries(uuid=u, first=True)
        if entry is not None:
            self._kp.delete_entry(entry)
            mergemod.record_deletion(self._kp, mergemod.uuid_text(entry.uuid))
        else:
            group = self._kp.find_groups(uuid=u, first=True)
            if group is None:
                return
            self._purge_group(group)
        self.save()

    def empty_trash(self) -> None:
        bin_group = self._bin()
        if bin_group is None:
            return
        for entry in list(bin_group.entries):
            self._kp.delete_entry(entry)
            mergemod.record_deletion(self._kp, mergemod.uuid_text(entry.uuid))
        for group in list(bin_group.subgroups):
            self._purge_group(group)
        self.save()

    def _purge_group(self, group) -> None:
        for sub in [group] + _all_subgroups(group):
            for entry in sub.entries:
                mergemod.record_deletion(self._kp, mergemod.uuid_text(entry.uuid))
            mergemod.record_deletion(self._kp, mergemod.uuid_text(sub.uuid))
        self._kp.delete_group(group)

    def _in_bin(self, group) -> bool:
        bin_group = self._bin()
        cursor = group
        while bin_group is not None and cursor is not None:
            if cursor.uuid == bin_group.uuid:
                return True
            cursor = cursor.parentgroup
        return False

    def _ensure_bin(self):
        """Prullenbak zoals KeePass die maakt: een groep in de hoofdgroep, in de metagegevens aangewezen."""
        group = self._bin()
        if group is None:
            group = self._kp._create_or_get_recyclebin_group(group_name="Prullenbak", icon="43")
            changed = self._kp.tree.getroot().find("Meta/RecycleBinChanged")
            if changed is not None:
                changed.text = self._kp._encode_time(datetime.now(timezone.utc))
        meta = self._kp.tree.getroot().find("Meta")
        enabled = meta.find("RecycleBinEnabled")
        if enabled is None:
            enabled = etree.SubElement(meta, "RecycleBinEnabled")
        enabled.text = "True"
        return group

    def _to_bin(self, element, parent) -> None:
        bin_group = self._ensure_bin()
        if parent is not None:
            _set_previous_parent(element, str(parent.uuid))
            _set_custom_data(element, PREVIOUS_PARENT, str(parent.uuid))
        _move(self._kp, element, bin_group._element)

    # --- opslaan en synchroniseren -----------------------------------------

    def _read_current(self) -> bytes | None:
        try:
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    def _load_other(self, data: bytes) -> PyKeePass:
        try:
            return _load(data, bytes(self._composite))
        except WrongKeyError as exc:
            raise MasterKeyChangedElsewhere(
                "Het hoofdwachtwoord of sleutelbestand van deze database is op een ander apparaat "
                "gewijzigd. Vergrendel NVict Pass en ontgrendel opnieuw met de nieuwe gegevens. "
                "Je laatste wijziging is niet opgeslagen."
            ) from exc

    def has_changed_on_disk(self) -> bool:
        current = self._read_current()
        return current is not None and _digest(current) != self._fingerprint

    def refresh(self) -> mergemod.MergeResult | None:
        """Wijzigingen van een ander apparaat ophalen. Geeft None als er niets veranderd is."""
        current = self._read_current()
        if current is None or _digest(current) == self._fingerprint:
            return None
        other = self._load_other(current)
        result = mergemod.merge_into(self._kp, other)
        self._fingerprint = _digest(current)
        if result.local_has_more:
            self._write(current)
        return result

    def save(self) -> SaveResult:
        current = self._read_current()
        outcome = SaveResult()
        if current is not None and _digest(current) != self._fingerprint:
            other = self._load_other(current)
            outcome.merge = mergemod.merge_into(self._kp, other)
            outcome.merged = True
        self._write(current)
        return outcome

    def _write(self, current: bytes | None) -> None:
        data = _build(self._kp, bytes(self._composite))
        _load(data, bytes(self._composite))  # controle vóór het origineel wordt vervangen
        if current is not None:
            try:
                _backup(self.path, current)
            except OSError:
                pass  # een mislukte back-up mag opslaan niet tegenhouden
        _atomic_write(self.path, data)
        self._fingerprint = _digest(data)
        if self.auto_backup_dir is not None:
            try:
                autobackup.write(Path(self.auto_backup_dir), self.path.stem, data)
                self.auto_backup_error = ""
            except OSError as exc:
                self.auto_backup_error = str(exc)  # een mislukte back-up mag opslaan niet tegenhouden

    # --- samenvoegen met een ander bestand ----------------------------------

    def _working_copy(self) -> tuple["Vault", bytes]:
        """Losse kopie van de database zoals hij nu is (bestand plus wat hier open staat), om op te proberen."""
        current = self._read_current()
        if current is None:
            raise VaultError(f"Het bestand {self.path} bestaat niet (meer).")
        kp = self._load_other(current)
        mergemod.merge_into(kp, self._kp)
        return Vault(self.path, kp, bytes(self._composite), _digest(current)), current

    def preview_merge(self, path: str | Path, composite: bytes | None = None) -> MergePreview:
        """Bekijken wat samenvoegen met ``path`` oplevert, zonder iets te wijzigen.

        Zonder ``composite`` wordt de sleutel van deze database geprobeerd; past die niet, dan WrongKeyError."""
        path = Path(path)
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise VaultError(f"Het bestand {path.name} is niet te lezen.") from exc
        composite = composite or bytes(self._composite)
        other = _load(data, composite)
        work, _current = self._working_copy()
        before = {e.uuid: e for e in work.entries()}
        groups_before = {g.uuid for g in work.groups()}
        same = mergemod.related(work._kp, other)
        mergemod.merge_into(work._kp, other)
        after = {e.uuid: e for e in work.entries()}
        return MergePreview(
            path=path,
            added=[e.title for uid, e in after.items() if uid not in before],
            changed=[e.title for uid, e in after.items() if uid in before and (
                e.modified != before[uid].modified or e.group_uuid != before[uid].group_uuid)],
            removed=[e.title for uid, e in before.items() if uid not in after],
            groups=[g.path for g in work.groups() if g.uuid not in groups_before],
            same_database=same, fingerprint=_digest(data), _data=data, _composite=composite)

    def merge_file(self, preview: MergePreview) -> MergePreview:
        """Het bekeken bestand echt samenvoegen en opslaan; het andere bestand zelf blijft ongemoeid.

        Lukt het opslaan niet, dan blijft de database zoals hij was. De vorige versie staat bij de reservekopieën."""
        other = _load(preview._data, preview._composite)
        work, current = self._working_copy()
        mergemod.merge_into(work._kp, other)
        previous, self._kp = self._kp, work._kp
        try:
            self._write(current)
        except Exception:
            self._kp = previous
            raise
        return preview

    def change_master_key(self, new_composite: bytes) -> None:
        """Nieuw hoofdwachtwoord en/of sleutelbestand instellen."""
        self.refresh()
        current = self._read_current()
        self._composite = bytearray(new_composite)
        self._write(current)


def _in_group(entry, group) -> bool:
    parent = entry.group
    while parent is not None:
        if parent.uuid == group.uuid:
            return True
        parent = parent.parentgroup
    return False


_RESERVED = {"Title", "UserName", "Password", "URL", "Notes", "otp"}
#: waar iets in de prullenbak vandaan kwam (naast PreviousParentGroup, dat alleen KDBX 4.1 bewaart); zelfde sleutel als Android
PREVIOUS_PARENT = "NVictPass.PreviousParent"


def _all_subgroups(group) -> list:
    result = []
    for sub in group.subgroups:
        result.append(sub)
        result.extend(_all_subgroups(sub))
    return result


def _set_custom_data(element, key: str, value: str | None) -> None:
    """CustomData-item van een item of groep zetten (None = weghalen)."""
    data = element.find("CustomData")
    if data is not None:
        for item in data.findall("Item"):
            if item.findtext("Key") == key:
                data.remove(item)
    if value is None:
        if data is not None and len(data) == 0:
            element.remove(data)
        return
    if data is None:
        data = etree.SubElement(element, "CustomData")
    item = etree.SubElement(data, "Item")
    etree.SubElement(item, "Key").text = key
    etree.SubElement(item, "Value").text = value


def _set_previous_parent(element, group_uuid: str) -> None:
    import base64
    el = element.find("PreviousParentGroup")
    if el is None:
        el = etree.SubElement(element, "PreviousParentGroup")
    el.text = base64.b64encode(uuidlib.UUID(group_uuid).bytes).decode("ascii")


def _previous_parent(element) -> str | None:
    import base64
    text = (element.findtext("PreviousParentGroup") or "").strip()
    if text:
        try:
            value = uuidlib.UUID(bytes=base64.b64decode(text))
            if value.int:
                return str(value)
        except (ValueError, TypeError):
            pass
    data = element.find("CustomData")
    if data is not None:
        for item in data.findall("Item"):
            if item.findtext("Key") == PREVIOUS_PARENT:
                return (item.findtext("Value") or "").strip() or None
    return None


def _attachment_key(entry) -> list[tuple]:
    return [(att.id, att.filename or "bijlage") for att in entry.attachments]


def _field_key(fields: list[CustomField]) -> list[tuple]:
    return sorted((f.name, f.value or "", bool(f.protected)) for f in fields)


def _move(kp: PyKeePass, element, target_group_element) -> None:
    """Item of groep naar een andere groep, met de verplaatstijd (LocationChanged) zoals KeePass."""
    element.getparent().remove(element)
    if element.tag == "Entry":
        mergemod._insert_entry(target_group_element, element)
    else:
        target_group_element.append(element)
    loc = element.find("Times/LocationChanged")
    if loc is not None:
        # Tijden staan in hele seconden in het bestand. Een verplaatsing in dezelfde seconde als de vorige (of als het
        # aanmaken) zou bij het samenvoegen met een ander toestel niet als nieuwer gelden en dan verloren gaan.
        moved = datetime.now(timezone.utc).replace(microsecond=0)
        previous = mergemod._time(kp, element, "LocationChanged")
        if moved <= previous:
            moved = previous.replace(microsecond=0) + timedelta(seconds=1)
        loc.text = kp._encode_time(moved)


FAVORITE = "NVictPass.Favorite"
BROWSER_PREFIX = "KPXC_BROWSER_"
BROWSER_SETTINGS = "KeePassXC-Browser Settings"
GROUP_COLOR = "NVictPass.Color"


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _minute(value) -> datetime | None:
    value = _aware(value)
    return value.replace(second=0, microsecond=0) if value is not None else None


def _custom_data(element, key: str) -> str | None:
    data = element.find("CustomData")
    if data is not None:
        for item in data.findall("Item"):
            if item.findtext("Key") == key:
                return item.findtext("Value") or ""
    return None


def _clean_tags(tags: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for tag in tags:
        tag = (tag or "").strip().replace(";", " ").replace(",", " ").strip()
        if tag:
            seen.setdefault(tag.lower(), tag)
    return list(seen.values())


def _set_icon(element, index: int) -> None:
    """Pictogram opslaan: KeePass-nummer in IconID, een extra pictogram ook als naam in CustomData."""
    icon_id, name = iconsmod.storage(index)
    el = element.find("IconID")
    if el is None:
        el = etree.SubElement(element, "IconID")
    el.text = str(icon_id)
    custom = element.find("CustomIconUUID")
    if custom is not None:
        element.remove(custom)
    _set_custom_data(element, iconsmod.ICON_KEY, name or None)


def _set_expiry(entry, expires: datetime | None) -> None:
    if expires is None:
        entry.expires = False
    else:
        entry.expiry_time = _aware(expires)
        entry.expires = True


def _password_changed(entry) -> datetime | None:
    """Wanneer het huidige wachtwoord is ingesteld: de oudste versie op rij met hetzelfde wachtwoord."""
    current = entry.password or ""
    versions = sorted(entry.history, key=lambda h: _aware(h.mtime) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    changed = _aware(entry.mtime)
    for version in versions:
        if (version.password or "") != current:
            return changed
        changed = _aware(version.mtime) or changed
    return _aware(entry.ctime) or changed


def _icon_of(element, default: int) -> int:
    try:
        value = int((element.findtext("IconID") or "").strip())
    except ValueError:
        return default
    return value if 0 <= value <= 68 else default


def _to_data(entry, group_uuid: str = "", group_path: str = "") -> EntryData:
    modified = entry.mtime
    if modified is not None and modified.tzinfo is None:
        modified = modified.replace(tzinfo=timezone.utc)
    fields = []
    for name, value in sorted(entry.custom_properties.items(), key=lambda kv: kv[0].lower()):
        if name in _RESERVED or passkeysmod.is_passkey_field(name):
            continue
        fields.append(CustomField(name, value or "", bool(entry.is_custom_property_protected(name))))
    props = entry.custom_properties
    passkey = passkeysmod.from_fields(str(entry.uuid), entry.title or "", {k: v or "" for k, v in props.items()})
    attachments = []
    for att in entry.attachments:
        try:
            size = len(att.data or b"")
        except Exception:
            size = 0
        attachments.append(AttachmentInfo(att.filename or "bijlage", size, att.id))
    return EntryData(
        uuid=str(entry.uuid),
        title=entry.title or "",
        username=entry.username or "",
        password=entry.password or "",
        url=entry.url or "",
        modified=modified,
        notes=entry.notes or "",
        fields=fields,
        attachments=attachments,
        group_uuid=group_uuid,
        group_path=group_path,
        favorite=bool(_custom_data(entry._element, FAVORITE)),
        passkey_rp=passkey.rp_id if passkey else "",
        passkey_user=passkey.username if passkey else "",
        tags=_clean_tags(entry.tags or []),
        expires=_aware(entry.expiry_time) if entry.expires else None,
        created=_aware(entry.ctime),
        password_changed=_password_changed(entry),
        history_count=len(entry.history),
    )
