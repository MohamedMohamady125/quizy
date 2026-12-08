"""Quizy logo. Drawn in code, like everything else visual in this project.

Two pieces:
  mark_svg()      the square app mark: a gold tile holding a Q whose tail is
                  one of the four answer shapes, tying the logo to the game.
  wordmark_svg()  mark plus the word QUIZY and the tagline, for wide headers.
"""
from __future__ import annotations

GOLD_HI = "#FFD873"
GOLD_LO = "#F2A81B"
INK = "#2A1105"
VIOLET = "#7A4FD4"
RED = "#C22B3F"
BLUE = "#125CA6"
GREEN = "#0E7A4D"
WHITE = "#FFFFFF"


def mark_svg(size: int = 128, rounded: bool = True) -> str:
    """Square Quizy mark. `rounded` off gives a flat tile for favicons."""
    r = 28 if rounded else 0
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 128 128" role="img" aria-label="Quizy">'
        f'<defs>'
        f'<linearGradient id="qzTile" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{GOLD_HI}"/>'
        f'<stop offset="1" stop-color="{GOLD_LO}"/></linearGradient>'
        f'</defs>'
        # tile
        f'<rect x="0" y="0" width="128" height="128" rx="{r}" fill="url(#qzTile)"/>'
        # soft top highlight so the tile does not read flat
        f'<rect x="8" y="7" width="112" height="46" rx="{max(r - 8, 0)}" '
        f'fill="#fff" opacity="0.18"/>'
        # the Q ring
        f'<circle cx="60" cy="60" r="31" fill="none" stroke="{INK}" stroke-width="13"/>'
        # the tail, an answer diamond rather than a plain stroke
        f'<rect x="78" y="78" width="30" height="30" rx="5" fill="{VIOLET}" '
        f'transform="rotate(45 93 93)"/>'
        f'<rect x="84" y="84" width="18" height="18" rx="3" fill="{WHITE}" '
        f'transform="rotate(45 93 93)" opacity="0.92"/>'
        f'</svg>'
    )


def wordmark_svg(height: int = 64) -> str:
    """Mark, wordmark and tagline on one line. Scales by height."""
    w = int(height * 4.45)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{height}" '
        f'viewBox="0 0 356 80" role="img" aria-label="Quizy, Quiz and Conquer">'
        f'<defs>'
        f'<linearGradient id="qzTile2" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{GOLD_HI}"/>'
        f'<stop offset="1" stop-color="{GOLD_LO}"/></linearGradient>'
        f'</defs>'
        f'<g transform="translate(0,8) scale(0.5)">'
        f'<rect x="0" y="0" width="128" height="128" rx="28" fill="url(#qzTile2)"/>'
        f'<rect x="8" y="7" width="112" height="46" rx="20" fill="#fff" opacity="0.18"/>'
        f'<circle cx="60" cy="60" r="31" fill="none" stroke="{INK}" stroke-width="13"/>'
        f'<rect x="78" y="78" width="30" height="30" rx="5" fill="{VIOLET}" '
        f'transform="rotate(45 93 93)"/>'
        f'<rect x="84" y="84" width="18" height="18" rx="3" fill="{WHITE}" '
        f'transform="rotate(45 93 93)" opacity="0.92"/>'
        f'</g>'
        f'<text x="82" y="47" font-family="Inter,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="40" font-weight="800" letter-spacing="3" fill="{WHITE}">QUIZ'
        f'<tspan fill="{GOLD_HI}">Y</tspan></text>'
        f'<text x="84" y="68" font-family="Inter,Segoe UI,Helvetica,Arial,sans-serif" '
        f'font-size="13" font-weight="700" letter-spacing="5.5" fill="{VIOLET}">'
        f'QUIZ &amp; CONQUER</text>'
        f'</svg>'
    )
