"""Saves the outlines of the few giant letters the home page stretches, so the page can draw them as shapes.

  python web/letters.py          # needs fonttools and brotli; writes web/src/saved/letters.json

A browser has to make every letter again whenever its width changes, which caused dropped frames in the "3.3 hours" scene.
Archivo's outlines change in a straight line from width 62 to 100, and from 100 to 125, so three sets give every width in between.
Archivo is under the SIL Open Font License (prodrome/ui/fonts/OFL-Archivo.txt).
"""
import json
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
WIDTHS, WEIGHT = (62, 100, 125), 780
LETTERS = "0123456789. hoursALERT"


def outline(font, ch):
    """(advance, commands, numbers), with every curve as its own quadratic: M x y, L x y, Q cx cy x y, Z."""
    glyphs, name = font.getGlyphSet(), font.getBestCmap()[ord(ch)]
    if ch.isdigit():
        name += ".tf"                                            # the page uses digits of equal width
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    ops, nums = "", []
    for op, pts in pen.value:
        if op == "moveTo":
            ops += "M"; nums += pts[0]
        elif op == "lineTo":
            ops += "L"; nums += pts[0]
        elif op == "qCurveTo":
            assert pts[-1] is not None
            for i, c in enumerate(pts[:-1]):
                end = pts[-1] if i == len(pts) - 2 else ((c[0] + pts[i + 1][0]) / 2, (c[1] + pts[i + 1][1]) / 2)
                ops += "Q"; nums += [*c, *end]
        else:
            assert op == "closePath", op
            ops += "Z"
    return glyphs[name].width, ops, nums


def main():
    fonts = [instantiateVariableFont(TTFont(ROOT / "prodrome/ui/fonts/Archivo-Variable.woff2"), {"wght": WEIGHT, "wdth": w}) for w in WIDTHS]
    out = {}
    for ch in LETTERS:
        got = [outline(f, ch) for f in fonts]
        assert len({g[1] for g in got}) == 1, ch                 # the same path at every width
        out[ch] = {"wide": [g[0] for g in got], "path": got[0][1], "at": [g[2] for g in got]}
    file = ROOT / "web" / "src" / "saved" / "letters.json"
    file.write_text(json.dumps({"font": "Archivo", "weight": WEIGHT, "widths": WIDTHS, "letters": out}, separators=(",", ":")), encoding="utf-8")
    print(file.name, file.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
