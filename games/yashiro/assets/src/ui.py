"""UI pieces (nine-patch panels and buttons, icons, the question sheet, the radial build menu,
upgrade cards, combo, wave banner, stars, focus, cooldown, threat, damage types, info card,
health bars) and projectiles. Charms are in charms.py."""

from __future__ import annotations

import math

from ink import (BAMBOO, BRONZE, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SLATE, STONE,
                 VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix, path, poly, rect,
                 pentagram_d, shade, star_points)
from people import arrow, bow, gohei, ofuda, shide, staff
from towers import STRAW_ROPE, flame_shape, shimenawa


# -- nine-patch pieces ------------------------------------------------------------------
def panel(fill: str, edge: str) -> Svg:
    """96x96, patch margins 28: corners carry the vermilion brackets, edges stretch."""
    s = Svg(96, 96)
    s.flat(rect(6, 8, 86, 84, 10), INDIGO, opacity=0.25)
    s.solid(rect(4, 4, 86, 86, 10), fill, rim=0, line=5)
    s.line("M14,12 L82,12", 2, mix(fill, INK, 0.2), 0.6)
    for x, y, sx, sy in ((4, 4, 1, 1), (90, 4, -1, 1), (4, 90, 1, -1), (90, 90, -1, -1)):
        s.line(f"M{x + sx * 6},{y + sy * 20} L{x + sx * 6},{y + sy * 6} L{x + sx * 20},{y + sy * 6}", 4, edge)
    return s


def button(fill: str, pressed: bool) -> Svg:
    """96x64, patch margins 22 left/right, 20 top, 24 bottom."""
    s = Svg(96, 64)
    lip = 0 if pressed else 6
    top = 4 + (6 - lip)
    s.solid(rect(4, top, 88, 52, 12), deep(fill), rim=0, line=5)
    s.solid(rect(4, top, 88, 52 - lip, 12), fill, rim=0, line=5)
    s.line(f"M16,{top + 8} L80,{top + 8}", 3, light(fill), 0.8)
    return s


# -- icons (96x96) ------------------------------------------------------------------------
def icon_spirit() -> Svg:
    s = Svg(96, 96)
    s.glow(48, 56, 44, FROST, 0.5)
    s.solid(path("M30,62 Q26,34 44,14 Q42,34 54,40 Q58,26 66,22 Q74,46 70,64 Q66,84 48,84 Q32,82 30,62 Z"), FROST,
            rim=5, lit=PAPER, ink=INDIGO)
    s.solid(path("M40,64 Q40,48 48,40 Q58,52 58,64 Q56,74 48,74 Q40,74 40,64 Z"), PAPER, rim=0, line=0)
    return s


def icon_life() -> Svg:
    s = Svg(96, 96)
    s.flat(ellipse(48, 86, 34, 6), INDIGO, opacity=0.2)
    for x in (28, 68):
        s.solid(rect(x - 5, 34, 10, 50, 2), VERMILION, rim=3, lit=light(VERMILION))
    s.solid(rect(16, 40, 64, 9, 2), VERMILION, rim=2)
    s.solid(path("M6,22 Q48,32 90,22 L84,32 Q48,40 12,32 Z"), VERMILION, rim=3, lit=light(VERMILION))
    s.solid(path("M4,16 Q48,26 92,16 L88,22 Q48,31 8,22 Z"), INK, rim=0, line=3)
    return s


def icon_bamboo() -> Svg:
    s = Svg(96, 96)
    s.solid(path("M38,90 L42,8 L58,8 L56,90 Z"), BAMBOO, rim=5, lit=light(BAMBOO))
    for y in (34, 62):
        s.line(f"M38,{y} Q49,{y + 4} 58,{y}", 4, INK)
    s.solid(path("M58,34 Q76,16 92,22 Q78,32 58,36 Z"), mix(BAMBOO, GOLD, 0.15), rim=2, line=4)
    s.solid(path("M40,62 Q20,48 6,56 Q20,64 40,64 Z"), mix(BAMBOO, GOLD, 0.15), rim=2, line=4)
    return s


def icon_combo() -> Svg:
    s = Svg(96, 96)
    s.glow(48, 56, 44, GOLD, 0.45)
    s.solid(flame_shape(48, 86, 52, 76, 4), VERMILION, rim=5, lit=GOLD)
    s.solid(flame_shape(48, 84, 26, 44, 2), GOLD, rim=3, lit=PAPER)
    return s


# -- projectiles ---------------------------------------------------------------------------
def proj_arrow() -> Svg:
    s = Svg(72, 24)
    arrow(s, 6, 12, 60, 12, VERMILION)
    return s


def proj_talisman() -> Svg:
    s = Svg(48, 56)
    s.glow(24, 28, 24, GOLD, 0.6)
    ofuda(s, 24, 28, 16, 38, 0)
    return s


def proj_bell() -> Svg:
    s = Svg(48, 48)
    s.glow(24, 24, 22, GOLD, 0.4)
    s.solid(path("M14,34 Q12,14 24,10 Q36,14 34,34 L38,38 L10,38 Z"), BRONZE, rim=3, lit=light(GOLD))
    s.solid(circle(24, 40, 4), BRONZE, rim=0, line=2.5)
    s.line("M14,26 L34,26", 2, INK)
    return s


def proj_light() -> Svg:
    s = Svg(64, 64)
    s.glow(32, 32, 32, GOLD, 0.8)
    for i in range(8):
        a = math.radians(i * 45)
        s.line(f"M{32 + math.cos(a) * 14:.1f},{32 + math.sin(a) * 14:.1f} L{32 + math.cos(a) * 26:.1f},{32 + math.sin(a) * 26:.1f}",
               3, light(GOLD))
    s.solid(circle(32, 32, 11), PAPER, rim=0, line=3, ink=GOLD)
    return s



# -- the question sheet -------------------------------------------------------------------
def question_panel() -> Svg:
    """128x128, patch margins 44: a washi card with an ink border and vermilion corner brackets."""
    s = Svg(128, 128)
    s.flat(rect(6, 10, 118, 116, 18), INDIGO, opacity=0.22)
    s.solid(rect(4, 6, 118, 116, 18), WASHI, rim=0, line=5)
    s.solid(rect(12, 14, 102, 100, 10), "none", rim=0, line=2, ink=mix(WASHI, INK, 0.25))
    for x, y, sx, sy in ((4, 6, 1, 1), (122, 6, -1, 1), (4, 122, 1, -1), (122, 122, -1, -1)):
        s.line(f"M{x + sx * 9},{y + sy * 30} L{x + sx * 9},{y + sy * 9} L{x + sx * 30},{y + sy * 9}", 4.5, VERMILION)
    return s


ANSWER_LOOKS = {
    "": (PAPER, INK),
    "pressed": (mix(PAPER, GOLD, 0.25), INK),
    "right": (mix(BAMBOO, WASHI, 0.62), mix(BAMBOO, INK, 0.45)),
    "wrong": (mix(VERMILION, WASHI, 0.66), WOOD),
}


def answer_button(look: str) -> Svg:
    """128x96, patch margins 34 left, 42 right, 30 top, 36 bottom: one of the four answers. The
    right and wrong looks carry a tick or a cross in the right margin."""
    fill, edge = ANSWER_LOOKS[look]
    s = Svg(128, 96)
    lip = 0 if look == "pressed" else 7
    top = 4 + (7 - lip)
    s.solid(rect(4, top, 120, 84, 16), deep(fill) if look else mix(WASHI, INK, 0.3), rim=0, line=4.5, ink=edge)
    s.solid(rect(4, top, 120, 84 - lip, 16), fill, rim=0, line=4.5, ink=edge)
    s.line(f"M20,{top + 10} L108,{top + 10}", 3, light(fill), 0.9)
    if look == "right":
        s.line(f"M92,{top + 38} L100,{top + 48} L112,{top + 26}", 6, edge)
    elif look == "wrong":
        s.line(f"M94,{top + 28} L110,{top + 48} M110,{top + 28} L94,{top + 48}", 5.5, edge)
    return s


LETTERS = {  # A-D as brush strokes, in a 24x28 box centred on (0, 0)
    "a": "M-10,13 L0,-13 L10,13 M-5.5,4 L5.5,4",
    "b": "M-8,-13 L-8,13 M-8,-13 L1,-13 Q9,-13 9,-6.5 Q9,0 1,0 L-8,0 M1,0 Q11,0 11,6.5 Q11,13 1,13 L-8,13",
    "c": "M10,-8 Q6,-13 0,-13 Q-11,-13 -11,0 Q-11,13 0,13 Q6,13 10,8",
    "d": "M-9,-13 L-9,13 L-1,13 Q11,13 11,0 Q11,-13 -1,-13 Z",
}


def badge(letter: str) -> Svg:
    """72x72, centre: the answer's letter on an ink disc with a vermilion ring."""
    s = Svg(72, 72)
    s.solid(circle(36, 36, 30), INK, rim=0, line=0)
    s.solid(circle(36, 36, 26), "none", rim=0, line=2.5, ink=VERMILION)
    with s.at(36, 36):
        s.line(LETTERS[letter], 5, WASHI)
    return s


# -- the radial build menu ----------------------------------------------------------------
def radial_ring() -> Svg:
    """420x420, centre: the ring the tower choices sit on, around the tapped pad."""
    s = Svg(420, 420)
    c = 210
    s.flat(circle(c, c, 168), INDIGO, opacity=0.28)
    s.solid(circle(c, c, 150), "none", rim=0, line=26, ink=mix(WASHI, INK, 0.1))
    s.line(f"M{c - 150},{c} A150,150 0 1 0 {c + 150},{c} A150,150 0 1 0 {c - 150},{c}", 20, WASHI, 0.92)
    for r in (137, 163):
        s.solid(circle(c, c, r), "none", rim=0, line=2.5)
    for i in range(4):
        a = math.radians(45 + i * 90)
        shide(s, c + math.cos(a) * 150 - 4, c + math.sin(a) * 150 - 6, 22, 8)
    return s


def radial_slot(locked: bool) -> Svg:
    """112x112, centre: the disc a tower icon sits in."""
    s = Svg(112, 112)
    fill = mix(STONE, INK, 0.25) if locked else PAPER
    s.flat(circle(57, 60, 50), INDIGO, opacity=0.25)
    s.solid(circle(56, 56, 50), fill, rim=4, lit=light(fill))
    s.solid(circle(56, 56, 44), "none", rim=0, line=3, ink=STONE if locked else VERMILION)
    return s


def radial_lock() -> Svg:
    """112x112, centre: crossed paper seals laid over a slot that is not for sale yet."""
    s = Svg(112, 112)
    with s.at(56, 56):
        for rot in (-30, 30):
            with s.at(0, 0, rot=rot):
                s.solid(rect(-44, -8, 88, 16, 2), PAPER, rim=2, line=3)
        s.solid(circle(0, 0, 9), VERMILION, rim=1.5, line=3)
    return s


def tower_icon(tid: str) -> Svg:
    """96x96, centre: the tower's person, head and shoulders, cut to a circle."""
    from people import figure
    outfit, arms, prop = {"archer": ("archer", "forward", "bow"), "onmyoji": ("onmyoji", "forward", "ofuda"),
                          "monk": ("monk", "down", "staff"), "miko": ("miko", "forward", "gohei")}[tid]
    s = Svg(96, 96)
    s.flat(circle(48, 48, 40), mix(WASHI, GOLD, 0.25))
    with s.clip(circle(48, 48, 40)):
        with s.at(48, 158, 1.45):
            figure(s, outfit, arms)
            if prop == "bow":
                bow(s, -30, -100, -10, 16)
            elif prop == "ofuda":
                ofuda(s, 38, -50, 10, 24, 20)
            elif prop == "staff":
                staff(s, -30, -128, -10)
            else:
                gohei(s, 37, -96, -38)
    s.solid(circle(48, 48, 40), "none", rim=0, line=4)
    return s


def cost_pill() -> Svg:
    """96x44, centre: the price under a tower icon; a spirit flame at the left, number by the scene."""
    s = Svg(96, 44)
    s.solid(rect(4, 4, 88, 36, 18), INK, rim=0, line=0)
    s.solid(path("M18,30 Q14,18 22,8 Q22,16 27,18 Q30,13 32,12 Q36,22 32,30 Q28,36 24,36 Q18,35 18,30 Z"), FROST,
            rim=2, lit=PAPER, ink=INDIGO, line=2.5)
    return s


def radial_cancel() -> Svg:
    s = Svg(72, 72)
    s.solid(circle(36, 36, 28), INK, rim=0, line=0)
    s.line("M26,26 L46,46 M46,26 L26,46", 5, WASHI)
    return s


# -- upgrade and branch cards ---------------------------------------------------------------
CARD_W, CARD_H = 256, 352


def card(tid: str | None = None, tier: str | None = None) -> Svg:
    """256x352, centre: an upgrade card. The top window shows the tower at that tier; the lower
    third is left plain for the name and price. Without a tower it is a plain frame."""
    import towers
    s = Svg(CARD_W, CARD_H)
    art = towers.TOWERS[tid](tier) if tid else None
    if art:
        s._n = art._n
    s.flat(rect(8, 12, 244, 336, 16), INDIGO, opacity=0.25)
    s.solid(rect(4, 6, 244, 336, 16), WASHI, rim=0, line=5)
    if art:
        win = rect(18, 20, 216, 216, 10)
        sky = {"t2": mix(FROST, WASHI, 0.55), "t3a": mix(GOLD, WASHI, 0.6), "t3b": mix(SAKURA, WASHI, 0.45)}[tier]
        s.flat(win, sky)
        with s.clip(win):
            s.flat(ellipse(126, 236, 120, 34), mix(sky, BAMBOO, 0.35))
            s.embed(art, 126 - 96 * 0.92, 232 - 236 * 0.92, 0.92)
        s.solid(win, "none", rim=0, line=4)
    s.line("M30,252 L222,252", 2, mix(WASHI, INK, 0.3))
    for x in (18, 234):
        s.solid(circle(x, 252, 4), VERMILION, rim=0, line=2)
    return s


def card_selected() -> Svg:
    """256x352, centre: laid over the chosen card."""
    s = Svg(CARD_W, CARD_H)
    s.solid(rect(4, 6, 244, 336, 16), "none", rim=0, line=10, ink=GOLD)
    s.solid(rect(4, 6, 244, 336, 16), "none", rim=0, line=3)
    for x, y, sx, sy in ((4, 6, 1, 1), (248, 6, -1, 1), (4, 342, 1, -1), (248, 342, -1, -1)):
        s.line(f"M{x + sx * 2},{y + sy * 34} L{x + sx * 2},{y + sy * 2} L{x + sx * 34},{y + sy * 2}", 6, VERMILION)
    return s


# -- combo, wave banner, stars ------------------------------------------------------------
def combo_flame(i: int, n: int = 4) -> Svg:
    """96x96, centre: one frame of the flame beside the combo meter."""
    s = Svg(96, 96)
    t = i / n
    sw = math.sin(t * math.tau)
    s.glow(48, 58, 42 + sw * 3, GOLD, 0.45)
    s.solid(flame_shape(48, 86, 50 + sw * 3, 74 + math.cos(t * math.tau) * 5, 5 * sw), VERMILION, rim=5, lit=GOLD)
    s.solid(flame_shape(48, 84, 24, 42 - sw * 4, -3 * sw), GOLD, rim=3, lit=PAPER)
    return s


def combo_meter() -> Svg:
    """96x48, patch margins 24 left/right, 20 top/bottom: the empty track."""
    s = Svg(96, 48)
    s.solid(rect(4, 6, 88, 36, 18), mix(INDIGO, INK, 0.3), rim=0, line=4.5)
    s.line("M20,14 L76,14", 2.5, light(INDIGO), 0.6)
    return s


def combo_fill() -> Svg:
    """96x48, same margins as the meter: the filled part, laid over it."""
    s = Svg(96, 48)
    s.solid(rect(8, 10, 80, 28, 14), VERMILION, rim=0, line=0)
    s.flat(rect(8, 24, 80, 14, 7), mix(VERMILION, GOLD, 0.35))
    s.line("M20,15 L76,15", 3, light(GOLD), 0.9)
    return s


def wave_banner() -> Svg:
    """1000x170, centre: a sweep of ink across the top of the board; the scene writes the wave
    on it in washi with the brush font."""
    s = Svg(1000, 170)
    d = ("M40,62 Q60,40 120,44 L860,36 Q930,34 962,52 L948,64 L976,74 L944,88 L968,104 Q930,132 860,130 "
         "L140,136 Q70,140 44,116 L64,102 L30,92 L58,80 Z")
    s.flat(path(d.replace("M40,62", "M46,70", 1)), INDIGO, opacity=0.25)
    s.solid(path(d), INK, rim=0, line=0)
    for y, x0, x1, op in ((56, 150, 820, 0.25), (118, 120, 760, 0.2), (70, 640, 900, 0.18)):
        s.line(f"M{x0},{y} Q{(x0 + x1) / 2},{y - 3} {x1},{y + 1}", 3, WASHI, op)
    s.solid(rect(880, 64, 52, 52, 6), VERMILION, rim=3, lit=light(VERMILION), line=0)
    s.solid(rect(888, 72, 36, 36, 3), "none", rim=0, line=2.5, ink=mix(VERMILION, WASHI, 0.6))
    s.flat(circle(906, 90, 7), mix(VERMILION, WASHI, 0.6))
    return s


def star(on: bool) -> Svg:
    s = Svg(96, 96)
    if on:
        s.glow(48, 50, 46, GOLD, 0.5)
    fill = GOLD if on else mix(WASHI, INK, 0.22)
    s.solid(poly(star_points(48, 50, 40, 18)), fill, rim=5, lit=light(fill), line=5 if on else 4,
            ink=INK if on else mix(WASHI, INK, 0.45))
    return s


# -- after the first play test ---------------------------------------------------------------
def focus_pip(on: bool) -> Svg:
    """64x64, centre: one focus (集中) charge. Lit: a gold flame in a vermilion ring; spent: the
    empty ring, dim, so a row of pips reads as charges left."""
    s = Svg(64, 64)
    if on:
        s.glow(32, 34, 30, GOLD, 0.55)
        s.solid(circle(32, 32, 24), VERMILION, rim=3, lit=light(VERMILION), line=4)
        s.solid(flame_shape(32, 46, 22, 32, 2), GOLD, rim=2.5, lit=PAPER, line=3)
    else:
        s.solid(circle(32, 32, 24), mix(INDIGO, INK, 0.3), rim=0, line=4, ink=mix(WASHI, INK, 0.45))
        s.solid(flame_shape(32, 46, 22, 32, 2), "none", rim=0, line=2.5, ink=mix(WASHI, INK, 0.45))
    return s


def cooldown_ring() -> Svg:
    """128x128, centre: the ring a TextureProgressBar fills radially as an ability recharges;
    draw it once dim under the bar and once full in the bar."""
    s = Svg(128, 128)
    s.solid(circle(64, 64, 50), "none", rim=0, line=18)
    s.solid(circle(64, 64, 50), "none", rim=0, line=11, ink=PAPER)
    for i in range(12):
        a = math.radians(i * 30)
        s.line(f"M{64 + math.cos(a) * 44:.1f},{64 + math.sin(a) * 44:.1f} "
               f"L{64 + math.cos(a) * 56:.1f},{64 + math.sin(a) * 56:.1f}", 1.6, mix(PAPER, INK, 0.3), 0.7)
    return s


def threat() -> Svg:
    """96x96, centre: shown over a tower a yokai is about to strike: a vermilion warning plaque
    (a diamond) with an exclamation mark drawn as strokes, and claw slashes behind it."""
    s = Svg(96, 96)
    s.glow(48, 48, 48, VERMILION, 0.45)
    for i in range(3):
        x = 18 + i * 12
        s.line(f"M{x},14 Q{x + 16},40 {x + 30},78", 5, INK, 0.85)
    s.solid(poly([(48, 8), (88, 48), (48, 88), (8, 48)]), VERMILION, rim=5, lit=light(VERMILION), line=5)
    s.solid(poly([(48, 20), (76, 48), (48, 76), (20, 48)]), "none", rim=0, line=2.5, ink=mix(VERMILION, WASHI, 0.6))
    s.line("M48,30 L48,52", 9, WASHI)
    s.flat(circle(48, 65, 5.5), WASHI)
    return s


def damage_icon(kind: str) -> Svg:
    """64x64, centre: the damage types on a yokai's and a tower's info card. Physical: a steel
    arrowhead on washi; spirit: a pentagram and ghost flame on indigo; area: a burst on
    vermilion."""
    s = Svg(64, 64)
    if kind == "physical":
        s.solid(circle(32, 32, 28), PAPER, rim=3, lit="#ffffff", line=4)
        s.line("M14,50 L34,30", 6, WOOD)
        s.solid(poly([(30, 20), (48, 16), (44, 34), (38, 28), (36, 26)]), STONE, rim=2, lit=light(STONE), line=3)
        s.solid(poly([(12, 44), (20, 52), (14, 54), (10, 50)]), VERMILION, rim=0, line=2.5)
    elif kind == "spirit":
        s.solid(circle(32, 32, 28), INDIGO, rim=3, lit=light(INDIGO), line=4)
        s.line(pentagram_d(32, 34, 20), 2.2, GOLD, 0.8)
        s.solid(path("M24,40 Q22,26 30,14 Q30,24 36,26 Q38,20 40,18 Q46,32 40,42 Q36,48 32,48 Q26,47 24,40 Z"), FROST,
                rim=2, lit=PAPER, ink=INDIGO, line=2.5)
    else:
        s.solid(circle(32, 32, 28), VERMILION, rim=3, lit=light(VERMILION), line=4)
        for r, w in ((20, 3), (12, 2.5)):
            s.solid(circle(32, 32, r), "none", rim=0, line=w, ink=GOLD)
        s.flat(poly(star_points(32, 32, 10, 4, 8)), PAPER)
    return s


def info_card() -> Svg:
    """192x256, nine-patch 40 left/right, 76 top, 40 bottom: the info card of a tower, yokai,
    charm or talent. The vermilion header takes the name; an i seal sits in the corner."""
    s = Svg(192, 256)
    s.flat(rect(8, 12, 180, 240, 14), INDIGO, opacity=0.25)
    s.solid(rect(4, 6, 180, 240, 14), WASHI, rim=0, line=5)
    s.solid(path("M6,22 Q6,8 20,8 L168,8 Q182,8 182,22 L182,60 L6,60 Z"), VERMILION, rim=0, line=0)
    s.line("M6,60 L182,60", 4)
    s.line("M14,66 L174,66", 2, mix(WASHI, INK, 0.3))
    s.solid(rect(12, 72, 164, 166, 8), "none", rim=0, line=2, ink=mix(WASHI, INK, 0.2))
    for x, y, sx, sy in ((4, 246, 1, -1), (184, 246, -1, -1)):
        s.line(f"M{x + sx * 9},{y + sy * 30} L{x + sx * 9},{y + sy * 9} L{x + sx * 30},{y + sy * 9}", 4, VERMILION)
    s.solid(circle(166, 34, 14), WASHI, rim=0, line=3)
    s.line("M166,30 L166,42", 4, VERMILION)
    s.flat(circle(166, 25, 2.6), VERMILION)
    return s


def new_label() -> Svg:
    """160x56, nine-patch 34 left/right, 16 top/bottom: the "New word" tag over a nopperabō.
    A gold ribbon with notched ends; the scene writes the words on it."""
    s = Svg(160, 56)
    d = "M4,10 L156,10 L144,28 L156,46 L4,46 L16,28 Z"
    s.flat(path(d.replace("M4,10", "M6,14", 1)), INDIGO, opacity=0.3)
    s.solid(path(d), GOLD, rim=3, lit=light(GOLD), line=4)
    s.line("M24,16 L136,16", 2, PAPER, 0.8)
    s.line("M24,40 L136,40", 1.6, deep(GOLD), 0.6)
    return s


def start_wave_button(pressed: bool = False) -> Svg:
    """360x128, nine-patch 128 left, 40 right, 34 top, 44 bottom: the big Start wave button, a
    taiko drum in the left margin (never stretched), the label written on the right."""
    s = Svg(360, 128)
    lip = 0 if pressed else 10
    top = 6 + (10 - lip)
    s.flat(rect(8, top + 8, 348, 104, 24), INDIGO, opacity=0.25)
    s.solid(rect(4, top, 348, 104, 24), deep(VERMILION), rim=0, line=6)
    s.solid(rect(4, top, 348, 104 - lip, 24), VERMILION, rim=0, line=6)
    s.line(f"M30,{top + 14} L326,{top + 14}", 4, light(VERMILION), 0.8)
    cy = top + (104 - lip) / 2
    s.solid(ellipse(66, cy, 40, 36), mix(WOOD, INK, 0.1), rim=4, lit=light(WOOD), line=5)
    s.solid(ellipse(66, cy, 28, 26), mix(WASHI, GOLD, 0.2), rim=0, line=3.5)
    s.line(f"M54,{cy + 6} Q66,{cy - 16} 80,{cy}", 4.5, VERMILION)
    s.flat(circle(54, cy + 6, 4), VERMILION)
    for a in range(0, 360, 45):
        r = math.radians(a)
        s.flat(circle(66 + math.cos(r) * 34, cy + math.sin(r) * 31, 2.6), GOLD)
    s.line(f"M104,{cy - 30} L120,{cy - 44} M106,{cy + 30} L122,{cy + 44}", 6, INK)
    s.line(f"M104,{cy - 30} L120,{cy - 44} M106,{cy + 30} L122,{cy + 44}", 3, mix(WOOD, WASHI, 0.4))
    return s


def health(part: str) -> Svg:
    """96x28, nine-patch 14 left/right, 10 top/bottom: a tower's health bar. "back" is the ink
    track, "fill" bamboo green, "danger" vermilion (swap when a strike is coming or health is
    low). Lay the fill over the back at the health's width."""
    s = Svg(96, 28)
    if part == "back":
        s.solid(rect(3, 3, 90, 22, 11), mix(INDIGO, INK, 0.4), rim=0, line=4)
        s.line("M14,9 L82,9", 2, light(INDIGO), 0.5)
    else:
        col = BAMBOO if part == "fill" else VERMILION
        s.solid(rect(6, 6, 84, 16, 8), col, rim=0, line=0)
        s.flat(rect(6, 14, 84, 8, 4), mix(col, INK, 0.2))
        s.line("M14,10 L82,10", 2.5, light(col), 0.9)
    return s


ENTRIES = {
    "ui.panel": ("ui/panel.svg", lambda: panel(WASHI, VERMILION), {"patch": [28, 28, 28, 28]}),
    "ui.panel.dark": ("ui/panel_dark.svg", lambda: panel(INDIGO, GOLD), {"patch": [28, 28, 28, 28]}),
    "ui.button": ("ui/button.svg", lambda: button(VERMILION, False), {"patch": [22, 20, 22, 24]}),
    "ui.button.pressed": ("ui/button_pressed.svg", lambda: button(VERMILION, True), {"patch": [22, 20, 22, 24]}),
    "ui.button.secondary": ("ui/button_secondary.svg", lambda: button(INDIGO, False), {"patch": [22, 20, 22, 24]}),
    "ui.button.disabled": ("ui/button_disabled.svg", lambda: button(STONE, True), {"patch": [22, 20, 22, 24]}),
    "ui.icon.spirit": ("ui/icon_spirit.svg", icon_spirit, {}),
    "ui.icon.life": ("ui/icon_life.svg", icon_life, {}),
    "ui.icon.bamboo": ("ui/icon_bamboo.svg", icon_bamboo, {}),
    "ui.icon.combo": ("ui/icon_combo.svg", icon_combo, {}),
    "projectile.arrow": ("projectiles/arrow.svg", proj_arrow, {}),
    "projectile.talisman": ("projectiles/talisman.svg", proj_talisman, {}),
    "projectile.bell": ("projectiles/bell.svg", proj_bell, {}),
    "projectile.light": ("projectiles/light.svg", proj_light, {}),
    "ui.question.panel": ("ui/question_panel.svg", question_panel, {"patch": [44, 44, 44, 44]}),
    "ui.radial.ring": ("ui/radial_ring.svg", radial_ring, {}),
    "ui.radial.slot": ("ui/radial_slot.svg", lambda: radial_slot(False), {}),
    "ui.radial.slot.locked": ("ui/radial_slot_locked.svg", lambda: radial_slot(True), {}),
    "ui.radial.lock": ("ui/radial_lock.svg", radial_lock, {}),
    "ui.radial.cost": ("ui/radial_cost.svg", cost_pill, {}),
    "ui.radial.cancel": ("ui/radial_cancel.svg", radial_cancel, {}),
    "ui.card.frame": ("ui/card_frame.svg", card, {"patch": [40, 40, 40, 120]}),
    "ui.card.selected": ("ui/card_selected.svg", card_selected, {}),
    "ui.combo.meter": ("ui/combo_meter.svg", combo_meter, {"patch": [24, 20, 24, 20]}),
    "ui.combo.fill": ("ui/combo_fill.svg", combo_fill, {"patch": [24, 20, 24, 20]}),
    "ui.banner.wave": ("ui/banner_wave.svg", wave_banner, {}),
    "ui.star.on": ("ui/star_on.svg", lambda: star(True), {}),
    "ui.star.off": ("ui/star_off.svg", lambda: star(False), {}),
}
for _look in ("", "pressed", "right", "wrong"):
    _id = "ui.question.answer" + (f".{_look}" if _look else "")
    ENTRIES[_id] = (f"ui/answer{'_' + _look if _look else ''}.svg", lambda look=_look: answer_button(look),
                    {"patch": [34, 30, 42, 36]})
for _letter in "abcd":
    ENTRIES[f"ui.question.badge.{_letter}"] = (f"ui/badge_{_letter}.svg", lambda c=_letter: badge(c), {})
for _tid in ("archer", "onmyoji", "monk", "miko"):
    ENTRIES[f"ui.radial.icon.{_tid}"] = (f"ui/radial_icon_{_tid}.svg", lambda t=_tid: tower_icon(t), {})
    for _tier in ("t2", "t3a", "t3b"):
        ENTRIES[f"ui.card.{_tid}.{_tier}"] = (f"ui/cards/{_tid}_{_tier}.svg", lambda t=_tid, r=_tier: card(t, r), {})
ENTRIES.update({
    "ui.focus.on": ("ui/focus_on.svg", lambda: focus_pip(True), {}),
    "ui.focus.off": ("ui/focus_off.svg", lambda: focus_pip(False), {}),
    "ui.cooldown": ("ui/cooldown.svg", cooldown_ring, {}),
    "ui.threat": ("ui/threat.svg", threat, {}),
    "ui.damage.physical": ("ui/damage_physical.svg", lambda: damage_icon("physical"), {}),
    "ui.damage.spirit": ("ui/damage_spirit.svg", lambda: damage_icon("spirit"), {}),
    "ui.damage.area": ("ui/damage_area.svg", lambda: damage_icon("area"), {}),
    "ui.card.info": ("ui/card_info.svg", info_card, {"patch": [40, 76, 40, 40]}),
    "ui.label.new": ("ui/label_new.svg", new_label, {"patch": [34, 16, 34, 16]}),
    "ui.button.start_wave": ("ui/button_start_wave.svg", start_wave_button, {"patch": [128, 34, 40, 44]}),
    "ui.button.start_wave.pressed": ("ui/button_start_wave_pressed.svg", lambda: start_wave_button(True),
                                     {"patch": [128, 34, 40, 44]}),
    "ui.health.back": ("ui/health_back.svg", lambda: health("back"), {"patch": [14, 10, 14, 10]}),
    "ui.health.fill": ("ui/health_fill.svg", lambda: health("fill"), {"patch": [14, 10, 14, 10]}),
    "ui.health.danger": ("ui/health_danger.svg", lambda: health("danger"), {"patch": [14, 10, 14, 10]}),
})
COMBO_FRAMES = 4


def build(out: str) -> dict:
    entries = {}
    for aid, (rel, fn, extra) in ENTRIES.items():
        fn().save(f"{out}/sprites/{rel}")
        entries[aid] = {"type": "texture", "path": f"sprites/{rel}", **extra}
    frames = []
    for i in range(COMBO_FRAMES):
        rel = f"sprites/ui/combo_flame_{i}.svg"
        combo_flame(i, COMBO_FRAMES).save(f"{out}/{rel}")
        frames.append(rel)
    entries["ui.combo.flame"] = {"type": "frames", "frames": frames, "fps": 8, "loop": True}
    return entries
