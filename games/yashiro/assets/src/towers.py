"""Towers, ruins and build pads. Canvas 192x256, the footprint centre (anchor) at (96, 236)."""

from __future__ import annotations

import math
from contextlib import contextmanager

from ink import (BAMBOO, BRONZE, DETAIL, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SKIN,
                 SLATE, STONE, VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix,
                 path, pentagram_d, poly, rect, shade, star_points)
from people import arrow, bell, bow, figure, gohei, ofuda, shide, staff, suzu

W, H = 192, 256
CX, GY = 96, 236
ANCHOR = (CX, GY)


# -- building blocks ----------------------------------------------------------------------
def plinth(s: Svg, tier: int, top_color: str = STONE, trim: str | None = None) -> float:
    """A round stone plinth; returns the y of its top surface centre."""
    if tier == 3:
        s.shadow(CX, GY + 4, 88, 22)
        _drum(s, 78, 20, GY, 10, top_color, trim or GOLD)
        return _drum(s, 62, 16, GY - 12, 12, top_color, trim or GOLD)
    rx, ry, h = (62, 16, 12) if tier == 1 else (70, 18, 16)
    s.shadow(CX, GY + 4, rx + 10, ry + 5)
    return _drum(s, rx, ry, GY, h, top_color, trim)


def _drum(s: Svg, rx: float, ry: float, bottom: float, h: float, top_color: str,
          trim: str | None) -> float:
    top = bottom - h
    side = (f"M{CX - rx},{top} L{CX - rx},{bottom} A{rx},{ry} 0 0 0 {CX + rx},{bottom} "
            f"L{CX + rx},{top} A{rx},{ry} 0 0 1 {CX - rx},{top} Z")
    s.solid(path(side), shade(top_color), rim=0)
    for i in range(1, 5):
        a = math.pi * i / 5
        x = CX - rx * math.cos(a)
        y = top + ry * math.sin(a)
        s.line(f"M{x:.1f},{y + 2:.1f} L{x:.1f},{y + h - 1:.1f}", 2.2, deep(top_color), 0.8)
    if trim:
        s.line(f"M{CX - rx + 2},{top + 3} A{rx - 2},{ry} 0 0 0 {CX + rx - 2},{top + 3}", 3, trim)
    s.solid(ellipse(CX, top, rx, ry), top_color, rim=4, lit=light(top_color))
    s.line(f"M{CX - rx * 0.55},{top - ry * 0.15} Q{CX - rx * 0.2},{top - ry * 0.45} {CX + rx * 0.1},{top - ry * 0.4}",
           2, deep(top_color), 0.45)
    return top


def post(s: Svg, x: float, y0: float, y1: float, w: float = 9, color: str = WOOD) -> None:
    s.solid(rect(x - w / 2, y0, w, y1 - y0, 1.5), color, rim=2.5)


def roof(s: Svg, cx: float, yb: float, w: float, h: float, color: str = SLATE,
         ornaments: str | None = None) -> None:
    x0, x1, yt = cx - w / 2, cx + w / 2, yb - h
    s.solid(rect(cx - w * 0.38, yb - 2, w * 0.76, 8, 2), WOOD, rim=2)
    d = (f"M{x0 - 10},{yb + 3} Q{x0 + w * 0.2},{yb - 1} {cx - w * 0.24},{yt} L{cx + w * 0.24},{yt} "
         f"Q{x1 - w * 0.2},{yb - 1} {x1 + 10},{yb + 3} Q{cx},{yb - 7} {x0 - 10},{yb + 3} Z")
    s.solid(path(d), color, rim=5, lit=light(color))
    n = max(3, int(w / 16))
    for i in range(1, n):
        t = i / n
        xt = cx - w * 0.24 + w * 0.48 * t
        xb = x0 - 4 + (w + 8) * t
        yb_i = yb + 1 - 6 * (1 - abs(2 * t - 1))
        s.line(f"M{xt:.1f},{yt + 4} L{xb:.1f},{yb_i - 2:.1f}", 2, mix(color, INK, 0.45), 0.7)
    s.solid(rect(cx - w * 0.28, yt - 7, w * 0.56, 8, 3), mix(color, INK, 0.3), rim=1.5)
    if ornaments:
        for sx in (-1, 1):
            s.solid(circle(cx + sx * w * 0.28, yt - 3, 5), ornaments, rim=1.5, line=3)


def banner(s: Svg, x: float, bottom: float, top: float, cloth: str, mon, t: float = 0.0) -> None:
    s.line(f"M{x},{bottom} L{x},{top}", 7, INK)
    s.line(f"M{x},{bottom} L{x},{top}", 3.5, WOOD)
    s.line(f"M{x - 30},{top + 4} L{x},{top + 4}", 6, INK)
    s.line(f"M{x - 30},{top + 4} L{x},{top + 4}", 3, WOOD)
    bh = (bottom - top) * 0.55
    sw = math.sin(t * math.tau) * 4
    d = (f"M{x - 28},{top + 6} L{x - 3},{top + 6} L{x - 3 + sw},{top + 6 + bh} L{x - 15 + sw},{top + bh - 2} "
         f"L{x - 28 + sw},{top + 6 + bh} Z")
    s.solid(path(d), cloth, rim=3, lit=light(cloth))
    mon(s, x - 15.5 + sw * 0.4, top + 6 + bh * 0.42)


def mon_arrows(s: Svg, x: float, y: float) -> None:
    s.solid(circle(x, y, 8), WASHI, rim=0, line=2.5)
    s.line(f"M{x - 5},{y + 5} L{x + 5},{y - 5} M{x - 5},{y - 5} L{x + 5},{y + 5}", 2.5, VERMILION)


def mon_sun(s: Svg, x: float, y: float) -> None:
    s.solid(circle(x, y, 7), VERMILION, rim=0, line=2.5)


def mon_star(s: Svg, x: float, y: float) -> None:
    s.line(pentagram_d(x, y, 8), 2.2, INK)


def mon_wheel(s: Svg, x: float, y: float) -> None:
    s.solid(circle(x, y, 7.5), GOLD, rim=0, line=2.5)
    for i in range(4):
        a = math.pi * i / 4
        s.line(f"M{x - 7 * math.cos(a):.1f},{y - 7 * math.sin(a):.1f} L{x + 7 * math.cos(a):.1f},{y + 7 * math.sin(a):.1f}", 1.6, INK)


def float_glow(s: Svg, x: float, y: float, color: str = GOLD, r: float = 14) -> None:
    s.glow(x, y, r, color, 0.55)


def cloud(s: Svg, cx: float, cy: float, w: float, color: str = SLATE) -> None:
    d = (f"M{cx - w / 2},{cy} Q{cx - w / 2 - 6},{cy - 14} {cx - w * 0.3},{cy - 14} "
         f"Q{cx - w * 0.22},{cy - 28} {cx - w * 0.02},{cy - 22} Q{cx + w * 0.14},{cy - 34} {cx + w * 0.3},{cy - 18} "
         f"Q{cx + w / 2 + 8},{cy - 16} {cx + w / 2},{cy} Z")
    s.solid(path(d), color, rim=4, lit=light(color))
    s.line(f"M{cx - w * 0.2},{cy - 8} q8,-6 16,0", 2.2, light(color), 0.8)


def bolt(s: Svg, x: float, y: float, k: float = 1.0) -> None:
    p = [(0, 0), (10, 0), (4, 12), (12, 12), (-4, 34), (1, 17), (-7, 17)]
    s.solid(poly([(x + px * k, y + py * k) for px, py in p]), GOLD, rim=0, line=3)


def drum(s: Svg, x: float, y: float, r: float = 13) -> None:
    """A taiko from Raijin's ring: vermilion body, a gold tomoe on the head."""
    s.solid(ellipse(x, y, r, r * 0.92), VERMILION, rim=2.5, line=4, lit=light(VERMILION))
    s.flat(ellipse(x, y, r * 0.6, r * 0.55), mix(VERMILION, WASHI, 0.35))
    s.line(f"M{x - r * 0.3:.1f},{y + r * 0.15:.1f} Q{x:.1f},{y - r * 0.55:.1f} {x + r * 0.32:.1f},{y:.1f}", 2.5, GOLD)
    s.flat(circle(x - r * 0.3, y + r * 0.15, r * 0.16), GOLD)


def ice(s: Svg, x: float, base: float, h: float, lean: float = 0) -> None:
    s.solid(poly([(x - 7, base), (x + lean, base - h), (x + 7, base)]), light(FROST), rim=2.5,
            lit=PAPER)


def snowflake(s: Svg, x: float, y: float, r: float = 6) -> None:
    for i in range(3):
        a = math.radians(i * 60)
        dx, dy = math.cos(a) * r, math.sin(a) * r
        s.line(f"M{x - dx:.1f},{y - dy:.1f} L{x + dx:.1f},{y + dy:.1f}", 4.5, INK)
    for i in range(3):
        a = math.radians(i * 60)
        dx, dy = math.cos(a) * r, math.sin(a) * r
        s.line(f"M{x - dx:.1f},{y - dy:.1f} L{x + dx:.1f},{y + dy:.1f}", 2, PAPER)


def flame_shape(cx: float, base: float, w: float, h: float, lean: float = 0) -> str:
    return path(f"M{cx - w / 2},{base} Q{cx - w / 2 - 2},{base - h * 0.55} {cx + lean},{base - h} "
                f"Q{cx + w * 0.15},{base - h * 0.6} {cx + w / 2},{base - h * 0.35} Q{cx + w / 2 + 3},{base} {cx},{base + 2} Z")


def blossom(s: Svg, x: float, y: float, r: float = 7) -> None:
    for i in range(5):
        a = math.radians(i * 72 - 90)
        s.solid(circle(x + math.cos(a) * r * 0.62, y + math.sin(a) * r * 0.62, r * 0.55), SAKURA,
                rim=0, line=2)
    s.flat(circle(x, y, r * 0.3), GOLD)


def shimenawa(s: Svg, x0: float, x1: float, y: float, sag: float = 8, n_shide: int = 3) -> None:
    d = f"M{x0},{y} Q{(x0 + x1) / 2},{y + sag * 2} {x1},{y}"
    s.line(d, 10, INK)
    s.line(d, 6, STRAW_ROPE)
    for i in range(1, 7):
        t = i / 7
        x = x0 + (x1 - x0) * t
        yy = y + sag * 4 * t * (1 - t)
        s.line(f"M{x - 2:.1f},{yy - 3:.1f} L{x + 2:.1f},{yy + 3:.1f}", 1.5, INK, 0.6)
    for i in range(n_shide):
        t = (i + 1) / (n_shide + 1)
        x = x0 + (x1 - x0) * t
        yy = y + sag * 4 * t * (1 - t)
        shide(s, x - 4, yy + 3, h=26, w=9)


STRAW_ROPE = mix(GOLD, WASHI, 0.35)


# -- towers -----------------------------------------------------------------------------
# A tower is drawn about half size on a phone (110-140 px tall), so the person on it has to
# carry the silhouette: figures are scaled up from the people module's 112 px and the
# buildings around them kept low and simple.
FIG = 1.3
IDLE_FRAMES = 4
IDLE_FPS = 5


def wave(t: float, shift: float = 0.0) -> float:
    """The idle loop's one motion, -1..1; frame 0 (t = 0) is the still sprite."""
    return math.sin((t + shift) * math.tau)


def breath(t: float) -> float:
    """Breathing scale for a figure: it grows about 2 px over the loop, from its feet."""
    return 1.0 + 0.018 * (1 - math.cos(t * math.tau)) / 2


def platform(s: Svg, top: float, h: float, trim: str | None = None) -> float:
    """The archer's low wooden stand; returns the deck's y."""
    deck = top - h
    wood = mix(WOOD, INK, 0.15)
    s.solid(rect(40, deck + 4, 112, h - 2, 2), wood, rim=3, lit=light(wood))
    for x in (66, 96, 126):
        s.line(f"M{x},{deck + 8} L{x},{top - 2}", 2.5, deep(wood), 0.8)
    s.solid(rect(32, deck - 4, 128, 11, 2), WOOD, rim=3, lit=light(WOOD))
    if trim:
        s.line(f"M38,{deck + 1} L154,{deck + 1}", 2.5, trim)
    return deck


def front_rail(s: Svg, deck: float, color: str = WOOD) -> None:
    """A low railing in front of the figure's legs: it reads as standing on the stand."""
    for x in (40, 152):
        post(s, x, deck - 22, deck + 4, 8, color)
    s.solid(rect(32, deck - 26, 128, 8, 2), color, rim=2, lit=light(color))
    s.line(f"M40,{deck - 10} L152,{deck - 10}", 4.5, INK)
    s.line(f"M40,{deck - 10} L152,{deck - 10}", 2, light(color))


def quiver(s: Svg, x: float, base: float, n: int = 3) -> None:
    with s.at(x, base, rot=14):
        for i in range(n):
            dx = (i - (n - 1) / 2) * 6
            s.line(f"M{dx},-40 L{dx * 1.4},-62", 5, INK)
            s.line(f"M{dx},-40 L{dx * 1.4},-62", 2, WASHI)
            s.solid(poly([(dx * 1.4 - 4, -58), (dx * 1.4, -70), (dx * 1.4 + 4, -58)]), VERMILION,
                    rim=0, line=2.2)
        s.solid(path("M-10,0 L-8,-44 L8,-44 L10,0 Z"), mix(WOOD, INK, 0.1), rim=2.5, lit=light(WOOD))
        s.line("M-9,-30 L9,-30", 2.5, GOLD)


def hamaya(s: Svg, x: float, base: float, top: float, t: float) -> None:
    """The New Year demon-breaking arrow, stood up large: white shaft, fletching, a bell."""
    s.line(f"M{x},{base} L{x},{top + 18}", 9, INK)
    s.line(f"M{x},{base} L{x},{top + 18}", 4.5, PAPER)
    s.solid(poly([(x - 7, top + 20), (x, top), (x + 7, top + 20)]), STONE, rim=1.5, line=3,
            lit=light(STONE))
    for side in (-1, 1):
        s.solid(poly([(x, base - 46), (x + side * 13, base - 40), (x + side * 13, base - 8), (x, base - 14)]),
                VERMILION if side < 0 else PAPER, rim=1.5, line=3)
    sw = wave(t) * 4
    with s.at(x, top + 40, rot=sw):
        s.line("M0,0 L0,14", 2, INK)
        s.solid(circle(0, 20, 6.5), GOLD, rim=1.6, line=2.5, lit=light(GOLD))
        s.flat(circle(0, 22, 1.6), INK)
        s.solid(path("M-9,30 L9,30 L9,46 L-9,46 L-9,34 L-5,28 L5,28 L9,34 Z"),
                mix(WOOD, WASHI, 0.45), rim=1.5, line=2.5)
        s.flat(circle(0, 39, 3), VERMILION)


# How far the figure leans while attacking (degrees, + toward the yokai on the right); set by
# attack() around a draw, so every tower function animates without an attack parameter.
LEAN = {"rot": 0.0}


@contextmanager
def person(s: Svg, x: float, y: float, outfit: str, arms: str, t: float, k: float = FIG):
    """A breathing figure; held things are drawn inside, in its local space (feet at 0, 0)."""
    with s.at(x, y, k * breath(t), rot=LEAN["rot"]):
        figure(s, outfit, arms)
        yield


def archer(tier: str, t: float = 0.0) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        quiver(s, 156, top + 2)
        with person(s, CX - 6, top, "archer", "forward", t):
            bow(s, -30, -100, -10, 16)
        return s
    gold = tier == "t3a"
    top = plinth(s, 2 if tier == "t2" else 3)
    deck = platform(s, top, 20, GOLD if tier != "t2" else None)
    if tier == "t2":
        banner(s, 180, top, deck - 104, WASHI, mon_arrows, t)
    elif gold:
        s.glow(CX - 10, deck - 80, 70, GOLD, 0.35 + 0.08 * wave(t))
        banner(s, 182, top, deck - 160, GOLD, mon_arrows, t)
    else:
        hamaya(s, 172, top - 2, deck - 166, t)
    with person(s, CX - 4, deck, "archer", "forward", t):
        if gold:
            bow(s, -34, -130, 8, 24, GOLD)
            arrow(s, -34, -60, 26, -64, GOLD)
        elif tier == "t3b":
            bow(s, -30, -104, -8, 18)
            arrow(s, -30, -56, 26, -60, VERMILION)
        else:
            bow(s, -30, -100, -10, 16)
    front_rail(s, deck, VERMILION if tier != "t2" else WOOD)
    return s


def onmyoji(tier: str, t: float = 0.0) -> Svg:
    s = Svg(W, H)
    bob = wave(t) * 3
    if tier == "t1":
        top = plinth(s, 1)
        for x, y, r, sh in ((34, top - 112, -14, 0.0), (160, top - 128, 12, 0.5)):
            yy = y + wave(t, sh) * 3
            float_glow(s, x, yy, GOLD, 22)
            ofuda(s, x, yy, 13, 32, r)
        with person(s, CX, top, "onmyoji", "forward", t):
            ofuda(s, 38, -50, 10, 24, 20)
        return s
    if tier == "t2":
        top = plinth(s, 2)
        cy = top - 116
        s.glow(CX, cy, 74, GOLD, 0.3 + 0.06 * wave(t))
        s.solid(circle(CX, cy, 54), INDIGO, rim=5, lit=light(INDIGO))
        s.solid(circle(CX, cy, 46), "none", rim=0, line=2.5, ink=GOLD)
        s.line(pentagram_d(CX, cy, 44), 3, GOLD)
        with person(s, CX, top, "onmyoji", "forward", t):
            ofuda(s, 38, -50, 10, 24, 20)
        for i in range(5):
            a = math.radians(-90 + i * 72 + t * 72)
            x, y = CX + math.cos(a) * 78, cy + 6 + math.sin(a) * 70
            ofuda(s, x, y, 11, 26, i * 14 - 28 + t * 72)
        return s
    if tier == "t3a":
        top = plinth(s, 3, mix(STONE, INDIGO, 0.25))
        cy = top - 88
        s.glow(CX, cy - 10, 92, FROST, 0.35 + 0.08 * wave(t))
        cloud(s, CX, top - 8, 170, light(SLATE))
        ring = (f"M{CX - 76},{top - 70} Q{CX - 78},{top - 172} {CX},{top - 174} "
                f"Q{CX + 78},{top - 172} {CX + 76},{top - 70}")
        s.line(ring, 9, INK)
        s.line(ring, 4.5, GOLD)
        for i in range(7):
            a = math.radians(180 + i * 30)
            drum(s, CX + math.cos(a) * 76, cy + math.sin(a) * 84, 15)
        bolt(s, 4, top - 70 + bob, 1.1)
        bolt(s, 172, top - 74 - bob, 0.9)
        with person(s, CX, top, "onmyoji", "up", t):
            ofuda(s, 25, -100, 10, 24, 10)
        s.glow(CX + 32, top - 130, 30, GOLD, 0.5 + 0.1 * wave(t))
        return s
    top = plinth(s, 3, light(FROST), FROST)
    s.glow(CX, top - 80, 84, FROST, 0.45 + 0.08 * wave(t))
    for x, h, lean in ((24, 46, -4), (40, 30, 3), (154, 52, 5), (170, 32, -2)):
        ice(s, x, top + 8, h, lean)
    with person(s, CX, top, "yukionna", "forward", t):
        pass
    for i, (x, y, r) in enumerate(((26, top - 140, 7), (164, top - 160, 6), (150, top - 116, 4.5),
                                   (44, top - 176, 5), (100, top - 190, 4))):
        snowflake(s, x + wave(t, i * 0.2) * 3, y + wave(t, i * 0.2 + 0.25) * 3, r)
    breath_d = (f"M{CX + 50},{top - 64} q14,-6 22,-2 q8,4 {18 + wave(t) * 4},-4")
    s.line(breath_d, 4, PAPER, 0.8)
    s.line(f"M{CX + 52},{top - 54} q12,-4 20,0 q10,4 {20 - wave(t) * 4},-2", 3, FROST, 0.8)
    return s


def monk(tier: str, t: float = 0.0) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        s.solid(path(f"M138,{top - 2} Q158,{top - 32} 178,{top - 2} Z"), STRAW_ROPE, rim=3, lit=light(STRAW_ROPE))
        s.line(f"M143,{top - 8} L173,{top - 8}", 2, mix(STRAW_ROPE, INK, 0.4))
        with person(s, CX - 6, top, "monk", "down", t):
            staff(s, -30, -128, -10)
        return s
    if tier == "t2":
        top = plinth(s, 2)
        post(s, 34, top - 150, top + 2, 11)
        post(s, 158, top - 150, top + 2, 11)
        s.solid(rect(22, top - 136, 148, 9, 2), WOOD, rim=2.5)
        roof(s, CX, top - 150, 160, 28, SLATE)
        with person(s, CX, top, "monk", "down", t):
            staff(s, -30, -128, -10)
        return s
    if tier == "t3a":
        top = plinth(s, 3)
        post(s, 30, top - 166, top + 2, 11)
        post(s, 162, top - 166, top + 2, 11)
        s.solid(rect(20, top - 156, 152, 9, 2), WOOD, rim=2.5)
        roof(s, CX, top - 168, 172, 34, SLATE, GOLD)
        with s.at(CX - 36, top - 147, rot=wave(t) * 3):
            s.line("M0,0 L0,10", 3, INK)
            bell(s, 0, 14, 50, 66)
        with person(s, CX + 22, top, "monk", "forward", t, 1.22):
            pass
        s.line(f"M{CX - 16},{top - 64} L{CX + 64},{top - 70}", 9, INK)
        s.line(f"M{CX - 16},{top - 64} L{CX + 64},{top - 70}", 5, mix(WOOD, WASHI, 0.3))
        return s
    return nio(s, t)


def nio(s: Svg, t: float) -> Svg:
    """Niō: the gate guardian, fierce and large, in a ring of flame."""
    top = plinth(s, 3, mix(STONE, VERMILION, 0.15))
    for i, (dx, h, lean) in enumerate(((-52, 120, -10), (-26, 156, -4), (0, 172, 0), (26, 156, 4), (52, 120, 10))):
        flick = wave(t, i * 0.3)
        s.solid(flame_shape(CX + dx, top - 40, 40, h + flick * 6, lean + flick * 3),
                VERMILION if i % 2 else OCHRE, rim=4, lit=GOLD)
    b = breath(t)
    with s.at(CX, top, b):
        _nio_body(s)
    return s


def _nio_body(s: Svg) -> None:
    # local space: feet centre at (0, 0)
    nio_skin = mix(VERMILION, SKIN, 0.25)
    s.solid(path("M-34,0 L-26,-50 L26,-50 L34,0 Q0,6 -34,0 Z"), PAPER, rim=5, lit=WASHI)
    s.solid(rect(-30, -58, 60, 12, 3), OCHRE, rim=3)
    s.solid(path("M-30,-52 Q-40,-96 -20,-114 L20,-114 Q40,-96 30,-52 Z"), nio_skin, rim=6, lit=light(nio_skin))
    s.line("M0,-108 L0,-66 M-16,-92 Q-8,-84 -2,-92 M2,-92 Q8,-84 16,-92", 2.5, deep(nio_skin))
    # raised arm with the vajra, the other fist forward
    s.solid(path("M20,-110 Q46,-118 54,-150 L66,-146 Q60,-104 30,-90 Z"), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(path("M-20,-110 Q-50,-104 -54,-74 L-42,-70 Q-40,-92 -26,-92 Z"), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(circle(-48, -68, 9), nio_skin, rim=2)
    s.solid(path("M52,-176 L58,-150 L66,-176 L62,-150 L70,-166 L64,-140 L54,-140 L48,-166 Z"), GOLD, rim=2, line=3)
    s.solid(circle(60, -148, 9), nio_skin, rim=2)
    s.line("M-48,-118 Q-80,-80 -60,-34", 8, INK)
    s.line("M-48,-118 Q-80,-80 -60,-34", 4, PAPER)
    # fierce head
    s.solid(circle(0, -128, 21), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(path("M-18,-140 Q0,-162 18,-140 Q10,-150 0,-148 Q-10,-150 -18,-140 Z"), INK, rim=0, line=3)
    s.solid(ellipse(0, -160, 8, 6), INK, rim=0, line=3)
    s.line("M-15,-136 L-4,-131 M15,-136 L4,-131", 4, INK)
    s.solid(circle(-8, -127, 3.6), PAPER, rim=0, line=2)
    s.solid(circle(8, -127, 3.6), PAPER, rim=0, line=2)
    s.flat(circle(-7, -127, 1.6), INK)
    s.flat(circle(9, -127, 1.6), INK)
    s.solid(path("M-8,-117 Q0,-110 8,-117 Q0,-121 -8,-117 Z"), mix(VERMILION, INK, 0.4), rim=0, line=2.5)


def miko(tier: str, t: float = 0.0) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        with person(s, CX - 4, top, "miko", "forward", t):
            gohei(s, 37, -96, -38)
        shimenawa(s, CX - 56, CX + 56, top + 6, 5, 0)
        return s
    if tier == "t2":
        top = plinth(s, 2)
        # a small hokora shrine behind her
        s.solid(rect(CX - 50, top - 150, 100, 92, 2), WOOD, rim=4)
        s.solid(rect(CX - 40, top - 140, 80, 74, 2), mix(WASHI, GOLD, 0.15), rim=3)
        roof(s, CX, top - 152, 128, 28, SLATE, GOLD)
        with person(s, CX, top, "miko", "forward", t):
            gohei(s, 37, -96, -38)
        shimenawa(s, CX - 60, CX + 60, top + 6, 5, 0)
        for i, (x, y) in enumerate(((22, top - 120), (172, top - 96), (166, top - 190))):
            blossom(s, x, y + wave(t, i * 0.33) * 3, 7)
        return s
    if tier == "t3a":
        top = plinth(s, 3, STONE, VERMILION)
        cy = top - 122
        s.glow(CX, cy, 90, GOLD, 0.5 + 0.1 * wave(t))
        for i in range(12):
            a = math.radians(i * 30 + t * 30)
            s.line(f"M{CX + math.cos(a) * 60:.1f},{cy + math.sin(a) * 60:.1f} "
                   f"L{CX + math.cos(a) * 78:.1f},{cy + math.sin(a) * 78:.1f}", 4, GOLD)
        s.solid(circle(CX, cy, 52), GOLD, rim=5, lit=light(GOLD))
        with person(s, CX, top, "miko", "up", t):
            gohei(s, 25, -150, -86, big=True)
        shimenawa(s, CX - 64, CX + 64, top + 6, 5, 0)
        return s
    top = plinth(s, 3, STONE, SAKURA)
    arch = f"M14,{top} Q2,{top - 128} {CX},{top - 180} Q190,{top - 128} 178,{top}"
    s.line(arch, 12, INK)
    s.line(arch, 7, WOOD)
    for i in range(14):
        u = (i + 0.5) / 14
        x = 14 + (178 - 14) * u + math.sin(u * math.pi) * (-12 if u < 0.5 else 12)
        y = top - math.sin(u * math.pi) * 170
        blossom(s, x, y + (i % 3 - 1) * 6 + wave(t, i * 0.13) * 1.5, 9)
    with person(s, CX, top, "miko", "forward", t):
        suzu(s, 37, -84 + wave(t) * 2, -40 + wave(t) * 2)
    shimenawa(s, CX - 60, CX + 60, top + 6, 5, 0)
    return s


def ruins() -> Svg:
    s = Svg(W, H)
    s.shadow(CX, GY + 4, 80, 20)
    s.flat(ellipse(CX, GY - 6, 70, 18), INK, opacity=0.25)
    top = _drum(s, 62, 16, GY, 10, mix(STONE, INK, 0.2), None)
    s.line(f"M{CX - 20},{top - 6} L{CX - 8},{top + 2} L{CX - 14},{top + 10}", 3, INK)
    for x, y0, h, rot in ((56, top - 2, 70, -18), (138, top, 44, 24)):
        with s.at(x, y0, rot=rot):
            post(s, 0, -h, 0, 10, mix(WOOD, INK, 0.35))
            s.solid(poly([(-5, -h), (0, -h - 9), (3, -h - 3), (5, -h)]), mix(WOOD, INK, 0.35), rim=0, line=3)
    for x, y, r in ((70, top + 8, 20), (118, top + 4, -14), (100, top + 14, 8), (40, top + 14, -30)):
        with s.at(x, y, rot=r):
            s.solid(path("M-12,-4 Q0,-9 12,-4 L10,4 Q0,0 -10,4 Z"), SLATE, rim=2, line=3)
    smoke = mix(WASHI, INK, 0.45)
    for x, y, k in ((86, top - 14, 1.0), (108, top - 6, 0.7)):
        d = f"M{x},{y} q{-10 * k},{-14 * k} 0,{-28 * k} q{10 * k},{-14 * k} {-2 * k},{-30 * k}"
        s.line(d, 9 * k, smoke, 0.55)
        s.line(d, 4 * k, WASHI, 0.5)
    return s


def pad(locked: bool = False) -> Svg:
    s = Svg(W, 140)
    cy = 84
    stone = mix(STONE, INK, 0.3) if locked else STONE
    s.shadow(CX, cy + 10, 84, 26)
    side = f"M{CX - 70},{cy} L{CX - 70},{cy + 8} A70,22 0 0 0 {CX + 70},{cy + 8} L{CX + 70},{cy} A70,22 0 0 1 {CX - 70},{cy} Z"
    s.solid(path(side), shade(stone), rim=0)
    s.solid(ellipse(CX, cy, 70, 22), stone, rim=4, lit=light(stone))
    s.solid(ellipse(CX, cy, 48, 14), mix(stone, WASHI, 0.25), rim=0, line=2.5)
    for i in range(8):
        a = math.radians(i * 45 + 22.5)
        x, y = CX + math.cos(a) * 59, cy + math.sin(a) * 18
        s.flat(circle(x, y, 2.2), deep(stone), opacity=0.7)
    stakes = [(CX - 62, cy - 4), (CX, cy - 22), (CX + 62, cy - 4), (CX, cy + 18)]
    if not locked:
        for (x0, y0), (x1, y1) in ((stakes[0], stakes[1]), (stakes[1], stakes[2])):
            d = f"M{x0},{y0 - 26} Q{(x0 + x1) / 2},{(y0 + y1) / 2 - 16} {x1},{y1 - 26}"
            s.line(d, 6, INK)
            s.line(d, 3, STRAW_ROPE)
    for i, (x, y) in enumerate(stakes):
        if i == 3:
            continue
        post(s, x, y - 30, y + 2, 7, mix(WOOD, INK, 0.3) if locked else WOOD)
    if not locked:
        for (x0, y0), (x1, y1) in ((stakes[0], stakes[3]), (stakes[3], stakes[2])):
            d = f"M{x0},{y0 - 26} Q{(x0 + x1) / 2},{(y0 + y1) / 2 - 10} {x1},{y1 - 4}"
            s.line(d, 6, INK)
            s.line(d, 3, STRAW_ROPE)
        shide(s, CX - 31, cy - 6, 14, 5)
        shide(s, CX + 31, cy - 6, 14, 5)
    else:
        with s.at(CX, cy - 2):
            for rot in (-28, 28):
                with s.at(0, 0, rot=rot):
                    s.solid(rect(-40, -6, 80, 12, 1.5), PAPER, rim=2, line=3)
                    s.flat(circle(0, 0, 4), VERMILION)
    return s


TOWERS = {"archer": archer, "onmyoji": onmyoji, "monk": monk, "miko": miko}
TIERS = ["t1", "t2", "t3a", "t3b"]


# -- attacks ------------------------------------------------------------------------------
# One shot as four frames: wind up (lean back), release (lean in, the big flash), follow
# through, settle. Each is (lean in degrees, strength of the effect 0..1).
ATTACK = [(-5.0, 0.35), (7.0, 1.0), (3.0, 0.6), (0.0, 0.2)]
ATTACK_FPS = 12


def _feet(tid: str, tier: str) -> float:
    """The y the tower's figure stands on (plinth top, or the archer's deck)."""
    top = {"t1": GY - 12, "t2": GY - 16}.get(tier, GY - 24)
    if tid == "archer" and tier != "t1":
        top -= 20
    return top


def _burst(s: Svg, x: float, y: float, r: float, color: str, rays: int = 8, rot: float = 0.0) -> None:
    s.glow(x, y, r * 1.6, color, 0.75)
    for i in range(rays):
        a = math.radians(rot + i * 360 / rays)
        s.line(f"M{x + math.cos(a) * r * 0.45:.1f},{y + math.sin(a) * r * 0.45:.1f} "
               f"L{x + math.cos(a) * r:.1f},{y + math.sin(a) * r:.1f}", 3.5, light(color))
    s.solid(circle(x, y, r * 0.28), PAPER, rim=0, line=2.5, ink=color)


def attack_fx(s: Svg, tid: str, tier: str, i: int) -> None:
    """The effect of frame i of a shot, drawn over the tower: archers loose an arrow up and to
    the right, onmyoji flash a talisman seal, monks ring the ground, miko scatter light."""
    _lean, k = ATTACK[i]
    feet = _feet(tid, tier)
    big = tier in ("t3a", "t3b")
    if tid == "archer":
        wx, wy = CX + 34, feet - 70
        if i == 0:
            s.glow(wx, wy, 14, GOLD, 0.6)
        else:
            d = 10 + i * 16
            ax, ay = wx + d, wy - d * 0.45
            trail = f"M{wx:.1f},{wy:.1f} L{ax - 20:.1f},{ay + 9:.1f}"
            s.line(trail, 9 * k, GOLD, 0.5 * k)
            s.line(trail, 3.5 * k, PAPER, 0.9 * k)
            if ax < W - 8:
                with s.at(ax, ay, 1.6, rot=-24):
                    arrow(s, -26, 0, 0, 0, GOLD if tier == "t3a" else VERMILION)
            if i == 1:
                _burst(s, wx, wy, 26 if big else 22, GOLD, 8, -20)
    elif tid == "onmyoji":
        wx, wy = CX + 46, feet - 78
        color = FROST if tier == "t3b" else GOLD
        if i == 0:
            s.glow(wx, wy, 16, color, 0.6)
        elif i == 1:
            s.glow(wx, wy, 56, color, 0.65)
            s.solid(circle(wx, wy, 26), "none", rim=0, line=4, ink=color)
            s.line(pentagram_d(wx, wy, 24), 3, light(color))
            _burst(s, wx, wy, 34 if big else 28, color, 8)
        else:
            r = 22 + i * 10
            s.solid(circle(wx, wy, r), "none", rim=0, line=3 - i * 0.6, ink=color)
            s.glow(wx, wy, r, color, 0.3 * k)
        if tier == "t3a" and i == 1:
            bolt(s, wx + 12, wy - 60, 1.0)
    elif tid == "monk":
        gx, gy = CX + 24, GY - 4
        if i == 0:
            s.glow(CX - 30, feet - 120, 14, GOLD, 0.5)
        else:
            rx = 40 + i * 20
            s.glow(gx, gy, rx, GOLD, 0.35 * k)
            s.solid(ellipse(gx, gy, rx, rx * 0.28), "none", rim=0, line=7 - i * 1.5, ink=GOLD)
            s.solid(ellipse(gx, gy, rx * 0.7, rx * 0.2), "none", rim=0, line=2.5, ink=PAPER)
            if i == 1:
                for j in range(5):
                    x = gx - 40 + j * 20
                    s.line(f"M{x},{gy - 8} L{x + (j - 2) * 4},{gy - 26 - (j % 2) * 10}", 3, light(GOLD))
                if tier == "t3a":
                    for r in (18, 28):
                        s.line(f"M{CX - 36 - r},{feet - 120} Q{CX - 36},{feet - 120 - r} {CX - 36 + r},{feet - 120}",
                               2.5, GOLD, 0.8)
    else:
        wx, wy = CX + 44, feet - 128 if tier != "t3b" else feet - 100
        color = SAKURA if tier == "t3b" else GOLD
        if i == 0:
            s.glow(wx, wy, 14, color, 0.6)
        else:
            _burst(s, wx, wy, (22 + i * 6) * (1.2 if big else 1.0), color, 6, i * 15)
            for j in range(4):
                a = math.radians(-60 + j * 40 + i * 20)
                d = 20 + i * 16
                blossom(s, wx + math.cos(a) * d, wy + math.sin(a) * d * 0.8, 7 if i < 3 else 5)


def attack(tid: str, tier: str, i: int) -> Svg:
    """Frame i of the tower's attack: the figure leans, then the effect goes over everything."""
    LEAN["rot"] = ATTACK[i][0]
    try:
        s = TOWERS[tid](tier)
    finally:
        LEAN["rot"] = 0.0
    attack_fx(s, tid, tier, i)
    return s


def build(out: str) -> dict:
    """Write every tower SVG and its idle frames; return manifest entries."""
    entries = {}
    for tid, fn in TOWERS.items():
        for tier in TIERS:
            frames = []
            for i in range(IDLE_FRAMES):
                rel = f"sprites/towers/{tid}_{tier}.svg" if i == 0 else f"sprites/towers/idle/{tid}_{tier}_{i}.svg"
                fn(tier, i / IDLE_FRAMES).save(f"{out}/{rel}")
                frames.append(rel)
            entries[f"tower.{tid}.{tier}"] = {"type": "texture", "path": frames[0], "anchor": list(ANCHOR)}
            entries[f"tower.{tid}.{tier}.idle"] = {"type": "frames", "frames": frames, "fps": IDLE_FPS,
                                                   "loop": True, "anchor": list(ANCHOR)}
            hits = []
            for i in range(len(ATTACK)):
                rel = f"sprites/towers/attack/{tid}_{tier}_{i}.svg"
                attack(tid, tier, i).save(f"{out}/{rel}")
                hits.append(rel)
            entries[f"tower.{tid}.{tier}.attack"] = {"type": "frames", "frames": hits, "fps": ATTACK_FPS,
                                                     "loop": False, "anchor": list(ANCHOR)}
    ruins().save(f"{out}/sprites/towers/ruins.svg")
    entries["tower.ruins"] = {"type": "texture", "path": "sprites/towers/ruins.svg", "anchor": list(ANCHOR)}
    pad().save(f"{out}/sprites/towers/pad.svg")
    pad(True).save(f"{out}/sprites/towers/pad_locked.svg")
    entries["pad"] = {"type": "texture", "path": "sprites/towers/pad.svg", "anchor": [CX, 84]}
    entries["pad.locked"] = {"type": "texture", "path": "sprites/towers/pad_locked.svg", "anchor": [CX, 84]}
    return entries
