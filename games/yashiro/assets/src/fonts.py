"""Subset the two OFL fonts for Yashiro.

    python games/yashiro/assets/src/fonts.py <NotoSansJP[wght].ttf> <YujiSyuku-Regular.ttf> <NotoSans[wdth,wght].ttf>

Words come from the learner's decks, so any common kanji must render: the subset keeps all of
JIS X 0208 (levels 1 and 2, about 6 350 kanji, which holds the jōyō list), kana, Latin with
Czech diacritics, and every character in the game's docs and UI strings. Noto Sans JP is pinned
to one static weight (500) first; the variable axis alone doubles its size.

The brush face (Yuji Syuku) is for big display kanji only and its outlines are heavy, so it keeps
JIS level 1 (2 965 common kanji) only; a rarer kanji falls back to the UI font.

Noto Sans JP lacks Latin Extended-A (č, ř, ž, ů…), so Czech text needs a Latin face behind it:
Noto Sans, pinned to the same weight and cut to Latin. Assets chains brush -> ui -> latin.
"""

from __future__ import annotations

import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "fonts")
GAME = os.path.dirname(os.path.dirname(HERE))
TEXT_SOURCES = ["DESIGN.md", "ARCHITECTURE.md", "../../frontend/src/i18n/en.ts", "../../frontend/src/i18n/cs.ts"]


def jis_x_0208(last_row: int = 0xF4) -> set[int]:
    """Characters of JIS X 0208; last_row 0xCF stops after level 1 kanji."""
    chars = set()
    for hi in range(0xA1, last_row + 1):
        for lo in range(0xA1, 0xFF):
            try:
                chars.add(ord(bytes([hi, lo]).decode("euc_jp")))
            except UnicodeDecodeError:
                pass
    return chars


def codepoints(last_row: int = 0xF4) -> set[int]:
    cps = set(range(0x20, 0x7F)) | set(range(0xA0, 0x180))  # ASCII, Latin-1, Latin Extended-A
    cps |= set(range(0x2000, 0x2070)) | set(range(0x3000, 0x3100)) | set(range(0xFF00, 0xFFF0))
    cps |= jis_x_0208(last_row)
    for rel in TEXT_SOURCES:
        p = os.path.normpath(os.path.join(GAME, rel))
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                cps |= {ord(c) for c in fh.read() if ord(c) >= 0x20}
    return cps


def write_subset(font: TTFont, cps: set[int], dst: str) -> None:
    opts = subset.Options()
    opts.layout_features = ["*"]
    opts.name_IDs = ["*"]
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    sub = subset.Subsetter(opts)
    sub.populate(unicodes=sorted(cps))
    sub.subset(font)
    font.save(dst)
    print(f"{dst}: {os.path.getsize(dst) / 1e6:.1f} MB")


def main(noto: str, yuji: str, latin: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    cps = codepoints()
    static = instancer.instantiateVariableFont(TTFont(noto), {"wght": 500})
    write_subset(static, cps, os.path.join(OUT, "NotoSansJP-Yashiro.ttf"))
    write_subset(TTFont(yuji), codepoints(0xCF), os.path.join(OUT, "YujiSyuku-Yashiro.ttf"))
    latin_static = instancer.instantiateVariableFont(TTFont(latin), {"wght": 500, "wdth": 100})
    latin_cps = set(range(0x20, 0x7F)) | set(range(0xA0, 0x250)) | set(range(0x2000, 0x2070)) | {0x20AC, 0x2122}
    write_subset(latin_static, latin_cps, os.path.join(OUT, "NotoSans-Latin.ttf"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
