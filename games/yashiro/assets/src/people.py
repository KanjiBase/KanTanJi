"""The shrine's people: one chibi figure, dressed per tower.

Local coordinates: feet at (0, 0), up is negative, about 112 px tall at scale 1.
"""

from __future__ import annotations

from ink import (BAMBOO, BRONZE, DETAIL, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SKIN,
                 SLATE, VERMILION, WASHI, WOOD, Svg, circle, ellipse, light, mix, path, poly, rect)

OUTFITS = {
    "archer": {"lower": INDIGO, "upper": light(INDIGO), "obi": VERMILION, "hair": "topknot"},
    "onmyoji": {"lower": INDIGO, "upper": PAPER, "obi": GOLD, "hair": "eboshi"},
    "monk": {"lower": SLATE, "upper": OCHRE, "obi": VERMILION, "hair": "bald"},
    "miko": {"lower": VERMILION, "upper": PAPER, "obi": VERMILION, "hair": "long"},
    "yukionna": {"lower": light(FROST), "upper": PAPER, "obi": FROST, "hair": "long"},
}


def figure(s: Svg, outfit: str, arms: str = "down") -> None:
    o = OUTFITS[outfit]
    hair = o["hair"]
    if hair == "long":
        s.solid(path("M-15,-80 Q-22,-50 -16,-34 L16,-34 Q22,-50 15,-80 Z"), INK, rim=3)
    # hakama / lower robe
    s.solid(path("M-21,0 L-15,-40 L15,-40 L21,0 Q0,5 -21,0 Z"), o["lower"], rim=5)
    s.line("M0,-36 L0,-2", DETAIL, mix(o["lower"], INK, 0.5))
    # sleeves first, so the torso sits on them
    if arms == "down":
        s.solid(path("M-12,-60 Q-30,-52 -30,-34 L-18,-32 L-10,-44 Z"), o["upper"], rim=4)
        s.solid(path("M12,-60 Q30,-52 30,-34 L18,-32 L10,-44 Z"), o["upper"], rim=4)
    elif arms == "forward":
        s.solid(path("M-12,-60 Q-30,-56 -34,-44 L-22,-38 L-10,-46 Z"), o["upper"], rim=4)
        s.solid(path("M12,-60 Q32,-58 38,-50 L32,-40 L10,-46 Z"), o["upper"], rim=4)
    elif arms == "up":
        s.solid(path("M-12,-60 Q-30,-52 -30,-34 L-18,-32 L-10,-44 Z"), o["upper"], rim=4)
        s.solid(path("M12,-58 Q30,-70 30,-88 L20,-90 L10,-66 Z"), o["upper"], rim=4)
    s.solid(path("M-15,-40 L-13,-60 Q0,-66 13,-60 L15,-40 Z"), o["upper"], rim=4)
    s.line("M-7,-62 L0,-50 L7,-62", DETAIL)
    s.solid(rect(-15, -44, 30, 6, 1), o["obi"], rim=0)
    # hands
    hands = {"down": [(-25, -31), (25, -31)], "forward": [(-28, -38), (37, -44)],
             "up": [(-25, -31), (25, -90)]}[arms]
    for hx, hy in hands:
        s.solid(circle(hx, hy, 4.5), SKIN, rim=0, line=3)
    head(s, hair)


def head(s: Svg, hair: str) -> None:
    s.solid(circle(0, -76, 17), SKIN, rim=4)
    if hair in ("topknot", "eboshi"):
        s.solid(path("M-17,-78 Q-16,-95 0,-95 Q16,-95 17,-78 Q8,-86 0,-85 Q-8,-86 -17,-78 Z"), INK, rim=0, line=3)
    if hair == "topknot":
        s.solid(ellipse(0, -97, 7, 5), INK, rim=0, line=3)
        s.solid(path("M-17,-82 Q0,-88 17,-82 L17,-77 Q0,-83 -17,-77 Z"), VERMILION, rim=0, line=2.5)
        s.solid(path("M-16,-80 Q-24,-76 -28,-68 L-24,-66 Q-21,-74 -15,-77 Z"), VERMILION, rim=0, line=2.5)
    elif hair == "eboshi":
        s.solid(path("M-11,-88 Q-14,-112 2,-118 Q14,-106 11,-88 Q0,-92 -11,-88 Z"), SLATE, rim=3)
        s.line("M-12,-90 L12,-90", 2.5, GOLD)
    elif hair == "long":
        s.solid(path("M-17,-74 Q-19,-96 0,-96 Q19,-96 17,-74 Q12,-84 4,-86 Q-2,-80 -9,-84 Q-14,-80 -17,-74 Z"),
                INK, rim=0, line=3)
        s.solid(path("M10,-94 L20,-100 L20,-88 Z"), PAPER, rim=0, line=2)
    elif hair == "bald":
        s.line("M-9,-89 Q-3,-92 2,-91", 2, light(SKIN))
    # face: two eyes and rosy cheeks, the same on every figure
    s.flat(ellipse(-6, -73, 2.3, 2.8), INK)
    s.flat(ellipse(6, -73, 2.3, 2.8), INK)
    s.flat(ellipse(-10, -67, 3.5, 2), SAKURA, opacity=0.8)
    s.flat(ellipse(10, -67, 3.5, 2), SAKURA, opacity=0.8)


# -- held things (in the figure's local space) ------------------------------------------
def bow(s: Svg, x: float, top: float, bottom: float, bend: float = 18, tip: str = WOOD) -> None:
    mid = (top + bottom) / 2
    d = f"M{x},{top} Q{x - bend * 2},{mid} {x},{bottom}"
    s.line(d, 9, INK)
    s.line(d, 4.5, tip)
    s.line(f"M{x},{top} L{x},{bottom}", 1.6, INK)
    s.line(f"M{x - bend * 0.9},{mid - 6} L{x - bend * 0.9},{mid + 6}", 6, INK)
    s.line(f"M{x - bend * 0.9},{mid - 5} L{x - bend * 0.9},{mid + 5}", 3, VERMILION)


def arrow(s: Svg, x0: float, y0: float, x1: float, y1: float, fletch: str = VERMILION) -> None:
    s.line(f"M{x0},{y0} L{x1},{y1}", 6, INK)
    s.line(f"M{x0},{y0} L{x1},{y1}", 2.5, WASHI)
    import math
    a = math.atan2(y1 - y0, x1 - x0)
    c, sn = math.cos(a), math.sin(a)
    hx, hy = x1 + c * 7, y1 + sn * 7
    s.solid(poly([(hx, hy), (x1 - sn * 4, y1 + c * 4), (x1 + sn * 4, y1 - c * 4)]), SLATE, rim=0, line=2.5)
    fx, fy = x0 + c * 8, y0 + sn * 8
    s.solid(poly([(x0, y0), (fx, fy), (fx - sn * 6 - c * 3, fy + c * 6 - sn * 3),
                  (x0 - sn * 6, y0 + c * 6)]), fletch, rim=0, line=2.5)


def ofuda(s: Svg, x: float, y: float, w: float = 12, h: float = 30, rot: float = 0) -> None:
    with s.at(x, y, rot=rot):
        s.solid(rect(-w / 2, -h / 2, w, h, 1.5), PAPER, rim=2, line=3)
        s.flat(circle(0, -h / 2 + w * 0.55, w * 0.28), VERMILION)
        s.line(f"M0,{-h / 2 + w * 1.1} L0,{h / 2 - 4}", 2.2, INK)
        s.line(f"M{-w * 0.25},{-h * 0.02} L{w * 0.25},{h * 0.06}", 1.8, INK)


def staff(s: Svg, x: float, top: float, bottom: float) -> None:
    s.line(f"M{x},{top + 10} L{x},{bottom}", 8, INK)
    s.line(f"M{x},{top + 10} L{x},{bottom}", 4, WOOD)
    s.line(f"M{x - 9},{top + 16} Q{x - 13},{top + 2} {x},{top} Q{x + 13},{top + 2} {x + 9},{top + 16}", 7, INK)
    s.line(f"M{x - 9},{top + 16} Q{x - 13},{top + 2} {x},{top} Q{x + 13},{top + 2} {x + 9},{top + 16}", 3.5, GOLD)
    for dx in (-10, 10):
        s.solid(circle(x + dx, top + 18, 3), GOLD, rim=0, line=2)


def shide(s: Svg, x: float, y: float, h: float = 26, w: float = 9) -> None:
    """The zigzag paper streamer of a shrine (on ropes and wands): a folded strip, filled."""
    sgn = 1 if w >= 0 else -1
    w = abs(w)
    st = h / 3
    pts_ = [(0, 0), (w, 0), (w, st), (w * 0.35, st + st * 0.35), (w * 1.1, st * 2),
            (w * 0.45, st * 2 + st * 0.4), (w * 0.9, h), (-w * 0.2, h), (-w * 0.55, st * 2 + st * 0.3),
            (w * 0.1, st * 2 - st * 0.1), (-w * 0.45, st + st * 0.2), (0, st * 0.9)]
    s.solid(poly([(x + px * sgn, y + py) for px, py in pts_]), PAPER, rim=1.5, line=2.5)


def gohei(s: Svg, x: float, top: float, bottom: float, big: bool = False) -> None:
    s.line(f"M{x},{top} L{x},{bottom}", 7, INK)
    s.line(f"M{x},{top} L{x},{bottom}", 3.5, WOOD)
    n = 4 if big else 2
    for i in range(n):
        side = -1 if i % 2 == 0 else 1
        off = (i // 2) * 7
        shide(s, x + side * (3 + off), top + 2 + off * 0.6, h=30 if big else 22, w=8 * side)


def suzu(s: Svg, x: float, top: float, bottom: float) -> None:
    ribbons = [VERMILION, BAMBOO, GOLD, PAPER, INDIGO]
    for i, c in enumerate(ribbons):
        dx = (i - 2) * 5
        d = f"M{x},{bottom - 4} Q{x + dx * 2},{bottom + 14} {x + dx * 3 + 4},{bottom + 30}"
        s.line(d, 5.5, INK)
        s.line(d, 3, c)
    s.line(f"M{x},{top + 14} L{x},{bottom}", 7, INK)
    s.line(f"M{x},{top + 14} L{x},{bottom}", 3.5, WOOD)
    for i, (bx, by) in enumerate([(0, 0), (-8, 8), (8, 8), (-5, 17), (5, 17), (0, 25)]):
        s.solid(circle(x + bx, top + by, 5.5), GOLD, rim=1.6, line=2.5)
        s.flat(circle(x + bx, top + by + 2, 1.4), INK)


def bell(s: Svg, cx: float, top: float, w: float, h: float) -> None:
    """A temple bell (bonshō): bronze, banded, studded."""
    hw = w / 2
    s.solid(rect(cx - 6, top - 10, 12, 12, 3), BRONZE, rim=2, line=3.5)
    d = (f"M{cx - hw * 0.8},{top} Q{cx},{top - h * 0.12} {cx + hw * 0.8},{top} "
         f"L{cx + hw * 0.9},{top + h * 0.85} Q{cx + hw * 1.05},{top + h} {cx + hw},{top + h} "
         f"L{cx - hw},{top + h} Q{cx - hw * 1.05},{top + h} {cx - hw * 0.9},{top + h * 0.85} Z")
    s.solid(path(d), BRONZE, rim=w * 0.12, lit=light(GOLD))
    for fy in (0.32, 0.72):
        y = top + h * fy
        s.line(f"M{cx - hw * 0.86},{y} L{cx + hw * 0.86},{y}", DETAIL)
    for i in range(3):
        for j in range(3):
            s.flat(circle(cx - hw * 0.45 + i * hw * 0.3, top + h * 0.08 + j * h * 0.075, 2.2), mix(BRONZE, INK, 0.4))
    s.solid(circle(cx - hw * 0.35, top + h * 0.55, h * 0.07), mix(BRONZE, INK, 0.3), rim=0, line=2.5)
