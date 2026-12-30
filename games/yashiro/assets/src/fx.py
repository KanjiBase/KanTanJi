"""Particle textures. Light ones are near-white so a particle's colour ramp tints them; ink stays ink.

Two soft textures (smoke, spark) are Kenney's Particle Pack (CC0), scaled down; see CREDITS.md.
"""

from __future__ import annotations

import math
import os

from PIL import Image

from ink import FROST, GOLD, INK, PAPER, SAKURA, Svg, circle, ellipse, light, path, poly, star_points

KENNEY_PARTICLES = os.environ.get("KENNEY_PARTICLES", "")  # folder "PNG (Transparent)" of the pack


def hit() -> Svg:
    s = Svg(64, 64)
    s.glow(32, 32, 30, "#ffffff", 0.6)
    s.flat(poly(star_points(32, 32, 30, 9, 8, -90)), "#ffffff")
    return s


def shard() -> Svg:
    s = Svg(32, 32)
    s.solid(poly([(4, 20), (14, 3), (28, 10), (20, 29)]), PAPER, rim=2, line=2.5, lit="#ffffff", ink=FROST)
    s.line("M10,18 L20,10", 1.5, "#ffffff")
    return s


def ink_blot() -> Svg:
    s = Svg(96, 96)
    radii = [30, 26, 33, 24, 29, 35, 25, 31, 27, 34, 23, 30]
    p = [(48 + math.cos(math.tau * i / 12) * r, 48 + math.sin(math.tau * i / 12) * r) for i, r in enumerate(radii)]
    mids = [((p[i][0] + p[i - 1][0]) / 2, (p[i][1] + p[i - 1][1]) / 2) for i in range(12)]
    d = f"M{mids[0][0]:.1f},{mids[0][1]:.1f} " + " ".join(
        f"Q{p[i][0]:.1f},{p[i][1]:.1f} {mids[(i + 1) % 12][0]:.1f},{mids[(i + 1) % 12][1]:.1f}" for i in range(12)) + " Z"
    s.flat(path(d), INK)
    for x, y, r in ((88, 30, 5), (10, 70, 6), (84, 84, 3.5), (12, 20, 3), (52, 92, 2.5), (70, 6, 3)):
        s.flat(circle(x, y, r), INK)
    return s


def lightning() -> Svg:
    s = Svg(64, 128)
    s.glow(32, 64, 40, light(GOLD), 0.5)
    d = "M38,2 L18,56 L34,56 L16,126 L50,46 L32,46 L46,2 Z"
    s.flat(path(d), "#ffffff")
    return s


def frost() -> Svg:
    s = Svg(48, 48)
    for i in range(3):
        a = math.radians(i * 60 + 90)
        dx, dy = math.cos(a) * 20, math.sin(a) * 20
        s.line(f"M{24 - dx:.1f},{24 - dy:.1f} L{24 + dx:.1f},{24 + dy:.1f}", 4, "#ffffff")
        for sgn in (-1, 1):
            bx, by = 24 + dx * 0.55 * sgn, 24 + dy * 0.55 * sgn
            for side in (-1, 1):
                b = a + math.radians(35 * side) + (math.pi if sgn < 0 else 0)
                s.line(f"M{bx:.1f},{by:.1f} L{bx + math.cos(b) * 7:.1f},{by + math.sin(b) * 7:.1f}", 3, "#ffffff")
    return s


def fire() -> Svg:
    s = Svg(64, 64)
    s.glow(32, 38, 30, "#ffffff", 0.5)
    s.flat(path("M18,46 Q14,28 30,8 Q32,24 40,26 Q42,18 46,16 Q54,34 46,48 Q40,58 32,58 Q20,56 18,46 Z"), "#ffffff")
    return s


def stun() -> Svg:
    s = Svg(48, 48)
    s.flat(poly(star_points(24, 24, 22, 9, 5)), "#ffffff")
    return s


def petal() -> Svg:
    s = Svg(32, 32)
    s.flat(path("M16,30 Q2,18 8,6 Q12,2 15,8 L16,10 L17,8 Q20,2 24,6 Q30,18 16,30 Z"), light(SAKURA))
    return s


def firework() -> Svg:
    """A spark of a firework burst: a bright core with four short rays."""
    s = Svg(48, 48)
    s.glow(24, 24, 24, "#ffffff", 0.7)
    s.flat(poly(star_points(24, 24, 20, 4, 4, 45)), "#ffffff")
    s.flat(circle(24, 24, 6), "#ffffff")
    return s


def snowflake() -> Svg:
    s = Svg(32, 32)
    s.glow(16, 16, 16, "#ffffff", 0.8)
    s.flat(circle(16, 16, 6), "#ffffff")
    return s


def raindrop() -> Svg:
    """A rain streak along y; the emitter aligns it with the fall."""
    s = Svg(8, 48)
    s.flat(path("M4,0 Q6,24 5,44 Q4,48 3,44 Q2,24 4,0 Z"), "#ffffff", opacity=0.9)
    return s


SVGS = {"hit": hit, "shatter": shard, "ink": ink_blot, "lightning": lightning, "frost": frost, "fire": fire,
        "stun": stun, "heal": petal, "firework": firework, "snow": snowflake, "rain": raindrop}


def build(out: str) -> dict:
    entries = {}
    for name, fn in SVGS.items():
        rel = f"fx/textures/{name}.svg"
        fn().save(f"{out}/{rel}")
        entries[f"fx.{name}"] = {"type": "texture", "path": rel}
    # Kenney's soft textures; kept in the repo once copied, so a rebuild without the pack keeps them
    for name, src, size in (("smoke", "smoke_04.png", 128), ("spark", "light_01.png", 64)):
        rel = f"fx/textures/{name}.png"
        dst = f"{out}/{rel}"
        if KENNEY_PARTICLES:
            img = Image.open(os.path.join(KENNEY_PARTICLES, src)).convert("RGBA")
            img.resize((size, size), Image.LANCZOS).save(dst, optimize=True)
        if not os.path.exists(dst):
            raise SystemExit(f"{dst} missing: set KENNEY_PARTICLES to the pack's 'PNG (Transparent)' folder")
        entries[f"fx.{name}"] = {"type": "texture", "path": rel}
    return entries
