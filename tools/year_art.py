"""Makes the pictures of the entry "Your Year in Games": the tile and the logo. On a PC with PyQt5 and Pillow:  python tools/year_art.py
Nothing in them is green: they keep their colours when the owner chooses another one."""

import os
import sys

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/year-in-games"]
from forest import look, qt  # noqa: E402

qt.offscreen()
from PyQt5 import QtGui, QtWidgets  # noqa: E402

app = QtWidgets.QApplication(["art"])
from kit import C, P, Qt, R, Bits, mix, pip, say, stripes, word  # noqa: E402
from PIL import Image  # noqa: E402

INK, YELLOW, PINK = "#17132B", "#FFC91F", "#FF4F8B"
OUT = TOP + "/year-in-games/images"


def tile(wide, high):
    """Pip at the left, a heap of blocks at the right. The menu lays the name over the middle"""
    im = QtGui.QImage(wide * 2, high * 2, QtGui.QImage.Format_RGB888)
    p = QtGui.QPainter(im)
    p.setRenderHints(p.Antialiasing | p.TextAntialiasing)
    u = high * 2 / 1080
    p.scale(u, u)
    w = wide * 2 / u
    stripes(p, R(0, 0, w, 1080), "#2B1B5A", "#33216B", 0)
    p.setPen(Qt.NoPen)
    size = 190
    for col, row, colour, sign in (
        (0, 0, YELLOW, "2"),
        (1, 0, "#3FA9FF", "0"),
        (1, 1, "#FF8A2B", "1"),
        (0, 1, look.CREAM, "?"),
        (1, 2, YELLOW, "P"),
    ):
        x, y = w - 2 * size - 40 + col * size, 1010 - (row + 1) * size
        p.setBrush(mix(colour, INK, 0.35))
        p.drawRoundedRect(R(x + 5, y + 14, size - 10, size - 10), 22, 22)
        p.setBrush(C(colour))
        p.drawRoundedRect(R(x + 5, y, size - 10, size - 10), 22, 22)
        g = word(sign, 130)
        say(p, g, x + size / 2, y + size / 2 - 5 + g.cap / 2, INK, align=0.5)
    Bits(40, 330, 900, 5, 420, (700, 1350)).draw(p, 0.62)
    pip(p, 270, 1010, 360, 0.5, looks=(0.8, -0.5), mouth="open", colour=PINK)
    p.end()
    im.save(OUT + "/big.png")
    Image.open(OUT + "/big.png").convert("RGB").resize((wide, high), Image.LANCZOS).quantize(
        64, dither=Image.Dither.NONE
    ).save(OUT + "/year-tile.png", optimize=True)
    os.remove(OUT + "/big.png")


def outline(path):
    """a QPainterPath as SVG has it"""
    out, i = [], 0
    while i < path.elementCount():
        e = path.elementAt(i)
        n = lambda k: "%g %g" % (round(path.elementAt(i + k).x, 1), round(path.elementAt(i + k).y, 1))
        if e.type == QtGui.QPainterPath.CurveToElement:
            out.append("C%s %s %s" % (n(0), n(1), n(2)))
            i += 3
        else:
            out.append(("M" if e.type == QtGui.QPainterPath.MoveToElement else "L") + n(0))
            i += 1
    return "".join(out) + "Z"


def logo():
    rows = [(word("YOUR YEAR", 74), YELLOW, 62), (word("IN GAMES", 74), look.CREAM, 134)]
    body = []
    wide = 150 + max(r[0].wide for r in rows)
    face = (
        '<rect x="6" y="30" width="112" height="100" rx="22" fill="%s"/><rect x="6" y="24" width="112" height="96" rx="22" fill="%s"/>'
        % (mix(PINK, INK, 0.35).name(), PINK)
        + "".join(
            '<ellipse cx="%g" cy="62" rx="14" ry="17" fill="#FFFFFF"/><ellipse cx="%g" cy="60" rx="7" ry="9" fill="%s"/>'
            % (x, x + 1, INK)
            for x in (53, 93)
        )
        + '<path d="M56 88Q73 114 92 88Z" fill="%s"/>' % INK
    )
    for w, colour, y in rows:
        body += [
            '<path fill="%s" fill-rule="evenodd" d="%s"/>'
            % (
                colour,
                "".join(outline(shape.translated(P(140 + x, y))) for shape, x, _ in w.spots if not shape.isEmpty()),
            )
        ]
    with open(OUT + "/year-marquee.svg", "w", encoding="utf-8", newline="\n") as f:
        f.write(
            '<svg width="%d" height="150" viewBox="0 0 %d 150" xmlns="http://www.w3.org/2000/svg">\n%s\n%s\n</svg>\n'
            % (wide, wide, face, "\n".join(body))
        )


os.makedirs(OUT, exist_ok=True)
tile(*Image.open(TOP + "/collections/ports/images/surprise-tile.png").size)
logo()
print({n: os.path.getsize(OUT + "/" + n) for n in os.listdir(OUT)})
