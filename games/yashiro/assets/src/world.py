"""Ground textures, path strips, map props and the shrine with its upgrades."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from ink import (BAMBOO, BRONZE, DETAIL, FROST, GOLD, INDIGO, INK, OCHRE, PAPER, SAKURA, SKIN,
                 SLATE, STONE, STRAW, VERMILION, WASHI, WOOD, Svg, _rgb, circle, deep, ellipse,
                 light, mix, path, poly, rect, shade)
from people import shide
from towers import blossom, post, roof, shimenawa, STRAW_ROPE


# -- seamless textures ------------------------------------------------------------------
def periodic_noise(n: int, beta: float, seed: int) -> np.ndarray:
    """Noise that tiles: white noise shaped by 1/f^beta in the frequency domain."""
    rng = np.random.default_rng(seed)
    white = rng.standard_normal((n, n))
    fx = np.fft.fftfreq(n)[:, None]
    fy = np.fft.fftfreq(n)[None, :]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1.0
    out = np.real(np.fft.ifft2(np.fft.fft2(white) / f ** beta))
    out -= out.min()
    return out / out.max()


def colourize(v: np.ndarray, stops: list[tuple[float, str]], bands: bool = True) -> np.ndarray:
    """Map 0..1 to colours. With bands, values snap to soft-edged steps: an ink-wash look."""
    img = np.zeros(v.shape + (3,))
    cols = [np.array(_rgb(c), dtype=float) for _, c in stops]
    xs = [x for x, _ in stops]
    if bands:
        k = np.zeros_like(v)
        for i in range(1, len(xs)):
            k += 1 / (1 + np.exp(-(v - xs[i]) * 60))
        lo = np.clip(np.floor(k).astype(int), 0, len(cols) - 1)
        hi = np.clip(lo + 1, 0, len(cols) - 1)
        t = (k - np.floor(k))[..., None]
        img = np.take(np.stack(cols), lo, axis=0) * (1 - t) + np.take(np.stack(cols), hi, axis=0) * t
    else:
        for c in range(3):
            img[..., c] = np.interp(v, xs, [col[c] for col in cols])
    return img


def wrap_draw(img: Image.Image, fn) -> None:
    """Draw so that strokes crossing an edge wrap around (the texture stays seamless)."""
    w, h = img.size
    d = ImageDraw.Draw(img, "RGBA")
    for ox in (-w, 0, w):
        for oy in (-h, 0, h):
            fn(d, ox, oy)


def _rgba(c: str, a: float) -> tuple[int, int, int, int]:
    return _rgb(c) + (round(a * 255),)


def _leaf_points(x: float, y: float, length: float, width: float, angle: float, n: int = 10):
    """An almond (a fallen leaf or a bamboo leaf) along `angle`, as a polygon."""
    c, s = math.cos(angle), math.sin(angle)
    local = []
    for side in (1, -1):
        for i in range(n + 1):
            u = i / n if side > 0 else 1 - i / n
            local.append(((u - 0.5) * length, side * math.sin(u * math.pi) ** 0.8 * width / 2))
    return [(x + lx * c - ly * s, y + lx * s + ly * c) for lx, ly in local]


def _stone_points(x: float, y: float, r: float, rng: np.random.Generator, n: int = 9):
    radii = r * (0.8 + 0.35 * rng.random(n))
    return [(x + math.cos(math.tau * i / n) * radii[i], y + math.sin(math.tau * i / n) * radii[i] * 0.7)
            for i in range(n)]


def _scatter(rng: np.random.Generator, mask: np.ndarray, count: int, size: int) -> list[tuple[float, float]]:
    """count points over the tile, denser where the (periodic) mask is high: decals come in drifts."""
    out: list[tuple[float, float]] = []
    while len(out) < count:
        x, y = rng.uniform(0, size), rng.uniform(0, size)
        if rng.random() < mask[int(y) % mask.shape[0], int(x) % mask.shape[1]] ** 2:
            out.append((x, y))
    return out


SS = 2  # decals are drawn at twice the size and scaled down, for clean edges


def ground(seed: int, stops: list[tuple[float, str]], speck: str, speck2: str, tufts: str | None,
           decals: dict, size: int = 1024) -> Image.Image:
    """A seamless ground tile. At 1024 px it repeats about twice across the board; broad tone
    drifts and drifts of decals (stones, tufts, fallen leaves) hide even that. Contrast stays low
    so yokai and towers are the loudest thing on screen.
    """
    v = periodic_noise(size, 1.25, seed)
    fine = periodic_noise(size, 0.6, seed + 1)
    broad = periodic_noise(size, 2.2, seed + 7)
    base = colourize(np.clip(v * 0.7 + broad * 0.18 + fine * 0.12, 0, 1), stops)
    grain = periodic_noise(size, 0.15, seed + 2)
    base *= (0.965 + 0.05 * grain + 0.04 * (broad - 0.5))[..., None]
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").resize((size * SS, size * SS),
                                                                                 Image.BILINEAR)
    rng = np.random.default_rng(seed + 3)
    mask = periodic_noise(size, 1.6, seed + 11)
    big = size * SS

    sp, sp2 = _rgba(speck, 0.4), _rgba(speck2, 0.55)
    marks = [(x * SS, y * SS, rng.uniform(1.2, 3.0) * SS, rng.random() < 0.5)
             for x, y in _scatter(rng, 1 - mask * 0.5, 900, size)]

    def specks(d, ox, oy):
        for x, y, r, alt in marks:
            d.ellipse([x + ox - r, y + oy - r * 0.7, x + ox + r, y + oy + r * 0.7], fill=sp2 if alt else sp)

    wrap_draw(img, specks)

    stone_fill = decals.get("stone")
    if stone_fill:
        stones = [(x * SS, y * SS, rng.uniform(4, 11) * SS) for x, y in _scatter(rng, mask, decals.get("stones", 70), size)]
        shapes = [_stone_points(x, y, r, rng) for x, y, r in stones]
        sh, fill, lit = _rgba(INDIGO, 0.16), _rgba(stone_fill, 0.85), _rgba(light(stone_fill), 0.5)
        edge = _rgba(mix(stone_fill, INK, 0.5), 0.5)

        def pebbles(d, ox, oy):
            for (x, y, r), pts_ in zip(stones, shapes):
                d.ellipse([x + ox - r * 1.1, y + oy - r * 0.2, x + ox + r * 1.2, y + oy + r * 0.9], fill=sh)
                p = [(px + ox, py + oy) for px, py in pts_]
                d.polygon(p, fill=fill, outline=edge, width=SS)
                d.ellipse([x + ox - r * 0.55, y + oy - r * 0.5, x + ox, y + oy - r * 0.15], fill=lit)

        wrap_draw(img, pebbles)

    for kind in ("leaf", "bamboo_leaf"):
        colours = decals.get(kind)
        if not colours:
            continue
        n = decals.get(kind + "s", 90)
        leaves = []
        for x, y in _scatter(rng, mask, n, size):
            if kind == "leaf":
                ln, wd = rng.uniform(7, 12), rng.uniform(4, 7)
            else:
                ln, wd = rng.uniform(18, 28), rng.uniform(3.5, 5)
            col = colours[int(rng.integers(len(colours)))]
            leaves.append((_leaf_points(x * SS, y * SS, ln * SS, wd * SS, rng.uniform(0, math.pi)), col))

        def draw_leaves(d, ox, oy, leaves=leaves):
            for pts_, col in leaves:
                d.polygon([(px + ox, py + oy) for px, py in pts_], fill=_rgba(col, 0.75),
                          outline=_rgba(mix(col, INK, 0.45), 0.45), width=SS)

        wrap_draw(img, draw_leaves)

    if tufts:
        tc = _rgba(tufts, 0.6)
        tc2 = _rgba(mix(tufts, WASHI, 0.25), 0.55)
        tf = [(x * SS, y * SS, rng.uniform(6, 11) * SS, int(rng.integers(3, 6)))
              for x, y in _scatter(rng, mask, decals.get("tufts", 260), size)]

        def grass(d, ox, oy):
            for x, y, hgt, n in tf:
                for i in range(n):
                    dx = (i - (n - 1) / 2) * 2.2 * SS
                    d.line([x + ox + dx * 0.3, y + oy, x + ox + dx * 1.4, y + oy - hgt + abs(dx) * 0.8],
                           fill=tc if i % 2 else tc2, width=SS + 1)

        wrap_draw(img, grass)
    return img.resize((size, size), Image.LANCZOS)


def path_strip(kind: str, seed: int, w: int = 512, h: int = 128) -> Image.Image:
    """A horizontal strip for a Line2D in tile mode: seamless along x, worn soft edges on y.

    The path is trodden earth (or flagstones) whose edge thins out into the ground: no ink line,
    a darker band of packed earth just inside, then a ragged fade with stray pebbles.
    """
    rng = np.random.default_rng(seed)
    noise2d = periodic_noise(w, 1.1, seed)[:h, :]
    y = np.arange(h)[:, None] / (h - 1)
    wobble = ((periodic_noise(w, 1.8, seed + 5)[0][None, :] - 0.5) * 0.16
              + (periodic_noise(w, 0.9, seed + 6)[3][None, :] - 0.5) * 0.08)
    dist = np.abs(y - 0.5) * 2 + wobble
    if kind == "dirt":
        col = colourize(noise2d, [(0.0, mix(WASHI, OCHRE, 0.42)), (0.55, mix(WASHI, OCHRE, 0.3)),
                                  (0.8, mix(WASHI, GOLD, 0.2))])
        worn = np.array(_rgb(mix(OCHRE, INK, 0.3)), dtype=float)
        ruts = sum(np.exp(-((y - c) / 0.035) ** 2) for c in (0.36, 0.64)) * (0.6 + 0.4 * noise2d)
        col = col * (1 - ruts[..., None] * 0.1) + worn * ruts[..., None] * 0.1
    elif kind == "snow":
        # trodden snow: greyer and bluer than the fresh snow either side, with two worn ruts
        col = colourize(noise2d, [(0.0, mix(FROST, STONE, 0.45)), (0.55, mix(WASHI, FROST, 0.45)),
                                  (0.8, mix(PAPER, FROST, 0.3))])
        worn = np.array(_rgb(mix(FROST, INDIGO, 0.35)), dtype=float)
        ruts = sum(np.exp(-((y - c) / 0.04) ** 2) for c in (0.38, 0.62)) * (0.6 + 0.4 * noise2d)
        col = col * (1 - ruts[..., None] * 0.16) + worn * ruts[..., None] * 0.16
    else:
        col = colourize(noise2d, [(0.0, mix(STONE, WASHI, 0.15)), (0.5, mix(STONE, WASHI, 0.3)),
                                  (0.85, light(STONE))])
        worn = np.array(_rgb(mix(STONE, OCHRE, 0.3)), dtype=float)
    band = np.clip(1 - np.abs(dist - 0.74) / 0.16, 0, 1) ** 1.5 * (0.3 if kind == "dirt" else 0.2)
    col = col * (1 - band[..., None]) + worn * band[..., None]
    grit = periodic_noise(w, 0.3, seed + 9)[:h, :]
    alpha = np.clip((0.96 - dist) / 0.2 + (grit - 0.5) * 0.9, 0, 1)
    alpha = alpha * alpha * (3 - 2 * alpha)
    rgba = np.dstack([np.clip(col, 0, 255), alpha * 255]).astype(np.uint8)
    img = Image.fromarray(rgba, "RGBA").resize((w * SS, h * SS), Image.BILINEAR)
    d = ImageDraw.Draw(img, "RGBA")
    pebble, edge = mix(STONE, INK, 0.15), mix(STONE, INK, 0.55)
    if kind == "stone":
        lc = _rgba(mix(STONE, INK, 0.45), 0.75)
        rows = [(0.24, 0.5), (0.5, 0.76)]
        for ri, (y0, y1) in enumerate(rows):
            x = (ri * 40) % 64
            while x < w + 64:
                for ox in (-w, 0):
                    d.line([(x + ox) * SS, y0 * h * SS, (x + ox) * SS, y1 * h * SS], fill=lc, width=3 * SS)
                x += 64
            d.line([0, y1 * h * SS, w * SS, y1 * h * SS], fill=lc, width=3 * SS)
        d.line([0, 0.24 * h * SS, w * SS, 0.24 * h * SS], fill=lc, width=3 * SS)
    for _ in range(90):
        x = rng.uniform(0, w)
        side = rng.choice([-1, 1])
        if rng.random() < 0.5:  # stray pebbles out at the ragged edge
            yy = 0.5 + side * rng.uniform(0.34, 0.46)
        else:
            yy = rng.uniform(0.22, 0.78)
        r = rng.uniform(1.4, 3.6)
        for ox in (-w, 0, w):
            box = [(x + ox - r) * SS, (yy * h - r * 0.7) * SS, (x + ox + r) * SS, (yy * h + r * 0.7) * SS]
            d.ellipse(box, fill=_rgba(pebble, 0.85), outline=_rgba(edge, 0.6), width=SS)
    return img.resize((w, h), Image.LANCZOS)


def light_point(size: int = 256) -> Image.Image:
    """The texture for a PointLight2D: white, full at the centre, smooth to nothing at the rim."""
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - (size - 1) / 2, y - (size - 1) / 2) / (size / 2)
    a = np.clip(1 - r, 0, 1) ** 2
    rgba = np.dstack([np.full((size, size, 3), 255.0), a * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def lantern_glow(size: int = 256) -> Image.Image:
    """The halo drawn over a lit lantern (additive): a warm core fading out through gold."""
    y, x = np.mgrid[0:size, 0:size]
    r = np.hypot(x - (size - 1) / 2, y - (size - 1) / 2) / (size / 2)
    core = np.array(_rgb(PAPER), dtype=float)
    warm = np.array(_rgb(GOLD), dtype=float)
    t = np.clip(r / 0.45, 0, 1)[..., None]
    col = core * (1 - t) + warm * t
    a = np.clip(1 - r, 0, 1) ** 2.2 * 0.9
    rgba = np.dstack([col, a * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def fog(size: int = 512, seed: int = 41) -> Image.Image:
    """Night mist that tiles both ways, to scroll slowly over the board: white, alpha in drifts."""
    v = periodic_noise(size, 1.7, seed) * 0.75 + periodic_noise(size, 1.0, seed + 1) * 0.25
    a = np.clip((v - 0.38) / 0.45, 0, 1)
    a = a * a * (3 - 2 * a) * 0.7
    rgba = np.dstack([np.full((size, size, 3), 255.0), a * 255]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


# -- props --------------------------------------------------------------------------------
def bamboo() -> Svg:
    s = Svg(170, 320)
    s.shadow(85, 306, 60, 12)
    stalks = [(52, 306, 18, -3, mix(BAMBOO, INDIGO, 0.25)), (120, 306, 16, 4, mix(BAMBOO, INDIGO, 0.25)),
              (78, 312, 22, -1, BAMBOO), (104, 310, 19, 2, light(BAMBOO))]
    for x, base, wdt, lean, col in stalks:
        top = 14 + (x % 30)
        d = f"M{x - wdt / 2},{base} L{x - wdt / 2 + lean * 6},{top} L{x + wdt / 2 + lean * 6},{top} L{x + wdt / 2},{base} Z"
        s.solid(path(d), col, rim=4, lit=light(col))
        for i, y in enumerate(range(base - 50, top, -52)):
            t = (base - y) / (base - top)
            cx = x + lean * 6 * t
            s.line(f"M{cx - wdt / 2 - 1},{y} Q{cx},{y + 4} {cx + wdt / 2 + 1},{y}", 3.5, INK)
            if i % 2 == 0:
                side = 1 if (x + i) % 2 else -1
                lx = cx + side * wdt / 2
                leaf = (f"M{lx},{y - 2} Q{lx + side * 22},{y - 16} {lx + side * 46},{y - 8} "
                        f"Q{lx + side * 22},{y - 2} {lx},{y - 2} Z")
                s.solid(path(leaf), mix(BAMBOO, GOLD, 0.15), rim=2, line=3)
    return s


def lantern() -> Svg:
    s = Svg(100, 170)
    s.shadow(50, 160, 34, 8)
    s.solid(path("M24,160 L30,148 L70,148 L76,160 Z"), STONE, rim=3, lit=light(STONE))
    s.solid(rect(42, 92, 16, 58, 2), STONE, rim=3, lit=light(STONE))
    s.solid(rect(26, 84, 48, 10, 2), STONE, rim=2.5)
    s.glow(50, 70, 34, GOLD, 0.6)
    s.solid(rect(30, 54, 40, 30, 2), STONE, rim=3, lit=light(STONE))
    s.solid(rect(38, 60, 24, 18, 1), mix(GOLD, WASHI, 0.35), rim=0, line=3)
    s.flat(circle(50, 69, 5), PAPER, opacity=0.9)
    s.solid(path("M12,56 Q50,40 88,56 Q70,30 50,24 Q30,30 12,56 Z"), STONE, rim=4, lit=light(STONE))
    s.solid(circle(50, 20, 7), STONE, rim=2)
    return s


def torii(w: int = 230, h: int = 210, rope: bool = False) -> Svg:
    s = Svg(w, h)
    cx = w / 2
    s.shadow(cx - w * 0.3, h - 8, 18, 5)
    s.shadow(cx + w * 0.3, h - 8, 18, 5)
    for sx in (-1, 1):
        x = cx + sx * w * 0.3
        s.solid(path(f"M{x - 9},{h - 8} L{x - 7 + sx * -2},{h * 0.22} L{x + 7 + sx * -2},{h * 0.22} L{x + 9},{h - 8} Z"),
                VERMILION, rim=4, lit=light(VERMILION))
        s.solid(rect(x - 11, h - 22, 22, 14, 2), INK, rim=0, line=3)
    s.solid(rect(cx - w * 0.4, h * 0.3, w * 0.8, 12, 2), VERMILION, rim=3, lit=light(VERMILION))
    s.solid(rect(cx - 8, h * 0.17, 16, h * 0.14, 1), VERMILION, rim=2)
    d = (f"M6,{h * 0.12} Q{cx},{h * 0.2} {w - 6},{h * 0.12} L{w - 14},{h * 0.2} Q{cx},{h * 0.27} 14,{h * 0.2} Z")
    s.solid(path(d), VERMILION, rim=3, lit=light(VERMILION))
    d2 = (f"M2,{h * 0.06} Q{cx},{h * 0.15} {w - 2},{h * 0.06} L{w - 8},{h * 0.12} Q{cx},{h * 0.2} 8,{h * 0.12} Z")
    s.solid(path(d2), INK, rim=0, line=3)
    if rope:
        shimenawa(s, cx - w * 0.3 + 10, cx + w * 0.3 - 10, h * 0.42, 8, 3)
    return s


def rock() -> Svg:
    s = Svg(130, 90)
    s.shadow(64, 78, 56, 10)
    s.solid(path("M10,78 Q6,52 26,40 Q40,18 70,22 Q100,24 114,48 Q124,66 116,80 Q60,86 10,78 Z"), STONE, rim=7,
            lit=light(STONE))
    s.line("M48,30 Q56,46 50,62 M82,30 Q78,40 88,50", 2.5, deep(STONE), 0.7)
    moss = mix(BAMBOO, STONE, 0.2)
    s.solid(path("M26,40 Q40,18 70,22 Q90,24 98,32 Q80,34 66,30 Q46,30 34,44 Z"), moss, rim=2, line=3)
    return s


def house() -> Svg:
    s = Svg(240, 200)
    s.shadow(120, 188, 108, 12)
    s.solid(rect(30, 96, 180, 88, 2), mix(WASHI, GOLD, 0.12), rim=5, lit=PAPER)
    for x in (30, 90, 150, 210):
        post(s, x, 96, 186, 10)
    s.solid(rect(26, 132, 188, 8, 1), WOOD, rim=2)
    for x0 in (40, 100, 160):
        for i in range(4):
            s.line(f"M{x0 + 5 + i * 10},{144} L{x0 + 5 + i * 10},{180}", 3, WOOD)
    s.solid(rect(42, 104, 40, 22, 1), mix(GOLD, WASHI, 0.5), rim=0, line=3)
    s.line("M62,104 L62,126 M42,115 L82,115", 2, WOOD)
    s.solid(rect(158, 104, 40, 22, 1), mix(GOLD, WASHI, 0.5), rim=0, line=3)
    s.line("M178,104 L178,126 M158,115 L198,115", 2, WOOD)
    # noren curtain over the door
    s.solid(path("M100,98 L140,98 L140,124 L132,124 L130,112 L122,124 L118,124 L110,112 L108,124 L100,124 Z"), INDIGO,
            rim=2, line=3)
    s.flat(circle(120, 108, 4), PAPER)
    roof(s, 120, 96, 220, 52, SLATE)
    return s


def bridge() -> Svg:
    s = Svg(300, 140)
    s.shadow(150, 124, 136, 12)
    s.solid(path("M8,120 Q150,40 292,120 L292,132 Q150,56 8,132 Z"), WOOD, rim=3, lit=light(WOOD))
    s.solid(path("M14,112 Q150,30 286,112 L286,120 Q150,40 14,120 Z"), mix(WOOD, WASHI, 0.3), rim=2, line=3)
    for i in range(1, 12):
        t = i / 12
        x = 14 + 272 * t
        y = 112 - 82 * 4 * t * (1 - t) * 0.98
        s.line(f"M{x},{y} L{x - 2},{y + 8}", 2, WOOD, 0.8)
    for i in range(7):
        t = (i + 0.5) / 7
        x = 14 + 272 * t
        y = 112 - 82 * 4 * t * (1 - t)
        post(s, x, y - 34, y + 2, 7, VERMILION)
        if i in (0, 6):
            s.solid(path(f"M{x - 6},{y - 34} Q{x},{y - 48} {x + 6},{y - 34} Z"), GOLD, rim=0, line=3)
    d = "M14,76 Q150,-6 286,76"
    s.line(d, 11, INK)
    s.line(d, 6, VERMILION)
    return s


def pine() -> Svg:
    s = Svg(180, 220)
    s.shadow(90, 208, 66, 12)
    s.solid(path("M82,208 Q78,160 70,140 Q90,120 98,140 Q94,170 100,208 Z"), WOOD, rim=3, lit=light(WOOD))
    s.line("M84,180 Q90,170 86,160 M92,196 L96,186", 2, deep(WOOD))
    needles = mix(BAMBOO, INDIGO, 0.35)
    for cx, cy, w in ((90, 136, 150), (70, 96, 110), (112, 82, 100), (92, 48, 90)):
        d = (f"M{cx - w / 2},{cy} Q{cx - w / 2 + 4},{cy - 22} {cx - w * 0.25},{cy - 20} Q{cx - w * 0.1},{cy - 34} "
             f"{cx + w * 0.1},{cy - 26} Q{cx + w * 0.3},{cy - 32} {cx + w * 0.38},{cy - 16} Q{cx + w / 2 + 4},{cy - 8} "
             f"{cx + w / 2},{cy} Q{cx},{cy + 10} {cx - w / 2},{cy} Z")
        s.solid(path(d), needles, rim=5, lit=light(needles))
        for i in range(-2, 3):
            s.line(f"M{cx + i * w * 0.15},{cy - 6} q4,-6 8,0", 2, light(needles), 0.7)
    return s


def grass() -> Svg:
    s = Svg(80, 50)
    c = mix(BAMBOO, GOLD, 0.15)
    for x, h, lean in ((20, 30, -10), (32, 40, -4), (42, 44, 2), (52, 36, 8), (62, 26, 12)):
        s.solid(path(f"M{x - 4},46 Q{x + lean * 0.3},{46 - h * 0.6} {x + lean},{46 - h} Q{x + lean * 0.4},{46 - h * 0.4} {x + 4},46 Z"),
                c, rim=1.5, line=3)
    return s


# -- the shrine and its upgrades ---------------------------------------------------------
def shrine_base() -> Svg:
    s = Svg(320, 300)
    cx = 160
    s.shadow(cx, 286, 150, 16)
    for i, (w, y) in enumerate(((300, 270), (270, 256), (240, 242))):
        s.solid(rect(cx - w / 2, y, w, 16, 2), STONE, rim=3, lit=light(STONE))
    s.solid(rect(cx - 110, 150, 220, 94, 2), mix(WASHI, GOLD, 0.15), rim=6, lit=PAPER)
    for x in (cx - 110, cx - 55, cx, cx + 55, cx + 110):
        post(s, x, 140, 244, 12, VERMILION)
    for x0 in (cx - 50, cx + 5):
        for i in range(5):
            s.line(f"M{x0 + 5 + i * 9},{176} L{x0 + 5 + i * 9},{236}", 2.5, WOOD)
    s.solid(rect(cx - 116, 166, 232, 9, 2), VERMILION, rim=2)
    # offering box and bell rope
    s.solid(rect(cx - 34, 214, 68, 28, 2), WOOD, rim=3, lit=light(WOOD))
    for i in range(6):
        s.line(f"M{cx - 28 + i * 11},{218} L{cx - 28 + i * 11},{226}", 2.5, INK)
    s.line(f"M{cx},{146} Q{cx + 6},{180} {cx},{210}", 8, INK)
    s.line(f"M{cx},{146} Q{cx + 6},{180} {cx},{210}", 4, mix(VERMILION, WASHI, 0.3))
    s.solid(circle(cx, 150, 9), GOLD, rim=2, lit=light(GOLD))
    shimenawa(s, cx - 104, cx + 104, 146, 10, 5)
    roof(s, cx, 142, 290, 82, SLATE, GOLD)
    # chigi: crossed beams on the ridge
    for sx in (-1, 1):
        x = cx + sx * 80
        s.line(f"M{x - 12},{40} L{x + 12},{68} M{x + 12},{40} L{x - 12},{68}", 9, INK)
        s.line(f"M{x - 12},{40} L{x + 12},{68} M{x + 12},{40} L{x - 12},{68}", 4.5, GOLD)
    return s


def lanterns_pair() -> Svg:
    s = Svg(240, 200)
    s.shadow(120, 190, 104, 10)
    post(s, 30, 30, 190, 10)
    post(s, 210, 30, 190, 10)
    s.solid(rect(16, 28, 208, 10, 2), WOOD, rim=2)
    for x in (70, 120, 170):
        s.line(f"M{x},38 L{x},56", 3, INK)
        s.glow(x, 86, 34, GOLD, 0.55)
        s.solid(ellipse(x, 86, 20, 30), VERMILION, rim=5, lit=light(VERMILION))
        for y in (70, 86, 102):
            s.line(f"M{x - 18},{y} Q{x},{y + 4} {x + 18},{y}", 1.6, deep(VERMILION), 0.7)
        s.solid(rect(x - 11, 54, 22, 6, 1.5), INK, rim=0, line=2)
        s.solid(rect(x - 11, 113, 22, 6, 1.5), INK, rim=0, line=2)
        s.solid(circle(x, 86, 8), PAPER, rim=0, line=2.5)
    return s


def komainu() -> Svg:
    s = Svg(150, 150)
    s.shadow(75, 140, 60, 10)
    s.solid(rect(24, 112, 102, 26, 3), STONE, rim=3, lit=light(STONE))
    st = mix(STONE, WASHI, 0.25)
    s.solid(path("M38,112 Q32,80 50,64 Q66,52 86,60 Q104,72 104,96 L110,112 Z"), st, rim=6, lit=light(st))
    s.solid(path("M30,96 Q18,80 26,62 Q36,74 40,90 Z"), st, rim=2, line=4)
    for i in range(3):
        s.solid(circle(26 + i * 2, 66 + i * 10, 7), st, rim=1.5, line=3.5)
    s.solid(circle(86, 50, 24), st, rim=5, lit=light(st))
    for i, (x, y) in enumerate(((66, 36), (74, 28), (86, 26), (98, 30), (106, 40))):
        s.solid(circle(x, y, 7), deep(st), rim=0, line=3)
    s.solid(circle(80, 48, 4.5), PAPER, rim=0, line=2)
    s.solid(circle(96, 48, 4.5), PAPER, rim=0, line=2)
    s.flat(circle(81, 49, 2), INK)
    s.flat(circle(97, 49, 2), INK)
    s.solid(path("M78,60 Q88,72 102,60 Q90,64 78,60 Z"), deep(st), rim=0, line=3)
    s.solid(path("M72,64 Q90,82 106,64 L104,70 Q90,86 74,70 Z"), VERMILION, rim=1.5, line=3)
    s.solid(circle(64, 112, 9), st, rim=2)
    s.solid(circle(98, 112, 9), st, rim=2)
    return s


def sakura_tree() -> Svg:
    s = Svg(240, 260)
    s.shadow(120, 248, 90, 14)
    s.solid(path("M106,248 Q110,190 96,150 L110,146 Q120,180 126,150 L140,150 Q130,200 134,248 Z"), WOOD, rim=4,
            lit=light(WOOD))
    s.line("M118,170 Q100,130 70,120 M128,160 Q150,120 180,110", 9, INK)
    s.line("M118,170 Q100,130 70,120 M128,160 Q150,120 180,110", 5, WOOD)
    pink = SAKURA
    for cx, cy, r in ((70, 110, 46), (170, 100, 50), (120, 74, 58), (96, 130, 34), (150, 134, 36), (120, 40, 34)):
        s.solid(circle(cx, cy, r), pink, rim=6, lit=light(pink))
    for x, y in ((60, 96), (90, 60), (150, 70), (176, 120), (120, 30), (100, 116), (140, 108), (190, 90)):
        blossom(s, x, y, 6)
    for x, y, r in ((40, 200, 12), (190, 214, -20), (160, 236, 40), (70, 232, 0)):
        with s.at(x, y, rot=r):
            s.solid(ellipse(0, 0, 5, 3), pink, rim=0, line=2)
    return s


def ema_rack() -> Svg:
    s = Svg(220, 170)
    s.shadow(110, 162, 96, 8)
    post(s, 20, 30, 162, 9)
    post(s, 200, 30, 162, 9)
    roof(s, 110, 28, 220, 20, SLATE)
    for row, y in enumerate((48, 96)):
        s.solid(rect(16, y - 4, 188, 6, 1.5), WOOD, rim=0, line=3)
        for i in range(6):
            x = 30 + i * 30 + (row * 12)
            if x > 192:
                continue
            ex = path(f"M{x - 12},{y + 8} L{x - 12},{y + 30} L{x + 12},{y + 30} L{x + 12},{y + 8} L{x},{y + 2} Z")
            s.solid(ex, mix(WOOD, WASHI, 0.55), rim=2, line=3)
            s.line(f"M{x - 5},{y + 14} L{x + 5},{y + 14} M{x - 4},{y + 20} L{x + 3},{y + 20}", 2, INK, 0.7)
            s.flat(circle(x, y + 25, 2.5), VERMILION)
    return s


def omikuji_rack() -> Svg:
    s = Svg(200, 160)
    s.shadow(100, 152, 86, 8)
    post(s, 24, 40, 152, 9)
    post(s, 176, 40, 152, 9)
    for y in (52, 88, 124):
        d = f"M20,{y} L180,{y}"
        s.line(d, 8, INK)
        s.line(d, 4, STRAW_ROPE)
        for i in range(9):
            x = 34 + i * 16 + (y % 3) * 2
            with s.at(x, y, rot=(i * 37 % 20) - 10):
                s.solid(path("M-4,-8 L4,-8 L6,0 L4,8 L-4,8 L-6,0 Z"), PAPER, rim=1, line=2.5)
    return s


def saisen_box() -> Svg:
    s = Svg(160, 120)
    s.shadow(80, 110, 72, 8)
    s.solid(path("M14,40 L146,40 L134,108 L26,108 Z"), WOOD, rim=4, lit=light(WOOD))
    s.solid(rect(10, 32, 140, 12, 2), mix(WOOD, INK, 0.2), rim=2)
    for i in range(9):
        s.line(f"M{24 + i * 14},{36} L{24 + i * 14},{44}", 3, INK)
    s.solid(rect(52, 66, 56, 24, 2), mix(WOOD, WASHI, 0.35), rim=0, line=3)
    s.flat(circle(80, 78, 6), GOLD)
    return s


_GROVE = mix(BAMBOO, WASHI, 0.48)
_PASS = mix(INDIGO, BAMBOO, 0.32)
_TOWN = mix(WASHI, OCHRE, 0.32)
# Decal colours are the ground's own tone pulled a little toward a palette colour, so they add
# texture without adding contrast.
GROUNDS = {
    "bamboo_grove": dict(seed=11, stops=[(0.0, mix(BAMBOO, WASHI, 0.38)), (0.45, _GROVE),
                                         (0.75, mix(BAMBOO, WASHI, 0.56)), (0.92, mix(WASHI, BAMBOO, 0.36))],
                         speck=mix(BAMBOO, INK, 0.3), speck2=mix(WASHI, GOLD, 0.3), tufts=mix(BAMBOO, INDIGO, 0.15),
                         decals={"stone": mix(_GROVE, STONE, 0.55), "stones": 50,
                                 "bamboo_leaf": [mix(_GROVE, STRAW, 0.55), mix(_GROVE, GOLD, 0.35),
                                                 mix(_GROVE, BAMBOO, 0.5)], "bamboo_leafs": 170,
                                 "tufts": 240}),
    "mountain_pass": dict(seed=23, stops=[(0.0, mix(INDIGO, BAMBOO, 0.25)), (0.45, _PASS),
                                          (0.75, mix(INDIGO, BAMBOO, 0.38)), (0.92, mix(INDIGO, FROST, 0.22))],
                          speck=mix(INDIGO, INK, 0.4), speck2=mix(INDIGO, FROST, 0.35), tufts=mix(INDIGO, BAMBOO, 0.55),
                          decals={"stone": mix(_PASS, STONE, 0.45), "stones": 110,
                                  "leaf": [mix(_PASS, OCHRE, 0.4), mix(_PASS, VERMILION, 0.3)], "leafs": 90,
                                  "tufts": 200}),
    "castle_town": dict(seed=37, stops=[(0.0, mix(WASHI, OCHRE, 0.4)), (0.45, _TOWN),
                                        (0.75, mix(WASHI, OCHRE, 0.25)), (0.92, mix(WASHI, STONE, 0.3))],
                        speck=mix(STONE, INK, 0.25), speck2=PAPER, tufts=mix(_TOWN, BAMBOO, 0.45),
                        decals={"stone": mix(_TOWN, STONE, 0.6), "stones": 90,
                                "leaf": [mix(_TOWN, SAKURA, 0.6), mix(_TOWN, VERMILION, 0.3)], "leafs": 70,
                                "tufts": 60}),
}

PROPS = {"bamboo": bamboo, "lantern": lantern, "torii": torii, "rock": rock, "house": house,
         "bridge": bridge, "pine": pine, "grass": grass}

SHRINE = {"base": shrine_base, "torii": lambda: torii(300, 260, True), "lanterns": lanterns_pair,
          "komainu": komainu, "sakura": sakura_tree, "ema": ema_rack, "omikuji": omikuji_rack,
          "saisen": saisen_box}


# where the glowing props hold their light, in texture pixels, for a night board's PointLight2Ds
LIGHTS = {"lantern": [[50, 69]], "shrine.lanterns": [[70, 86], [120, 86], [170, 86]]}


def _bottom_anchor(s: Svg) -> list[int]:
    return [s.w // 2, s.h - 10]


def build(out: str) -> dict:
    import os
    entries = {}
    os.makedirs(f"{out}/maps", exist_ok=True)
    for mid, spec in GROUNDS.items():
        rel = f"maps/{mid}_ground.png"
        ground(**spec).save(f"{out}/{rel}", optimize=True)
        entries[f"map.{mid}.ground"] = {"type": "texture", "path": rel, "repeat": True}
    for kind, seed in (("dirt", 5), ("stone", 9)):
        rel = f"maps/path_{kind}.png"
        path_strip(kind, seed).save(f"{out}/{rel}", optimize=True)
        entries[f"map.path.{kind}"] = {"type": "texture", "path": rel, "repeat": True}
    fog().save(f"{out}/maps/fog.png", optimize=True)
    entries["map.fog"] = {"type": "texture", "path": "maps/fog.png", "repeat": True}
    os.makedirs(f"{out}/sprites/light", exist_ok=True)
    light_point().save(f"{out}/sprites/light/point.png", optimize=True)
    lantern_glow().save(f"{out}/sprites/light/lantern.png", optimize=True)
    entries["light.point"] = {"type": "texture", "path": "sprites/light/point.png"}
    entries["light.lantern"] = {"type": "texture", "path": "sprites/light/lantern.png"}
    for name, fn in PROPS.items():
        s = fn()
        rel = f"sprites/props/{name}.svg"
        s.save(f"{out}/{rel}")
        entries[f"map.prop.{name}"] = {"type": "texture", "path": rel, "anchor": _bottom_anchor(s)}
        if name in LIGHTS:
            entries[f"map.prop.{name}"]["lights"] = LIGHTS[name]
    for name, fn in SHRINE.items():
        s = fn()
        rel = f"sprites/shrine/{name}.svg"
        s.save(f"{out}/{rel}")
        entries[f"shrine.{name}"] = {"type": "texture", "path": rel, "anchor": _bottom_anchor(s)}
        if f"shrine.{name}" in LIGHTS:
            entries[f"shrine.{name}"]["lights"] = LIGHTS[f"shrine.{name}"]
    return entries
