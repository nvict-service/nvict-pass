# -*- coding: utf-8 -*-
"""Wachtwoordgenerator op basis van de cryptografische randomgenerator van het OS."""
from __future__ import annotations

import secrets
from dataclasses import dataclass

LOWER = "abcdefghijklmnopqrstuvwxyz"
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DIGITS = "0123456789"
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?/~"
AMBIGUOUS = set("0O1lI|`'\"")

MIN_LENGTH = 8
MAX_LENGTH = 128


@dataclass
class GeneratorOptions:
    length: int = 20
    lower: bool = True
    upper: bool = True
    digits: bool = True
    symbols: bool = True
    avoid_ambiguous: bool = True


def _pools(opts: GeneratorOptions) -> list[str]:
    pools = []
    for enabled, chars in (
        (opts.lower, LOWER), (opts.upper, UPPER), (opts.digits, DIGITS), (opts.symbols, SYMBOLS),
    ):
        if enabled:
            if opts.avoid_ambiguous:
                chars = "".join(c for c in chars if c not in AMBIGUOUS)
            pools.append(chars)
    if not pools:
        # Niets aangevinkt: val terug op kleine letters, zodat er altijd iets uitkomt.
        pools.append("".join(c for c in LOWER if c not in AMBIGUOUS) if opts.avoid_ambiguous else LOWER)
    return pools


def generate(opts: GeneratorOptions | None = None) -> str:
    """Maak een wachtwoord met minstens één teken uit elke gekozen tekensoort."""
    opts = opts or GeneratorOptions()
    length = max(MIN_LENGTH, min(MAX_LENGTH, int(opts.length)))
    pools = _pools(opts)
    alphabet = "".join(pools)
    chars = [secrets.choice(pool) for pool in pools]
    chars += [secrets.choice(alphabet) for _ in range(length - len(chars))]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


# ------------------------------------------------------------------ woordenzin

MIN_WORDS = 3
MAX_WORDS = 10


@dataclass
class PassphraseOptions:
    words: int = 4
    separator: str = "-"
    capitalize: bool = True
    number: bool = True


def passphrase(opts: PassphraseOptions | None = None) -> str:
    """Woordenzin als 'Fiets-Molen-Zeeland-47': makkelijk te typen, 12 bits per woord (+ 6,6 voor het getal)."""
    from .words_nl import WORDS

    opts = opts or PassphraseOptions()
    count = max(MIN_WORDS, min(MAX_WORDS, int(opts.words)))
    chosen = [secrets.choice(WORDS) for _ in range(count)]
    if opts.capitalize:
        chosen = [w[:1].upper() + w[1:] for w in chosen]
    if opts.number:
        chosen.append(str(secrets.randbelow(90) + 10))
    return (opts.separator or "").join(chosen)
