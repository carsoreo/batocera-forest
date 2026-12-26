#!/usr/bin/env python3
"""Puts four signs into our fonts: four dots as the four buttons of a controller lie, with one of them full. For a button of a controller whose
letters nobody knows. Run once for a new font: signs.py forest/fonts/*.ttf      Needs fontTools.
Nothing else in the font may change, not even by one unit: every page would be drawn a little differently."""

import sys

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

SIGNS = {
    0x2B19: ("signSouth", (0, -1)),
    0x2B17: ("signEast", (1, 0)),
    0x2B16: ("signWest", (-1, 0)),
    0x2B18: ("signNorth", (0, 1)),
}
WAYS = ((0, -1), (1, 0), (-1, 0), (0, 1))


def circle(pen, x, y, r, hole=False):
    """eight curves; a hole runs the other way round"""
    from math import cos, pi, sin

    n = 8
    way = 1 if hole else -1
    at = lambda a, r: (round(x + r * cos(a)), round(y + r * sin(a)))
    pen.moveTo(at(0, r))
    for i in range(n):
        a = way * 2 * pi * (i + 0.5) / n
        b = way * 2 * pi * (i + 1) / n
        pen.qCurveTo(at(a, r / cos(pi / n)), at(b, r))
    pen.closePath()


def main(files):
    for path in files:
        font = TTFont(path, recalcBBoxes=False)
        high = font["OS/2"].sCapHeight
        wide = round(high * 1.36)
        order = font.getGlyphOrder()
        for code, (name, full) in SIGNS.items():
            pen = TTGlyphPen(None)
            middle = wide / 2, high / 2
            step, r, line = high * 0.42, high * 0.22, high * 0.075
            for way in WAYS:
                x, y = middle[0] + way[0] * step, middle[1] + way[1] * step
                circle(pen, x, y, r)
                if way != full:
                    circle(pen, x, y, r - line, True)
            if name not in order:
                order = order + [name]
                font.setGlyphOrder(order)
            glyph = pen.glyph()
            glyph.recalcBounds(font["glyf"])
            font["glyf"][name] = glyph
            font["hmtx"][name] = wide, glyph.xMin
            for table in font["cmap"].tables:
                if table.isUnicode():
                    table.cmap[code] = name
        font["maxp"].numGlyphs = len(order)
        font.save(path)
        print(path, len(order))


if __name__ == "__main__":
    main(sys.argv[1:])
