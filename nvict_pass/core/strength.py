# -*- coding: utf-8 -*-
"""Sterkte van een wachtwoord inschatten met zxcvbn (score 0-4)."""
from __future__ import annotations

from dataclasses import dataclass

from zxcvbn import zxcvbn

# Minimale score voor een hoofdwachtwoord: 3 = "sterk".
MASTER_MIN_SCORE = 3


@dataclass
class Strength:
    score: int          # 0..4
    label_nl: str
    label_en: str
    color: str


_LEVELS = [
    ("Zeer zwak", "Very weak", "#d13438"),
    ("Zwak", "Weak", "#d13438"),
    ("Redelijk", "Fair", "#ff8c00"),
    ("Sterk", "Strong", "#28a745"),
    ("Zeer sterk", "Very strong", "#28a745"),
]


def evaluate(password: str, user_inputs: list[str] | None = None) -> Strength:
    if not password:
        nl, en, color = _LEVELS[0]
        return Strength(0, nl, en, color)
    # zxcvbn is traag bij heel lange invoer; de eerste 100 tekens zeggen genoeg.
    result = zxcvbn(password[:100], user_inputs=user_inputs or [])
    score = int(result["score"])
    nl, en, color = _LEVELS[score]
    return Strength(score, nl, en, color)
