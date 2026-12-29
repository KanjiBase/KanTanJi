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

from ink import (BAMBOO, FROST, GOLD, INDIGO, INK, PAPER, SAKURA, VERMILION, WASHI, Svg, circle,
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


def build(out: str) -> dict:
    os.makedirs(f"{out}/sprites/title", exist_ok=True)
    background().save(f"{out}/sprites/title/background.svg")
    logo().save(f"{out}/sprites/title/logo.svg")
    return {"title.background": {"type": "texture", "path": "sprites/title/background.svg"},
            "title.logo": {"type": "texture", "path": "sprites/title/logo.svg"}}
