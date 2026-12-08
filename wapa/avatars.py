"""Procedural SVG avatar generator (spec section 14).

Deterministic: the same `i` always yields the same avatar. No external
references and no image files -- every avatar is a complete standalone <svg>
string, so a 30-player room costs a few KB of markup instead of 30 image
requests. Nothing here is derived from third-party artwork.

Design rule, learned the hard way in Topic 2: each avatar is defined
explicitly rather than by modular arithmetic over a few parts. The first
generated set was criticised for all twelve looking alike. Here every index
gets its own silhouette, its own headgear and its own face, so the twelve are
told apart by outline alone -- which also means they survive being shrunk to a
lobby chip or seen by a player who cannot separate the colours.
"""
from __future__ import annotations

# (light, dark, ink) -- `ink` is the deepest shade, used for facial strokes
# and the gradient floor behind the character.
PALETTES = [
    ("#FFD36B", "#E9951F", "#5A3600"),  # 0  gold
    ("#56D3C4", "#1D9C8C", "#083B36"),  # 1  teal
    ("#FF8A7A", "#E0493A", "#4C130D"),  # 2  coral
    ("#7FC4FF", "#2E7BD6", "#0A2D52"),  # 3  sky
    ("#AEE86B", "#5FA524", "#243F09"),  # 4  lime
    ("#B79BFF", "#7A4FD4", "#271550"),  # 5  violet
    ("#FFC24B", "#B05600", "#3A1C00"),  # 6  amber
    ("#CFE3FF", "#8FA8CC", "#2A3850"),  # 7  ice
    ("#FF9ED2", "#D44E9B", "#4A0E31"),  # 8  rose
    ("#8EE3A1", "#2E9B57", "#0C3A1E"),  # 9  mint
    ("#FFB38A", "#D96A2C", "#4A2008"),  # 10 clay
    ("#9FD8E8", "#3E92AC", "#0E3340"),  # 11 lagoon
]

NAMES = [
    "Beacon", "Visor", "Crown", "Cadet", "Cyclops", "Sprout",
    "Pebble", "Horns", "Bolt", "Halo", "Rotor", "Shield",
]

CX = 60  # horizontal centre of the 120x120 viewBox


# --------------------------------------------------------------------- heads
# Each returns the head outline only. Twelve distinct silhouettes.
def _head(i: int, light: str, dark: str) -> str:
    s = f'fill="{light}" stroke="{dark}" stroke-width="3" stroke-linejoin="round"'
    if i == 0:   # soft square
        return f'<rect x="27" y="33" width="66" height="62" rx="18" {s}/>'
    if i == 1:   # wide visor box
        return f'<rect x="22" y="38" width="76" height="54" rx="10" {s}/>'
    if i == 2:   # pentagon
        return f'<polygon points="60,27 96,54 82,95 38,95 24,54" {s}/>'
    if i == 3:   # tall capsule
        return f'<rect x="33" y="28" width="54" height="68" rx="27" {s}/>'
    if i == 4:   # big circle
        return f'<circle cx="{CX}" cy="63" r="35" {s}/>'
    if i == 5:   # egg, narrow at the top
        return (f'<path d="M60 28 C84 28 92 50 92 66 C92 86 78 96 60 96 '
                f'C42 96 28 86 28 66 C28 50 36 28 60 28 Z" {s}/>')
    if i == 6:   # pebble, lopsided on purpose
        return (f'<path d="M34 46 C40 31 84 28 92 48 C99 66 94 92 62 95 '
                f'C34 97 26 64 34 46 Z" {s}/>')
    if i == 7:   # hexagon
        return f'<polygon points="60,26 94,45 94,81 60,100 26,81 26,45" {s}/>'
    if i == 8:   # arch, flat bottom
        return (f'<path d="M28 95 L28 58 C28 36 92 36 92 58 L92 95 Z" {s}/>')
    if i == 9:   # diamond with rounded corners
        return (f'<path d="M60 24 L96 62 L60 100 L24 62 Z" {s}/>')
    if i == 10:  # cloud / bumpy crown
        return (f'<path d="M30 60 A14 14 0 0 1 46 42 A16 16 0 0 1 74 42 '
                f'A14 14 0 0 1 90 60 L90 92 L30 92 Z" {s}/>')
    # 11 shield
    return (f'<path d="M26 38 L94 38 L94 68 C94 88 76 96 60 99 '
            f'C44 96 26 88 26 68 Z" {s}/>')


# ------------------------------------------------------------------ headgear
def _gear(i: int, light: str, dark: str, ink: str) -> str:
    if i == 0:   # beacon: antenna with a lit bulb
        return (f'<line x1="{CX}" y1="33" x2="{CX}" y2="15" stroke="{dark}" '
                f'stroke-width="3.5" stroke-linecap="round"/>'
                f'<circle cx="{CX}" cy="12" r="6" fill="{light}" stroke="{dark}" '
                f'stroke-width="2.5"/>'
                f'<circle cx="{CX-2}" cy="10" r="1.8" fill="#fff" opacity=".9"/>')
    if i == 1:   # visor: brow bar across the top
        return (f'<rect x="18" y="30" width="84" height="11" rx="5.5" fill="{dark}"/>'
                f'<rect x="24" y="32" width="30" height="4" rx="2" fill="#fff" opacity=".25"/>')
    if i == 2:   # crown: three spikes
        return (f'<polygon points="36,30 42,13 49,30" fill="{light}" stroke="{dark}" stroke-width="2"/>'
                f'<polygon points="53,28 60,8 67,28" fill="{light}" stroke="{dark}" stroke-width="2"/>'
                f'<polygon points="71,30 78,13 84,30" fill="{light}" stroke="{dark}" stroke-width="2"/>')
    if i == 3:   # cadet: cap is drawn in front, see _gear_front
        return ''
    if i == 4:   # cyclops: single bolt fin
        return (f'<path d="M60 28 L52 14 L68 14 Z" fill="{dark}"/>'
                f'<rect x="56" y="10" width="8" height="8" rx="3" fill="{light}" '
                f'stroke="{dark}" stroke-width="2"/>')
    if i == 5:   # sprout: stem and two leaves
        return (f'<line x1="{CX}" y1="30" x2="{CX}" y2="14" stroke="{dark}" '
                f'stroke-width="3" stroke-linecap="round"/>'
                f'<path d="M60 18 C50 10 42 14 44 22 C50 26 57 24 60 18 Z" fill="{light}" '
                f'stroke="{dark}" stroke-width="2"/>'
                f'<path d="M60 22 C70 14 78 18 76 26 C70 30 63 28 60 22 Z" fill="{light}" '
                f'stroke="{dark}" stroke-width="2"/>')
    if i == 6:   # pebble: side ears, one higher
        return (f'<circle cx="24" cy="58" r="9" fill="{dark}"/>'
                f'<circle cx="97" cy="66" r="9" fill="{dark}"/>')
    if i == 7:   # horns
        return (f'<path d="M30 42 C18 34 16 20 26 16 C34 14 38 28 36 40 Z" fill="{dark}"/>'
                f'<path d="M90 42 C102 34 104 20 94 16 C86 14 82 28 84 40 Z" fill="{dark}"/>')
    if i == 8:   # bolt: lightning crest
        return (f'<path d="M66 8 L46 34 L58 34 L52 52 L74 26 L62 26 Z" fill="{light}" '
                f'stroke="{dark}" stroke-width="2.5" stroke-linejoin="round"/>')
    if i == 9:   # halo
        return (f'<ellipse cx="{CX}" cy="18" rx="22" ry="7" fill="none" '
                f'stroke="{light}" stroke-width="5"/>'
                f'<ellipse cx="{CX}" cy="18" rx="22" ry="7" fill="none" '
                f'stroke="{dark}" stroke-width="1.6"/>')
    if i == 10:  # rotor: propeller
        return (f'<line x1="{CX}" y1="40" x2="{CX}" y2="20" stroke="{dark}" stroke-width="3"/>'
                f'<ellipse cx="42" cy="18" rx="16" ry="5" fill="{light}" stroke="{dark}" stroke-width="2"/>'
                f'<ellipse cx="78" cy="18" rx="16" ry="5" fill="{light}" stroke="{dark}" stroke-width="2"/>'
                f'<circle cx="{CX}" cy="18" r="4" fill="{dark}"/>')
    # 11 shield: top fin
    return (f'<path d="M60 38 L60 12 L74 24 Z" fill="{light}" stroke="{dark}" stroke-width="2"/>')


# -------------------------------------------------------- headgear, in front
# A few pieces have to sit ON the head rather than behind it.
def _gear_front(i: int, light: str, dark: str) -> str:
    if i == 3:   # cadet peaked cap
        return (f'<path d="M30 42 C38 22 82 22 90 42 Z" fill="{dark}"/>'
                f'<rect x="22" y="40" width="76" height="9" rx="4.5" fill="{dark}"/>'
                f'<rect x="22" y="40" width="30" height="3" rx="1.5" fill="#fff" opacity=".22"/>'
                f'<circle cx="{CX}" cy="33" r="4" fill="{light}"/>')
    return ''


# ---------------------------------------------------------------------- eyes
def _eyes(i: int, ink: str, light: str, dark: str) -> str:
    lx, rx, y = 44, 76, 62

    def pupils(r_out=8, r_in=4):
        return (f'<circle cx="{lx}" cy="{y}" r="{r_out}" fill="#fff"/>'
                f'<circle cx="{rx}" cy="{y}" r="{r_out}" fill="#fff"/>'
                f'<circle cx="{lx}" cy="{y}" r="{r_in}" fill="{ink}"/>'
                f'<circle cx="{rx}" cy="{y}" r="{r_in}" fill="{ink}"/>'
                f'<circle cx="{lx-2}" cy="{y-2.5}" r="1.5" fill="#fff"/>'
                f'<circle cx="{rx-2}" cy="{y-2.5}" r="1.5" fill="#fff"/>')

    if i in (0, 5, 10):      # wide open
        return pupils()
    if i in (1, 11):         # glowing slot across a visor face
        return (f'<rect x="30" y="{y-8}" width="60" height="17" rx="8.5" fill="{ink}"/>'
                f'<circle cx="{lx}" cy="{y}" r="4" fill="{light}"/>'
                f'<circle cx="{rx}" cy="{y}" r="4" fill="{light}"/>')
    if i == 2:               # regal half-lidded
        return (f'<path d="M{lx-9} {y} A9 9 0 0 1 {lx+9} {y} Z" fill="#fff"/>'
                f'<path d="M{rx-9} {y} A9 9 0 0 1 {rx+9} {y} Z" fill="#fff"/>'
                f'<circle cx="{lx}" cy="{y-2}" r="3.5" fill="{ink}"/>'
                f'<circle cx="{rx}" cy="{y-2}" r="3.5" fill="{ink}"/>')
    if i == 3:               # small determined dots with brows
        return (f'<circle cx="{lx}" cy="{y}" r="5" fill="{ink}"/>'
                f'<circle cx="{rx}" cy="{y}" r="5" fill="{ink}"/>'
                f'<rect x="{lx-8}" y="{y-12}" width="16" height="4" rx="2" fill="{ink}" '
                f'transform="rotate(8 {lx} {y-10})"/>'
                f'<rect x="{rx-8}" y="{y-12}" width="16" height="4" rx="2" fill="{ink}" '
                f'transform="rotate(-8 {rx} {y-10})"/>')
    if i == 4:               # one big eye
        return (f'<circle cx="{CX}" cy="{y}" r="17" fill="#fff" stroke="{dark}" stroke-width="2.5"/>'
                f'<circle cx="{CX}" cy="{y}" r="8" fill="{ink}"/>'
                f'<circle cx="{CX-3}" cy="{y-4}" r="2.8" fill="#fff"/>')
    if i == 6:               # sleepy arcs
        return (f'<path d="M{lx-9} {y+2} Q{lx} {y-7} {lx+9} {y+2}" fill="none" '
                f'stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>'
                f'<path d="M{rx-9} {y+2} Q{rx} {y-7} {rx+9} {y+2}" fill="none" '
                f'stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>')
    if i == 7:               # fierce angled slits
        return (f'<path d="M{lx-10} {y-6} L{lx+9} {y+1} L{lx-10} {y+4} Z" fill="{ink}"/>'
                f'<path d="M{rx+10} {y-6} L{rx-9} {y+1} L{rx+10} {y+4} Z" fill="{ink}"/>')
    if i == 8:               # square goggles
        return (f'<rect x="{lx-10}" y="{y-9}" width="20" height="18" rx="4" fill="#fff" '
                f'stroke="{dark}" stroke-width="2.5"/>'
                f'<rect x="{rx-10}" y="{y-9}" width="20" height="18" rx="4" fill="#fff" '
                f'stroke="{dark}" stroke-width="2.5"/>'
                f'<circle cx="{lx}" cy="{y}" r="4" fill="{ink}"/>'
                f'<circle cx="{rx}" cy="{y}" r="4" fill="{ink}"/>')
    # 9 calm closed eyes
    return (f'<path d="M{lx-9} {y} Q{lx} {y+8} {lx+9} {y}" fill="none" '
            f'stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>'
            f'<path d="M{rx-9} {y} Q{rx} {y+8} {rx+9} {y}" fill="none" '
            f'stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>')


# --------------------------------------------------------------------- mouth
def _mouth(i: int, ink: str, light: str) -> str:
    y = 83
    if i in (0, 5, 9):       # friendly smile
        return (f'<path d="M48 {y} Q60 {y+11} 72 {y}" fill="none" stroke="{ink}" '
                f'stroke-width="4.5" stroke-linecap="round"/>')
    if i in (1, 8, 11):      # speaker grille
        return (f'<rect x="46" y="{y-3}" width="28" height="9" rx="4.5" fill="{ink}" opacity=".85"/>'
                f'<rect x="50" y="{y-1}" width="2.5" height="5" rx="1.2" fill="{light}"/>'
                f'<rect x="56" y="{y-1}" width="2.5" height="5" rx="1.2" fill="{light}"/>'
                f'<rect x="62" y="{y-1}" width="2.5" height="5" rx="1.2" fill="{light}"/>'
                f'<rect x="68" y="{y-1}" width="2.5" height="5" rx="1.2" fill="{light}"/>')
    if i in (2, 3):          # neutral bar
        return f'<rect x="50" y="{y-2}" width="20" height="6" rx="3" fill="{ink}"/>'
    if i in (4, 10):         # small open circle
        return f'<circle cx="{CX}" cy="{y+2}" r="6.5" fill="{ink}"/>'
    if i == 6:               # tiny content line
        return (f'<path d="M52 {y+1} Q60 {y+6} 68 {y+1}" fill="none" stroke="{ink}" '
                f'stroke-width="4" stroke-linecap="round"/>')
    # 7 grin with a fang
    return (f'<path d="M46 {y-1} Q60 {y+12} 74 {y-1} Z" fill="{ink}"/>'
            f'<polygon points="54,{y+2} 58,{y+9} 61,{y+2}" fill="#fff"/>')


def avatar_svg(i: int, size: int = 120) -> str:
    """Return a complete standalone <svg> for avatar `i` (0..11)."""
    i = int(i) % 12
    light, dark, ink = PALETTES[i]
    gid = f"qzg{i}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 120 120" role="img" aria-label="Avatar {i + 1}, {NAMES[i]}">'
        f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{dark}"/>'
        f'<stop offset="1" stop-color="#160B26"/></linearGradient></defs>'
        f'<rect x="2" y="2" width="116" height="116" rx="30" fill="url(#{gid})"/>'
        f'{_gear(i, light, dark, ink)}'
        f'{_head(i, light, dark)}'
        f'{_gear_front(i, light, dark)}'
        f'{_eyes(i, ink, light, dark)}'
        f'{_mouth(i, ink, light)}'
        f'</svg>'
    )
