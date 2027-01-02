# -*- coding: utf-8 -*-
"""Twee versies van dezelfde database samenvoegen (Windows <-> Android, cloud).

Werkt zoals KeePass en KeePassXC het doen:
- items worden herkend aan hun UUID;
- bij een item dat aan beide kanten bestaat wint de laatst gewijzigde versie,
  de andere versie gaat naar de geschiedenis van het item;
- verwijderingen reizen mee via de lijst DeletedObjects in de database. Een item
  dat ergens is verwijderd verdwijnt overal, tenzij het na die verwijdering nog
  is gewijzigd.

Alles werkt direct op de XML-boom die pykeepass na het ontsleutelen bijhoudt.
"""
from __future__ import annotations

import base64
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone

from lxml import etree
from pykeepass import PyKeePass

EPOCH = datetime(1, 1, 1, tzinfo=timezone.utc)
_TIME_TAGS = ("CreationTime", "LastModificationTime", "LastAccessTime", "ExpiryTime", "LocationChanged")


@dataclass
class MergeResult:
    added: int = 0
    updated: int = 0
    removed: int = 0
    # True als de lokale versie iets heeft wat de andere versie niet heeft,
    # zodat er na het samenvoegen opgeslagen moet worden.
    local_has_more: bool = False

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.removed)


# ---------------------------------------------------------------- helpers

def _root(kp: PyKeePass):
    return kp.tree.getroot().find("Root")


def _root_group(kp: PyKeePass):
    return _root(kp).find("Group")


def _uuid(el) -> str:
    return (el.findtext("UUID") or "").strip()


def _time(kp: PyKeePass, el, tag: str = "LastModificationTime") -> datetime:
    t = el.find(f"Times/{tag}")
    if t is None or not t.text:
        return EPOCH
    try:
        return kp._decode_time(t.text)
    except Exception:
        return EPOCH


def _entries(kp: PyKeePass) -> dict:
    return {_uuid(e): e for e in _root_group(kp).xpath(".//Entry[not(ancestor::History)]")}


def _groups(kp: PyKeePass) -> dict:
    root = _root_group(kp)
    result = {_uuid(root): root}
    for g in root.iter("Group"):
        result[_uuid(g)] = g
    return result


def _deleted_container(kp: PyKeePass):
    root = _root(kp)
    container = root.find("DeletedObjects")
    if container is None:
        container = etree.SubElement(root, "DeletedObjects")
    return container


def deleted_objects(kp: PyKeePass) -> dict:
    result = {}
    container = _root(kp).find("DeletedObjects")
    if container is None:
        return result
    for obj in container.findall("DeletedObject"):
        uid = _uuid(obj)
        text = obj.findtext("DeletionTime")
        try:
            when = kp._decode_time(text) if text else EPOCH
        except Exception:
            when = EPOCH
        if uid and (uid not in result or when > result[uid]):
            result[uid] = when
    return result


def write_deleted_objects(kp: PyKeePass, deleted: dict) -> None:
    container = _deleted_container(kp)
    for child in list(container):
        container.remove(child)
    for uid, when in sorted(deleted.items(), key=lambda kv: kv[1]):
        obj = etree.SubElement(container, "DeletedObject")
        etree.SubElement(obj, "UUID").text = uid
        etree.SubElement(obj, "DeletionTime").text = kp._encode_time(when)


def record_deletion(kp: PyKeePass, uid: str, when: datetime | None = None) -> None:
    deleted = deleted_objects(kp)
    deleted[uid] = when or datetime.now(timezone.utc)
    write_deleted_objects(kp, deleted)


def _convert_times(el, src: PyKeePass, dst: PyKeePass) -> None:
    """Tijden omzetten als de twee databases een andere KDBX-versie hebben."""
    if src.version == dst.version:
        return
    for times in el.iter("Times"):
        for tag in _TIME_TAGS:
            t = times.find(tag)
            if t is not None and t.text:
                try:
                    t.text = dst._encode_time(src._decode_time(t.text))
                except Exception:
                    pass


def _copy_attachments(el, src: PyKeePass, dst: PyKeePass) -> None:
    """Bijlagen verwijzen naar een lijst op databaseniveau: opnieuw koppelen."""
    for value in el.iter("Value"):
        ref = value.get("Ref")
        if ref is None:
            continue
        try:
            data = src.binaries[int(ref)]
        except (IndexError, ValueError):
            continue
        value.set("Ref", str(dst.add_binary(data)))


def _copy_custom_icon(el, src: PyKeePass, dst: PyKeePass) -> None:
    icon_uuid = (el.findtext("CustomIconUUID") or "").strip()
    if not icon_uuid:
        return
    dst_icons = dst.tree.getroot().find("Meta/CustomIcons")
    src_icons = src.tree.getroot().find("Meta/CustomIcons")
    if src_icons is None:
        return
    if dst_icons is not None and any(_uuid(i) == icon_uuid for i in dst_icons.findall("Icon")):
        return
    for icon in src_icons.findall("Icon"):
        if _uuid(icon) == icon_uuid:
            if dst_icons is None:
                dst_icons = etree.SubElement(dst.tree.getroot().find("Meta"), "CustomIcons")
            dst_icons.append(deepcopy(icon))
            return


def _import_element(el, src: PyKeePass, dst: PyKeePass):
    new = deepcopy(el)
    _convert_times(new, src, dst)
    _copy_attachments(new, src, dst)
    _copy_custom_icon(new, src, dst)
    return new


def _pick_group(uid, local_groups, root_alias, local_root):
    # Let op: een lxml-element zonder kinderen telt als False, dus geen `or` gebruiken.
    group = local_groups.get(uid)
    if group is None:
        group = root_alias.get(uid)
    return local_root if group is None else group


def _insert_entry(group, entry) -> None:
    """Een Entry hoort vóór de subgroepen in de XML te staan."""
    for index, child in enumerate(group):
        if child.tag == "Group":
            group.insert(index, entry)
            return
    group.append(entry)


def _add_to_history(entry_el, archived_el) -> None:
    archived = deepcopy(archived_el)
    old_history = archived.find("History")
    if old_history is not None:
        archived.remove(old_history)
    history = entry_el.find("History")
    if history is None:
        history = etree.SubElement(entry_el, "History")
    fingerprint = _version_fingerprint(archived)
    if any(_version_fingerprint(h) == fingerprint for h in history.findall("Entry")):
        return
    history.append(archived)


def _version_fingerprint(entry_el) -> tuple:
    """Wijzigingstijd plus alle velden: zo telt een versie maar één keer in de geschiedenis."""
    fields = tuple(sorted(
        (s.findtext("Key") or "", s.findtext("Value") or "") for s in entry_el.findall("String")
    ))
    return entry_el.findtext("Times/LastModificationTime"), fields


# ---------------------------------------------------------------- merge

def merge_into(local: PyKeePass, remote: PyKeePass) -> MergeResult:
    """Voeg de wijzigingen van `remote` samen in `local` (local wordt aangepast)."""
    result = MergeResult()

    deleted = deleted_objects(local)
    for uid, when in deleted_objects(remote).items():
        if uid not in deleted or when > deleted[uid]:
            deleted[uid] = when

    local_root = _root_group(local)
    remote_root = _root_group(remote)
    local_groups = _groups(local)
    # Een database die los is aangemaakt heeft een andere hoofdgroep: die geldt als dezelfde.
    root_alias = {_uuid(remote_root): local_root}

    # 1. Groepen (in documentvolgorde, zodat een ouder er altijd eerst is)
    for r_group in remote_root.iter("Group"):
        if r_group is remote_root:
            continue
        uid = _uuid(r_group)
        r_time = _time(remote, r_group)
        l_group = local_groups.get(uid)
        if l_group is not None:
            if r_time > _time(local, l_group):
                for tag in ("Name", "Notes", "IconID"):
                    r_val = r_group.find(tag)
                    l_val = l_group.find(tag)
                    if r_val is not None and l_val is not None:
                        l_val.text = r_val.text
                # eigen kleur (CustomData) en eigen pictogram gaan mee met de nieuwste versie van de groep
                for tag in ("CustomData", "CustomIconUUID"):
                    l_val = l_group.find(tag)
                    r_val = r_group.find(tag)
                    if l_val is not None:
                        l_group.remove(l_val)
                    if r_val is not None:
                        if tag == "CustomIconUUID":
                            _copy_custom_icon(r_group, remote, local)
                        anchor = next((i for i, child in enumerate(l_group) if child.tag in ("Entry", "Group")), len(l_group))
                        l_group.insert(anchor, deepcopy(r_val))
                l_times = l_group.find("Times")
                r_times = r_group.find("Times")
                if l_times is not None and r_times is not None:
                    new_times = _import_element(r_times, remote, local)
                    l_group.replace(l_times, new_times)
            # Groep verplaatst (bv. naar de prullenbak): de laatste verplaatsing wint
            r_parent = _pick_group(_uuid(r_group.getparent()), local_groups, root_alias, local_root)
            l_parent = l_group.getparent()
            if r_parent is not l_parent and l_group is not local_root and not _is_inside(r_parent, l_group):
                if _time(remote, r_group, "LocationChanged") > _time(local, l_group, "LocationChanged"):
                    l_parent.remove(l_group)
                    r_parent.append(l_group)
                    loc = l_group.find("Times/LocationChanged")
                    r_loc = r_group.find("Times/LocationChanged")
                    if loc is not None and r_loc is not None:
                        loc.text = local._encode_time(remote._decode_time(r_loc.text))
                    result.updated += 1
                else:
                    result.local_has_more = True
            continue
        if uid in deleted and deleted[uid] >= r_time:
            continue
        parent_uid = _uuid(r_group.getparent())
        target = _pick_group(parent_uid, local_groups, root_alias, local_root)
        shell = deepcopy(r_group)
        for child in list(shell):
            if child.tag in ("Entry", "Group"):
                shell.remove(child)
        _convert_times(shell, remote, local)
        target.append(shell)
        local_groups[uid] = shell
        deleted.pop(uid, None)

    # 2. Items
    local_entries = _entries(local)
    remote_entries = _entries(remote)
    for uid, r_entry in remote_entries.items():
        r_time = _time(remote, r_entry)
        l_entry = local_entries.get(uid)
        if l_entry is None:
            if uid in deleted and deleted[uid] >= r_time:
                continue
            parent_uid = _uuid(r_entry.getparent())
            target = _pick_group(parent_uid, local_groups, root_alias, local_root)
            _insert_entry(target, _import_element(r_entry, remote, local))
            deleted.pop(uid, None)
            result.added += 1
            continue
        l_time = _time(local, l_entry)
        l_moved = _time(local, l_entry, "LocationChanged")
        if r_time > l_time:
            new = _import_element(r_entry, remote, local)
            _add_to_history(new, l_entry)
            l_entry.getparent().replace(l_entry, new)
            result.updated += 1
            l_entry = new
        elif l_time > r_time:
            # Hier is de nieuwste versie: de andere bewaren in de geschiedenis
            _add_to_history(l_entry, _import_element(r_entry, remote, local))
            result.local_has_more = True

        # Naar een andere groep verplaatst: de laatste verplaatsing wint (LocationChanged, zoals KeePass)
        r_parent = _pick_group(_uuid(r_entry.getparent()), local_groups, root_alias, local_root)
        l_parent = l_entry.getparent()
        if r_parent is not l_parent:
            if _time(remote, r_entry, "LocationChanged") > l_moved:
                l_parent.remove(l_entry)
                _insert_entry(r_parent, l_entry)
                times = l_entry.find("Times/LocationChanged")
                r_times = r_entry.find("Times/LocationChanged")
                if times is not None and r_times is not None:
                    times.text = local._encode_time(remote._decode_time(r_times.text))
                result.updated += 1
            else:
                result.local_has_more = True

    # 3. Verwijderingen toepassen
    for uid, l_entry in local_entries.items():
        if uid in remote_entries:
            continue
        when = deleted.get(uid)
        if when is not None and when >= _time(local, l_entry):
            l_entry.getparent().remove(l_entry)
            result.removed += 1
        else:
            # Bestaat alleen hier (nieuw, of hier gewijzigd na verwijdering elders)
            deleted.pop(uid, None)
            result.local_has_more = True

    for uid, l_group in list(_groups(local).items()):
        if l_group is local_root or uid not in deleted:
            continue
        if deleted[uid] >= _time(local, l_group) and l_group.find("Entry") is None and l_group.find("Group") is None:
            l_group.getparent().remove(l_group)
            result.removed += 1

    # Verwijderingen die de ander nog niet kende, moeten ook terug naar het bestand
    remote_deleted = deleted_objects(remote)
    if any(uid not in remote_deleted for uid in deleted):
        result.local_has_more = True

    write_deleted_objects(local, deleted)
    _adopt_recycle_bin(local, remote)
    return result


def related(local: PyKeePass, remote: PyKeePass) -> bool:
    """Zijn dit twee versies van dezelfde database? Ze hebben dan items of groepen gemeen (ook verwijderde).

    De hoofdgroep zegt niets: die is gelijk bij alle databases die deze versie voor Windows heeft gemaakt."""
    def ids(kp):
        root = _uuid(_root_group(kp))
        return (set(_entries(kp)) | set(_groups(kp)) | set(deleted_objects(kp))) - {root}
    theirs = ids(remote)
    return not theirs or bool(theirs & ids(local))


def _is_inside(candidate, group) -> bool:
    """Is `candidate` de groep zelf of een subgroep ervan? (dan zou verplaatsen een kring maken)"""
    cursor = candidate
    while cursor is not None:
        if cursor is group:
            return True
        cursor = cursor.getparent()
    return False


def _adopt_recycle_bin(local: PyKeePass, remote: PyKeePass) -> None:
    """Heeft alleen de andere versie een prullenbak, dan die ook hier als prullenbak aanwijzen."""
    l_meta = local.tree.getroot().find("Meta")
    r_meta = remote.tree.getroot().find("Meta")
    if l_meta is None or r_meta is None:
        return
    empty = "AAAAAAAAAAAAAAAAAAAAAA=="
    l_bin = (l_meta.findtext("RecycleBinUUID") or "").strip()
    r_bin = (r_meta.findtext("RecycleBinUUID") or "").strip()
    if (l_bin and l_bin != empty) or not r_bin or r_bin == empty:
        return
    for tag, value in (("RecycleBinUUID", r_bin), ("RecycleBinEnabled", r_meta.findtext("RecycleBinEnabled") or "True")):
        el = l_meta.find(tag)
        if el is None:
            el = etree.SubElement(l_meta, tag)
        el.text = value


def uuid_text(value) -> str:
    """UUID (uuid.UUID) zoals hij in de XML staat (base64)."""
    return base64.b64encode(value.bytes).decode("ascii")
