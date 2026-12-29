"""Charms, drawn large for the shrine's shelf (256 x 320, standing on (128, 300)), and the shelf.

The shrine screen shows each charm as an object on the shelf with its info card, so these carry
detail that the old 96 px icons could not: brocade, embroidered kanji, cords and knots. They stay
readable scaled down to 30 % for the HUD's charm slot.

Embroidered and brushed kanji are outlines from the brush font (Yuji Syuku), like the logo's
letters (see title.glyphs), so the art stays shapes.
"""

from __future__ import annotations

import math

from ink import (BAMBOO, BRONZE, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SLATE, STONE,
                 VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix, path, poly, rect,
                 shade)
from people import shide
from title import glyphs
from towers import STRAW_ROPE, shimenawa

W, H = 256, 320
BASE = (128, 300)


def _ground(s: Svg, rx: float = 92) -> None:
    s.shadow(128, 300, rx, 12, 0.28)


def kanji(s: Svg, text: str, cx: float, top: float, size: float, fill: str, edge: str = INK,
          vertical: bool = True, stitch: str | None = None) -> None:
    """Text in the brush face, centred on cx from top down (or across). With stitch, the glyphs
    get thread lines in that colour, like embroidery."""
    for i, ch in enumerate(text):
        d, wd = glyphs(ch, 0, 0, size)
        x = cx - wd / 2 + (0 if vertical else (i - (len(text) - 1) / 2) * size)
        y = top + size * 0.86 + (i * size if vertical else 0)
        t = f"translate({x:.1f},{y:.1f})"
        s.raw(f'<path d="{d}" transform="{t}" fill="none" stroke="{edge}" stroke-width="{size * 0.09:.1f}" '
              f'stroke-linejoin="round"/>')
        s.raw(f'<path d="{d}" transform="{t}" fill="{fill}"/>')
        if stitch:
            cid = s.uid("k")
            s.defs.append(f'<clipPath id="{cid}"><path d="{d}" transform="{t}"/></clipPath>')
            lines = "".join(f'<path d="M{x - size + j * 7:.1f},{y + 10:.1f} l{size * 1.2:.1f},{-size * 1.2:.1f}" '
                            f'stroke="{stitch}" stroke-width="1.6" opacity="0.55"/>' for j in range(int(size / 3)))
            s.raw(f'<g clip-path="url(#{cid})">{lines}</g>')


def seigaiha(s: Svg, x0: float, y0: float, x1: float, y1: float, color: str, r: float = 16,
             opacity: float = 0.4) -> None:
    """Rows of overlapping wave arcs (seigaiha), the brocade of an omamori."""
    rows = []
    y = y0
    row = 0
    while y < y1 + r:
        x = x0 + (r if row % 2 else 0)
        while x < x1 + r:
            for k in (1.0, 0.68, 0.36):
                rows.append(f"M{x - r * k:.1f},{y:.1f} A{r * k:.1f},{r * k:.1f} 0 0 1 {x + r * k:.1f},{y:.1f}")
            x += 2 * r
        y += r * 0.55
        row += 1
    s.line(" ".join(rows), 1.6, color, opacity)


def _stitched(s: Svg, d: str, color: str, width: float = 2.4) -> None:
    s.raw(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="7 5" '
          f'stroke-linecap="round"/>')


def _cord_loop(s: Svg, top: float, color_a: str = GOLD, color_b: str = PAPER) -> None:
    """The braided cord at the top of an omamori, tied in a knot over the pleats."""
    loop = f"M118,{top + 48} Q92,{top - 6} 128,{top - 8} Q164,{top - 6} 138,{top + 48}"
    s.line(loop, 13, INK)
    s.line(loop, 8, color_a)
    s.raw(f'<path d="{loop}" fill="none" stroke="{color_b}" stroke-width="3" stroke-dasharray="6 6"/>')
    # the knot with two short tails
    s.solid(ellipse(128, top + 50, 15, 11), color_a, rim=2, lit=light(color_a), line=4)
    for side in (-1, 1):
        d = f"M{128 + side * 6},{top + 58} q{side * 10},12 {side * 6},28"
        s.line(d, 10, INK)
        s.line(d, 5, color_a)


def omamori(color: str, text: str, trim: str = GOLD) -> Svg:
    """An omamori: a brocade pouch in its colour, a woven band under the cord, the blessing
    embroidered in gold thread down the front."""
    s = Svg(W, H)
    _ground(s, 84)
    bag = "M52,108 Q52,62 128,60 Q204,62 204,108 L204,284 Q204,298 190,298 L66,298 Q52,298 52,284 Z"
    s.solid(path(bag), color, rim=9, lit=light(color))
    with s.clip(path(bag)):
        seigaiha(s, 40, 120, 216, 300, light(color), 15, 0.32)
        s.flat(rect(40, 52, 180, 50), shade(color), opacity=0.35)
    # pleats where the cord gathers the cloth
    for x in (88, 108, 148, 168):
        s.line(f"M{x},66 Q{x + (128 - x) * 0.2},84 {x},100", 2.5, deep(color), 0.6)
    s.solid(path(bag), "none", rim=0, line=6)
    # woven band and the embroidered panel
    s.solid(rect(52, 102, 152, 18, 2), trim, rim=3, lit=light(trim), line=3.5)
    for x in range(60, 200, 10):
        s.line(f"M{x},104 l6,14", 1.6, deep(trim), 0.6)
    panel = rect(84, 130, 88, 150, 8)
    s.solid(panel, mix(color, INK, 0.12), rim=0, line=3, ink=trim)
    _stitched(s, "M90,136 L166,136 L166,274 L90,274 Z", light(trim), 2)
    kanji(s, text, 128, 140, 62, trim, mix(trim, INK, 0.55), stitch=light(trim))
    _cord_loop(s, 30, trim, PAPER if color != WASHI else VERMILION)
    return s


def _sanbo(s: Svg, top: float, w: float = 150) -> None:
    """A sanbō offering stand of plain hinoki: a tray on a pierced box."""
    wood = mix(STRAW_ROPE, WOOD, 0.25)
    cx = 128
    s.solid(path(f"M{cx - w * 0.36},{top + 20} L{cx + w * 0.36},{top + 20} L{cx + w * 0.3},298 L{cx - w * 0.3},298 Z"),
            wood, rim=5, lit=light(wood))
    s.solid(path(f"M{cx - 16},{top + 46} Q{cx},{top + 30} {cx + 16},{top + 46} L{cx + 16},{top + 64} L{cx - 16},{top + 64} Z"),
            mix(INK, WOOD, 0.4), rim=0, line=3)
    s.solid(rect(cx - w / 2, top, w, 22, 3), wood, rim=4, lit=light(wood))
    s.line(f"M{cx - w / 2 + 6},{top + 6} L{cx + w / 2 - 6},{top + 6}", 2, deep(wood), 0.5)


def ofuda() -> Svg:
    """A shrine talisman: a tall paper sheet in a folded wrapper, the shrine's seal stamped in
    vermilion and the character for protection brushed in ink."""
    s = Svg(W, H)
    _ground(s, 70)
    with s.at(128, 170, rot=-3):
        s.solid(rect(-62, -150, 124, 280, 5), mix(PAPER, WASHI, 0.4), rim=7, lit="#ffffff")
        # the folded wrapper over the lower half
        s.solid(path("M-62,20 L62,20 L62,124 Q62,130 56,130 L-56,130 Q-62,130 -62,124 Z"), mix(WASHI, STONE, 0.15),
                rim=5, lit=PAPER)
        s.line("M-62,20 L0,54 L62,20", 3, mix(WASHI, INK, 0.35))
        s.solid(rect(-46, 70, 92, 14, 2), VERMILION, rim=2, line=3)
        s.solid(rect(-12, 62, 24, 30, 2), GOLD, rim=0, line=3)
        kanji(s, "守", 0, -138, 112, INK, mix(INK, WASHI, 0.2))
        # a square vermilion seal with a fretwork inside
        with s.at(0, -12, rot=4):
            s.solid(rect(-24, -24, 48, 48, 4), VERMILION, rim=0, line=3, ink=mix(VERMILION, INK, 0.4))
            s.line("M-14,-14 L14,-14 L14,14 L-14,14 Z M-14,0 L6,0 L6,8 M0,-14 L0,-6", 3, mix(VERMILION, WASHI, 0.65))
    return s


def shimenawa_charm() -> Svg:
    """A short sacred rope, twisted straw tied at both ends, with paper shide: hung over a path."""
    s = Svg(W, H)
    _ground(s, 96)
    # two wooden posts hold it, like a small gate
    for x in (36, 220):
        s.solid(rect(x - 8, 90, 16, 210, 3), WOOD, rim=3, lit=light(WOOD))
        s.solid(circle(x, 88, 10), GOLD, rim=2, line=3)
    rope = "M30,120 Q128,190 226,120"
    s.line(rope, 34, INK)
    s.line(rope, 26, STRAW_ROPE)
    for i in range(1, 16):
        t = i / 16
        x = 30 + 196 * t
        y = 120 + 70 * 4 * t * (1 - t) * 0.5 * 2 * 0.5
        s.line(f"M{x - 8:.1f},{y - 10:.1f} Q{x:.1f},{y:.1f} {x + 8:.1f},{y + 10:.1f}", 3, mix(STRAW_ROPE, INK, 0.4), 0.8)
    for x in (30, 226):
        s.solid(ellipse(x, 120, 16, 20), STRAW_ROPE, rim=3, lit=light(STRAW_ROPE), line=4)
    for i, t in enumerate((0.2, 0.4, 0.6, 0.8)):
        x = 30 + 196 * t
        y = 120 + 35 * 4 * t * (1 - t)
        shide(s, x - 10, y + 8, h=78, w=24)
        if i in (1, 2):
            for j in range(5):
                s.line(f"M{x + (j - 2) * 4},{y + 10} L{x + (j - 2) * 6},{y + 70}", 3, STRAW_ROPE)
    return s


def morijio() -> Svg:
    """Morijio: a cone of purifying salt on a white dish, set on an offering stand."""
    s = Svg(W, H)
    _ground(s, 80)
    _sanbo(s, 200, 160)
    s.solid(ellipse(128, 196, 64, 14), mix(PAPER, STONE, 0.15), rim=3, lit="#ffffff")
    s.solid(path("M76,194 L120,64 Q128,52 136,64 L180,194 Q128,212 76,194 Z"), PAPER, rim=8, lit="#ffffff",
            shade_to=mix(PAPER, FROST, 0.6))
    for x, y in ((112, 120), (140, 104), (134, 156), (106, 170), (150, 176), (126, 90)):
        s.flat(circle(x, y, 2.4), mix(PAPER, FROST, 0.6))
    s.line("M112,90 Q104,140 98,186", 3, "#ffffff", 0.8)
    return s


def omiki() -> Svg:
    """Omiki: a pair of white sake bottles with paper caps and red-and-white cords, and a red
    sake cup, on an offering stand."""
    s = Svg(W, H)
    _ground(s, 88)
    _sanbo(s, 222, 176)
    for x in (88, 168):
        body = (f"M{x - 10},74 L{x + 10},74 L{x + 12},96 Q{x + 34},124 {x + 30},190 Q{x + 26},222 {x},222 "
                f"Q{x - 26},222 {x - 30},190 Q{x - 34},124 {x - 12},96 Z")
        s.solid(path(body), PAPER, rim=8, lit="#ffffff", shade_to=mix(PAPER, FROST, 0.55))
        s.solid(path(f"M{x - 16},78 Q{x},44 {x + 16},78 L{x + 12},92 L{x - 12},92 Z"), mix(PAPER, WASHI, 0.4), rim=2,
                line=4)
        s.line(f"M{x - 13},88 L{x + 13},88", 5, VERMILION)
        s.line(f"M{x - 13},88 L{x + 13},88", 1.6, PAPER)
        for side in (-1, 1):
            d = f"M{x + side * 4},90 q{side * 12},14 {side * 8},34"
            s.line(d, 7, INK)
            s.line(d, 4, VERMILION if side < 0 else PAPER)
        s.solid(rect(x - 15, 146, 30, 46, 3), VERMILION, rim=0, line=3)
        s.solid(rect(x - 9, 152, 18, 34, 2), mix(PAPER, GOLD, 0.3), rim=0, line=2)
        s.flat(circle(x, 169, 5), VERMILION)
    s.solid(path("M106,214 Q128,236 150,214 Z"), VERMILION, rim=2, lit=light(VERMILION), line=3.5)
    s.solid(ellipse(128, 214, 22, 6), mix(VERMILION, GOLD, 0.3), rim=0, line=3)
    return s


def suzu() -> Svg:
    """Suzu: the shrine bell, a cluster of gold bells on a braided red-and-white rope."""
    s = Svg(W, H)
    _ground(s, 70)
    rope = "M128,10 L128,96"
    s.line(rope, 22, INK)
    s.line(rope, 15, VERMILION)
    s.raw(f'<path d="{rope}" fill="none" stroke="{PAPER}" stroke-width="15" stroke-dasharray="8 10"/>')
    s.solid(rect(104, 92, 48, 16, 4), GOLD, rim=2, line=4)
    # small bells on cords that run behind the big one
    for x, y in ((64, 246), (192, 246)):
        s.line(f"M128,120 Q{(x + 128) / 2},{y - 60} {x},{y - 16}", 5, INK)
        s.line(f"M128,120 Q{(x + 128) / 2},{y - 60} {x},{y - 16}", 2.5, VERMILION)
        s.solid(circle(x, y, 18), GOLD, rim=4, lit=light(GOLD))
        s.line(f"M{x - 10},{y + 6} Q{x},{y + 12} {x + 10},{y + 6}", 3, mix(GOLD, INK, 0.5))
    # the big bell
    s.glow(128, 170, 90, GOLD, 0.35)
    s.solid(circle(128, 168, 62), GOLD, rim=10, lit=light(GOLD))
    s.line("M70,160 Q128,176 186,160", 4, deep(GOLD))
    s.line("M72,174 Q128,190 184,174", 3, deep(GOLD), 0.7)
    s.solid(path("M92,200 Q128,224 164,200 L160,208 Q128,232 96,208 Z"), mix(GOLD, INK, 0.5), rim=0, line=3)
    s.solid(circle(128, 214, 9), mix(GOLD, INK, 0.55), rim=0, line=3)
    s.line("M96,132 Q110,116 132,114", 6, PAPER, 0.8)
    for i, c in enumerate((VERMILION, PAPER, VERMILION)):
        d = f"M{122 + i * 6},228 Q{118 + i * 8},262 {120 + i * 8},296"
        s.line(d, 9, INK)
        s.line(d, 5, c)
    return s


def kaeshi_fuda() -> Svg:
    """Kaeshi-fuda, the returning talisman: a pointed wooden plaque bound with a red cord in a
    loop that comes back to itself, its character brushed in ink."""
    s = Svg(W, H)
    _ground(s, 70)
    s.glow(128, 150, 110, GOLD, 0.25)
    wood = mix(STRAW_ROPE, WOOD, 0.2)
    plaque = "M76,64 L128,30 L180,64 L180,284 Q180,294 170,294 L86,294 Q76,294 76,284 Z"
    s.solid(path(plaque), wood, rim=8, lit=light(wood))
    for y in (110, 170, 230):
        s.line(f"M84,{y} Q128,{y + 4} 172,{y - 2}", 1.6, deep(wood), 0.35)
    s.solid(path("M88,70 L128,44 L168,70 L168,278 L88,278 Z"), "none", rim=0, line=2.5, ink=deep(wood))
    kanji(s, "返", 128, 92, 104, INK, mix(INK, WASHI, 0.2))
    # the returning cord: a loop round the plaque with an arrowhead coming back to its tail
    loop = "M128,222 C40,214 46,300 128,286 C210,300 216,214 140,222"
    s.line(loop, 11, INK)
    s.line(loop, 6, VERMILION)
    s.solid(poly([(132, 212), (150, 222), (132, 232)]), VERMILION, rim=0, line=3)
    s.solid(circle(128, 46, 7), VERMILION, rim=0, line=3)
    s.line("M128,46 Q112,20 96,30 M128,46 Q144,20 160,30", 4, VERMILION)
    return s


def kitsune_men() -> Svg:
    """Kitsune-men: the white fox mask of festivals and of Inari, red markings, gold eyes."""
    s = Svg(W, H)
    _ground(s, 70)
    s.line("M40,150 Q20,120 34,96 M216,150 Q236,120 222,96", 7, INK)
    s.line("M40,150 Q20,120 34,96 M216,150 Q236,120 222,96", 3.5, VERMILION)
    mask = ("M60,110 L74,26 L112,84 Q128,78 144,84 L182,26 L196,110 Q214,150 196,196 Q176,236 150,262 "
            "Q138,284 128,286 Q118,284 106,262 Q80,236 60,196 Q42,150 60,110 Z")
    s.solid(path(mask), PAPER, rim=9, lit="#ffffff", shade_to=mix(PAPER, STONE, 0.5))
    for d in ("M78,42 L104,86 L84,96 Z", "M178,42 L152,86 L172,96 Z"):
        s.solid(path(d), VERMILION, rim=0, line=3)
    # markings: brows, cheeks and the forehead jewel
    for side in (-1, 1):
        x = 128 + side * 46
        s.solid(path(f"M{x - side * 30},132 Q{x},104 {x + side * 26},126 Q{x},120 {x - side * 30},132 Z"),
                VERMILION, rim=0, line=2.5)
        s.solid(path(f"M{x - side * 24},150 Q{x},132 {x + side * 22},152 L{x + side * 14},166 Q{x},150 {x - side * 18},162 Z"),
                mix(GOLD, PAPER, 0.25), rim=0, line=3)
        s.line(f"M{x - side * 4},164 Q{x},168 {x + side * 6},162", 4, INK)
        for k in range(3):
            s.line(f"M{128 + side * 32},{208 + k * 10} L{128 + side * (64 + k * 6)},{200 + k * 14}", 2.5, INK)
        s.solid(path(f"M{128 + side * 20},186 Q{128 + side * 44},196 {128 + side * 52},180"), "none", rim=0, line=4,
                ink=VERMILION)
    s.solid(path("M128,98 Q140,110 128,124 Q116,110 128,98 Z"), VERMILION, rim=0, line=2.5)
    s.flat(circle(128, 112, 3.5), GOLD)
    s.solid(ellipse(128, 262, 14, 10), INK, rim=0, line=0)
    s.line("M106,240 Q128,252 150,240", 3.5, VERMILION)
    return s


# -- the shelf ------------------------------------------------------------------------------
SHELF_W, SHELF_H = 1600, 1000
# the top surface of each board, as [left, right, y] in texture pixels
SHELVES = [[180, 1420, 470], [140, 1460, 860]]


def shelf() -> Svg:
    """The shrine's charm shelf: a dark wooden alcove under a shimenawa, two boards draped with
    vermilion runners, lanterns at the sides. The charms stand on the boards (SHELVES)."""
    s = Svg(SHELF_W, SHELF_H)
    back = mix(WOOD, INK, 0.45)
    s.flat(rect(0, 0, SHELF_W, SHELF_H), mix(INDIGO, INK, 0.35))
    s.solid(rect(80, 60, SHELF_W - 160, SHELF_H - 60, 6), back, rim=10, lit=light(back), line=6)
    for x in range(140, SHELF_W - 100, 120):
        s.line(f"M{x},90 L{x},{SHELF_H}", 3, mix(back, INK, 0.4), 0.6)
        s.line(f"M{x + 40},140 Q{x + 52},300 {x + 44},520", 2, light(back), 0.25)
    s.glow(SHELF_W / 2, 420, 620, GOLD, 0.22)
    # posts and lintel
    for x in (80, SHELF_W - 80):
        s.solid(rect(x - 34, 40, 68, SHELF_H - 40, 4), VERMILION, rim=6, lit=light(VERMILION))
    s.solid(rect(30, 40, SHELF_W - 60, 56, 6), VERMILION, rim=6, lit=light(VERMILION))
    s.solid(rect(10, 10, SHELF_W - 20, 36, 6), INK, rim=0, line=0)
    # a thick sacred rope across the alcove (the map's shimenawa is drawn for 100 px props)
    rope = f"M120,120 Q{SHELF_W / 2},220 {SHELF_W - 120},120"
    s.line(rope, 46, INK)
    s.line(rope, 36, STRAW_ROPE)
    for i in range(1, 40):
        t = i / 40
        x = 120 + (SHELF_W - 240) * t
        y = 120 + 100 * 2 * t * (1 - t)
        s.line(f"M{x - 12:.1f},{y - 14:.1f} Q{x:.1f},{y:.1f} {x + 12:.1f},{y + 14:.1f}", 4, mix(STRAW_ROPE, INK, 0.4), 0.7)
    for i in range(1, 8):
        t = i / 8
        x = 120 + (SHELF_W - 240) * t
        y = 120 + 100 * 2 * t * (1 - t)
        shide(s, x - 18, y + 16, h=96, w=34)
    wood = mix(STRAW_ROPE, WOOD, 0.3)
    for x0, x1, y in SHELVES:
        s.shadow((x0 + x1) / 2, y + 40, (x1 - x0) / 2, 26, 0.3)
        s.solid(rect(x0 - 30, y, x1 - x0 + 60, 34, 5), wood, rim=6, lit=light(wood))
        s.line(f"M{x0 - 20},{y + 8} L{x1 + 20},{y + 8}", 2.5, deep(wood), 0.4)
        # the runner hangs over the front edge, its ends tasselled
        s.solid(path(f"M{x0 + 60},{y + 2} L{x1 - 60},{y + 2} L{x1 - 60},{y + 84} L{x1 - 140},{y + 66} "
                     f"L{(x0 + x1) / 2},{y + 86} L{x0 + 140},{y + 66} L{x0 + 60},{y + 84} Z"),
                VERMILION, rim=5, lit=light(VERMILION))
        s.line(f"M{x0 + 70},{y + 16} L{x1 - 70},{y + 16}", 3, GOLD, 0.9)
        seigaiha(s, x0 + 80, y + 26, x1 - 80, y + 60, light(VERMILION), 14, 0.3)
        for x in (x0 + 60, x1 - 60):
            s.line(f"M{x},{y + 84} L{x},{y + 110}", 6, GOLD)
        for x in (x0 - 10, x1 + 10):
            s.solid(rect(x - 14, y + 34, 28, SHELF_H - y - 34, 3), wood, rim=3, lit=light(wood))
    for x in (230, SHELF_W - 230):
        from places import chochin
        chochin(s, x, 340, 46)
    return s


ENTRIES = {
    "charm.omamori.yakuyoke": (lambda: omamori(VERMILION, "厄除"), "omamori_yakuyoke"),
    "charm.omamori.hissho": (lambda: omamori(INDIGO, "必勝"), "omamori_hissho"),
    "charm.omamori.gakugyo": (lambda: omamori(BAMBOO, "学業"), "omamori_gakugyo"),
    "charm.ofuda": (ofuda, "ofuda"),
    "charm.shimenawa": (shimenawa_charm, "shimenawa"),
    "charm.morijio": (morijio, "morijio"),
    "charm.omiki": (omiki, "omiki"),
    "charm.suzu": (suzu, "suzu"),
    "charm.kaeshi_fuda": (kaeshi_fuda, "kaeshi_fuda"),
    "charm.kitsune_men": (kitsune_men, "kitsune_men"),
}


def build(out: str) -> dict:
    entries = {}
    for aid, (fn, name) in ENTRIES.items():
        rel = f"sprites/charms/{name}.svg"
        fn().save(f"{out}/{rel}")
        entries[aid] = {"type": "texture", "path": rel, "anchor": list(BASE)}
    shelf().save(f"{out}/sprites/shrine/shelf.svg")
    entries["shrine.shelf"] = {"type": "texture", "path": "sprites/shrine/shelf.svg", "shelves": SHELVES}
    return entries
