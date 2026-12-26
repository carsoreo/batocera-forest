"""The controls picture for the Guitar Hero games: the CRKD Les Paul lying down, neck to the right, as the games draw one.
Measured in the drawings of its user guide: u across the guitar (0 is the middle of the strings, minus is the side of the
navigation hub), v along it from the bottom edge. card.py shows it when a guitar is connected; `sheet` holds the lines and
texts, so a test can measure them."""

import re

FRETS = (
    ("Orange", "#D97B2B", 421),
    ("Blue", "#3F7FD6", 441),
    ("Yellow", "#DDB733", 460),
    ("Red", "#CF3F3F", 480),
    ("Green", "#2FA866", 500),
)
K, LEFT, MID = 2.2, 335, 520
BODY = (
    (0, 0),
    (-35, 4),
    (-69, 21),
    (-96, 57),
    (-105, 91),
    (-96, 131),
    (-69, 164),
    (-58, 188),
    (-63, 211),
    (-74, 236),
    (-66, 263),
    (-43, 277),
    (-17, 281),
    (18, 281),
    (21, 246),
    (34, 235),
    (50, 238),
    (59, 249),
    (68, 252),
    (75, 240),
    (74, 222),
    (66, 205),
    (58, 187),
    (67, 164),
    (91, 137),
    (104, 104),
    (103, 77),
    (91, 44),
    (64, 17),
    (30, 3),
)
CORNERS = (12, 13)  # of BODY: where the neck comes in
HEAD = (
    (13, 521),
    (19, 533),
    (27, 546),
    (24, 575),
    (25, 596),
    (29, 612),
    (0, 606),
    (-29, 612),
    (-25, 596),
    (-24, 575),
    (-27, 546),
    (-19, 533),
    (-13, 521),
)
VIEW, CAPTURE, MENU = (20, 1), (30, 3), (40, 6)  # on the bottom edge, beside the strap pin


def at(u, v):
    return LEFT + v * K, MID + u * K


def connected(devices="/proc/bus/input/devices"):
    try:
        with open(devices, encoding="utf-8", errors="replace") as f:
            return any(line.startswith("N:") and "guitar" in line.lower() for line in f)
    except OSError:
        return False


def title(rom):
    """Guitar Hero II (USA).chd and Guitar Hero 3 - Legends of Rock.wbfs, with or without the shell's backslashes"""
    m = re.search(r"guitar hero\s*(?:[ivx]+\b|\d+)?", re.sub(r"\\(.)", r"\1", rom).rsplit("/", 1)[-1], re.I)
    return m.group(0).strip() if m else "Guitar"


def sheet(card, name):
    """(texts, leader lines, the row at the bottom)"""
    T, texts, lines = card.Text, [], []
    texts.append(T(name, card.TITLE_PX, True, card.CREAM, 960, 100, "center"))
    fret = {n: at(0, v)[0] for n, _, v in FRETS}
    neck = at(-14, 0)[1], at(14, 0)[1]
    strum = at(0, 150)[0]
    view, menu, arm = at(*VIEW), at(*MENU), at(38, 166)

    def label(what, key, x, y):
        texts.append(T(what, card.LABEL_PX, True, card.CREAM, x, y, "center"))
        if key:
            texts.append(T(key, card.NOTE_PX, False, card.DIM, x, y + 40, "center"))

    label("Strum", "Up and down in menus", strum, 206)
    lines.append([(strum, 270), (strum, MID - 26)])
    label("Back", "Red", fret["Red"] - 70, 330)
    lines.append([(fret["Red"] - 70, 394), (fret["Red"] - 70, 414), (fret["Red"], 414), (fret["Red"], neck[0] - 8)])
    label("Confirm", "Green", fret["Green"] + 50, 330)
    lines.append(
        [(fret["Green"] + 50, 394), (fret["Green"] + 50, 414), (fret["Green"], 414), (fret["Green"], neck[0] - 8)]
    )
    ctrl = at(-37, 56)
    label("Star Power", "Or raise the neck", 375, 206)
    lines.append([(375, 270), (375, ctrl[1]), (ctrl[0] - 8, ctrl[1])])
    label("View", "", 195, 820)
    lines.append([(view[0] - 12, view[1]), (195, view[1]), (195, 790)])
    label("Pause", "Menu", 375, 820)
    lines.append([(menu[0] - 10, menu[1]), (menu[0] - 40, menu[1]), (menu[0] - 40, 765), (375, 765), (375, 790)])
    label("Whammy", "", arm[0], 820)
    lines.append([(arm[0], arm[1] + 12), (arm[0], 790)])
    left, right, y = fret["Orange"] - 16, fret["Green"] + 16, neck[1] + 34
    lines += [[(left, y - 16), (left, y), (right, y), (right, y - 16)], [(fret["Yellow"], y), (fret["Yellow"], 660)]]
    label("Frets", "", fret["Yellow"], 690)
    return texts, lines, card.Keys([("View + Menu", "Quit")])


def draw(q, card, name):
    from PyQt5.QtCore import QPointF, QRectF, Qt
    from PyQt5.QtGui import QColor, QPainterPath

    texts, lines, keys = sheet(card, name)
    P = lambda u, v: QPointF(*at(u, v))
    box = lambda u0, v0, u1, v1: QRectF(P(u0, v0), P(u1, v1))

    def smooth(points, corners=()):
        """a curve through all the points; straight in and out of a corner"""
        n, path = len(points), QPainterPath(P(*points[0]))
        for i in range(n):
            a, b, c, d = (points[(i + k) % n] for k in (-1, 0, 1, 2))
            j = (i + 1) % n
            one = b if i in corners else (b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6)
            two = c if j in corners else (c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6)
            path.cubicTo(P(*one), P(*two), P(*c))
        return path

    def ring(u, v, *sizes):
        for r in sizes:
            q.drawEllipse(P(u, v), r * K, r * K)

    edge, faint = card.shapes.pen(card.LEADER, 2), card.shapes.pen(card.shapes.QUIET, 2)
    q.setPen(edge)
    q.setBrush(QColor(card.PANEL))
    # the strap pins
    q.drawRoundedRect(box(-5, -8, 5, 2), 3, 3)
    ring(-73, 268, 5)
    for b in (VIEW, CAPTURE, MENU):
        ring(*b, 3.6)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(card.GREEN))
    for b in (VIEW, MENU):
        ring(*b, 4.4)
    q.setPen(edge)
    q.setBrush(QColor(card.PANEL))
    q.drawPath(smooth(HEAD, (0, 12)))
    q.drawPath(smooth(BODY, CORNERS))
    neck = QPainterPath(P(-19, 217))
    [neck.lineTo(P(*p)) for p in ((-13, 521), (13, 521), (19, 217))]
    neck.closeSubpath()
    q.drawPath(neck)
    q.setPen(faint)
    q.setBrush(Qt.NoBrush)
    for v in (230, 240, 252, 265, 279, 294, 310, 328, 347, 367, 388, 409):
        w = 19 - (v - 217) * 6 / 304 - 1
        q.drawLine(P(-w, v), P(w, v))
    for v in (545, 565, 585):
        ring(-14, v, 4)
        ring(14, v, 4)
    # the two plates with the strum bar between them
    for v in (199, 102):
        q.drawRoundedRect(box(-27, v - 7, 27, v + 7), 14, 14)
    q.drawRect(box(-15, 109, 15, 192))
    q.drawRoundedRect(box(-47, 56, 47, 89), 8, 8)
    q.drawLine(P(28, 56), P(28, 89))
    for i in range(6):
        q.drawLine(P(-20 + i * 8.4, 62), P(-20 + i * 8.4, 84))
    # the navigation hub round the left stick, the CRKD button in its dial, the right stick
    ring(-48, 242, 15, 9, 4)
    ring(81, 73, 11, 7)
    ring(63, 48, 10, 6.5)
    q.setPen(Qt.NoPen)
    for _, color, v in FRETS:
        q.setBrush(QColor(color))
        q.drawRoundedRect(box(-11, v - 7.6, 11, v + 7.6), 6, 6)
    # and the CTRL button across from the whammy bar
    q.setBrush(QColor(card.GREEN))
    q.drawRoundedRect(box(-8, 115, 8, 186), 8, 8)
    q.drawRoundedRect(box(-44, 59, -29, 86), 6, 6)
    ring(37, 73, 6)
    q.drawRect(box(35, 73, 39.5, 160))
    q.drawRoundedRect(box(33.5, 155, 41, 177), 8, 8)
    for line in lines:
        card.draw_leader(q, line)
    for t in texts:
        card.draw_text(q, t)
    keys.draw(q)
