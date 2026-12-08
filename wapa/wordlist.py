"""Nickname blacklist.

The blocked-word list now lives in the database so a professor can edit it from
the admin screen (add/remove words, shown in a list). This module reads the
live set from the DB on each check, with a tiny hard-coded fallback so nickname
filtering still works even if the DB is somehow unavailable.
"""
from __future__ import annotations

_FALLBACK = {
    "admin", "host", "server", "null", "undefined",
    "fuck", "shit", "bitch", "cunt", "nigger", "faggot",
    "nazi", "rape", "slut", "whore", "dick", "cock", "pussy",
}


def _blocked_set() -> set[str]:
    try:
        from .store import blacklist_words
        words = blacklist_words()
        return words or _FALLBACK
    except Exception:
        return _FALLBACK


# Look-alike characters players use to sneak past the filter ("sh1t",
# "f u c k", "a$$hole"). Each maps back to the letter it imitates before the
# blocked-word check runs.
_LEET = str.maketrans({
    "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b",
    "9": "g", "@": "a", "$": "s", "!": "i", "+": "t", "€": "e", "£": "l",
})


def _normalise(nickname: str) -> str:
    """Lowercase, map look-alike digits/symbols to letters, then drop anything
    that is not a letter — spaces, dots, underscores and the rest vanish, so
    'F.u_c k' and 'sh1t' both collapse to the plain blocked word."""
    low = (nickname or "").lower().translate(_LEET)
    return "".join(ch for ch in low if ch.isalpha())


def is_blocked(nickname: str) -> bool:
    low = (nickname or "").lower()
    squeezed = _normalise(nickname)
    return any(bad in low or bad in squeezed for bad in _blocked_set())
