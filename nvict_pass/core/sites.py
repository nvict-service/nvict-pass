# -*- coding: utf-8 -*-
"""Hoort een opgeslagen adres bij de site die om inloggegevens vraagt?

Zelfde regels als `android/.../data/Sites.kt`. Gelijk domein, of de een is een subdomein van de ander
(login.bank.nl en bank.nl). Het gedeelde stuk moet wel een eigen domein zijn: "co.uk" of een gedeelde
dienst als "github.io" telt niet, anders zou iemand.github.io de gegevens van een-ander.github.io krijgen.
De lijsten hieronder zijn een selectie, niet de volledige Public Suffix List.
"""
from __future__ import annotations

from urllib.parse import urlsplit

#: landdomeinen met een vast tweede deel (voorbeeld.co.uk)
SECOND_LEVEL = frozenset((
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "ltd.uk", "plc.uk", "net.uk",
    "sch.uk", "com.au", "net.au", "org.au", "edu.au", "gov.au", "co.nz", "net.nz",
    "org.nz", "co.za", "com.br", "com.mx", "com.ar", "com.tr", "com.cn", "net.cn",
    "org.cn", "com.hk", "com.sg", "com.tw", "co.jp", "ne.jp", "or.jp", "co.kr",
    "co.in", "net.in", "org.in", "co.il", "com.pl", "com.ua", "co.at", "or.at",
    "com.pt", "com.gr", "com.ru", "co.id", "com.my", "com.ph", "com.vn", "co.th",
    "com.eg", "com.sa", "com.ng", "co.ke",
))
#: diensten waar elke klant een eigen subdomein heeft
SHARED = frozenset((
    "github.io", "gitlab.io", "github.dev", "pages.dev", "workers.dev", "web.app",
    "firebaseapp.com", "appspot.com", "googleusercontent.com", "netlify.app", "vercel.app", "herokuapp.com",
    "onrender.com", "fly.dev", "glitch.me", "repl.co", "replit.app", "azurewebsites.net",
    "azurestaticapps.net", "cloudfront.net", "amazonaws.com", "sharepoint.com", "onmicrosoft.com", "blogspot.com",
    "blogspot.nl", "wordpress.com", "wixsite.com", "weebly.com", "ngrok.io", "ngrok-free.app",
    "synology.me", "myds.me", "quickconnect.to", "myqnapcloud.com", "duckdns.org", "ddns.net",
    "no-ip.org", "mooo.com",
))


def host_of(url: str) -> str:
    """Het domein uit een adres, kleine letters, zonder "www."; leeg als er geen is."""
    if not url or url.startswith("androidapp://"):
        return ""
    full = url if "://" in url else "https://" + url
    try:
        host = (urlsplit(full).hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def _is_ip(host: str) -> bool:
    return ":" in host or all(part.isdigit() for part in host.split("."))


def can_share(parent: str) -> bool:
    """Mag `parent` gelden als gezamenlijk domein voor zijn subdomeinen?"""
    return "." in parent and not _is_ip(parent) and parent not in SHARED and parent not in SECOND_LEVEL


def same_site(entry_host: str, site: str) -> bool:
    if not entry_host or not site:
        return False
    if entry_host == site:
        return True
    if site.endswith("." + entry_host):
        return can_share(entry_host)
    if entry_host.endswith("." + site):
        return can_share(site)
    return False
