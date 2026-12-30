"""Primitives for Yashiro's ink-and-paper sprites.

Every sprite is built from these so that line weight, palette and lighting stay identical:
outlines are LINE px of ink, details DETAIL px, light comes from the upper left, and the
shade is the fill pulled toward indigo night, never toward black. See ../style.md.
"""

from __future__ import annotations

import math
import os
import re
from contextlib import contextmanager

INDIGO = "#1f2a44"
WASHI = "#f3ead8"
VERMILION = "#d8432e"
BAMBOO = "#5f8f3e"
GOLD = "#e0b341"
INK = "#22201d"
SAKURA = "#f2b8c6"
FROST = "#9fd3e6"

LINE = 5.0
DETAIL = 3.0


def _rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#%02x%02x%02x" % (
        round(ra + (rb - ra) * t),
        round(ga + (gb - ga) * t),
        round(ba + (bb - ba) * t),
    )


def shade(c: str) -> str:
    return mix(c, INDIGO, 0.32)


def deep(c: str) -> str:
    return mix(c, INK, 0.5)


def light(c: str) -> str:
    return mix(c, WASHI, 0.5)


# Derived tones. Every colour in a sprite is a palette colour or one of these mixes.
STONE = mix(WASHI, INK, 0.38)
WOOD = mix(VERMILION, INK, 0.55)
BRONZE = mix(GOLD, INK, 0.35)
SLATE = mix(INDIGO, INK, 0.25)
STRAW = mix(GOLD, WASHI, 0.45)
SKIN = mix(WASHI, SAKURA, 0.45)
OCHRE = mix(GOLD, VERMILION, 0.35)
PAPER = mix(WASHI, "#ffffff", 0.35)


def f(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def pts(points) -> str:
    return " ".join(f"{f(x)},{f(y)}" for x, y in points)


class Svg:
    """One sprite. Geometry is given as SVG element strings without paint, e.g. path('M…')."""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.defs: list[str] = []
        self.body: list[str] = []
        self._n = 0

    k = 1.0  # current scale, so scaled parts keep the same outline width on screen
    # A sprite meant for the dissolve shader leaves out the ground shadow and the glows: they
    # are not matter, and a soft gradient breaking up into blots reads as a smudge.
    shadows = True
    glows = True

    @contextmanager
    def at(self, x: float, y: float, s: float = 1.0, rot: float = 0.0, flip: bool = False,
           opacity: float = 1.0):
        start = len(self.body)
        outer = self.k
        self.k = outer * s
        try:
            yield
        finally:
            self.k = outer
            inner = "".join(self.body[start:])
            del self.body[start:]
            sx = -s if flip else s
            t = f"translate({f(x)},{f(y)})"
            if rot:
                t += f" rotate({f(rot)})"
            if s != 1 or flip:
                t += f" scale({f(sx)},{f(s)})"
            op = f' opacity="{f(opacity)}"' if opacity < 1 else ""
            self.body.append(f'<g transform="{t}"{op}>{inner}</g>')

    @contextmanager
    def clip(self, geo: str):
        """Draw inside a clip shape (geometry as for solid), e.g. a portrait inside a circle."""
        start = len(self.body)
        try:
            yield
        finally:
            inner = "".join(self.body[start:])
            del self.body[start:]
            cid = self.uid("k")
            self.defs.append(f'<clipPath id="{cid}">{geo}</clipPath>')
            self.body.append(f'<g clip-path="url(#{cid})">{inner}</g>')

    def embed(self, other: "Svg", x: float = 0, y: float = 0, s: float = 1.0, flip: bool = False,
              tint: str | None = None, opacity: float = 1.0) -> None:
        """Draw another sprite into this one, its (0, 0) at (x, y). Its ids are renamed so they
        cannot clash. With tint, every fill and stroke becomes that colour: a silhouette.
        """
        tag = self.uid("e")
        defs = re.sub(r'id="([^"]+)"', lambda m: f'id="{tag}{m.group(1)}"', "".join(other.defs))
        body = "".join(other.body)
        defs = re.sub(r"url\(#([^)]+)\)", lambda m: f"url(#{tag}{m.group(1)})", defs)
        body = re.sub(r"url\(#([^)]+)\)", lambda m: f"url(#{tag}{m.group(1)})", body)
        if tint:
            body = re.sub(r'(fill|stroke)="#[0-9a-fA-F]{6}"', lambda m: f'{m.group(1)}="{tint}"', body)
            defs = re.sub(r'stop-color="#[0-9a-fA-F]{6}"', f'stop-color="{tint}"', defs)
        self.defs.append(defs)
        sx = -s if flip else s
        op = f' opacity="{f(opacity)}"' if opacity < 1 else ""
        self.body.append(f'<g transform="translate({f(x)},{f(y)}) scale({f(sx)},{f(s)})"{op}>{body}</g>')

    def uid(self, prefix: str = "c") -> str:
        self._n += 1
        return f"{prefix}{self._n}"

    def raw(self, s: str) -> None:
        self.body.append(s)

    def group(self, inner: list[str] | str, transform: str = "", opacity: float = 1.0) -> None:
        attrs = ""
        if transform:
            attrs += f' transform="{transform}"'
        if opacity < 1:
            attrs += f' opacity="{f(opacity)}"'
        content = inner if isinstance(inner, str) else "".join(inner)
        self.body.append(f"<g{attrs}>{content}</g>")

    # -- painting -----------------------------------------------------------------------
    def solid(self, geo: str, fill: str, *, rim: float = 6.0, line: float = LINE,
              lit: str | None = None, ink: str = INK, shade_to: str | None = None) -> None:
        """A filled, outlined shape with the house lighting: a shaded rim on the lower right.

        rim is how far the lit fill is pushed toward the light; 0 gives a flat shape.
        """
        rim /= self.k
        line /= self.k
        if rim > 0:
            cid = self.uid()
            self.defs.append(f'<clipPath id="{cid}">{geo}</clipPath>')
            self.body.append(paint(geo, shade_to or shade(fill)))
            shifted = f'<g transform="translate({f(-rim)},{f(-rim)})">{paint(geo, fill)}</g>'
            if lit:
                # Highlight on the upper left: the fill is the shape moved away from the light,
                # cut to the shape moved toward it, so the lit copy shows only along that edge.
                h = rim * 0.5
                cid2 = self.uid()
                self.defs.append(
                    f'<clipPath id="{cid2}">{transformed(geo, f"translate({f(-rim)},{f(-rim)})")}</clipPath>'
                )
                shifted = (
                    f'<g transform="translate({f(-rim)},{f(-rim)})">{paint(geo, lit)}</g>'
                    f'<g clip-path="url(#{cid2})"><g transform="translate({f(h)},{f(h)})">'
                    f"{paint(geo, fill)}</g></g>"
                )
            self.body.append(f'<g clip-path="url(#{cid})">{shifted}</g>')
        else:
            self.body.append(paint(geo, fill))
        if line > 0:
            self.body.append(stroke(geo, line, ink))

    def flat(self, geo: str, fill: str, line: float = 0, opacity: float = 1.0) -> None:
        self.body.append(paint(geo, fill, opacity))
        if line > 0:
            self.body.append(stroke(geo, line / self.k))

    def line(self, d: str, width: float = DETAIL, color: str = INK, opacity: float = 1.0) -> None:
        op = f' opacity="{f(opacity)}"' if opacity < 1 else ""
        self.body.append(
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{f(width / self.k)}" '
            f'stroke-linecap="round" stroke-linejoin="round"{op}/>'
        )

    def shadow(self, cx: float, cy: float, rx: float, ry: float, opacity: float = 0.22) -> None:
        """A soft indigo ground shadow: denser under the thing, fading out past the ellipse, so
        it sits on any ground without a hard rim. The ellipse grows 15 % to make room for the fade.
        """
        if not self.shadows:
            return
        gid = self.uid("s")
        self.defs.append(
            f'<radialGradient id="{gid}"><stop offset="0" stop-color="{INDIGO}" stop-opacity="{f(min(1.0, opacity * 1.5))}"/>'
            f'<stop offset="0.6" stop-color="{INDIGO}" stop-opacity="{f(opacity)}"/>'
            f'<stop offset="1" stop-color="{INDIGO}" stop-opacity="0"/></radialGradient>'
        )
        self.body.append(
            f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx * 1.15)}" ry="{f(ry * 1.15)}" fill="url(#{gid})"/>'
        )

    def glow(self, cx: float, cy: float, r: float, color: str, opacity: float = 0.6) -> None:
        if not self.glows:
            return
        gid = self.uid("g")
        self.defs.append(
            f'<radialGradient id="{gid}"><stop offset="0" stop-color="{color}" stop-opacity="{f(opacity)}"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
        )
        self.body.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}" fill="url(#{gid})"/>')

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        doc = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}">{defs}{"".join(self.body)}</svg>\n'
        )
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(doc)


def paint(geo: str, fill: str, opacity: float = 1.0) -> str:
    op = f' fill-opacity="{f(opacity)}"' if opacity < 1 else ""
    return geo.replace("/>", f' fill="{fill}"{op} stroke="none"/>', 1)


def transformed(geo: str, transform: str) -> str:
    return geo.replace("/>", f' transform="{transform}"/>', 1)


def stroke(geo: str, width: float, color: str = INK) -> str:
    return geo.replace(
        "/>",
        f' fill="none" stroke="{color}" stroke-width="{f(width)}" stroke-linejoin="round" '
        f'stroke-linecap="round"/>',
        1,
    )


# -- geometry ---------------------------------------------------------------------------
def path(d: str) -> str:
    return f'<path d="{d}"/>'


def ellipse(cx: float, cy: float, rx: float, ry: float) -> str:
    return f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx)}" ry="{f(ry)}"/>'


def circle(cx: float, cy: float, r: float) -> str:
    return f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}"/>'


def rect(x: float, y: float, w: float, h: float, r: float = 0) -> str:
    return f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(r)}" ry="{f(r)}"/>'


def poly(points) -> str:
    return f'<polygon points="{pts(points)}"/>'


def star_points(cx: float, cy: float, r_out: float, r_in: float, n: int = 5, rot: float = -90):
    out = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = math.radians(rot + i * 180 / n)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def pentagram_d(cx: float, cy: float, r: float, rot: float = -90) -> str:
    p = [(cx + r * math.cos(math.radians(rot + i * 72)), cy + r * math.sin(math.radians(rot + i * 72)))
         for i in range(5)]
    order = [0, 2, 4, 1, 3, 0]
    return "M" + " L".join(f"{f(p[i][0])},{f(p[i][1])}" for i in order) + "Z"
