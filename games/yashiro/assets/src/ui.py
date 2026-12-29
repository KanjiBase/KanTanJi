"""UI pieces (nine-patch panels and buttons, icons), charms and projectiles."""

from __future__ import annotations

import math

from ink import (BAMBOO, BRONZE, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SLATE, STONE,
                 VERMILION, WASHI, WOOD, Svg, circle, deep, ellipse, light, mix, path, poly, rect,
                 shade)
from people import arrow, ofuda, shide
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


# -- charms (96x128) ----------------------------------------------------------------------
def omamori(color: str, mark: str) -> Svg:
    s = Svg(96, 128)
    s.flat(ellipse(48, 120, 30, 5), INDIGO, opacity=0.2)
    s.line("M48,26 Q36,8 48,4 Q60,8 48,26", 5, INK)
    s.line("M48,26 Q36,8 48,4 Q60,8 48,26", 2.5, GOLD)
    s.solid(path("M18,40 Q18,22 48,22 Q78,22 78,40 L78,112 Q78,118 72,118 L24,118 Q18,118 18,112 Z"), color, rim=6,
            lit=light(color))
    s.line("M24,48 L72,48 M24,108 L72,108", 2.5, GOLD, 0.9)
    s.solid(path("M38,22 Q48,32 58,22 Q52,30 48,36 Q44,30 38,22 Z"), GOLD, rim=0, line=2.5)
    cx, cy = 48, 78
    if mark == "ward":
        for i in range(6):
            a = math.radians(i * 60)
            s.solid(ellipse(cx + math.cos(a) * 9, cy + math.sin(a) * 9, 6, 6), light(GOLD), rim=0, line=2)
        s.flat(circle(cx, cy, 5), GOLD)
    elif mark == "victory":
        s.solid(poly([(cx, cy - 18), (cx + 6, cy - 4), (cx + 18, cy - 4), (cx + 8, cy + 5), (cx + 12, cy + 18),
                      (cx, cy + 10), (cx - 12, cy + 18), (cx - 8, cy + 5), (cx - 18, cy - 4), (cx - 6, cy - 4)]),
                GOLD, rim=2, line=2.5)
    else:  # study: an open book
        s.solid(path(f"M{cx - 20},{cy - 10} Q{cx - 10},{cy - 16} {cx},{cy - 10} L{cx},{cy + 14} "
                     f"Q{cx - 10},{cy + 8} {cx - 20},{cy + 14} Z"), PAPER, rim=1.5, line=2.5)
        s.solid(path(f"M{cx + 20},{cy - 10} Q{cx + 10},{cy - 16} {cx},{cy - 10} L{cx},{cy + 14} "
                     f"Q{cx + 10},{cy + 8} {cx + 20},{cy + 14} Z"), PAPER, rim=1.5, line=2.5)
    return s


def charm_ofuda() -> Svg:
    s = Svg(96, 128)
    s.flat(ellipse(48, 120, 26, 5), INDIGO, opacity=0.2)
    with s.at(48, 64):
        s.solid(rect(-20, -54, 40, 108, 3), PAPER, rim=4, line=5)
        s.flat(circle(0, -36, 10), VERMILION)
        s.line("M0,-18 L0,40 M-10,-6 L10,-2 M-8,14 L8,18 M-12,30 Q0,26 12,32", 4, INK)
    return s


def charm_shimenawa() -> Svg:
    s = Svg(128, 96)
    shimenawa(s, 8, 120, 30, 12, 3)
    return s


def charm_morijio() -> Svg:
    s = Svg(96, 96)
    s.flat(ellipse(48, 88, 36, 6), INDIGO, opacity=0.2)
    s.solid(ellipse(48, 76, 38, 10), mix(WOOD, WASHI, 0.25), rim=3, lit=light(WOOD))
    s.solid(path("M24,76 L44,18 Q48,12 52,18 L72,76 Q48,84 24,76 Z"), PAPER, rim=5, lit="#ffffff")
    for x, y in ((40, 50), (54, 40), (52, 64), (38, 68)):
        s.flat(circle(x, y, 1.8), mix(PAPER, STONE, 0.5))
    return s


def charm_omiki() -> Svg:
    s = Svg(96, 128)
    s.flat(ellipse(48, 120, 36, 6), INDIGO, opacity=0.2)
    for x in (30, 66):
        s.solid(path(f"M{x - 6},26 L{x + 6},26 L{x + 7},40 Q{x + 18},56 {x + 16},96 Q{x + 14},116 {x},116 "
                     f"Q{x - 14},116 {x - 16},96 Q{x - 18},56 {x - 7},40 Z"), PAPER, rim=5, lit="#ffffff")
        s.solid(path(f"M{x - 9},28 Q{x},12 {x + 9},28 L{x + 7},36 L{x - 7},36 Z"), PAPER, rim=1.5, line=3)
        s.line(f"M{x - 8},34 L{x + 8},34", 3, VERMILION)
        s.solid(rect(x - 8, 70, 16, 22, 2), GOLD, rim=0, line=2.5)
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
    "charm.omamori.yakuyoke": ("charms/omamori_yakuyoke.svg", lambda: omamori(VERMILION, "ward"), {}),
    "charm.omamori.hissho": ("charms/omamori_hissho.svg", lambda: omamori(INDIGO, "victory"), {}),
    "charm.omamori.gakugyo": ("charms/omamori_gakugyo.svg", lambda: omamori(BAMBOO, "study"), {}),
    "charm.ofuda": ("charms/ofuda.svg", charm_ofuda, {}),
    "charm.shimenawa": ("charms/shimenawa.svg", charm_shimenawa, {}),
    "charm.morijio": ("charms/morijio.svg", charm_morijio, {}),
    "charm.omiki": ("charms/omiki.svg", charm_omiki, {}),
    "projectile.arrow": ("projectiles/arrow.svg", proj_arrow, {}),
    "projectile.talisman": ("projectiles/talisman.svg", proj_talisman, {}),
    "projectile.bell": ("projectiles/bell.svg", proj_bell, {}),
    "projectile.light": ("projectiles/light.svg", proj_light, {}),
}


def build(out: str) -> dict:
    entries = {}
    for aid, (rel, fn, extra) in ENTRIES.items():
        fn().save(f"{out}/sprites/{rel}")
        entries[aid] = {"type": "texture", "path": f"sprites/{rel}", **extra}
    return entries
