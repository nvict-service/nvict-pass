# -*- coding: utf-8 -*-
"""Wachtwoordcontrole: zwakke, dubbel gebruikte, oude en verlopen wachtwoorden (alles op dit apparaat)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import strength

OLD_DAYS = 365          # ouder dan een jaar = "oud"
EXPIRING_DAYS = 14      # verloopt binnen twee weken = "verloopt binnenkort"
WEAK_SCORE = 1          # zxcvbn-score 0 of 1 = zwak


@dataclass
class Health:
    weak: list = field(default_factory=list)
    #: groepen items met hetzelfde wachtwoord
    reused: list[list] = field(default_factory=list)
    old: list = field(default_factory=list)
    expired: list = field(default_factory=list)
    expiring: list = field(default_factory=list)

    @property
    def problems(self) -> int:
        return len(self.weak) + sum(len(g) for g in self.reused) + len(self.old) + len(self.expired) + len(self.expiring)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def expiry_state(entry, now: datetime | None = None) -> str:
    """"expired", "expiring" of "" voor een item."""
    expires = _aware(getattr(entry, "expires", None))
    if expires is None:
        return ""
    now = now or datetime.now(timezone.utc)
    if expires <= now:
        return "expired"
    if expires <= now + timedelta(days=EXPIRING_DAYS):
        return "expiring"
    return ""


def check(entries: list, now: datetime | None = None) -> Health:
    now = now or datetime.now(timezone.utc)
    result = Health()
    by_password: dict[str, list] = {}
    for e in entries:
        state = expiry_state(e, now)
        if state == "expired":
            result.expired.append(e)
        elif state == "expiring":
            result.expiring.append(e)
        if not e.password:
            continue
        by_password.setdefault(e.password, []).append(e)
        if strength.evaluate(e.password, [e.username, e.title]).score <= WEAK_SCORE:
            result.weak.append(e)
        changed = _aware(getattr(e, "password_changed", None))
        if changed is not None and changed < now - timedelta(days=OLD_DAYS):
            result.old.append(e)
    result.reused = sorted((group for group in by_password.values() if len(group) > 1),
                           key=lambda g: (-len(g), (g[0].title or "").lower()))
    return result
