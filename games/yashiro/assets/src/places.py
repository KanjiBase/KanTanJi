"""The maps added after the first play test (summer festival at night, snowy temple, Rashomon),
and what makes every map move: animated water, swaying foliage and weather overlays.

Props stand on their bottom centre, 10 px up, like world.py's. Flat ground pieces (ice, the
flying-route marker) are anchored at their centre. A prop that glows lists its light sources
(texture pixels) under "lights", so a night board can put a PointLight2D on each.
"""

from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw

from ink import (BAMBOO, BRONZE, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SLATE, STONE,
                 STRAW, VERMILION, WASHI, WOOD, Svg, _rgb, circle, deep, ellipse, light, mix, path,
                 poly, rect, shade)
from people import shide
from towers import post, roof, shimenawa, STRAW_ROPE
from world import SS, _rgba, colourize, ground, lantern, periodic_noise, pine, bamboo, wrap_draw

SNOW = mix(PAPER, FROST, 0.18)
SNOW_SHADE = mix(FROST, INDIGO, 0.12)


# -- small parts --------------------------------------------------------------------------
def chochin(s: Svg, x: float, y: float, r: float = 12, color: str = VERMILION, lit: bool = True,
            mark: bool = True) -> None:
    """A round paper lantern hanging from (x, y - r * 1.3): ribbed, black caps, glowing."""
    s.line(f"M{x},{y - r * 1.9} L{x},{y - r * 1.25}", 2.5, INK)
    if lit:
        s.glow(x, y, r * 2.6, GOLD, 0.55)
    s.solid(ellipse(x, y, r, r * 1.2), color, rim=max(1.5, r * 0.18), lit=light(color), line=3)
    for k in (-0.55, 0.0, 0.55):
        s.line(f"M{x - r * 0.95},{y + k * r} Q{x},{y + k * r + r * 0.15} {x + r * 0.95},{y + k * r}", 1.4,
               deep(color), 0.6)
    if mark:
        s.flat(ellipse(x, y, r * 0.42, r * 0.5), mix(PAPER, GOLD, 0.3), opacity=0.85)
    s.solid(rect(x - r * 0.55, y - r * 1.32, r * 1.1, r * 0.3, 1), INK, rim=0, line=0)
    s.solid(rect(x - r * 0.55, y + r * 1.04, r * 1.1, r * 0.3, 1), INK, rim=0, line=0)


def snowcap(s: Svg, d: str) -> None:
    """A soft lump of snow along a top edge, outlined like everything else."""
    s.solid(path(d), SNOW, rim=3, lit=PAPER, shade_to=SNOW_SHADE)


def crow_shape(s: Svg, x: float, y: float, k: float = 1.0, flip: bool = False, wings: float = 0.0) -> None:
    """A crow perched (wings 0) or with its wings half up (wings 1); faces right unless flipped."""
    with s.at(x, y, k, flip=flip):
        body = mix(INK, INDIGO, 0.25)
        if wings > 0:
            s.solid(path(f"M-6,-18 Q-20,{-34 - wings * 14} -36,{-30 - wings * 10} Q-26,-22 -12,-14 Z"), body,
                    rim=2, lit=light(body))
        s.line("M-2,0 L-4,6 M4,0 L5,6", 2.5, INK)
        s.solid(path("M-20,-10 Q-12,-24 4,-22 Q14,-22 16,-14 Q14,-4 2,-2 Q-10,0 -20,-10 Z"), body, rim=3,
                lit=light(body))
        s.solid(path("M-20,-10 L-32,-6 L-30,-12 Z"), body, rim=0, line=2.5)
        s.solid(circle(14, -22, 8), body, rim=2, lit=light(body))
        s.solid(path("M20,-24 L30,-20 L20,-18 Z"), mix(STONE, INK, 0.5), rim=0, line=2)
        s.flat(circle(16, -24, 2), GOLD)


# -- summer festival at night ---------------------------------------------------------------
def stall() -> tuple[Svg, list]:
    """A yatai food stall: wooden counter, striped awning, a noren, lanterns along the eave."""
    s = Svg(260, 230)
    s.shadow(130, 218, 118, 12)
    for x in (30, 230):
        post(s, x, 70, 218, 10)
    s.solid(rect(24, 150, 212, 64, 3), WOOD, rim=5, lit=light(WOOD))
    for x in range(40, 230, 24):
        s.line(f"M{x},156 L{x},208", 2, deep(WOOD), 0.6)
    s.solid(rect(18, 142, 224, 12, 2), mix(WOOD, WASHI, 0.35), rim=2, lit=light(WOOD))
    # pots and skewers on the counter
    for x, c in ((60, SLATE), (100, BRONZE)):
        s.solid(path(f"M{x - 16},126 L{x + 16},126 L{x + 13},142 L{x - 13},142 Z"), c, rim=2, line=3)
        s.line(f"M{x - 8},124 q2,-8 0,-14 M{x + 4},124 q2,-8 0,-14", 2, PAPER, 0.6)
    for i in range(5):
        x = 150 + i * 12
        s.line(f"M{x},142 L{x + 4},112", 2.5, WOOD)
        for j in range(3):
            s.solid(circle(x + 3 - j * 0.6, 118 + j * 7, 4), mix(SAKURA, OCHRE, 0.3 * (j % 2)), rim=0, line=1.6)
    # the awning: red and white stripes, scalloped
    stripes = 9
    for i in range(stripes):
        x0 = 14 + i * 232 / stripes
        x1 = x0 + 232 / stripes
        col = VERMILION if i % 2 == 0 else PAPER
        s.solid(path(f"M{x0},62 L{x1},62 L{x1},90 Q{(x0 + x1) / 2},100 {x0},90 Z"), col, rim=2, line=2.5)
    s.solid(path("M6,64 L130,30 L254,64 Z"), mix(WOOD, INK, 0.1), rim=4, lit=light(WOOD))
    s.solid(rect(4, 58, 252, 8, 2), WOOD, rim=0, line=3)
    # noren with a mon, split in three
    for i in range(3):
        x = 82 + i * 32
        s.solid(rect(x, 92, 30, 32, 1.5), INDIGO, rim=2, line=2.5)
    s.flat(circle(130, 106, 7), PAPER)
    lights = []
    for x in (38, 222):
        chochin(s, x, 118, 13)
        lights.append([x, 118])
    return s, lights


def lantern_string() -> tuple[Svg, list]:
    """A rope of paper lanterns between two poles, to hang over a path."""
    s = Svg(440, 240)
    s.shadow(30, 228, 16, 5)
    s.shadow(410, 228, 16, 5)
    post(s, 30, 30, 228, 10)
    post(s, 410, 30, 228, 10)
    for x in (30, 410):
        s.solid(circle(x, 30, 7), GOLD, rim=0, line=3)
    sag = 46
    d = f"M30,44 Q220,{44 + sag * 2} 410,44"
    s.line(d, 6, INK)
    s.line(d, 3, STRAW_ROPE)
    lights = []
    cols = [VERMILION, PAPER, VERMILION, GOLD, VERMILION, PAPER, VERMILION]
    for i, c in enumerate(cols):
        t = (i + 1) / (len(cols) + 1)
        x = 30 + 380 * t
        y = 44 + sag * 4 * t * (1 - t)
        chochin(s, x, y + 30, 14, c if c != PAPER else mix(PAPER, GOLD, 0.2))
        if i % 2 == 1:  # every other lantern: a light each would blow the night out to white
            lights.append([round(x), round(y + 30)])
    return s, lights


def yagura() -> tuple[Svg, list]:
    """The festival tower: a timber scaffold wrapped in red and white, a taiko on the platform,
    lantern ropes running out from the roof."""
    s = Svg(300, 380)
    cx = 150
    s.shadow(cx, 366, 130, 14)
    timber = mix(WOOD, WASHI, 0.15)
    for x0, x1 in ((40, 70), (260, 230)):
        s.solid(poly([(x0 - 6, 366), (x0 + 6, 366), (x1 + 5, 140), (x1 - 5, 140)]), timber, rim=3, lit=light(timber))
    for y in (300, 230):
        s.solid(rect(44, y, 212, 9, 2), timber, rim=2)
    s.line("M50,296 L246,236 M250,296 L54,236", 5, INK)
    s.line("M50,296 L246,236 M250,296 L54,236", 2.5, timber)
    # kohaku maku: red and white curtain round the platform
    for i in range(10):
        x0 = 52 + i * 19.6
        s.solid(rect(x0, 150, 19.6, 46, 0), VERMILION if i % 2 == 0 else PAPER, rim=0, line=2)
    s.solid(rect(48, 144, 204, 10, 2), WOOD, rim=2)
    s.solid(rect(48, 194, 204, 8, 2), WOOD, rim=2)
    # the drum on its stand
    s.solid(rect(cx - 30, 120, 60, 26, 2), WOOD, rim=2, line=3)
    s.solid(ellipse(cx, 102, 34, 26), VERMILION, rim=4, lit=light(VERMILION))
    s.solid(ellipse(cx, 102, 22, 18), mix(WASHI, GOLD, 0.2), rim=0, line=3)
    s.line(f"M{cx - 9},{106} Q{cx},{90} {cx + 10},{102}", 3, GOLD)
    for x in (cx - 34, cx + 34):
        s.flat(circle(x, 102, 3), GOLD)
    roof(s, cx, 66, 250, 30, SLATE, GOLD)
    lights = []
    for side in (-1, 1):
        x0 = cx + side * 120
        for i in range(3):
            x = x0 + side * (i * 10 - 14)
            y = 92 + i * 30
            chochin(s, x, y, 11)
            if i == 1:  # one light for each side's cluster of lanterns
                lights.append([round(x), y])
    return s, lights


def chochin_stand() -> tuple[Svg, list]:
    """One big paper lantern on a pole: the festival's street light."""
    s = Svg(110, 240)
    s.shadow(55, 228, 26, 6)
    post(s, 55, 40, 228, 9)
    s.solid(rect(36, 220, 38, 10, 2), STONE, rim=2)
    s.solid(rect(34, 34, 42, 8, 2), WOOD, rim=0, line=3)
    chochin(s, 55, 92, 30)
    s.line("M55,138 L55,150", 3, INK)
    for dx in (-6, 0, 6):
        s.line(f"M{55 + dx},150 L{55 + dx * 1.4},170", 2, VERMILION)
    return s, [[55, 92]]


# -- snowy temple ---------------------------------------------------------------------------
def snow_temple() -> Svg:
    """A temple hall under deep snow: broad hipped roof, vermilion posts, a hanging bell rope."""
    s = Svg(380, 320)
    cx = 190
    s.shadow(cx, 306, 176, 16)
    for w, y in ((340, 288), (310, 274)):
        s.solid(rect(cx - w / 2, y, w, 16, 2), STONE, rim=3, lit=light(STONE))
    snowcap(s, f"M{cx - 172},292 Q{cx - 120},280 {cx - 60},286 Q{cx},278 {cx + 60},286 Q{cx + 120},280 {cx + 172},292 "
               f"L{cx + 170},296 L{cx - 170},296 Z")
    s.solid(rect(cx - 130, 170, 260, 104, 2), mix(WASHI, GOLD, 0.12), rim=6, lit=PAPER)
    for x in range(cx - 130, cx + 131, 52):
        post(s, x, 160, 274, 12, VERMILION)
    for x0 in (cx - 70, cx + 18):
        for i in range(6):
            s.line(f"M{x0 + 6 + i * 9},{196} L{x0 + 6 + i * 9},{266}", 2.5, WOOD)
    s.solid(rect(cx - 136, 186, 272, 9, 2), VERMILION, rim=2)
    s.line(f"M{cx},{166} Q{cx + 6},{200} {cx},{232}", 8, INK)
    s.line(f"M{cx},{166} Q{cx + 6},{200} {cx},{232}", 4, mix(VERMILION, WASHI, 0.3))
    s.solid(circle(cx, 170, 9), GOLD, rim=2, lit=light(GOLD))
    roof(s, cx, 162, 340, 96, SLATE, GOLD)
    # snow on the roof: a thick blanket with drifts hanging over the eaves
    snowcap(s, f"M{cx - 182},168 Q{cx - 150},150 {cx - 100},124 Q{cx - 70},86 {cx - 60},70 L{cx + 60},70 "
               f"Q{cx + 70},86 {cx + 100},124 Q{cx + 150},150 {cx + 182},168 Q{cx + 160},178 {cx + 150},172 "
               f"Q{cx + 120},182 {cx + 100},172 Q{cx + 40},166 {cx},170 Q{cx - 40},166 {cx - 100},172 "
               f"Q{cx - 120},182 {cx - 150},172 Q{cx - 160},178 {cx - 182},168 Z")
    s.line(f"M{cx - 90},120 Q{cx},112 {cx + 90},120 M{cx - 40},90 L{cx + 40},90", 2.5, SNOW_SHADE, 0.8)
    for x in (cx - 150, cx - 100, cx + 100, cx + 150):
        s.solid(path(f"M{x - 3},174 L{x},190 L{x + 3},174 Z"), light(FROST), rim=0, line=2)
    snowcap(s, f"M{cx - 64},70 Q{cx},54 {cx + 64},70 Q{cx},64 {cx - 64},70 Z")
    return s


def ice_patch() -> Svg:
    """A frozen puddle on the path: flat, pale, with crack lines and a shine (centre anchor)."""
    s = Svg(240, 120)
    d = ("M18,62 Q14,34 52,26 Q90,14 132,22 Q190,18 216,44 Q232,66 210,86 Q178,104 120,100 "
         "Q60,104 32,90 Q16,80 18,62 Z")
    s.flat(path(d.replace("M18,62", "M22,68", 1)), INDIGO, opacity=0.16)
    s.solid(path(d), mix(FROST, PAPER, 0.35), rim=4, lit=PAPER, line=3.5, ink=mix(FROST, INDIGO, 0.45))
    s.line("M60,40 L84,58 L76,78 M84,58 L120,62 L150,48 M120,62 L132,88 M150,48 L184,56", 2, mix(FROST, INDIGO, 0.3), 0.8)
    s.line("M48,44 Q70,34 96,36", 4, PAPER, 0.9)
    s.line("M150,80 Q172,78 188,70", 3, PAPER, 0.7)
    return s


def toro_snow() -> tuple[Svg, list]:
    """A stone lantern (toro) with a cap of snow, lit."""
    s = lantern()
    snowcap(s, "M8,56 Q30,34 50,30 Q70,34 92,56 Q80,60 70,54 Q60,60 50,54 Q40,60 30,54 Q20,60 8,56 Z")
    snowcap(s, "M40,18 Q50,8 60,18 Q50,22 40,18 Z")
    snowcap(s, "M24,148 Q50,140 76,148 L78,154 L22,154 Z")
    return s, [[50, 69]]


def pine_snow(t: float = 0.0) -> Svg:
    """The map pine, its tiers heavy with snow."""
    s = pine()
    for cx, cy, w in ((90, 136, 150), (70, 96, 110), (112, 82, 100), (92, 48, 90)):
        snowcap(s, f"M{cx - w * 0.42},{cy - 10} Q{cx - w * 0.2},{cy - 30} {cx},{cy - 26} Q{cx + w * 0.22},{cy - 32} "
                   f"{cx + w * 0.4},{cy - 12} Q{cx + w * 0.2},{cy - 16} {cx},{cy - 14} Q{cx - w * 0.2},{cy - 18} "
                   f"{cx - w * 0.42},{cy - 10} Z")
    return s


# -- Rashomon -------------------------------------------------------------------------------
GATE = mix(VERMILION, STONE, 0.45)  # vermilion long faded by weather


def gate_rashomon() -> Svg:
    """The ruined gate of the capital: two storeys, a broken roof with tiles gone, the timbers
    faded, ivy and a crow on the ridge."""
    s = Svg(460, 400)
    cx = 230
    s.shadow(cx, 386, 214, 16)
    s.solid(rect(cx - 210, 360, 420, 24, 3), mix(STONE, INK, 0.2), rim=4, lit=light(STONE))
    for x in (cx - 180, cx - 108, cx - 36, cx + 36, cx + 108, cx + 180):
        post(s, x, 200, 362, 16, GATE)
    s.solid(rect(cx - 200, 214, 400, 14, 2), GATE, rim=3)
    s.solid(rect(cx - 200, 300, 400, 10, 2), GATE, rim=2)
    # the dark passages between the posts
    for x0 in (cx - 100, cx - 28):
        s.flat(rect(x0 + 2, 230, 54, 130), mix(INK, INDIGO, 0.4), opacity=0.85)
    # upper storey with its balcony, then the lower roof over its foot
    s.solid(rect(cx - 150, 110, 300, 80, 2), mix(GATE, INK, 0.15), rim=5, lit=GATE)
    for x in range(cx - 150, cx + 151, 50):
        post(s, x, 106, 182, 10, GATE)
    for x in range(cx - 125, cx + 126, 50):
        s.flat(rect(x - 14, 124, 28, 34), mix(INK, INDIGO, 0.4), opacity=0.7)
    s.solid(rect(cx - 162, 160, 324, 9, 2), mix(WOOD, INK, 0.2), rim=2)
    for x in range(cx - 156, cx + 157, 16):
        s.line(f"M{x},{148} L{x},{160}", 2.5, mix(WOOD, INK, 0.3))
    s.solid(rect(cx - 162, 144, 324, 6, 2), mix(WOOD, INK, 0.2), rim=0, line=3)
    roof(s, cx, 210, 430, 36, mix(SLATE, INK, 0.2))
    roof(s, cx, 102, 380, 64, mix(SLATE, INK, 0.2))
    # broken tiles: a hole in the upper roof, slipped tiles on the eave
    s.solid(path(f"M{cx + 40},78 L{cx + 86},70 L{cx + 110},96 L{cx + 70},104 L{cx + 56},92 Z"), mix(INK, INDIGO, 0.4),
            rim=0, line=3)
    for x in (cx + 52, cx + 68, cx + 84):
        s.line(f"M{x},76 L{x + 6},100", 4, mix(WOOD, INK, 0.3))
    for x, y, r in ((cx - 150, 204, 20), (cx + 120, 210, -30), (cx + 180, 220, 50)):
        with s.at(x, y, rot=r):
            s.solid(path("M-12,-4 Q0,-9 12,-4 L10,4 Q0,0 -10,4 Z"), SLATE, rim=2, line=3)
    # ivy down the left posts, cracks
    ivy = mix(BAMBOO, INK, 0.3)
    s.line(f"M{cx - 184},120 Q{cx - 176},200 {cx - 188},280 Q{cx - 180},320 {cx - 186},360", 4, ivy)
    for y in range(140, 350, 26):
        s.solid(ellipse(cx - 182 + (y % 3) * 4, y, 7, 4), ivy, rim=0, line=2)
    s.line(f"M{cx + 30},140 L{cx + 40},160 L{cx + 32},176", 2.5, INK, 0.6)
    crow_shape(s, cx - 96, 40, 1.0)
    return s


def ruined_wall() -> Svg:
    """A stretch of crumbling earthen wall under broken tiles."""
    s = Svg(320, 170)
    s.shadow(160, 158, 150, 10)
    earth = mix(OCHRE, STONE, 0.55)
    d = "M10,158 L12,58 L80,56 L96,74 L120,60 L210,58 L226,40 L250,58 L310,58 L308,158 Z"
    s.solid(path(d), earth, rim=6, lit=light(earth))
    for y in (86, 116, 140):
        s.line(f"M14,{y} Q160,{y + 3} 306,{y}", 2, deep(earth), 0.45)
    s.line("M70,70 L80,100 L72,120 M240,66 L230,96 L244,112", 2.5, INK, 0.6)
    s.solid(path("M120,158 L132,120 L150,126 L160,158 Z"), mix(INK, INDIGO, 0.4), rim=0, line=3)
    for x0, x1, y in ((8, 82, 54), (118, 214, 56), (248, 314, 56)):
        s.solid(path(f"M{x0},{y + 4} Q{(x0 + x1) / 2},{y - 10} {x1},{y + 4} L{x1 - 4},{y - 6} Q{(x0 + x1) / 2},{y - 18} {x0 + 4},{y - 6} Z"),
                mix(SLATE, INK, 0.2), rim=2, lit=light(SLATE))
    for x, y, r in ((96, 150, 20), (110, 156, -10), (230, 152, 30)):
        with s.at(x, y, rot=r):
            s.solid(path("M-10,-3 Q0,-7 10,-3 L8,3 Q0,0 -8,3 Z"), SLATE, rim=0, line=2.5)
    return s


def crow() -> Svg:
    s = Svg(90, 70)
    s.shadow(44, 62, 22, 4)
    crow_shape(s, 44, 58, 1.4)
    return s


def dead_tree() -> Svg:
    """A bare, crooked tree: Rashomon's trees gave up long ago."""
    s = Svg(220, 280)
    s.shadow(110, 268, 70, 12)
    bark = mix(WOOD, INK, 0.45)
    s.solid(path("M96,268 Q100,220 88,180 Q80,150 96,120 L112,120 Q104,160 118,190 Q128,226 124,268 Z"), bark, rim=4,
            lit=light(bark))
    for d, w in (("M98,140 Q70,110 40,104 Q26,96 20,80", 11), ("M108,128 Q130,90 170,76 Q186,64 196,44", 12),
                 ("M100,120 Q96,80 110,40 Q114,26 108,14", 9), ("M60,108 Q48,84 54,64", 6),
                 ("M150,82 Q160,108 186,112", 6), ("M110,70 Q86,56 76,36", 6)):
        s.line(d, w + 5, INK)
        s.line(d, w, bark)
    crow_shape(s, 168, 80, 0.9, wings=0.6)
    return s


def flight_marker() -> Svg:
    """Marks the ground under the flying route: chevrons and a feather, pale like wind (centre)."""
    s = Svg(180, 80)
    wind = mix(FROST, PAPER, 0.4)
    for i in range(3):
        x = 40 + i * 34
        s.line(f"M{x},18 L{x + 22},40 L{x},62", 11, INDIGO, 0.35)
        s.line(f"M{x},18 L{x + 22},40 L{x},62", 6, wind, 0.9)
    with s.at(150, 40, rot=-30):
        s.solid(path("M-18,8 Q-6,-14 18,-12 Q6,4 -18,8 Z"), wind, rim=2, line=2.5, ink=INDIGO)
        s.line("M-18,8 L14,-10", 1.6, INDIGO)
    return s


# -- grounds --------------------------------------------------------------------------------
_EARTH = mix(OCHRE, STONE, 0.45)
_FEST = mix(_EARTH, WASHI, 0.45)
_SNOW = mix(WASHI, FROST, 0.18)
_RASHO = mix(STONE, INK, 0.3)
GROUNDS = {
    # trodden festival earth; at night the board's CanvasModulate cools it, so it starts warm
    "festival_night": dict(seed=53, stops=[(0.0, mix(_EARTH, WASHI, 0.35)), (0.45, _FEST),
                                           (0.75, mix(_EARTH, WASHI, 0.55)), (0.92, mix(WASHI, STONE, 0.35))],
                           speck=mix(_EARTH, INK, 0.35), speck2=PAPER, tufts=None,
                           decals={"stone": mix(_FEST, STONE, 0.55), "stones": 70,
                                   "leaf": [mix(_FEST, VERMILION, 0.45), mix(_FEST, GOLD, 0.5), mix(_FEST, SAKURA, 0.5)],
                                   "leafs": 110}),
    "snow_temple": dict(seed=61, stops=[(0.0, mix(WASHI, FROST, 0.3)), (0.45, _SNOW),
                                        (0.75, mix(PAPER, FROST, 0.1)), (0.92, PAPER)],
                        speck=mix(FROST, INDIGO, 0.25), speck2=PAPER, tufts=mix(STRAW, STONE, 0.3),
                        decals={"stone": mix(_SNOW, STONE, 0.6), "stones": 30, "tufts": 40}),
    "rashomon": dict(seed=71, stops=[(0.0, mix(STONE, INK, 0.38)), (0.45, _RASHO),
                                     (0.75, mix(STONE, INK, 0.22)), (0.92, mix(STONE, INDIGO, 0.3))],
                     speck=mix(INK, INDIGO, 0.3), speck2=mix(STONE, WASHI, 0.3), tufts=mix(OCHRE, INK, 0.45),
                     decals={"stone": mix(_RASHO, STONE, 0.5), "stones": 160,
                             "leaf": [mix(_RASHO, OCHRE, 0.4), mix(_RASHO, WOOD, 0.4)], "leafs": 80, "tufts": 70}),
}


# -- water, weather, sway -------------------------------------------------------------------
WATER_FRAMES = 6
WATER_FPS = 6


def water(i: int, n: int = WATER_FRAMES, size: int = 256, seed: int = 81) -> Image.Image:
    """Frame i of a seamless water tile that also loops in time: two noise fields mixed by the
    cosine and sine of the phase, banded like the grounds, with drifting glints."""
    a = math.tau * i / n
    f1 = periodic_noise(size, 1.5, seed) - 0.5
    f2 = periodic_noise(size, 1.5, seed + 1) - 0.5
    broad = periodic_noise(size, 2.4, seed + 2)
    v = np.clip(0.5 + (f1 * math.cos(a) + f2 * math.sin(a)) * 1.1 + (broad - 0.5) * 0.3, 0, 1)
    deep_, mid, shallow = mix(INDIGO, FROST, 0.35), mix(INDIGO, FROST, 0.5), mix(FROST, INDIGO, 0.3)
    base = colourize(v, [(0.0, deep_), (0.5, mid), (0.8, shallow), (0.94, light(FROST))])
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").resize((size * SS, size * SS), Image.BILINEAR)
    rng = np.random.default_rng(seed + 3)
    glints = [(rng.uniform(0, size), rng.uniform(0, size), rng.uniform(8, 18), rng.uniform(0, 1)) for _ in range(26)]

    def draw(d, ox, oy):
        for x, y, ln, ph in glints:
            k = 0.5 + 0.5 * math.cos(a + ph * math.tau)
            if k < 0.25:
                continue
            xx, yy = (x * SS + ox), (y * SS + oy)
            d.line([xx - ln * SS * k, yy, xx + ln * SS * k, yy - 1], fill=_rgba(PAPER, 0.55 * k), width=2 * SS)

    wrap_draw(img, draw)
    return img.resize((size, size), Image.LANCZOS)


def weather_rain(size: int = 512, seed: int = 91) -> Image.Image:
    """Rain streaks that tile both ways, to scroll down and a little left over the board."""
    img = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    rng = np.random.default_rng(seed)
    drops = [(rng.uniform(0, size), rng.uniform(0, size), rng.uniform(18, 42), rng.uniform(0.25, 0.6))
             for _ in range(220)]

    def draw(d, ox, oy):
        for x, y, ln, al in drops:
            xx, yy = x * SS + ox, y * SS + oy
            d.line([xx, yy, xx - ln * 0.22 * SS, yy + ln * SS], fill=(255, 255, 255, round(al * 255)), width=SS + 1)

    wrap_draw(img, draw)
    return img.resize((size, size), Image.LANCZOS)


def weather_snow(size: int = 512, seed: int = 97) -> Image.Image:
    """Soft snowflakes that tile both ways, to drift down over the board (blizzard waves)."""
    img = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    rng = np.random.default_rng(seed)
    flakes = [(rng.uniform(0, size), rng.uniform(0, size), rng.uniform(1.5, 5.0), rng.uniform(0.45, 0.95))
              for _ in range(260)]

    def draw(d, ox, oy):
        for x, y, r, al in flakes:
            xx, yy = x * SS + ox, y * SS + oy
            for k, a in ((1.8, 0.25), (1.0, 1.0)):
                rr = r * k * SS
                d.ellipse([xx - rr, yy - rr, xx + rr, yy + rr], fill=(255, 255, 255, round(al * a * 255)))

    wrap_draw(img, draw)
    return img.resize((size, size), Image.LANCZOS)


SWAY_FRAMES = 4
SWAY_FPS = 4


def swayed(make, t: float, base: float, lean: float = 0.035) -> Svg:
    """A prop bent by the wind: everything above `base` sheared sideways in proportion to its
    height, so the foot stays put and the top moves most. t = 0 is the still prop."""
    src = make()
    c = math.sin(t * math.tau) * lean
    s = Svg(src.w, src.h)
    s.embed(src)
    inner = s.body.pop()
    s.body.append(f'<g transform="matrix(1,0,{c:.4f},1,{-c * base:.2f},0)">{inner}</g>')
    return s


PROPS = {"stall": stall, "lantern_string": lantern_string, "yagura": yagura, "chochin": chochin_stand,
         "snow_temple": snow_temple, "ice": ice_patch, "toro_snow": toro_snow, "pine_snow": pine_snow,
         "gate_rashomon": gate_rashomon, "wall": ruined_wall, "crow": crow, "dead_tree": dead_tree,
         "flight": flight_marker}
FLAT = {"ice", "flight"}
# which props sway, from which still file, and where their foot is
SWAY = {"bamboo": (bamboo, "sprites/props/bamboo.svg", 306), "pine": (pine, "sprites/props/pine.svg", 208),
        "pine_snow": (pine_snow, "sprites/props/pine_snow.svg", 208)}


def build(out: str) -> dict:
    entries = {}
    os.makedirs(f"{out}/maps", exist_ok=True)
    for mid, spec in GROUNDS.items():
        rel = f"maps/{mid}_ground.png"
        ground(**spec).save(f"{out}/{rel}", optimize=True)
        entries[f"map.{mid}.ground"] = {"type": "texture", "path": rel, "repeat": True}
    from world import path_strip
    path_strip("snow", 13).save(f"{out}/maps/path_snow.png", optimize=True)
    entries["map.path.snow"] = {"type": "texture", "path": "maps/path_snow.png", "repeat": True}
    frames = []
    for i in range(WATER_FRAMES):
        rel = f"maps/water_{i}.png"
        water(i).save(f"{out}/{rel}", optimize=True)
        frames.append(rel)
    entries["map.water"] = {"type": "frames", "frames": frames, "fps": WATER_FPS, "loop": True, "repeat": True}
    os.makedirs(f"{out}/maps/weather", exist_ok=True)
    weather_rain().save(f"{out}/maps/weather/rain.png", optimize=True)
    weather_snow().save(f"{out}/maps/weather/snow.png", optimize=True)
    entries["weather.rain"] = {"type": "texture", "path": "maps/weather/rain.png", "repeat": True}
    entries["weather.snow"] = {"type": "texture", "path": "maps/weather/snow.png", "repeat": True}
    for name, fn in PROPS.items():
        made = fn()
        s, lights = made if isinstance(made, tuple) else (made, None)
        rel = f"sprites/props/{name}.svg"
        s.save(f"{out}/{rel}")
        anchor = [s.w // 2, s.h // 2] if name in FLAT else [s.w // 2, s.h - 10]
        entries[f"map.prop.{name}"] = {"type": "texture", "path": rel, "anchor": anchor}
        if lights:
            entries[f"map.prop.{name}"]["lights"] = lights
    for name, (make, still, base) in SWAY.items():
        paths = [still]
        for i in range(1, SWAY_FRAMES):
            rel = f"sprites/props/sway/{name}_{i}.svg"
            swayed(make, i / SWAY_FRAMES, base).save(f"{out}/{rel}")
            paths.append(rel)
        s = make()
        entries[f"map.prop.{name}.sway"] = {"type": "frames", "frames": paths, "fps": SWAY_FPS, "loop": True,
                                            "anchor": [s.w // 2, s.h - 10]}
    return entries
