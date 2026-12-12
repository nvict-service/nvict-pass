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

import base64
import hashlib
import io
import os
import re
import secrets
import time
import uuid as uuidlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import argon2
from lxml import etree
from pykeepass import PyKeePass
from pykeepass.exceptions import CredentialsError, HeaderChecksumError, PayloadChecksumError
from pykeepass.kdbx_parsing import KDBX
from pykeepass.kdbx_parsing.common import aes_kdf, compute_key_composite
from pykeepass.kdbx_parsing.kdbx4 import kdf_uuids
from pykeepass.pykeepass import BLANK_DATABASE_LOCATION, BLANK_DATABASE_PASSWORD

from . import merge as mergemod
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
    #: standaardpictogram van KeePass (0-68)
    icon: int = 0
    #: eigen pictogram uit de database (UUID zoals in het bestand); gaat voor ``icon``
    custom_icon: str = ""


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


@dataclass
class SaveResult:
    merged: bool = False
    merge: mergemod.MergeResult | None = None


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
                icon=_icon_of(group._element, 48),
                custom_icon=self._custom_icon_id(group._element, ids),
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
        data.icon = _icon_of(entry._element, 0)
        data.custom_icon = self._custom_icon_id(entry._element, ids)
        return data

    def attachment(self, uid: str, attachment_id: int) -> tuple[str, bytes]:
        for att in self._find(uid).attachments:
            if att.id == attachment_id:
                return att.filename or "bijlage", att.data or b""
        raise VaultError("Deze bijlage bestaat niet meer.")

    # --- items -------------------------------------------------------------

    def add(self, title: str, username: str, password: str, url: str, notes: str = "",
            fields: list[CustomField] | None = None, group: str | None = None, icon: int = 0) -> str:
        entry = self._kp.add_entry(
            self._find_group(group), title or "", username or "", password or "", url=url or None,
            notes=notes or None, force_creation=True,
        )
        entry.icon = str(icon if 0 <= icon <= 68 else 0)
        for f in fields or []:
            if f.name and f.name not in _RESERVED:
                entry.set_custom_property(f.name, f.value or "", protect=f.protected)
        self.save()
        return str(entry.uuid)

    def update(self, uid: str, title: str, username: str, password: str, url: str,
               notes: str | None = None, fields: list[CustomField] | None = None,
               group: str | None = None, icon: int | None = None) -> None:
        """``icon`` = nieuw standaardpictogram (vervangt ook een eigen pictogram); None = ongewijzigd."""
        entry = self._find(uid)
        current = self._with_icon(_to_data(entry), entry)
        icon_changed = icon is not None and 0 <= icon <= 68 and (icon != current.icon or bool(current.custom_icon))
        new_notes = current.notes if notes is None else notes
        new_fields = current.fields if fields is None else [f for f in fields if f.name and f.name not in _RESERVED]
        changed = (current.title, current.username, current.password, current.url, current.notes) != (
            title or "", username or "", password or "", url or "", new_notes or ""
        ) or _field_key(current.fields) != _field_key(new_fields) or icon_changed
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
                entry.delete_custom_property(name)
            for f in new_fields:
                entry.set_custom_property(f.name, f.value or "", protect=f.protected)
            if icon_changed:
                entry.icon = str(icon)
                custom = entry._element.find("CustomIconUUID")
                if custom is not None:
                    entry._element.remove(custom)
            entry.touch(modify=True)
        if moved:
            _move(self._kp, entry._element, target._element)
        self.save()

    def add_attachment(self, uid: str, filename: str, data: bytes) -> None:
        entry = self._find(uid)
        entry.save_history()
        binary_id = self._kp.add_binary(data, compressed=True, protected=False)
        entry.add_attachment(binary_id, filename)
        entry.touch(modify=True)
        self.save()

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
        loc.text = kp._encode_time(datetime.now(timezone.utc))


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
        if name in _RESERVED:
            continue
        fields.append(CustomField(name, value or "", bool(entry.is_custom_property_protected(name))))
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
    )
