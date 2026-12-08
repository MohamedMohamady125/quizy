"""Type-answer fuzzy matching (spec §9). Pure functions, no Flask.
Threshold 0.85 is documented in the Sprint 1 report — do not change it."""
from __future__ import annotations

from difflib import SequenceMatcher


def normalise(s: str) -> str:
    """lower-case, strip, collapse internal whitespace."""
    return " ".join(s.lower().strip().split())


def is_match(given: str, accepted: list[str], threshold: float = 0.85) -> bool:
    g = normalise(given)
    if not g:
        return False
    for a in accepted:
        na = normalise(a)
        if g == na:                 # exact match short-circuits
            return True
        if SequenceMatcher(None, g, na).ratio() >= threshold:
            return True
    return False
