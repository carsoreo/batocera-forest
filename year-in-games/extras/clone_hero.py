"""Clone Hero: how many songs have a score, and how many of them five stars. Read from its own file of scores."""

import re
import struct

import playlog

NAME = "clone_hero"
SCORES = "/userdata/system/.config/unity3d/srylain Inc_/Clone Hero/scoredata.bin"


def songs(path=SCORES):
    """(songs with a score, how many of them with five stars or more), or None"""
    data = playlog.read(playlog.real(path))
    at, stars = 8, []
    if len(data) < 8:
        return None
    try:
        for _ in range(struct.unpack_from("<i", data, 4)[0]):
            parts = data[at + 16]
            at += 20
            best = 0
            for _ in range(parts):
                best = max(best, struct.unpack_from("<HBHHB", data, at)[4])
                at += 16
            stars.append(best)
    except (struct.error, IndexError):
        return None
    return (len(stars), sum(s >= 5 for s in stars)) if stars and at == len(data) else None


def facts(y, begun):
    """it does not say when a song was played: so only when the game was played in no other year"""
    its = next((g for g in y.games if game(g)), None)
    return songs() if its and (y.whole or its.key in y.only) else None


def game(g):
    """is it this one?"""
    return re.sub(r"\W", "", g.name).lower() == "clonehero"


def words(y):
    return "songs: %d, with five stars: %d" % y.extras[NAME]


def rows(y):
    n, five = y.extras[NAME]
    best = "%d of them with five stars" % five if 0 < five < n else "all with five stars" if five else "with a score"
    return [("1 SONG" if n == 1 else "%s SONGS" % format(n, ","), "with five stars" if n == five == 1 else best)]


def picture(y):
    """five lanes, and the notes come down them. Drawn where the cover would be: 0 to 880 of 1920"""
    import math
    import random

    from PyQt5 import QtGui

    from forest import look
    from kit import C, P, Qt, R, ease, flat, mix, pip, tint
    from pages import CREAM, INK

    r = random.Random(11)
    notes = [(0.25 + i * 0.21, r.randrange(5)) for i in range(48)]
    frets = look.RING, "#E5243B", "#FFC91F", "#3FA9FF", "#FF8A2B"

    def lane(x, z):
        """(x, y, size) of a place on the lanes. x: -2.5 to 2.5; z: 1 far away, 0 at the strings"""
        k = 1 / (1 + 3.2 * z)
        return 462 + x * 152 * k, 70 + 750 * (k - 0.238) / 0.762, k

    def draw(p, t):
        p.setPen(Qt.NoPen)
        p.save()
        p.translate(0, 1100 * (1 - ease(t / 0.5)))
        for grow, colour in ((0.12, INK), (0.0, "#1D1838")):
            corner = [
                lane(a, z)[:2]
                for a, z in ((-2.7 - grow, 1), (2.7 + grow, 1), (2.7 + grow, -0.06), (-2.7 - grow, -0.06))
            ]
            flat(p, corner, colour, R(-200, -200, 2400, 1700))
        for k in range(7):
            z = 1 - ((t * 0.55 + k / 7) % 1) * 1.05
            a, b = lane(-2.7, z), lane(2.7, z)
            p.fillRect(R(a[0], a[1], b[0] - a[0], 8 * a[2]), C("#3A3266"))
        for i in range(6):
            a, b = lane(i - 2.5, 1), lane(i - 2.5, -0.09)
            p.setPen(QtGui.QPen(C("#4B4280"), 5))
            p.drawLine(P(a[0], a[1]), P(b[0], b[1]))
        p.setPen(Qt.NoPen)
        hit = {}
        for at, n in notes:
            s = t - at - 0.9
            if s > 0:
                hit[n] = min(hit.get(n, 9), s)
        for n in range(5):
            x, y, _ = lane(n - 2, 0)
            lit = math.exp(-hit.get(n, 9) * 7)
            p.setBrush(C(CREAM))
            p.drawEllipse(P(x, y), 66, 28)
            p.setBrush(mix(INK, frets[n], 0.25 + lit))
            p.drawEllipse(P(x, y - 4), 54, 21)
            if lit > 0.05:
                p.setBrush(tint(frets[n], 200 * lit))
                p.drawPolygon(QtGui.QPolygonF([P(x - 52, y), P(x, y - 300 * (1 - lit * 0.4)), P(x + 52, y)]))
        for at, n in reversed(notes):
            z = 1 - (t - at) / 0.9
            if 0 < z < 1:
                x, y, k = lane(n - 2, z)
                p.setBrush(C(CREAM))
                p.drawEllipse(P(x, y), 60 * k, 27 * k)
                p.setBrush(C(frets[n]))
                p.drawEllipse(P(x, y - 8 * k), 52 * k, 21 * k)
        p.restore()
        beat = t * 2.6
        up, squash = 40 * abs(math.sin(beat * math.pi)), 1 - 0.1 * math.cos(beat * 2 * math.pi)
        pip(p, 90, 1050 - up, 116, t, squash, (0.6, -0.6), "open", look.SAVER, extra="shades")

    return draw
