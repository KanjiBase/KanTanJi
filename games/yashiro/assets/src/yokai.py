"""Yokai walk cycles, a hurt frame and a death sprite. Every yokai faces right; scenes flip it
for leftward paths.

Small yokai: canvas 128x128, feet at (64, 118). Bosses (oni, tsuchigumo): 224x224, feet at
(112, 212), drawn at 1.35x with the same on-screen line weight. The hurt and death sprites share
the walk's canvas and anchor, so a scene swaps the texture in place.
"""

from __future__ import annotations

import math

from ink import (BAMBOO, BRONZE, DETAIL, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SKIN,
                 SLATE, STONE, STRAW, VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix,
                 path, poly, rect, shade)

FRAMES = 6
SMALL = (128, 128, 64, 118)
BIG = (224, 224, 112, 212, 1.35)
# the nurikabe: a wall, bigger than a small yokai but not a boss
LARGE = (160, 160, 80, 150, 1.0)
# the rokurokubi strike: the walk's feet at the lower left, room for the neck up and to the right
STRIKE_CANVAS = (256, 256, 64, 246, 1.0)


class YokaiSvg(Svg):
    """A yokai sprite in one pose: "walk", "hurt" (eyes squeezed shut) or "death" (eyes closed)."""

    def __init__(self, w: int, h: int, pose: str = "walk"):
        super().__init__(w, h)
        self.pose = pose


def _shut(s: Svg, x: float, y: float, r: float, color: str) -> bool:
    """Draw a shut eye for the hurt or death pose; False when the eye is open."""
    pose = getattr(s, "pose", "walk")
    if pose == "hurt":
        s.line(f"M{x - r},{y - r * 0.7} L{x + r * 0.6},{y} L{x - r},{y + r * 0.7}", 2.6, color)
    elif pose == "death":
        s.line(f"M{x - r},{y - r * 0.2} Q{x},{y + r * 0.9} {x + r},{y - r * 0.2}", 2.6, color)
    else:
        return False
    return True


def _dot_eye(s: Svg, x: float, y: float, rx: float, ry: float, color: str = INK) -> None:
    if not _shut(s, x, y, max(rx, ry) * 1.2, color):
        s.flat(ellipse(x, y, rx, ry), color)


def _eye(s: Svg, x: float, y: float, r: float = 5.5, look: float = 1.5, iris: str = INK) -> None:
    if _shut(s, x, y, r * 0.9, INK):
        return
    s.solid(ellipse(x, y, r, r * 1.1), PAPER, rim=0, line=2.5)
    s.flat(circle(x + look, y + 0.5, r * 0.55), iris)
    s.flat(circle(x + look + r * 0.2, y - r * 0.25, r * 0.18), PAPER)


def _limb(s: Svg, d: str, color: str, w: float = 9) -> None:
    s.line(d, w + 5, INK)
    s.line(d, w, color)


# -- the small yokai ----------------------------------------------------------------------
def kappa(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 30, 7)
    green = BAMBOO
    for side, ph in ((-1, sw), (1, -sw)):
        lift = max(0.0, ph) * 6
        x = side * 9 + ph * 7
        _limb(s, f"M{side * 8},-14 L{x},{-4 - lift}", mix(green, INK, 0.15), 8)
        s.solid(path(f"M{x - 7},{-lift} Q{x},{-8 - lift} {x + 9},{-lift} L{x + 6},{2 - lift} L{x + 2},{-1 - lift} L{x - 2},{2 - lift} Z"),
                mix(green, GOLD, 0.25), rim=1.5, line=3)
    bob = -abs(sw) * 3
    with s.at(0, bob, rot=sw * 4):
        shell = mix(green, INK, 0.45)
        s.solid(ellipse(-12, -38, 24, 28), shell, rim=4, lit=light(shell))
        s.line("M-30,-48 L-20,-40 L-28,-28 M-20,-40 L-6,-44", 2.5, deep(shell))
        s.solid(path("M-16,-10 Q-24,-42 -4,-56 Q16,-62 22,-40 Q26,-16 14,-8 Q0,-2 -16,-10 Z"), green, rim=5,
                lit=light(green))
        belly = mix(GOLD, WASHI, 0.5)
        s.solid(ellipse(8, -30, 11, 17), belly, rim=2.5, line=3)
        for y in (-38, -30, -22):
            s.line(f"M1,{y} Q8,{y + 2} 15,{y}", 2, mix(belly, INK, 0.35))
        arm = sw * 10
        _limb(s, f"M14,-42 Q24,{-36 + arm * 0.3} {26 + arm * 0.2},{-26 + arm * 0.5}", green, 7)
        s.solid(circle(26 + arm * 0.2, -25 + arm * 0.5, 4.5), mix(green, GOLD, 0.25), rim=0, line=2.5)
        s.solid(circle(6, -70, 22), green, rim=5, lit=light(green))
        spikes = []
        for i in range(13):
            a = math.radians(190 + i * 13.3)
            r = 20 if i % 2 == 0 else 13
            spikes.append((6 + math.cos(a) * r * 1.1, -82 + math.sin(a) * r * 0.55))
        s.solid(poly(spikes), INK, rim=0, line=2)
        s.solid(ellipse(5, -88, 13, 4.5), PAPER, rim=1.5, line=3)
        _eye(s, 2, -70, 5.5)
        _eye(s, 17, -70, 5)
        s.solid(path("M20,-63 Q31,-62 30,-57 Q24,-54 18,-58 Z"), GOLD, rim=1.2, line=2.5)
        s.flat(ellipse(-6, -62, 4, 2.4), SAKURA, opacity=0.75)


def tengu(s: Svg, t: float) -> None:
    with s.at(8, 0, 0.95):
        _tengu(s, t)


def _tengu(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    hop = -abs(math.sin(p)) * 9
    s.shadow(0, 0, 26, 6, 0.22 - abs(sw) * 0.05)
    flap = math.sin(p * 2) * 12
    with s.at(0, hop):
        # wings behind
        for dx, rot, col in ((-4, -20 + flap, SLATE), (2, -8 + flap * 0.6, mix(SLATE, INDIGO, 0.3))):
            with s.at(dx, -62, rot=rot):
                s.solid(path("M0,0 Q-26,-30 -50,-24 L-42,-16 L-52,-10 L-42,-4 L-50,4 L-38,6 L-42,14 Q-20,10 0,4 Z"),
                        col, rim=3, lit=light(col))
                s.line("M-6,-2 L-38,-14 M-6,2 L-36,0 M-6,4 L-32,10", 2, light(col), 0.7)
        # legs on tall one-tooth geta
        for side, ph in ((-1, sw), (1, -sw)):
            x = side * 6 + ph * 8
            _limb(s, f"M{side * 5},-30 L{x},-8", mix(VERMILION, SKIN, 0.3), 6)
            s.solid(rect(x - 9, -9, 18, 5, 1.5), WOOD, rim=0, line=3)
            s.solid(rect(x - 2, -4, 4, 6, 0.5), WOOD, rim=0, line=2.5)
        s.solid(path("M-16,-28 L-12,-58 L14,-58 L18,-28 Q0,-24 -16,-28 Z"), PAPER, rim=4, lit=WASHI)
        s.solid(path("M-16,-30 L-14,-40 L16,-40 L18,-30 Q0,-27 -16,-30 Z"), SLATE, rim=2)
        for y in (-52, -44):
            s.solid(circle(10, y, 4.2), VERMILION, rim=0, line=2.5)
        # arm with the feather fan
        fan = sw * 8
        with s.at(16, -52, rot=-30 + fan):
            _limb(s, "M0,0 L16,8", PAPER, 7)
            s.solid(path("M16,8 Q22,-14 36,-22 Q44,-8 30,14 Q22,14 16,8 Z"), BAMBOO, rim=2.5, lit=light(BAMBOO))
            s.line("M17,8 L32,-16 M18,9 L37,-6 M20,10 L36,6", 1.8, deep(BAMBOO))
        # head: red face, long nose, white brows and hair
        s.solid(path("M-18,-74 Q-28,-60 -18,-50 Q-10,-58 -14,-70 Z"), PAPER, rim=2, line=3)
        s.solid(circle(2, -74, 17), VERMILION, rim=4, lit=light(VERMILION))
        s.solid(path("M14,-78 Q30,-80 44,-86 Q46,-82 42,-79 Q30,-73 15,-70 Z"), VERMILION, rim=2.5, lit=light(VERMILION))
        s.solid(path("M-8,-64 Q2,-56 14,-64 Q12,-50 2,-46 Q-8,-50 -8,-64 Z"), PAPER, rim=1.5, line=3)
        s.solid(path("M-4,-84 Q4,-90 14,-84 L12,-80 Q4,-84 -2,-80 Z"), PAPER, rim=0, line=2.5)
        _dot_eye(s, 6, -77, 2.4, 2.8)
        _dot_eye(s, 13, -78, 1.8, 2.4)
        s.solid(poly([(-6, -90), (6, -98), (14, -92), (10, -86), (-2, -86)]), INK, rim=0, line=2.5)


def kitsune(s: Svg, t: float) -> None:
    with s.at(18, 0, 0.84):
        _kitsune(s, t)


def _kitsune(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 34, 6)
    fur = PAPER
    sock = mix(WASHI, INK, 0.25)
    bob = -abs(math.cos(p)) * 2.5
    # far legs first (darker), near legs after the body
    legs = [(-20, 1, sw), (16, 1, -sw), (-14, -1, -sw), (22, -1, sw)]
    for hx, depth, ph in legs[2:]:
        _limb(s, f"M{hx},-30 L{hx + ph * 9},-14 L{hx + ph * 12 + 2},{-max(0, ph) * 4}", shade(fur), 6)
    with s.at(0, bob):
        # three tails, swaying
        for i, (rot, col) in enumerate(((-30, light(GOLD)), (-6, PAPER), (18, light(FROST)))):
            with s.at(-26, -38, rot=rot + sw * 6 - 20):
                d = ("M2,2 Q-10,4 -20,-6 Q-30,-6 -32,-16 Q-42,-22 -38,-32 Q-44,-44 -32,-50 "
                     "Q-28,-40 -20,-38 Q-14,-30 -6,-26 Q2,-18 8,-8 Z")
                s.solid(path(d), fur, rim=3, lit=WASHI)
                s.solid(path("M-38,-32 Q-44,-44 -32,-50 Q-28,-40 -20,-38 Q-26,-30 -38,-32 Z"), col, rim=0, line=2.5)
                s.line("M-6,-10 Q-16,-16 -22,-26", 2, mix(fur, INK, 0.2), 0.6)
        s.solid(ellipse(-2, -36, 28, 13), fur, rim=4, lit=WASHI)
        s.line("M-20,-30 Q-4,-26 12,-30", 2, mix(fur, INK, 0.25), 0.6)
        # the red bib of a shrine fox
        s.solid(path("M14,-44 Q24,-30 34,-44 L30,-48 Q24,-40 18,-48 Z"), VERMILION, rim=1.5, line=2.5)
        # head
        with s.at(26, -54, rot=sw * 3):
            s.solid(poly([(-6, -10), (-2, -30), (6, -12)]), fur, rim=1.5, line=3)
            s.solid(poly([(4, -12), (12, -30), (14, -10)]), fur, rim=1.5, line=3)
            s.flat(poly([(-2, -12), (-1, -24), (3, -13)]), VERMILION)
            s.flat(poly([(7, -12), (11, -24), (12, -12)]), VERMILION)
            s.solid(path("M-10,-6 Q-8,-16 4,-16 Q14,-14 18,-6 L30,0 Q28,6 18,6 Q2,10 -8,4 Q-12,0 -10,-6 Z"),
                    fur, rim=3, lit=WASHI)
            s.flat(circle(30, 0, 2.6), INK)
            if not _shut(s, 10, -8, 4, INK):
                s.line("M6,-8 Q10,-11 14,-8", 2.6, INK)
            s.line("M5,-9 Q2,-12 0,-8", 2, VERMILION)
            s.line("M14,-7 L18,-10", 2, VERMILION)
    for hx, depth, ph in legs[:2]:
        _limb(s, f"M{hx},-30 L{hx + ph * 9},-14 L{hx + ph * 12 + 2},{-max(0, ph) * 4}", fur, 7)
        s.flat(circle(hx + ph * 12 + 2, -max(0, ph) * 4, 4), sock)
    # a wisp of foxfire by the tails
    s.glow(-44 + sw * 3, -78, 12, FROST, 0.8)
    s.solid(path(f"M{-44 + sw * 3},-72 Q-50,-78 {-45 + sw * 4},-88 Q-38,-80 {-44 + sw * 3},-72 Z"), light(FROST), rim=0,
            line=2, ink=INDIGO)


def hitodama(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    fy = -40 + math.sin(p) * 4
    s.shadow(0, 0, 14, 4, 0.12)
    s.glow(0, fy - 10, 40, FROST, 0.55)
    with s.at(0, fy):
        tail = (f"M-14,-4 Q-20,-30 {-30 + sw * 6},-44 Q{-14 + sw * 3},-40 -6,-26 "
                f"Q4,-40 {-4 + sw * 5},-58 Q16,-40 16,-14 Q18,8 0,10 Q-18,8 -14,-4 Z")
        s.solid(path(tail), FROST, rim=4, lit=PAPER, ink=INDIGO)
        s.solid(path("M-8,-4 Q-6,-20 2,-28 Q8,-16 8,-4 Q6,6 0,6 Q-8,6 -8,-4 Z"), PAPER, rim=0, line=0)
        _dot_eye(s, -2, -6, 2.2, 3, INDIGO)
        _dot_eye(s, 6, -6, 2.2, 3, INDIGO)
        s.line("M0,1 Q2,3 4,1", 1.8, INDIGO)


def nopperabo(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 26, 6)
    bob = -abs(sw) * 1.5
    robe = INDIGO
    with s.at(0, bob):
        for side, ph in ((-1, sw), (1, -sw)):
            x = side * 7 + ph * 4
            s.solid(rect(x - 7, -6, 14, 5, 1.5), WOOD, rim=0, line=3)
        hem = sw * 3
        s.solid(path(f"M-22,{-4} Q-24,-36 -14,-62 Q0,-68 14,-62 Q24,-36 {22 + hem},-4 Q0,2 -22,-4 Z"), robe, rim=5,
                lit=light(robe))
        s.line(f"M-2,-60 L{4 + hem * 0.5},-4", 2.5, light(robe))
        s.solid(rect(-18, -36, 36, 7, 1.5), OCHRE, rim=0, line=3)
        # hands hidden in joined sleeves
        s.solid(path("M-20,-52 Q-6,-44 18,-50 Q22,-40 16,-34 Q-4,-30 -20,-36 Z"), light(robe), rim=3)
        # paper lantern on a short pole, swinging
        sway = sw * 8
        s.line(f"M16,-44 L34,-60", 6, INK)
        s.line(f"M16,-44 L34,-60", 3, WOOD)
        with s.at(34, -60, rot=sway):
            s.line("M0,0 L0,8", 2.5, INK)
            s.glow(0, 22, 22, GOLD, 0.6)
            s.solid(ellipse(0, 22, 10, 14), mix(GOLD, WASHI, 0.55), rim=2.5, line=3)
            for y in (14, 22, 30):
                s.line(f"M-9,{y} Q0,{y + 2} 9,{y}", 1.5, mix(GOLD, INK, 0.4), 0.7)
            s.solid(rect(-5, 6, 10, 3, 1), INK, rim=0, line=0)
            s.solid(rect(-5, 35, 10, 3, 1), INK, rim=0, line=0)
        # the blank egg face: no features, only a soft shine
        s.solid(ellipse(2, -82, 16, 20), SKIN, rim=4, lit=PAPER)
        s.flat(ellipse(-4, -90, 4, 6), PAPER, opacity=0.8)
        s.solid(path("M-14,-90 Q-12,-104 2,-104 Q16,-104 18,-90 Q10,-98 2,-98 Q-6,-98 -14,-90 Z"), INK, rim=0, line=2.5)
        s.solid(path("M-2,-104 Q2,-114 12,-110 L10,-104 Z"), INK, rim=0, line=2.5)


def kamaitachi(s: Svg, t: float) -> None:
    with s.at(-2, 0, 0.92):
        _kamaitachi(s, t)


def _sickle(s: Svg, x: float, y: float, rot: float, fur: str) -> None:
    """A foreleg that ends in a sickle blade instead of a paw (the wind weasel's own blade)."""
    with s.at(x, y, rot=rot):
        _limb(s, "M0,0 Q8,2 12,7", fur, 7)
        with s.at(12, 7, rot=-rot * 0.4 - 4):
            s.solid(path("M-2,-5 Q18,-20 37,-7 Q42,0 38,9 Q29,-2 14,-1 Q6,0 0,5 Z"), light(FROST),
                    rim=2.5, lit=PAPER)
            s.line("M5,-6 Q18,-14 33,-6", 1.6, PAPER, 0.9)


def _kamaitachi(s: Svg, t: float) -> None:
    """A weasel in a bounding run: long low body, round ear, bushy tail, sickles for forelegs."""
    p = t * math.tau
    sw = math.sin(p)
    cw = math.cos(p)
    s.shadow(0, 0, 40, 6)
    fur = mix(OCHRE, WASHI, 0.3)
    tip = mix(WOOD, INK, 0.2)
    for i, (y, ln) in enumerate(((-30, 40), (-60, 30), (-12, 26))):
        off = ((t * 3 + i * 0.33) % 1) * 30
        s.line(f"M{-54 - off},{y} q12,-8 24,0 q10,6 {ln - 24},-2", 3, FROST, 0.8)
    bob = -abs(sw) * 4
    arch = cw * 4
    with s.at(0, bob):
        with s.at(-30, -34, rot=sw * 10):
            s.solid(path("M6,4 Q-16,10 -30,-6 Q-42,-24 -32,-52 Q-20,-46 -16,-34 Q-8,-20 8,-12 Z"), fur, rim=3,
                    lit=light(fur))
            s.solid(path("M-32,-52 Q-42,-24 -30,-6 Q-34,-26 -24,-40 Z"), tip, rim=0, line=2.5)
        _limb(s, f"M-20,-28 L{-24 + sw * 8},-14 L{-20 + sw * 12},-1", shade(fur), 6)
        _sickle(s, 22, -40, -12 - sw * 14, shade(fur))
        body = (f"M-36,-34 Q-38,{-50 - arch} -14,{-52 - arch} Q12,-54 26,-44 Q32,-30 14,-24 "
                f"Q-10,-19 -28,-23 Q-38,-26 -36,-34 Z")
        s.solid(path(body), fur, rim=4, lit=light(fur))
        s.solid(path("M-26,-24 Q-4,-19 16,-25 Q4,-30 -22,-28 Z"), PAPER, rim=0, line=2)
        _limb(s, f"M-28,-28 L{-32 - sw * 8},-14 L{-28 - sw * 12},-1", fur, 7)
        with s.at(30, -54, rot=-sw * 3):
            s.solid(circle(-4, -13, 6.5), fur, rim=0, line=3)
            s.flat(circle(-4, -13, 2.8), SAKURA)
            s.solid(path("M-12,-2 Q-12,-15 0,-15 Q12,-15 18,-7 L32,0 Q30,7 18,7 Q2,10 -8,6 Q-14,4 -12,-2 Z"),
                    fur, rim=3, lit=light(fur))
            s.solid(path("M4,3 Q18,7 30,2 Q24,9 10,9 Z"), PAPER, rim=0, line=2)
            s.flat(circle(32, 0, 2.6), INK)
            _eye(s, 9, -6, 3.8, 1.2)
            if getattr(s, "pose", "walk") == "walk":
                s.line("M3,-12 L14,-9", 2.6, INK)
            s.line("M-2,-2 L6,1", 2, VERMILION)
        _sickle(s, 10, -30, 40 + sw * 14, fur)


# -- bosses -------------------------------------------------------------------------------
def oni(s: Svg, t: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 40, 9)
    skin = VERMILION
    stomp = -abs(sw) * 4
    for side, ph in ((-1, sw), (1, -sw)):
        lift = max(0.0, ph) * 7
        x = side * 12 + ph * 6
        s.solid(path(f"M{side * 14 - 8},-34 L{x - 8},{-6 - lift} L{x + 9},{-6 - lift} L{side * 14 + 8},-34 Z"),
                skin, rim=3, lit=light(skin))
        s.solid(path(f"M{x - 10},{-lift} Q{x - 10},{-9 - lift} {x},{-9 - lift} Q{x + 12},{-9 - lift} {x + 13},{-lift} Z"),
                skin, rim=2, line=4)
    with s.at(0, stomp):
        # tiger-skin loincloth
        s.solid(path("M-24,-30 L-22,-46 L24,-46 L26,-30 L14,-24 L2,-30 L-10,-24 Z"), GOLD, rim=3, lit=light(GOLD))
        for x in (-14, -2, 10, 20):
            s.line(f"M{x},-44 q-3,6 1,12", 3, INK)
        s.solid(path("M-26,-44 Q-34,-78 -14,-92 L16,-92 Q36,-78 28,-44 Q0,-38 -26,-44 Z"), skin, rim=6, lit=light(skin))
        s.line("M-10,-80 Q-4,-74 2,-80 M4,-80 Q10,-74 16,-80 M2,-70 L2,-50", 2.5, deep(skin))
        # club over the right shoulder
        club = sw * 4
        with s.at(20, -84, rot=-50 + club):
            s.solid(path("M-4,-6 L52,-11 L54,11 L-4,6 Z"), SLATE, rim=3, lit=light(SLATE))
            for i in range(4):
                for j in (-5, 5):
                    s.solid(circle(14 + i * 11, j, 2.5), light(SLATE), rim=0, line=2)
            s.solid(rect(-14, -4, 14, 8, 2), WOOD, rim=0, line=3)
        s.solid(path("M18,-88 Q34,-84 34,-70 L26,-64 Q22,-76 14,-78 Z"), skin, rim=2.5, lit=light(skin))
        s.solid(circle(24, -68, 6), skin, rim=1.5, line=3.5)
        s.solid(path("M-22,-86 Q-36,-74 -34,-54 L-24,-52 Q-24,-68 -14,-76 Z"), skin, rim=2.5, lit=light(skin))
        s.solid(circle(-28, -52, 6), skin, rim=1.5, line=3.5)
        # head
        s.solid(path("M-20,-104 Q-30,-120 -18,-132 Q-4,-142 10,-136 Q28,-132 26,-114 Q30,-104 22,-96 L-16,-96 Z"),
                INK, rim=0, line=3)
        s.solid(circle(2, -106, 18), skin, rim=4, lit=light(skin))
        for hx, rot in ((-10, -18), (14, 18)):
            with s.at(hx, -122, rot=rot):
                s.solid(path("M-5,2 Q-2,-14 2,-20 Q6,-12 5,2 Z"), light(GOLD), rim=1.5, line=3)
        s.line("M-12,-114 L-3,-110 M16,-114 L7,-110", 4, INK)
        _eye(s, -6, -105, 4.2, 1, GOLD)
        _eye(s, 10, -105, 4.2, 1, GOLD)
        s.solid(path("M-8,-96 Q2,-90 12,-96 Q2,-99 -8,-96 Z"), mix(VERMILION, INK, 0.45), rim=0, line=2.5)
        s.solid(poly([(-5, -96), (-3, -92), (-1, -96)]), PAPER, rim=0, line=1.6)
        s.solid(poly([(6, -96), (8, -92), (10, -96)]), PAPER, rim=0, line=1.6)


def tsuchigumo(s: Svg, t: float) -> None:
    p = t * math.tau
    s.shadow(0, 0, 50, 9)
    leg_col = mix(WOOD, INK, 0.35)
    body = mix(WOOD, OCHRE, 0.4)

    # All eight legs spring from one hip point and step in two alternating sets. The far four are
    # short and mostly hidden; the near four come out from under the abdomen and the head, so no
    # leg crosses the body and the silhouette stays a body with a fringe of arches.
    def leg(hx: float, hy: float, reach: float, ph: float, far: bool, ground: float = 0.0) -> None:
        lift = max(0.0, math.sin(ph)) * 8
        fx = hx + reach + math.cos(ph) * 5
        kx, ky = hx + reach * 0.62, hy - (16 if far else 24)
        col = shade(leg_col) if far else leg_col
        _limb(s, f"M{hx},{hy} Q{kx - reach * 0.15},{ky - 4} {kx},{ky} L{fx},{ground - lift}", col, 5 if far else 7)

    reaches = [(-56, 0.0), (-30, math.pi), (20, 0.0), (46, math.pi)]
    for r, ph in reaches:
        leg(0, -40, r * 0.7, p + ph + math.pi, True, -8)
    bob = -abs(math.sin(p * 2)) * 2
    with s.at(0, bob):
        for r, ph in reaches[:2]:
            leg(-6, -34, r, p + ph, False, -bob)
        s.solid(ellipse(-24, -50, 34, 28), body, rim=6, lit=light(body))
        s.line("M-40,-72 Q-30,-50 -40,-28 M-24,-76 Q-14,-50 -24,-24", 3, deep(body), 0.7)
        for r, ph in reaches[2:]:
            leg(10, -32, r, p + ph, False, -bob)
        s.solid(ellipse(12, -40, 20, 17), body, rim=4, lit=light(body))
        # the demon face
        s.solid(path("M14,-58 Q34,-60 38,-42 Q38,-26 24,-24 Q12,-26 12,-40 Z"), VERMILION, rim=3, lit=light(VERMILION))
        for hx in (18, 30):
            s.solid(path(f"M{hx - 3},-56 Q{hx},-68 {hx + 3},-72 Q{hx + 5},-62 {hx + 3},-56 Z"), light(GOLD), rim=0, line=2.5)
        _eye(s, 22, -44, 3.6, 1, GOLD)
        _eye(s, 32, -44, 3.2, 1, GOLD)
        s.line("M18,-50 L25,-48 M36,-50 L30,-48", 3, INK)
        s.solid(path("M20,-32 Q28,-28 36,-34 Q28,-36 20,-32 Z"), mix(VERMILION, INK, 0.45), rim=0, line=2.2)
        s.solid(poly([(23, -32), (24, -26), (26, -32)]), PAPER, rim=0, line=1.5)
        s.solid(poly([(30, -33), (31, -27), (33, -33)]), PAPER, rim=0, line=1.5)


# -- after the first play test ------------------------------------------------------------
def _onibi(s: Svg, x: float, y: float, k: float = 1.0) -> None:
    """A small ghost flame (onibi), outlined in indigo like every spirit."""
    s.glow(x, y - 4 * k, 16 * k, FROST, 0.7)
    s.solid(path(f"M{x},{y + 4 * k} Q{x - 7 * k},{y - 2 * k} {x - 1 * k},{y - 14 * k} "
                 f"Q{x + 1 * k},{y - 6 * k} {x + 4 * k},{y - 8 * k} Q{x + 8 * k},{y} {x},{y + 4 * k} Z"),
            light(FROST), rim=0, line=2, ink=INDIGO)


def yurei(s: Svg, t: float) -> None:
    """The drowned-white ghost: burial kimono, the forehead triangle, hair over one eye, limp hands
    held forward, and no feet: the robe trails off into a wisp. Outlined in indigo (a spirit)."""
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 20, 5, 0.12)
    fy = -10 + sw * 4
    robe = mix(PAPER, FROST, 0.22)
    pale = mix(SKIN, FROST, 0.45)
    _onibi(s, -34 + sw * 3, -84 + math.cos(p) * 4, 0.9)
    with s.at(0, fy):
        # hair falls down the back, behind everything
        s.solid(path("M-15,-98 Q-26,-70 -24,-40 Q-14,-46 -8,-58 Q2,-60 10,-62 Q16,-80 14,-96 Z"), INK, rim=0, line=2.5)
        tail = (f"M-14,-74 Q-24,-50 -22,-30 Q-24,-16 {-36 + sw * 6},-6 Q-22,-8 -12,-14 "
                f"Q-10,-4 {-20 + sw * 5},6 Q2,-2 10,-20 Q20,-36 16,-74 Z")
        s.solid(path(tail), robe, rim=4, lit=PAPER, ink=INDIGO)
        s.line(f"M-6,-60 Q-4,-34 {-12 + sw * 3},-12", 2, mix(robe, INDIGO, 0.3), 0.7)
        s.line("M-12,-72 L2,-54 L14,-72", 2.5, INDIGO)
        s.solid(rect(-14, -50, 30, 5, 1.5), mix(robe, INDIGO, 0.18), rim=0, line=2, ink=INDIGO)
        # both sleeves reach forward; the hands hang from the wrists
        droop = math.cos(p) * 2
        s.solid(path(f"M4,-70 Q24,-72 34,{-62 + droop} L34,{-46 + droop} Q26,{-42 + droop} 22,-50 L8,-54 Z"),
                robe, rim=3, lit=PAPER, ink=INDIGO)
        for dx in (0, 6):
            s.solid(path(f"M{31 + dx},{-58 + droop} q6,3 5,12 q-4,1 -6,-4 q-2,-4 1,-8 Z"), pale, rim=0, line=2,
                    ink=INDIGO)
        s.solid(circle(2, -84, 14), pale, rim=3, lit=PAPER, ink=INDIGO)
        # the hitaikakushi on the brow and the curtain of hair over the left eye
        s.solid(poly([(-6, -97), (8, -97), (1, -88)]), PAPER, rim=0, line=2, ink=INDIGO)
        s.solid(path("M-13,-92 Q-6,-100 4,-96 Q-2,-86 -2,-74 Q-8,-62 -14,-56 Q-16,-74 -13,-92 Z"), INK, rim=0,
                line=2)
        _eye(s, 8, -83, 4.2, 1.2, INDIGO)
        s.line("M4,-74 Q8,-72 11,-74", 1.8, INDIGO)


def rokurokubi(s: Svg, t: float, reach: float = 0.0) -> None:
    """A woman in a sakura kimono whose neck keeps going. reach 0 walks with the head bobbing on
    a short curve of neck; reach 1 is the strike, the head flung far up and forward."""
    with s.at(0, 0, 0.84):
        _rokurokubi(s, t, reach)


def _rokurokubi(s: Svg, t: float, reach: float) -> None:
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 28, 7)
    kimono = mix(VERMILION, SAKURA, 0.45)
    bob = -abs(sw) * 1.5
    for side, ph in ((-1, sw), (1, -sw)):
        x = side * 7 + ph * 4
        s.solid(rect(x - 7, -6, 14, 5, 1.5), WOOD, rim=0, line=3)
    with s.at(0, bob):
        hem = sw * 3
        # the far sleeve hangs behind; the kimono flares at the hem
        swing = sw * 3
        s.solid(path(f"M-10,-58 Q-30,-56 {-32 - swing},-34 L{-30 - swing},-14 Q{-22 - swing},-10 -18,-22 L-12,-40 Z"),
                shade(kimono), rim=3, lit=kimono)
        s.solid(path(f"M-25,-2 Q-21,-34 -13,-58 Q0,-64 13,-58 Q21,-34 {25 + hem},-2 Q0,3 -25,-2 Z"), kimono,
                rim=5, lit=light(kimono))
        for x, y in ((-10, -18), (8, -26), (-4, -40), (12, -12)):
            blossom_mark(s, x, y)
        s.solid(rect(-16, -40, 32, 9, 2), GOLD, rim=2, line=3)
        s.line("M-16,-36 L16,-36", 1.5, deep(GOLD), 0.7)
        s.line("M-6,-60 L0,-50 L6,-60", 2.5, PAPER)
        # the near arm raises a folding fan: it gives the small figure a second shape
        fan = math.sin(p) * 4
        s.solid(path(f"M6,-56 Q22,-60 28,{-70 + fan} L34,{-64 + fan} Q26,-48 10,-44 Z"), light(kimono), rim=2.5,
                lit=PAPER)
        with s.at(32, -72 + fan, rot=-20 + fan):
            s.solid(path("M0,0 L-14,-22 Q0,-30 14,-22 Z"), VERMILION, rim=2, lit=light(VERMILION), line=3)
            s.line("M0,0 L-7,-25 M0,0 L0,-27 M0,0 L7,-25", 1.4, GOLD, 0.9)
        s.solid(circle(30, -68 + fan, 3.6), SKIN, rim=0, line=2.5)
        # the neck: a curve from the collar to wherever the head is
        hx = 6 + sw * 3 + reach * 168
        hy = -96 - math.cos(p * 2) * 2 - reach * 92
        c1x, c1y = 2 - reach * 10, -78 - reach * 40
        c2x, c2y = hx - 12 - reach * 40, hy + 18 + reach * 10
        neck = f"M0,-58 C{c1x},{c1y} {c2x},{c2y} {hx},{hy + 10}"
        s.line(neck, 15, INK)
        s.line(neck, 9.5, SKIN)
        s.line(neck, 3, light(SKIN), 0.7)
        with s.at(hx, hy, rot=reach * 12 + sw * 3):
            s.solid(path("M-16,-4 Q-20,-24 -4,-30 Q14,-32 16,-14 Q20,-6 14,4 L-14,4 Z"), INK, rim=0, line=3)
            s.solid(circle(1, 0, 14), SKIN, rim=3, lit=PAPER)
            s.solid(ellipse(-2, -28, 12, 8), INK, rim=0, line=3)
            s.solid(path("M-16,-8 Q-8,-18 4,-14 Q12,-16 16,-6 Q8,-12 2,-10 Q-8,-12 -16,-8 Z"), INK, rim=0, line=2.5)
            s.line("M6,-30 L22,-38", 3.5, INK)
            s.line("M6,-30 L22,-38", 1.8, GOLD)
            s.solid(circle(23, -39, 3), VERMILION, rim=0, line=2)
            _eye(s, 0, -1, 3.6, 1.6)
            _eye(s, 10, -1, 3.2, 1.4)
            if reach > 0.8:
                s.solid(path("M2,7 Q7,14 12,7 Q7,9 2,7 Z"), mix(VERMILION, INK, 0.4), rim=0, line=2)
            else:
                s.line("M3,8 Q7,10 11,7", 2.2, VERMILION)
            s.flat(ellipse(-7, 5, 3.4, 2), SAKURA, opacity=0.8)


def blossom_mark(s: Svg, x: float, y: float) -> None:
    """A tiny five-dot blossom on cloth."""
    for i in range(5):
        a = math.radians(i * 72 - 90)
        s.flat(circle(x + math.cos(a) * 2.6, y + math.sin(a) * 2.6, 1.7), PAPER, opacity=0.85)


def karakasa(s: Svg, t: float, spread: float = 0.0, lift: float | None = None) -> None:
    """The one-eyed paper umbrella on its single leg, hopping. spread 0 is closed; 1 opens the
    canopy into a dome for the long hop over the path (the scene raises the sprite itself)."""
    p = t * math.tau
    hop = -abs(math.sin(p)) * 12 if lift is None else lift
    squash = 1.0 - max(0.0, math.cos(p * 2)) * 0.06 if lift is None else 1.0
    s.shadow(0, 0, 22 + spread * 18, 5, 0.22 + hop * 0.006)
    canopy = mix(VERMILION, OCHRE, 0.3)
    leg_len = 28 - spread * 12
    with s.at(0, hop):
        # the handle is the leg; a geta on its one foot
        knee = math.sin(p) * 4 * (1 - spread)
        _limb(s, f"M0,-30 Q{6 + knee},{-30 + leg_len * 0.5} 0,{-30 + leg_len}", WOOD, 6)
        s.solid(rect(-9, -30 + leg_len, 18, 5, 1.5), WOOD, rim=0, line=3)
        s.solid(rect(-6, -25 + leg_len, 3, 4, 0.5), WOOD, rim=0, line=2)
        s.solid(rect(3, -25 + leg_len, 3, 4, 0.5), WOOD, rim=0, line=2)
        with s.at(0, -30, 1.0, rot=math.sin(p) * 4 * (1 - spread)):
            w = 24 + spread * 34
            h = 82 - spread * 34
            # scalloped hem between the ribs
            ribs = 5 + int(spread * 3)
            hem = []
            for i in range(ribs * 2 + 1):
                u = i / (ribs * 2)
                x = -w + 2 * w * u
                hem.append((x, (2 if i % 2 else -3) - spread * 2))
            d = f"M{-w},{-3} Q{-w * 0.9},{-h * 0.62} 0,{-h} Q{w * 0.9},{-h * 0.62} {w},{-3} "
            d += " ".join(f"L{x:.1f},{y:.1f}" for x, y in reversed(hem)) + " Z"
            with s.at(0, 0, squash):
                s.solid(path(d), canopy, rim=5, lit=light(canopy))
                for i in range(1, ribs):
                    x = -w + 2 * w * i / ribs
                    s.line(f"M{x * 0.12:.1f},{-h + 6} Q{x * 0.7:.1f},{-h * 0.5:.1f} {x:.1f},-2", 2, deep(canopy), 0.6)
                s.solid(rect(-w * 0.85, -h * 0.32, w * 1.7, 6, 2), PAPER, rim=0, line=2.5)
                s.solid(path(f"M-3,{-h + 2} L0,{-h - 12} L3,{-h + 2} Z"), WOOD, rim=0, line=2.5)
                # one big eye and a long tongue
                ey = -h * 0.56
                if not _shut(s, 2, ey, 9, INK):
                    s.solid(ellipse(2, ey, 10, 11), PAPER, rim=0, line=3)
                    s.flat(circle(4, ey + 1, 5.5), INK)
                    s.flat(circle(6, ey - 2, 1.8), PAPER)
                tongue = math.sin(p * 2) * 3
                s.solid(path(f"M-4,{-h * 0.36 + 6} Q6,{-h * 0.36 + 4} 12,{-h * 0.36 + 8} "
                             f"Q18,{-h * 0.36 + 18 + tongue} 10,{-h * 0.36 + 24 + tongue} "
                             f"Q8,{-h * 0.36 + 14} 0,{-h * 0.36 + 10} Z"), mix(VERMILION, SAKURA, 0.35),
                        rim=1.5, line=2.5)
            # little arms from the sides
            for side in (-1, 1):
                wave_ = math.sin(p + side) * 6
                _limb(s, f"M{side * (w * 0.82)},-16 q{side * 10},{-4 + wave_} {side * 14},{4 + wave_}", WOOD, 4)


def nurikabe(s: Svg, t: float) -> None:
    """The wall that walks: a plastered slab under a strip of roof tiles, with a sleepy face,
    stubby arms and legs. Slow, so it sways more than it steps."""
    p = t * math.tau
    sw = math.sin(p)
    s.shadow(0, 0, 54, 9)
    plaster = mix(WASHI, STONE, 0.35)
    for side, ph in ((-1, sw), (1, -sw)):
        lift = max(0.0, ph) * 4
        x = side * 22 + ph * 4
        s.solid(path(f"M{x - 11},{-lift} L{x - 9},{-16 - lift} L{x + 9},{-16 - lift} L{x + 11},{-lift} Z"),
                shade(plaster), rim=2, line=4)
    with s.at(0, -abs(sw) * 2, rot=sw * 2):
        s.solid(path("M-50,-12 L-46,-118 L46,-118 L50,-12 Q0,-6 -50,-12 Z"), plaster, rim=7, lit=PAPER)
        # bands of plaster and a skirting of stones
        s.solid(path("M-50,-34 L50,-34 L50,-12 Q0,-6 -50,-12 Z"), mix(STONE, plaster, 0.3), rim=3)
        for x in range(-42, 50, 16):
            s.line(f"M{x},-32 L{x + 2},-14", 2, deep(STONE), 0.6)
        s.line("M-30,-108 L-24,-92 L-30,-80 M34,-60 L28,-48 L36,-40", 2.5, deep(plaster), 0.6)
        moss = mix(BAMBOO, plaster, 0.25)
        s.solid(path("M-50,-40 Q-42,-50 -30,-44 Q-24,-36 -16,-36 L-16,-34 L-50,-34 Z"), moss, rim=0, line=2.5)
        # roof tiles on the cap
        s.solid(path("M-58,-114 Q0,-128 58,-114 L52,-124 Q0,-136 -52,-124 Z"), SLATE, rim=3, lit=light(SLATE))
        for x in range(-48, 52, 12):
            s.line(f"M{x},-126 L{x + 1},-116", 2, light(SLATE), 0.6)
        s.solid(rect(-30, -136, 60, 6, 2), mix(SLATE, INK, 0.3), rim=0, line=3)
        # the face, low and broad
        if not _shut(s, -16, -74, 7, INK):
            s.solid(path("M-26,-76 Q-16,-84 -6,-76 Q-16,-72 -26,-76 Z"), PAPER, rim=0, line=2.5)
            s.flat(circle(-14, -77, 3.2), INK)
        if not _shut(s, 18, -74, 7, INK):
            s.solid(path("M8,-76 Q18,-84 28,-76 Q18,-72 8,-76 Z"), PAPER, rim=0, line=2.5)
            s.flat(circle(20, -77, 3.2), INK)
        s.line("M-28,-88 L-6,-86 M8,-86 L30,-88", 4, INK)
        s.solid(path("M-18,-58 Q2,-48 22,-58 Q2,-54 -18,-58 Z"), mix(VERMILION, INK, 0.4), rim=0, line=2.5)
        s.flat(ellipse(-30, -64, 6, 3), SAKURA, opacity=0.6)
        s.flat(ellipse(32, -64, 6, 3), SAKURA, opacity=0.6)
        for side in (-1, 1):
            push = math.sin(p + side) * 3
            _limb(s, f"M{side * 46},-60 q{side * 12},{6 + push} {side * 14},{18 + push}", plaster, 9)
            s.solid(circle(side * 60, -42 + push, 6), plaster, rim=1.5, line=3)


def _spider_legs(s: Svg, p: float, hx: float, hy: float, reaches: list[tuple[float, float]], col: str,
                 width: float, rise: float, bands: str | None = None) -> None:
    """Thin jointed legs from one hip point, stepping in two alternating sets."""
    for r, ph in reaches:
        lift = max(0.0, math.sin(p + ph)) * 6
        fx = hx + r + math.cos(p + ph) * 4
        kx, ky = hx + r * 0.55, hy - rise
        d = f"M{hx},{hy} Q{kx - r * 0.1},{ky - 4} {kx},{ky} L{fx},{-lift}"
        _limb(s, d, col, width)
        if bands:
            for u in (0.35, 0.7):
                bx = kx + (fx - kx) * u
                by = ky + (-lift - ky) * u
                s.flat(circle(bx, by, width * 0.55), bands)


def jorogumo(s: Svg, t: float) -> None:
    """The spider woman: a pale lady in a web-patterned kimono riding a banded gold-and-ink
    abdomen, eight long striped legs, threads of silk from her fingers."""
    p = t * math.tau
    s.shadow(0, 0, 54, 9)
    leg = mix(INK, INDIGO, 0.3)
    far = [(-62, math.pi), (-34, 0.0), (26, math.pi), (54, 0.0)]
    _spider_legs(s, p + math.pi, -4, -40, [(r * 0.75, ph) for r, ph in far], shade(leg), 3.5, 22)
    bob = -abs(math.sin(p * 2)) * 2
    with s.at(0, bob):
        # the abdomen, behind and below her
        abd = mix(GOLD, OCHRE, 0.25)
        s.solid(ellipse(-30, -42, 34, 26), abd, rim=6, lit=light(abd))
        for i, x in enumerate((-50, -38, -26, -14)):
            s.line(f"M{x},-64 Q{x - 6},-42 {x},-18", 5 if i % 2 == 0 else 3, INK, 0.9)
        s.solid(ellipse(-44, -40, 6, 9), VERMILION, rim=0, line=2.5)
        _spider_legs(s, p, -2, -36, far, leg, 5, 30, GOLD)
        # her kimono, sitting where the spider's head would be
        kimono = mix(INDIGO, INK, 0.2)
        s.solid(path("M-16,-30 Q-22,-58 -10,-80 Q4,-86 16,-80 Q26,-58 22,-30 Q4,-24 -16,-30 Z"), kimono, rim=5,
                lit=light(kimono))
        s.solid(path("M-6,-82 L2,-66 L10,-82 Z"), PAPER, rim=0, line=2.5)
        for d in ("M2,-80 L2,-34", "M2,-62 L-14,-48 M2,-62 L18,-50 M2,-48 L-12,-36 M2,-48 L16,-36",
                  "M-8,-56 Q2,-52 12,-56 M-10,-44 Q2,-40 14,-44"):
            s.line(d, 1.5, PAPER, 0.55)
        s.solid(rect(-14, -60, 32, 7, 2), VERMILION, rim=0, line=3)
        # arms forward, a thread of silk from each hand
        for dy, ln in ((-70, 0.0), (-62, 1.0)):
            hx = 32 + ln * 6
            _limb(s, f"M10,{dy} Q22,{dy - 4} {hx},{dy - 10}", kimono, 7)
            s.solid(circle(hx + 2, dy - 11, 4), mix(SKIN, WASHI, 0.4), rim=0, line=2.5)
            s.line(f"M{hx + 4},{dy - 12} Q{hx + 24},{dy - 30 + math.sin(p) * 6} {hx + 30},{dy + 20}", 1.4, PAPER, 0.8)
        # the head: long black hair, gold pins, red eyes
        s.solid(path("M-14,-90 Q-24,-70 -18,-52 L-6,-60 Q-8,-74 -4,-84 Z"), INK, rim=0, line=3)
        s.solid(circle(2, -94, 14), mix(SKIN, WASHI, 0.4), rim=3, lit=PAPER)
        s.solid(path("M-14,-96 Q-12,-114 4,-112 Q18,-110 16,-94 Q10,-104 2,-102 Q-6,-104 -14,-96 Z"), INK, rim=0,
                line=2.5)
        s.solid(ellipse(0, -114, 10, 6), INK, rim=0, line=2.5)
        for a in (-30, 20):
            with s.at(0, -114, rot=a):
                s.line("M0,0 L18,-4", 3, INK)
                s.line("M0,0 L18,-4", 1.6, GOLD)
                s.solid(circle(19, -4, 2.6), GOLD, rim=0, line=1.6)
        _eye(s, -2, -93, 3.4, 1.3, VERMILION)
        _eye(s, 8, -93, 3.2, 1.2, VERMILION)
        s.line("M1,-84 Q4,-82 7,-84", 2, VERMILION)
        # two small spider eyes on her brow: she is not what she seems
        s.flat(circle(0, -103, 1.5), VERMILION)
        s.flat(circle(6, -103, 1.5), VERMILION)


def kumo(s: Svg, t: float) -> None:
    """A spiderling of the jorogumo: a banded gold-and-ink abdomen like its mother's, a round
    head with two big eyes, skittering on legs that stay behind the body so it reads small."""
    with s.at(0, 0, 0.8):
        _kumo(s, t)


def _kumo(s: Svg, t: float) -> None:
    p = t * math.tau * 2
    s.shadow(0, 0, 26, 5)
    leg = mix(INK, INDIGO, 0.3)
    reaches = [(-36, 0.0), (-22, math.pi), (18, 0.0), (32, math.pi)]
    _spider_legs(s, p + math.pi, 0, -18, [(r * 0.8, ph) for r, ph in reaches], shade(leg), 4, 16)
    _spider_legs(s, p, 2, -18, reaches, leg, 5, 24)
    bob = -abs(math.sin(p)) * 2
    with s.at(0, bob):
        abd = mix(GOLD, OCHRE, 0.25)
        s.solid(ellipse(-12, -26, 20, 16), abd, rim=4, lit=light(abd))
        for x, w in ((-24, 4), (-14, 3), (-4, 3)):
            s.line(f"M{x},-40 Q{x - 4},-26 {x},-12", w, INK, 0.9)
        body = mix(INK, INDIGO, 0.35)
        s.solid(circle(14, -26, 14), body, rim=4, lit=light(body))
        _eye(s, 12, -29, 6.5, 1.8)
        _eye(s, 25, -29, 5.6, 1.6)
        s.line("M14,-15 L16,-11 M23,-15 L21,-11", 2.5, PAPER)


# -- overlays ----------------------------------------------------------------------------
def shield(cracked: bool) -> Svg:
    s = Svg(128, 128)
    cx, cy, r = 64, 64, 56
    s.glow(cx, cy, r + 6, FROST, 0.35)
    s.flat(circle(cx, cy, r), light(FROST), opacity=0.18)
    s.solid(circle(cx, cy, r), "none", rim=0, line=4, ink=FROST)
    s.line(f"M{cx - r + 4},{cy} A{r - 4},{r - 4} 0 0 1 {cx},{cy - r + 4}", 4, PAPER, 0.9)
    s.line(f"M{cx - r * 0.7},{cy - r * 0.3} A{r * 0.8},{r * 0.8} 0 0 1 {cx - r * 0.3},{cy - r * 0.7}", 3, PAPER, 0.7)
    # four paper seals hold the ward
    for a in (45, 135, 225, 315):
        x = cx + math.cos(math.radians(a)) * r
        y = cy + math.sin(math.radians(a)) * r
        with s.at(x, y, rot=a + 90):
            s.solid(rect(-5, -8, 10, 16, 1), PAPER, rim=0, line=2.5)
            s.flat(circle(0, -3, 2.4), VERMILION)
    if cracked:
        for d in ("M64,10 L58,34 L68,48 L60,70", "M58,34 L40,40", "M68,48 L92,56 L98,74", "M20,70 L36,64 L44,80"):
            s.line(d, 4, INK, 0.9)
            s.line(d, 1.6, PAPER)
    return s


def gold_glow() -> Svg:
    s = Svg(160, 160)
    s.glow(80, 80, 78, GOLD, 0.75)
    s.glow(80, 80, 44, light(GOLD), 0.5)
    return s


KINDS = {
    "kappa": (kappa, SMALL, 8),
    "tengu": (tengu, SMALL, 12),
    "kitsune": (kitsune, SMALL, 10),
    "hitodama": (hitodama, SMALL, 8),
    "nopperabo": (nopperabo, SMALL, 6),
    "kamaitachi": (kamaitachi, SMALL, 14),
    "oni": (oni, BIG, 7),
    "tsuchigumo": (tsuchigumo, BIG, 9),
    "yurei": (yurei, SMALL, 6),
    "rokurokubi": (rokurokubi, SMALL, 7),
    "karakasa": (karakasa, SMALL, 9),
    "nurikabe": (nurikabe, LARGE, 5),
    "jorogumo": (jorogumo, BIG, 8),
    "kumo": (kumo, SMALL, 14),
}


# where each kind's ground shadow sits, in its own space: (x, rx, ry, opacity)
SHADOWS = {"kappa": (0, 30, 7, 0.22), "tengu": (8, 25, 6, 0.22), "kitsune": (18, 29, 5, 0.22),
           "hitodama": (0, 14, 4, 0.12), "nopperabo": (0, 26, 6, 0.22), "kamaitachi": (-2, 37, 6, 0.22),
           "oni": (0, 40, 9, 0.22), "tsuchigumo": (0, 50, 9, 0.22), "yurei": (0, 20, 5, 0.12),
           "rokurokubi": (0, 24, 6, 0.22), "karakasa": (0, 22, 5, 0.22), "nurikabe": (0, 54, 9, 0.22),
           "jorogumo": (0, 54, 9, 0.22), "kumo": (0, 21, 4, 0.22)}
# the hurt frame recoils away from the hit; the death sprite slumps further back
LEAN = {"hurt": (-3, -12), "death": (-6, -20)}

# The shield rings' centre and radius in each kind's drawing space (feet at 0, 0, before the
# canvas scale): the middle of the body and a radius that takes in its silhouette, so the rings
# sit around the yokai rather than at a fixed height. Tails, foxfire and blades may poke out.
SHIELD = {"kappa": (0, -50, 52), "tengu": (6, -50, 50), "kitsune": (16, -40, 46), "hitodama": (0, -62, 38),
          "nopperabo": (6, -56, 56), "kamaitachi": (0, -36, 50), "oni": (2, -70, 72), "tsuchigumo": (-4, -42, 58),
          "yurei": (0, -60, 50), "rokurokubi": (2, -50, 48), "karakasa": (0, -56, 52), "nurikabe": (0, -66, 70),
          "jorogumo": (-6, -62, 66), "kumo": (4, -22, 28)}

# Extra poses some kinds have, on their own canvas: (draw(s, i), frames, fps, loop, canvas spec).
STRIKE = [0.2, 0.6, 1.0, 1.0, 0.45]
HOP = [(0.0, 4.0), (0.35, -6.0), (1.0, -10.0), (1.0, -10.0), (0.4, -2.0)]
POSES = {
    "rokurokubi": {"strike": (lambda s, i: rokurokubi(s, 0.0, STRIKE[i]), len(STRIKE), 10, False, STRIKE_CANVAS)},
    "karakasa": {"hop": (lambda s, i: karakasa(s, 0.0, HOP[i][0], HOP[i][1]), len(HOP), 10, False, SMALL)},
}


def frame(kind: str, i: int, pose: str = "walk", glows: bool = True, shadows: bool = True) -> Svg:
    """One sprite of a yokai: walk frame i, the hurt or death pose (from walk frame 0), or frame
    i of one of its POSES.

    The hurt frame keeps the ground shadow upright under the leaning body. The death sprite has
    no shadow and no glows, so the dissolve shader breaks up only the body.
    """
    fn, spec, _fps = KINDS[kind]
    extra = POSES.get(kind, {}).get(pose)
    if extra:
        spec = extra[4]
    w, h, fx, fy = spec[:4]
    k = spec[4] if len(spec) > 4 else 1.0
    s = YokaiSvg(w, h, pose)
    s.glows = glows
    s.shadows = shadows
    with s.at(fx, fy, k):
        if pose == "walk":
            fn(s, i / FRAMES)
        elif extra:
            extra[0](s, i)
        else:
            if pose == "hurt" and shadows:
                x, rx, ry, op = SHADOWS[kind]
                s.shadow(x, 0, rx, ry, op)
            s.shadows = False
            s.glows = glows and pose == "hurt"
            dx, rot = LEAN[pose]
            with s.at(dx, 0, rot=rot):
                fn(s, 0.0)
    return s


def shield_spot(kind: str) -> tuple[list[float], float]:
    """The shield centre in texture pixels (on the walk's canvas) and its radius, from SHIELD."""
    _fn, spec, _fps = KINDS[kind]
    k = spec[4] if len(spec) > 4 else 1.0
    cx, cy, r = SHIELD[kind]
    return [round(spec[2] + cx * k, 1), round(spec[3] + cy * k, 1)], round(r * k, 1)


def build(out: str) -> dict:
    entries = {}
    for kind, (_fn, spec, fps) in KINDS.items():
        anchor = [spec[2], spec[3]]
        paths = []
        for i in range(FRAMES):
            rel = f"sprites/yokai/{kind}_{i}.svg"
            frame(kind, i).save(f"{out}/{rel}")
            paths.append(rel)
        centre, radius = shield_spot(kind)
        entries[f"yokai.{kind}.walk"] = {"type": "frames", "frames": paths, "fps": fps, "loop": True,
                                         "anchor": anchor, "shield": centre, "shield_radius": radius}
        for pose in ("hurt", "death"):
            rel = f"sprites/yokai/{kind}_{pose}.svg"
            frame(kind, 0, pose).save(f"{out}/{rel}")
            entries[f"yokai.{kind}.{pose}"] = {"type": "texture", "path": rel, "anchor": anchor}
        for pose, (_draw, n, pfps, loop, pspec) in POSES.get(kind, {}).items():
            ppaths = []
            for i in range(n):
                rel = f"sprites/yokai/{kind}_{pose}_{i}.svg"
                frame(kind, i, pose).save(f"{out}/{rel}")
                ppaths.append(rel)
            entries[f"yokai.{kind}.{pose}"] = {"type": "frames", "frames": ppaths, "fps": pfps, "loop": loop,
                                               "anchor": [pspec[2], pspec[3]]}
    shield(False).save(f"{out}/sprites/yokai/shield.svg")
    shield(True).save(f"{out}/sprites/yokai/shield_cracked.svg")
    gold_glow().save(f"{out}/sprites/yokai/gold.svg")
    # the ring art's own radius, so a scene scales a ring by a yokai's shield_radius / this one
    ring = {"anchor": [64, 64], "shield": [64, 64], "shield_radius": 56}
    entries["yokai.shield"] = {"type": "texture", "path": "sprites/yokai/shield.svg", **ring}
    entries["yokai.shield.cracked"] = {"type": "texture", "path": "sprites/yokai/shield_cracked.svg", **ring}
    entries["yokai.gold"] = {"type": "texture", "path": "sprites/yokai/gold.svg", "anchor": [80, 80]}
    return entries
