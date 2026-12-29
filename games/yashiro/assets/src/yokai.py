"""Yokai walk cycles, a hurt frame and a death sprite. Every yokai faces right; scenes flip it
for leftward paths.

Small yokai: canvas 128x128, feet at (64, 118). Bosses (oni, tsuchigumo): 224x224, feet at
(112, 212), drawn at 1.35x with the same on-screen line weight. The hurt and death sprites share
the walk's canvas and anchor, so a scene swaps the texture in place.
"""

from __future__ import annotations

import math

from ink import (BAMBOO, BRONZE, DETAIL, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SKIN,
                 SLATE, STRAW, VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix,
                 path, poly, rect, shade)

FRAMES = 6
SMALL = (128, 128, 64, 118)
BIG = (224, 224, 112, 212, 1.35)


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
}


# where each kind's ground shadow sits, in its own space: (x, rx, ry, opacity)
SHADOWS = {"kappa": (0, 30, 7, 0.22), "tengu": (8, 25, 6, 0.22), "kitsune": (18, 29, 5, 0.22),
           "hitodama": (0, 14, 4, 0.12), "nopperabo": (0, 26, 6, 0.22), "kamaitachi": (-2, 37, 6, 0.22),
           "oni": (0, 40, 9, 0.22), "tsuchigumo": (0, 50, 9, 0.22)}
# the hurt frame recoils away from the hit; the death sprite slumps further back
LEAN = {"hurt": (-3, -12), "death": (-6, -20)}


def frame(kind: str, i: int, pose: str = "walk", glows: bool = True, shadows: bool = True) -> Svg:
    """One sprite of a yokai: walk frame i, or the hurt or death pose (from walk frame 0).

    The hurt frame keeps the ground shadow upright under the leaning body. The death sprite has
    no shadow and no glows, so the dissolve shader breaks up only the body.
    """
    fn, spec, _fps = KINDS[kind]
    w, h, fx, fy = spec[:4]
    k = spec[4] if len(spec) > 4 else 1.0
    s = YokaiSvg(w, h, pose)
    s.glows = glows
    s.shadows = shadows
    with s.at(fx, fy, k):
        if pose == "walk":
            fn(s, i / FRAMES)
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


def build(out: str) -> dict:
    entries = {}
    for kind, (_fn, spec, fps) in KINDS.items():
        anchor = [spec[2], spec[3]]
        paths = []
        for i in range(FRAMES):
            rel = f"sprites/yokai/{kind}_{i}.svg"
            frame(kind, i).save(f"{out}/{rel}")
            paths.append(rel)
        entries[f"yokai.{kind}.walk"] = {"type": "frames", "frames": paths, "fps": fps, "loop": True,
                                         "anchor": anchor}
        for pose in ("hurt", "death"):
            rel = f"sprites/yokai/{kind}_{pose}.svg"
            frame(kind, 0, pose).save(f"{out}/{rel}")
            entries[f"yokai.{kind}.{pose}"] = {"type": "texture", "path": rel, "anchor": anchor}
    shield(False).save(f"{out}/sprites/yokai/shield.svg")
    shield(True).save(f"{out}/sprites/yokai/shield_cracked.svg")
    gold_glow().save(f"{out}/sprites/yokai/gold.svg")
    entries["yokai.shield"] = {"type": "texture", "path": "sprites/yokai/shield.svg", "anchor": [64, 64]}
    entries["yokai.shield.cracked"] = {"type": "texture", "path": "sprites/yokai/shield_cracked.svg", "anchor": [64, 64]}
    entries["yokai.gold"] = {"type": "texture", "path": "sprites/yokai/gold.svg", "anchor": [80, 80]}
    return entries
