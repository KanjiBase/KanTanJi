"""Towers, ruins and build pads. Canvas 192x256, the footprint centre (anchor) at (96, 236)."""

from __future__ import annotations

import math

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


def railing(s: Svg, x0: float, x1: float, y: float, h: float = 18, color: str = VERMILION) -> None:
    for x in (x0, (x0 + x1) / 2, x1):
        post(s, x, y - h, y, 7, color)
    s.solid(rect(x0 - 6, y - h - 4, x1 - x0 + 12, 7, 2), color, rim=2)
    s.line(f"M{x0},{y - h / 2} L{x1},{y - h / 2}", 4.5, INK)
    s.line(f"M{x0},{y - h / 2} L{x1},{y - h / 2}", 2, light(color))


def banner(s: Svg, x: float, bottom: float, top: float, cloth: str, mon) -> None:
    s.line(f"M{x},{bottom} L{x},{top}", 7, INK)
    s.line(f"M{x},{bottom} L{x},{top}", 3.5, WOOD)
    s.line(f"M{x - 30},{top + 4} L{x},{top + 4}", 6, INK)
    s.line(f"M{x - 30},{top + 4} L{x},{top + 4}", 3, WOOD)
    bh = (bottom - top) * 0.55
    d = f"M{x - 28},{top + 6} L{x - 3},{top + 6} L{x - 3},{top + 6 + bh} L{x - 15},{top + bh - 2} L{x - 28},{top + 6 + bh} Z"
    s.solid(path(d), cloth, rim=3, lit=light(cloth))
    mon(s, x - 15.5, top + 6 + bh * 0.42)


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


def yagura(s: Svg, top: float, height: float = 58) -> float:
    """The archer's raised deck; returns the deck's y."""
    deck = top - height
    post(s, 62, deck, top - 2, 8, mix(WOOD, INK, 0.25))
    post(s, 130, deck, top - 2, 8, mix(WOOD, INK, 0.25))
    s.line(f"M50,{deck + 10} L142,{top - 6} M142,{deck + 10} L50,{top - 6}", 5, INK)
    s.line(f"M50,{deck + 10} L142,{top - 6} M142,{deck + 10} L50,{top - 6}", 2.2, WOOD)
    post(s, 48, deck, top + 4, 10)
    post(s, 144, deck, top + 4, 10)
    s.solid(rect(34, deck - 4, 124, 12, 2), WOOD, rim=3, lit=light(WOOD))
    return deck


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
def archer(tier: str) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        banner(s, 160, top + 4, top - 120, WASHI, mon_arrows)
        s.solid(path(f"M108,{top - 64} L122,{top - 98} L130,{top - 95} L118,{top - 60} Z"), WOOD, rim=2)
        for dx in (0, 5, 10):
            arrow(s, 117 + dx * 0.3, top - 70, 121 + dx, top - 102 - dx * 0.4)
        with s.at(CX - 4, top):
            figure(s, "archer", "forward")
            bow(s, -30, -100, -10, 16)
        return s
    top = plinth(s, 2 if tier == "t2" else 3)
    deck = yagura(s, top, 58 if tier == "t2" else 40)
    if tier == "t2":
        banner(s, 172, top, deck - 70, WASHI, mon_arrows)
        with s.at(CX, deck, 0.9):
            figure(s, "archer", "forward")
            bow(s, -30, -100, -10, 16)
        railing(s, 40, 152, deck + 2, 20)
        return s
    post(s, 44, deck - 112, deck, 8, VERMILION)
    post(s, 148, deck - 112, deck, 8, VERMILION)
    if tier == "t3a":
        banner(s, 176, top - 6, deck - 120, GOLD, mon_arrows)
        with s.at(CX, deck, 0.95):
            figure(s, "archer", "forward")
            bow(s, -34, -128, 6, 22, GOLD)
            arrow(s, -34, -60, 24, -66, GOLD)
        railing(s, 40, 152, deck + 2, 20, VERMILION)
        roof(s, CX, deck - 112, 136, 30, SLATE, GOLD)
        s.glow(CX - 32, deck - 64, 30, GOLD, 0.4)
    else:
        banner(s, 176, top - 6, deck - 120, PAPER, mon_arrows)
        for i, dx in enumerate((-46, -38, -30)):
            arrow(s, CX + dx + 4, deck + 2, CX + dx - 4 - i * 3, deck - 54, VERMILION)
        with s.at(CX + 6, deck, 0.95):
            figure(s, "archer", "forward")
            bow(s, -30, -100, -10, 16)
            for a in (-12, 0, 12):
                arrow(s, -28, -55 + a * 0.3, 20, -60 + a, VERMILION)
        railing(s, 40, 152, deck + 2, 20, VERMILION)
        # a little ema plaque on the railing
        s.solid(path(f"M126,{deck - 6} L146,{deck - 6} L146,{deck + 8} L126,{deck + 8} L126,{deck - 2} L131,{deck - 9} L141,{deck - 9} L146,{deck - 2}"),
                mix(WOOD, WASHI, 0.45), rim=2, line=3)
        roof(s, CX, deck - 112, 136, 30, mix(VERMILION, INK, 0.2), PAPER)
    return s


def onmyoji(tier: str) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        for x, y, r in ((44, top - 78, -14), (150, top - 92, 12)):
            float_glow(s, x, y, GOLD, 20)
            ofuda(s, x, y, rot=r)
        with s.at(CX, top):
            figure(s, "onmyoji", "forward")
            ofuda(s, 38, -50, 10, 24, 20)
        return s
    if tier == "t2":
        top = plinth(s, 2)
        s.glow(CX, top - 92, 64, GOLD, 0.3)
        s.solid(circle(CX, top - 96, 48), INDIGO, rim=5, lit=light(INDIGO))
        s.solid(circle(CX, top - 96, 40), "none", rim=0, line=2.5, ink=GOLD)
        s.line(pentagram_d(CX, top - 96, 38), 3, GOLD)
        with s.at(CX, top):
            figure(s, "onmyoji", "forward")
            ofuda(s, 38, -50, 10, 24, 20)
        for i in range(5):
            a = math.radians(-90 + i * 72)
            x, y = CX + math.cos(a) * 70, top - 96 + math.sin(a) * 62
            ofuda(s, x, y, 10, 24, i * 14 - 28)
        return s
    if tier == "t3a":
        top = plinth(s, 3, mix(STONE, INDIGO, 0.25))
        s.glow(CX, top - 100, 90, FROST, 0.35)
        cloud(s, CX, top - 8, 170, light(SLATE))
        s.line(f"M{CX - 70},{top - 70} Q{CX - 72},{top - 158} {CX},{top - 160} Q{CX + 72},{top - 158} {CX + 70},{top - 70}", 9, INK)
        s.line(f"M{CX - 70},{top - 70} Q{CX - 72},{top - 158} {CX},{top - 160} Q{CX + 72},{top - 158} {CX + 70},{top - 70}", 4.5, GOLD)
        for i in range(7):
            a = math.radians(180 + i * 30)
            drum(s, CX + math.cos(a) * 70, top - 78 + math.sin(a) * 78, 15)
        bolt(s, 8, top - 56, 1.1)
        bolt(s, 172, top - 60, 0.9)
        with s.at(CX, top):
            figure(s, "onmyoji", "up")
            ofuda(s, 25, -100, 10, 24, 10)
        s.glow(CX + 25, top - 110, 30, GOLD, 0.5)
        return s
    top = plinth(s, 3, light(FROST), FROST)
    s.glow(CX, top - 70, 80, FROST, 0.45)
    for x, h, lean in ((28, 46, -4), (44, 30, 3), (150, 52, 5), (166, 32, -2)):
        ice(s, x, top + 8, h, lean)
    with s.at(CX, top):
        figure(s, "yukionna", "forward")
    for x, y, r in ((34, top - 120, 7), (158, top - 140, 6), (138, top - 100, 4.5), (56, top - 150, 5), (96, top - 160, 4)):
        snowflake(s, x, y, r)
    s.line(f"M{CX + 38},{top - 50} q14,-6 22,-2 q8,4 18,-4", 4, PAPER, 0.8)
    s.line(f"M{CX + 40},{top - 40} q12,-4 20,0 q10,4 22,-2", 3, FROST, 0.8)
    return s


def monk(tier: str) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        with s.at(CX, top):
            staff(s, -30, -128, -10)
            figure(s, "monk", "down")
        s.solid(path(f"M122,{top - 2} Q140,{top - 30} 158,{top - 2} Z"), STRAW_ROPE, rim=3, lit=light(STRAW_ROPE))
        s.line(f"M127,{top - 8} L153,{top - 8}", 2, mix(STRAW_ROPE, INK, 0.4))
        return s
    if tier == "t2":
        top = plinth(s, 2)
        post(s, 42, top - 140, top + 2, 11)
        post(s, 150, top - 140, top + 2, 11)
        s.solid(rect(30, top - 126, 132, 9, 2), WOOD, rim=2.5)
        roof(s, CX, top - 140, 148, 26, SLATE)
        with s.at(CX, top):
            staff(s, -30, -128, -10)
            figure(s, "monk", "down")
        return s
    if tier == "t3a":
        top = plinth(s, 3)
        post(s, 34, top - 160, top + 2, 11)
        post(s, 158, top - 160, top + 2, 11)
        s.solid(rect(24, top - 150, 144, 9, 2), WOOD, rim=2.5)
        roof(s, CX, top - 162, 168, 34, SLATE, GOLD)
        s.line(f"M{CX - 14},{top - 141} L{CX - 14},{top - 128}", 3, INK)
        bell(s, CX - 14, top - 124, 66, 84)
        with s.at(142, top, 0.72):
            figure(s, "monk", "forward")
        s.line(f"M112,{top - 72} L150,{top - 76}", 9, INK)
        s.line(f"M112,{top - 72} L150,{top - 76}", 5, mix(WOOD, WASHI, 0.3))
        return s
    # Niō: the gate guardian, fierce and large
    top = plinth(s, 3, mix(STONE, VERMILION, 0.15))
    for i, (dx, h, lean) in enumerate(((-52, 120, -10), (-26, 156, -4), (0, 172, 0), (26, 156, 4), (52, 120, 10))):
        s.solid(flame_shape(CX + dx, top - 40, 40, h, lean), VERMILION if i % 2 else OCHRE, rim=4, lit=GOLD)
    nio_skin = mix(VERMILION, SKIN, 0.25)
    s.solid(path(f"M{CX - 34},{top} L{CX - 26},{top - 50} L{CX + 26},{top - 50} L{CX + 34},{top} Q{CX},{top + 6} {CX - 34},{top} Z"),
            PAPER, rim=5, lit=WASHI)
    s.solid(rect(CX - 30, top - 58, 60, 12, 3), OCHRE, rim=3)
    s.solid(path(f"M{CX - 30},{top - 52} Q{CX - 40},{top - 96} {CX - 20},{top - 114} L{CX + 20},{top - 114} "
                 f"Q{CX + 40},{top - 96} {CX + 30},{top - 52} Z"), nio_skin, rim=6, lit=light(nio_skin))
    s.line(f"M{CX},{top - 108} L{CX},{top - 66} M{CX - 16},{top - 92} Q{CX - 8},{top - 84} {CX - 2},{top - 92} "
           f"M{CX + 2},{top - 92} Q{CX + 8},{top - 84} {CX + 16},{top - 92}", 2.5, deep(nio_skin))
    # raised arm with the vajra, the other fist forward
    s.solid(path(f"M{CX + 20},{top - 110} Q{CX + 46},{top - 118} {CX + 54},{top - 150} L{CX + 66},{top - 146} "
                 f"Q{CX + 60},{top - 104} {CX + 30},{top - 90} Z"), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(path(f"M{CX - 20},{top - 110} Q{CX - 50},{top - 104} {CX - 54},{top - 74} L{CX - 42},{top - 70} "
                 f"Q{CX - 40},{top - 92} {CX - 26},{top - 92} Z"), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(circle(CX - 48, top - 68, 9), nio_skin, rim=2)
    s.solid(path(f"M{CX + 52},{top - 176} L{CX + 58},{top - 150} L{CX + 66},{top - 176} L{CX + 62},{top - 150} "
                 f"L{CX + 70},{top - 166} L{CX + 64},{top - 140} L{CX + 54},{top - 140} L{CX + 48},{top - 166} Z"),
            GOLD, rim=2, line=3)
    s.solid(circle(CX + 60, top - 148, 9), nio_skin, rim=2)
    s.line(f"M{CX - 48},{top - 118} Q{CX - 80},{top - 80} {CX - 60},{top - 34}", 8, INK)
    s.line(f"M{CX - 48},{top - 118} Q{CX - 80},{top - 80} {CX - 60},{top - 34}", 4, PAPER)
    # fierce head
    s.solid(circle(CX, top - 128, 21), nio_skin, rim=4, lit=light(nio_skin))
    s.solid(path(f"M{CX - 18},{top - 140} Q{CX},{top - 162} {CX + 18},{top - 140} Q{CX + 10},{top - 150} {CX},{top - 148} Q{CX - 10},{top - 150} {CX - 18},{top - 140} Z"),
            INK, rim=0, line=3)
    s.solid(ellipse(CX, top - 160, 8, 6), INK, rim=0, line=3)
    s.line(f"M{CX - 15},{top - 136} L{CX - 4},{top - 131} M{CX + 15},{top - 136} L{CX + 4},{top - 131}", 4, INK)
    s.solid(circle(CX - 8, top - 127, 3.6), PAPER, rim=0, line=2)
    s.solid(circle(CX + 8, top - 127, 3.6), PAPER, rim=0, line=2)
    s.flat(circle(CX - 7, top - 127, 1.6), INK)
    s.flat(circle(CX + 9, top - 127, 1.6), INK)
    s.solid(path(f"M{CX - 8},{top - 117} Q{CX},{top - 110} {CX + 8},{top - 117} Q{CX},{top - 121} {CX - 8},{top - 117} Z"),
            mix(VERMILION, INK, 0.4), rim=0, line=2.5)
    return s


def miko(tier: str) -> Svg:
    s = Svg(W, H)
    if tier == "t1":
        top = plinth(s, 1)
        with s.at(CX, top):
            figure(s, "miko", "forward")
            gohei(s, 37, -96, -38)
        shimenawa(s, CX - 56, CX + 56, top + 6, 5, 0)
        return s
    if tier == "t2":
        top = plinth(s, 2)
        # a small hokora shrine behind her
        s.solid(rect(CX - 44, top - 96, 88, 58, 2), WOOD, rim=4)
        s.solid(rect(CX - 34, top - 86, 68, 40, 2), mix(WASHI, GOLD, 0.15), rim=3)
        s.line(f"M{CX},{top - 86} L{CX},{top - 46}", DETAIL)
        roof(s, CX, top - 98, 116, 28, SLATE, GOLD)
        with s.at(CX + 4, top):
            figure(s, "miko", "forward")
            gohei(s, 37, -96, -38)
        shimenawa(s, CX - 60, CX + 60, top + 6, 5, 0)
        for x, y in ((30, top - 140), (160, top - 120), (150, top - 160)):
            blossom(s, x, y, 6)
        return s
    if tier == "t3a":
        top = plinth(s, 3, STONE, VERMILION)
        s.glow(CX, top - 110, 86, GOLD, 0.5)
        for i in range(12):
            a = math.radians(i * 30)
            s.line(f"M{CX + math.cos(a) * 52:.1f},{top - 110 + math.sin(a) * 52:.1f} "
                   f"L{CX + math.cos(a) * 70:.1f},{top - 110 + math.sin(a) * 70:.1f}", 4, GOLD)
        s.solid(circle(CX, top - 110, 44), GOLD, rim=5, lit=light(GOLD))
        with s.at(CX, top):
            figure(s, "miko", "up")
            gohei(s, 25, -150, -86, big=True)
        shimenawa(s, CX - 64, CX + 64, top + 6, 5, 0)
        return s
    top = plinth(s, 3, STONE, SAKURA)
    s.line(f"M20,{top} Q10,{top - 120} {CX},{top - 168} Q182,{top - 120} 172,{top}", 12, INK)
    s.line(f"M20,{top} Q10,{top - 120} {CX},{top - 168} Q182,{top - 120} 172,{top}", 7, WOOD)
    for i in range(14):
        t = (i + 0.5) / 14
        x = 20 + (172 - 20) * t + math.sin(t * math.pi) * (-10 if t < 0.5 else 10)
        y = top - math.sin(t * math.pi) * 160
        blossom(s, x, y + (i % 3 - 1) * 6, 9)
    with s.at(CX, top):
        figure(s, "miko", "forward")
        suzu(s, 37, -84, -40)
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


def build(out: str) -> dict:
    """Write every tower SVG; return manifest entries."""
    entries = {}
    for tid, fn in TOWERS.items():
        for tier in TIERS:
            rel = f"sprites/towers/{tid}_{tier}.svg"
            fn(tier).save(f"{out}/{rel}")
            entries[f"tower.{tid}.{tier}"] = {"type": "texture", "path": rel, "anchor": list(ANCHOR)}
    ruins().save(f"{out}/sprites/towers/ruins.svg")
    entries["tower.ruins"] = {"type": "texture", "path": "sprites/towers/ruins.svg", "anchor": list(ANCHOR)}
    pad().save(f"{out}/sprites/towers/pad.svg")
    pad(True).save(f"{out}/sprites/towers/pad_locked.svg")
    entries["pad"] = {"type": "texture", "path": "sprites/towers/pad.svg", "anchor": [CX, 84]}
    entries["pad.locked"] = {"type": "texture", "path": "sprites/towers/pad_locked.svg", "anchor": [CX, 84]}
    return entries
