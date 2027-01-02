# -*- coding: utf-8 -*-
"""Importeren uit CSV-bestanden van Chrome, Edge, Firefox, Bitwarden, KeePassXC en andere, en exporteren naar CSV.

Het exportbestand heeft de kolommen van KeePassXC, zodat KeePassXC, Bitwarden en de meeste andere wachtwoordkluizen
het kunnen inlezen. Dezelfde regels staan in android/.../data/Transfer.kt.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

EXPORT_HEADER = ["Group", "Title", "Username", "Password", "URL", "Notes", "TOTP", "Icon", "Last Modified", "Created"]


@dataclass
class Record:
    title: str = ""
    username: str = ""
    password: str = ""
    url: str = ""
    notes: str = ""
    #: pad van de groep, delen gescheiden door "/" (leeg = in de importgroep zelf)
    group: str = ""
    favorite: bool = False
    tags: list[str] = field(default_factory=list)


@dataclass
class ParseResult:
    source: str
    records: list[Record]


class ImportError_(ValueError):
    pass


def _norm(name: str) -> str:
    return "".join(ch for ch in name.strip().lower() if ch.isalnum())


def _pick(row: dict, *names: str) -> str:
    for name in names:
        value = row.get(name)
        if value:
            return value.strip() if name not in ("password", "loginpassword") else value
    return ""


def _title_from_url(url: str) -> str:
    host = url.split("://", 1)[-1].split("/", 1)[0].split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def parse_csv(text: str) -> ParseResult:
    """Herkent het formaat aan de kolomnamen. Geeft een foutmelding als het geen bruikbaar CSV-bestand is."""
    text = text.lstrip("﻿")
    if not text.strip():
        raise ImportError_("Het bestand is leeg.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    rows = list(reader)
    if len(rows) < 1:
        raise ImportError_("Het bestand is leeg.")
    header = [_norm(h) for h in rows[0]]
    data = [dict(zip(header, r)) for r in rows[1:] if any(cell.strip() for cell in r)]
    cols = set(header)

    if {"loginpassword", "name"} <= cols:
        source = "Bitwarden"
        records = []
        for row in data:
            kind = (row.get("type") or "login").strip().lower()
            if kind not in ("login", "note"):
                continue
            notes = row.get("notes", "") or ""
            extra = (row.get("fields") or "").strip()
            if extra:
                notes = (notes + "\n\n" + extra).strip()
            records.append(Record(
                title=_pick(row, "name"), username=_pick(row, "loginusername"), password=row.get("loginpassword", ""),
                url=_pick(row, "loginuri").split(",")[0].strip(), notes=notes, group=_pick(row, "folder"),
                favorite=(row.get("favorite") or "").strip() in ("1", "true", "yes"),
            ))
    elif {"title", "username", "password", "group"} <= cols:
        source = "KeePassXC"
        records = []
        for row in data:
            group = _pick(row, "group")
            parts = [p for p in group.split("/") if p]
            # het eerste deel is de hoofdgroep van de andere database
            records.append(Record(
                title=_pick(row, "title"), username=_pick(row, "username"), password=row.get("password", ""),
                url=_pick(row, "url"), notes=row.get("notes", "") or "", group="/".join(parts[1:]),
            ))
    elif {"url", "username", "password", "httprealm"} <= cols:
        source = "Firefox"
        records = [Record(title=_title_from_url(_pick(row, "url")), username=_pick(row, "username"),
                          password=row.get("password", ""), url=_pick(row, "url")) for row in data]
    elif {"name", "url", "username", "password"} <= cols:
        source = "Chrome / Edge"
        records = [Record(title=_pick(row, "name") or _title_from_url(_pick(row, "url")), username=_pick(row, "username"),
                          password=row.get("password", ""), url=_pick(row, "url"), notes=_pick(row, "note", "notes"))
                   for row in data]
    else:
        title_col = next((c for c in ("title", "name", "titel", "naam", "account") if c in cols), None)
        user_col = next((c for c in ("username", "user", "login", "email", "gebruikersnaam", "loginname") if c in cols), None)
        pass_col = next((c for c in ("password", "pass", "wachtwoord") if c in cols), None)
        url_col = next((c for c in ("url", "website", "uri", "loginuri", "site", "web") if c in cols), None)
        notes_col = next((c for c in ("notes", "note", "notities", "notitie", "extra", "comments") if c in cols), None)
        if pass_col is None or (title_col is None and url_col is None and user_col is None):
            raise ImportError_("Dit CSV-bestand wordt niet herkend: er moet minstens een kolom voor het wachtwoord "
                               "en een voor de naam, website of gebruikersnaam in staan.")
        source = "CSV"
        records = []
        for row in data:
            url = row.get(url_col, "").strip() if url_col else ""
            records.append(Record(
                title=(row.get(title_col, "").strip() if title_col else "") or _title_from_url(url),
                username=row.get(user_col, "").strip() if user_col else "",
                password=row.get(pass_col, ""), url=url,
                notes=row.get(notes_col, "") if notes_col else "",
            ))
    records = [r for r in records if r.title or r.username or r.password or r.url]
    return ParseResult(source, records)


def export_csv(rows: list[list[str]]) -> str:
    """CSV met de kolommen van KeePassXC; ``rows`` volgt EXPORT_HEADER."""
    out = io.StringIO()
    writer = csv.writer(out, quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    writer.writerow(EXPORT_HEADER)
    writer.writerows(rows)
    return out.getvalue()
