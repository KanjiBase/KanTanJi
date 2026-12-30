"""The title screen: a shrine at dusk with yokai on the ridges (1920x1080), and the logo.

The logo's letters are outlines taken from the brush font (Yuji Syuku, OFL) with fontTools, so
the art stays shapes, as style.md asks, and still uses the game's own face.
"""

from __future__ import annotations

import math
import os

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

from ink import (BAMBOO, FROST, GOLD, INDIGO, INK, PAPER, SAKURA, STONE, VERMILION, WASHI, Svg, circle,
                 ellipse, light, mix, path, poly, rect)
from towers import blossom
from world import lantern, shrine_base, torii
import yokai

W, H = 1920, 1080
BRUSH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts", "YujiSyuku-Yashiro.ttf")
SILHOUETTE = mix(INDIGO, INK, 0.55)


def glyphs(text: str, x: float, baseline: float, size: float, spacing: float = 0.0) -> tuple[str, float]:
    """SVG path data for text in the brush font, starting at x on the baseline; and its width."""
    font = TTFont(BRUSH)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    k = size / font["head"].unitsPerEm
    d, cx = [], x
    for ch in text:
        g = gs[cmap[ord(ch)]]
        pen = SVGPathPen(gs)
        g.draw(TransformPen(pen, (k, 0, 0, -k, cx, baseline)))
        d.append(pen.getCommands())
        cx += g.width * k + spacing
    return " ".join(d), cx - spacing - x


def _band(s: Svg, y: float, colour: str, amp: float, seed: float) -> None:
    """A sky band from y to the bottom, its top edge a slow ink-wash wave."""
    pts = [(0, H)]
    for i in range(25):
        x = i * W / 24
        pts.append((x, y + math.sin(x / 260 + seed) * amp + math.sin(x / 97 + seed * 2) * amp * 0.3))
    pts.append((W, H))
    s.flat(poly(pts), colour)


def _ridge(s: Svg, base: float, peaks: list[tuple[float, float]], colour: str, line: float = 0) -> None:
    pts = [(-20, H), (-20, base)]
    for x, h in peaks:
        pts.append((x, base - h))
    pts += [(W + 20, base), (W + 20, H)]
    s.solid(poly(pts), colour, rim=0, line=line)


def _cedar(s: Svg, x: float, base: float, h: float, colour: str) -> None:
    w = h * 0.32
    tiers = 4
    for i in range(tiers):
        top = base - h + i * h * 0.2
        bot = top + h * 0.34
        ww = w * (0.45 + 0.55 * i / (tiers - 1))
        s.solid(poly([(x, top), (x + ww, bot), (x - ww, bot)]), colour, rim=0, line=3)
    s.solid(rect(x - 6, base - h * 0.2, 12, h * 0.2, 2), colour, rim=0, line=3)


def _yokai(s: Svg, kind: str, x: float, y: float, k: float, flip: bool = False, frame: int = 1,
           eyes: list[tuple[float, float]] | None = None) -> None:
    """A yokai as a dusk silhouette, with its eyes glowing gold."""
    src = yokai.frame(kind, frame, glows=False, shadows=False)
    fx, fy = yokai.KINDS[kind][1][2:4]
    s.embed(src, x - fx * k * (-1 if flip else 1), y - fy * k, k, flip=flip, tint=SILHOUETTE)
    for ex, ey in eyes or []:
        px = x + (-ex if flip else ex) * k
        s.glow(px, y + ey * k, 9 * k, GOLD, 0.9)
        s.flat(circle(px, y + ey * k, 2.2 * k), light(GOLD))


def background() -> Svg:
    s = Svg(W, H)
    sky = [(0, mix(INDIGO, INK, 0.15)), (150, INDIGO), (300, mix(INDIGO, VERMILION, 0.25)),
           (420, mix(INDIGO, SAKURA, 0.45)), (520, mix(VERMILION, SAKURA, 0.45)), (600, mix(SAKURA, GOLD, 0.4)),
           (660, mix(GOLD, WASHI, 0.35))]
    s.flat(rect(0, 0, W, H), sky[0][1])
    for i, (y, c) in enumerate(sky[1:]):
        _band(s, y, c, 14, i * 1.7)
    s.glow(1240, 600, 520, GOLD, 0.55)
    s.glow(1240, 600, 220, light(GOLD), 0.7)
    s.flat(circle(1240, 600, 96), mix(GOLD, WASHI, 0.55))
    for y, x0, x1 in ((240, 1380, 1760), (300, 160, 520), (470, 1480, 1840), (420, 120, 400)):
        s.line(f"M{x0},{y} Q{(x0 + x1) / 2},{y - 10} {x1},{y}", 7, mix(SAKURA, WASHI, 0.4), 0.5)
    _ridge(s, 790, [(120, 90), (380, 170), (620, 100), (900, 190), (1100, 120), (1460, 160), (1720, 110),
                    (1900, 170)], mix(INDIGO, SAKURA, 0.45))
    _ridge(s, 830, [(60, 70), (300, 130), (560, 60), (820, 140), (1080, 80), (1360, 110), (1640, 70),
                    (1880, 130)], mix(INDIGO, SAKURA, 0.22))
    # the shrine's hill
    hill = mix(INDIGO, BAMBOO, 0.25)
    s.solid(path("M600,1080 Q780,800 1240,760 Q1660,780 1960,920 L1960,1080 Z"), hill, rim=0, line=4)
    for x, h in ((910, 260), (980, 300), (1560, 290), (1640, 240), (1700, 300)):
        _cedar(s, x, 830 + (x % 3) * 4, h * 0.85, mix(hill, INK, 0.35))
    s.glow(1240, 730, 260, GOLD, 0.25)
    s.embed(shrine_base(), 1240 - 160 * 1.15, 808 - 290 * 1.15, 1.15)
    # stone steps up the hill, lanterns beside them
    for i in range(8):
        y = 832 + i * 31
        w = 90 + i * 22
        s.solid(rect(1240 - w / 2 + i * -18, y, w, 16, 3), mix(WASHI, INDIGO, 0.45), rim=0, line=3)
    for side, x, y, k in ((-1, 1030, 960, 0.8), (1, 1380, 900, 0.7), (-1, 1080, 880, 0.6), (1, 1440, 1010, 0.9)):
        s.glow(x, y - 80 * k, 70 * k, GOLD, 0.55)
        s.embed(lantern(), x - 50 * k, y - 160 * k, k)
    # yokai gathering on the near ridge
    near = mix(INDIGO, INK, 0.35)
    s.solid(path("M-20,1080 L-20,860 Q200,830 420,870 Q620,910 820,890 Q980,880 1080,1080 Z"), near, rim=0, line=4)
    _yokai(s, "kitsune", 640, 906, 1.2, frame=2)
    _yokai(s, "oni", 800, 902, 1.45, eyes=[(-6 * 1.35, -105 * 1.35), (10 * 1.35, -105 * 1.35)])
    _yokai(s, "kappa", 950, 920, 1.15, eyes=[(2, -70), (17, -70)])
    _yokai(s, "tsuchigumo", 1780, 1000, 1.3, flip=True, eyes=[(22 * 1.35, -44 * 1.35), (32 * 1.35, -44 * 1.35)])
    _yokai(s, "tengu", 1720, 520, 1.2, flip=True, frame=3)
    _yokai(s, "tengu", 1560, 450, 0.8, flip=True, frame=0)
    for x, y, k in ((300, 640, 1.0), (380, 560, 0.7), (1500, 600, 0.8), (760, 520, 0.6), (220, 760, 0.8)):
        s.embed(_wisp(), x - 20 * k, y - 30 * k, k)
    # the great torii in front, a sakura branch from the corner
    s.embed(torii(230, 210, rope=True), -30, 1080 - 210 * 2.6 + 26, 2.6)
    branch = "M1960,-10 Q1820,60 1740,40 Q1660,30 1580,90 M1820,60 Q1800,130 1720,170"
    s.line(branch, 22, INK)
    s.line(branch, 14, mix(VERMILION, INK, 0.55))
    for x, y, r in ((1600, 90, 16), (1660, 50, 14), (1740, 40, 17), (1800, 20, 15), (1720, 170, 16), (1770, 120, 14),
                    (1860, 50, 16), (1560, 120, 12), (1690, 110, 13)):
        blossom(s, x, y, r)
    for x, y, rot in ((1400, 200, 20), (1180, 330, -30), (980, 160, 50), (1520, 470, 10), (860, 400, -10),
                      (1300, 520, 40), (700, 260, 70), (1880, 320, -40)):
        with s.at(x, y, rot=rot):
            s.solid(ellipse(0, 0, 9, 5), SAKURA, rim=0, line=2.5)
    return s


def _wisp() -> Svg:
    s = Svg(40, 60)
    s.glow(20, 34, 26, FROST, 0.6)
    s.solid(path("M10,40 Q8,24 16,10 Q16,22 22,24 Q26,16 28,14 Q34,30 30,42 Q26,52 20,52 Q12,50 10,40 Z"), FROST,
            rim=3, lit=PAPER, ink=INDIGO, line=3)
    return s


def logo() -> Svg:
    """1000x320, centre: a vermilion seal with 社 cut out of it, and the name in the brush face."""
    s = Svg(1000, 320)
    with s.at(160, 160, rot=-4):
        s.solid(rect(-128, -128, 256, 256, 22), VERMILION, rim=8, lit=light(VERMILION), line=7)
        s.solid(rect(-110, -110, 220, 220, 12), "none", rim=0, line=4, ink=mix(VERMILION, WASHI, 0.55))
        d, wd = glyphs("社", 0, 0, 200)
        s.raw(f'<path d="{d}" transform="translate({-wd / 2:.1f},72)" fill="{WASHI}"/>')
    d, wd = glyphs("YASHIRO", 0, 0, 118, 4)
    x0 = 330 + (640 - wd) / 2
    s.raw(f'<path d="{d}" transform="translate({x0},212)" fill="none" stroke="{WASHI}" stroke-width="22" '
          f'stroke-linejoin="round"/>')
    s.raw(f'<path d="{d}" transform="translate({x0},212)" fill="{INK}"/>')
    sweep = f"M{x0 + 6},250 Q{x0 + wd / 2},238 {x0 + wd},252"
    s.line(sweep, 14, WASHI)
    s.line(sweep, 7, VERMILION)
    return s


# -- parallax layers ----------------------------------------------------------------------
# Four layers, 2400 wide so a 20:9 phone is covered; the 1920 middle is the composition. Layer 0
# is opaque; the others are transparent above their outline. A scene moves layer i by about
# (i + 1) / 4 of the camera's drift.
LW = 2400
OX = (LW - W) / 2


def _sky_band(s: Svg, y: float, colour: str, amp: float, seed: float) -> None:
    pts = [(0, H)]
    for i in range(31):
        x = i * LW / 30
        pts.append((x, y + math.sin(x / 260 + seed) * amp + math.sin(x / 97 + seed * 2) * amp * 0.3))
    pts.append((LW, H))
    s.flat(poly(pts), colour)


def _cloud_bank(s: Svg, cx: float, cy: float, w: float, colour: str, edge: str) -> None:
    """A long, low cloud in soft lobes with a flat underside, lit on top by the moon."""
    n = max(3, int(w / 90))
    d = f"M{cx - w / 2 - 20},{cy} "
    for i in range(n):
        u = i / (n - 1)
        x = cx - w / 2 + w * u
        r = 30 + 26 * math.sin(u * math.pi) + (i % 2) * 10
        y = cy - r * 0.55
        d += f"Q{x - r},{y - r * 0.6} {x},{y - r * 0.5} Q{x + r},{y - r * 0.6} {x + r * 0.9},{cy} "
    d += f"L{cx + w / 2 + 20},{cy} Q{cx},{cy + 14} {cx - w / 2 - 20},{cy} Z"
    s.solid(path(d), colour, rim=5, lit=edge, line=0)


def layer_sky() -> Svg:
    s = Svg(LW, H)
    sky = [(0, mix(INDIGO, INK, 0.25)), (180, mix(INDIGO, INK, 0.05)), (330, INDIGO), (460, mix(INDIGO, SAKURA, 0.28)),
           (560, mix(INDIGO, SAKURA, 0.5)), (640, mix(SAKURA, GOLD, 0.35)), (700, mix(GOLD, WASHI, 0.4))]
    s.flat(rect(0, 0, LW, H), sky[0][1])
    for i, (y, c) in enumerate(sky[1:]):
        _sky_band(s, y, c, 14, i * 1.7)
    for i in range(70):
        x = (i * 397) % LW
        y = (i * 131) % 420
        s.flat(circle(x, y, 1.2 + (i % 3) * 0.7), mix(WASHI, FROST, 0.3), opacity=0.5 + (i % 4) * 0.1)
    mx, my = OX + 1620, 250  # right of the logo, which sits top centre
    s.glow(mx, my, 420, mix(GOLD, WASHI, 0.5), 0.4)
    s.glow(mx, my, 170, PAPER, 0.6)
    s.solid(circle(mx, my, 92), mix(WASHI, GOLD, 0.25), rim=6, lit=PAPER, line=0, shade_to=mix(WASHI, SAKURA, 0.35))
    for x, y, r in ((mx - 30, my - 20, 16), (mx + 26, my + 18, 11), (mx - 8, my + 40, 8)):
        s.flat(circle(x, y, r), mix(WASHI, STONE, 0.25), opacity=0.35)
    for cx, cy, w in ((OX + 1560, 370, 460), (OX + 160, 250, 560), (OX + 1820, 480, 520), (OX - 120, 430, 480),
                      (OX + 640, 480, 360), (OX + 2120, 200, 420)):
        _cloud_bank(s, cx, cy, w, mix(INDIGO, SAKURA, 0.38), mix(SAKURA, WASHI, 0.35))
    return s


def _wide_ridge(s: Svg, base: float, peaks: list[tuple[float, float]], colour: str) -> None:
    pts = [(-20, H), (-20, base)] + [(x, base - h) for x, h in peaks] + [(LW + 20, base), (LW + 20, H)]
    s.solid(poly(pts), colour, rim=0, line=0)


def layer_mountains() -> Svg:
    s = Svg(LW, H)
    _wide_ridge(s, 780, [(80, 70), (260, 150), (520, 110), (760, 230), (980, 120), (1240, 200), (1500, 130),
                         (1760, 250), (2000, 140), (2240, 190), (2400, 100)], mix(INDIGO, SAKURA, 0.42))
    # snow on the tallest peak: the far ridge's one light shape
    s.solid(path("M1712,560 L1760,530 L1808,560 Q1792,556 1780,566 Q1768,554 1754,568 Q1740,558 1712,560 Z"),
            mix(WASHI, SAKURA, 0.3), rim=0, line=0)
    _wide_ridge(s, 830, [(40, 60), (300, 130), (620, 70), (900, 150), (1180, 80), (1460, 120), (1720, 70),
                         (1980, 140), (2240, 90), (2400, 60)], mix(INDIGO, SAKURA, 0.22))
    return s


def layer_shrine() -> Svg:
    s = Svg(LW, H)
    hill = mix(INDIGO, BAMBOO, 0.25)
    s.solid(path(f"M{OX + 600},1080 Q{OX + 780},800 {OX + 1240},760 Q{OX + 1660},780 {LW + 40},920 L{LW + 40},1080 Z"),
            hill, rim=0, line=4)
    for x, h in ((910, 260), (980, 300), (1560, 290), (1640, 240), (1700, 300), (1980, 280), (2060, 230)):
        _cedar(s, OX + x, 830 + (x % 3) * 4, h * 0.85, mix(hill, INK, 0.35))
    s.glow(OX + 1240, 730, 260, GOLD, 0.25)
    s.embed(shrine_base(), OX + 1240 - 160 * 1.15, 808 - 290 * 1.15, 1.15)
    for i in range(8):
        y = 832 + i * 31
        w = 90 + i * 22
        s.solid(rect(OX + 1240 - w / 2 + i * -18, y, w, 16, 3), mix(WASHI, INDIGO, 0.45), rim=0, line=3)
    for x, y, k in ((1030, 960, 0.8), (1380, 900, 0.7), (1080, 880, 0.6), (1440, 1010, 0.9)):
        s.glow(OX + x, y - 80 * k, 70 * k, GOLD, 0.55)
        s.embed(lantern(), OX + x - 50 * k, y - 160 * k, k)
    near = mix(INDIGO, INK, 0.35)
    s.solid(path(f"M-20,1080 L-20,860 Q{OX + 200},830 {OX + 420},870 Q{OX + 620},910 {OX + 820},890 "
                 f"Q{OX + 980},880 {OX + 1080},1080 Z"), near, rim=0, line=4)
    _yokai(s, "kitsune", OX + 640, 906, 1.2, frame=2)
    _yokai(s, "oni", OX + 800, 902, 1.45, eyes=[(-6 * 1.35, -105 * 1.35), (10 * 1.35, -105 * 1.35)])
    _yokai(s, "kappa", OX + 950, 920, 1.15, eyes=[(2, -70), (17, -70)])
    _yokai(s, "karakasa", OX + 1040, 1000, 1.1, frame=1, eyes=[(2, -86)])
    _yokai(s, "tsuchigumo", OX + 1780, 1000, 1.3, flip=True, eyes=[(22 * 1.35, -44 * 1.35), (32 * 1.35, -44 * 1.35)])
    _yokai(s, "tengu", OX + 1720, 520, 1.2, flip=True, frame=3)
    _yokai(s, "tengu", OX + 1560, 450, 0.8, flip=True, frame=0)
    for x, y, k in ((300, 640, 1.0), (380, 560, 0.7), (1500, 600, 0.8), (760, 520, 0.6), (220, 760, 0.8),
                    (2000, 640, 0.9)):
        s.embed(_wisp(), OX + x - 20 * k, y - 30 * k, k)
    s.embed(torii(230, 210, rope=True), OX - 30, 1080 - 210 * 2.6 + 26, 2.6)
    return s


def layer_front() -> Svg:
    """The foreground: bamboo at both edges, hanging lanterns, a sakura branch and petals."""
    from places import chochin
    s = Svg(LW, H)
    stalks = ((40, -0.03, 46, 0.45), (120, 0.02, 38, 0.35), (190, -0.01, 30, 0.5),
              (LW - 60, 0.03, 48, 0.45), (LW - 150, -0.02, 36, 0.35), (LW - 230, 0.01, 28, 0.5))
    for x, lean, w, dark in stalks:
        col = mix(BAMBOO, INK, dark)
        dx = lean * H
        s.solid(path(f"M{x - w / 2},{H + 10} L{x - w / 2 + dx},-20 L{x + w / 2 + dx},-20 L{x + w / 2},{H + 10} Z"),
                col, rim=6, lit=light(col))
        for j, y in enumerate(range(H - 120, 0, -160)):
            cx = x + dx * (H - y) / H
            s.line(f"M{cx - w / 2 - 2},{y} Q{cx},{y + 8} {cx + w / 2 + 2},{y}", 6, INK)
            side = 1 if (j + int(x)) % 2 else -1
            lx = cx + side * w / 2
            s.solid(path(f"M{lx},{y - 4} Q{lx + side * 50},{y - 40} {lx + side * 110},{y - 20} "
                         f"Q{lx + side * 50},{y - 6} {lx},{y - 4} Z"), mix(col, GOLD, 0.15), rim=3, line=4)
    for x, y, r in ((330, 190, 34), (430, 120, 26), (LW - 360, 170, 34), (LW - 460, 110, 26)):
        s.line(f"M{x},0 L{x},{y - r * 1.9}", 4, INK)
        chochin(s, x, y, r)
    branch = (f"M{LW + 40},-10 Q{LW - 100},60 {LW - 180},40 Q{LW - 260},30 {LW - 340},90 "
              f"M{LW - 100},60 Q{LW - 120},130 {LW - 200},170")
    s.line(branch, 22, INK)
    s.line(branch, 14, mix(VERMILION, INK, 0.55))
    for x, y, r in ((LW - 320, 90, 16), (LW - 260, 50, 14), (LW - 180, 40, 17), (LW - 120, 20, 15),
                    (LW - 200, 170, 16), (LW - 150, 120, 14), (LW - 60, 50, 16), (LW - 360, 120, 12)):
        blossom(s, x, y, r)
    for x, y, rot in ((1400, 200, 20), (1180, 330, -30), (980, 160, 50), (1520, 470, 10), (860, 400, -10),
                      (1300, 520, 40), (700, 260, 70), (1880, 320, -40), (400, 640, 15), (1650, 700, -25)):
        with s.at(OX + x, y, rot=rot):
            s.solid(ellipse(0, 0, 9, 5), SAKURA, rim=0, line=2.5)
    return s


LAYERS = [layer_sky, layer_mountains, layer_shrine, layer_front]


def build(out: str) -> dict:
    os.makedirs(f"{out}/sprites/title", exist_ok=True)
    background().save(f"{out}/sprites/title/background.svg")
    logo().save(f"{out}/sprites/title/logo.svg")
    entries = {"title.background": {"type": "texture", "path": "sprites/title/background.svg"},
               "title.logo": {"type": "texture", "path": "sprites/title/logo.svg"}}
    for i, fn in enumerate(LAYERS):
        rel = f"sprites/title/layer_{i}.svg"
        fn().save(f"{out}/{rel}")
        entries[f"title.layer.{i}"] = {"type": "texture", "path": rel}
    return entries
