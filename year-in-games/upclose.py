"""The favourite, up close: its cover under a magnifying glass, and beside it what the box knows of it, one thing after the other. Everybody has this
page, whatever they play: the things stand on road signs for a racing game, on a scroll for a role-playing game, on a scoreboard for one of sports."""

import math
import sys

from PyQt5 import QtGui

import favourite
import worlds
from forest import look
from kit import (
    C,
    P,
    Qt,
    R,
    back,
    bounce,
    cover,
    ease,
    lay,
    lines,
    mix,
    once,
    part,
    pip,
    plate,
    put,
    say,
    small,
    smooth,
    star,
    tint,
    word,
)
from more import icon
from pages import CREAM, INK, ORANGE, PINK, RED, YELLOW, Page
from worlds import box, dot, shape

WIDE, LEFT = 930, 910  # of a row
GREEN, BLUE = "#1B7A4B", "#1F4FD8"
PAPERS = "#C8402A", "#1E6FB8", "#7A3FC4", "#0E8069", "#B4316A", "#2E4A9E"  # of a card for a game without a cover


def sign(p, row, x, y, r, ink, ground, t, family=""):
    """what the row is about, in a circle around (x, y)"""
    if row.sort == "kind":
        icon(p, family, x, y, r, C(ink) if isinstance(ink, str) else ink, C(ground), t)
        return
    p.save()
    p.translate(x, y)
    p.scale(r / 100, r / 100)
    if row.sort == "when":
        dot(p, ink, 0, 0, 96)
        dot(p, ground, 0, 0, 74)
        for turn, long, wide in ((t * 70, 56, 14), (t * 70 / 12 + 60, 38, 16)):
            p.save()
            p.rotate(turn)
            box(p, ink, -wide / 2, -long, wide, long + 6, 6)
            p.restore()
    elif row.sort == "dates":
        box(p, ink, -84, -74, 168, 160, 22)
        box(p, ground, -66, -28, 132, 96, 8)
        for i in (-40, 40):
            box(p, ink, i - 11, -100, 22, 44, 8)
        for i in range(6):
            dot(p, ink, (i % 3 - 1) * 40, 2 + i // 3 * 40, 11)
    elif row.sort == "long":
        # sand that runs, and the glass turns over
        at = t % 3.2
        p.rotate(180 * ease((at - 2.7) / 0.5) if at > 2.7 else 0)
        for side in (-1, 1):
            box(p, ink, -70, side * 82 - 13, 140, 26, 10)
            shape(p, ink, (-52, side * 74), (52, side * 74), (0, 0))
        k = part(at / 2.7)
        shape(p, ground, (-34 * (1 - k), -58 * (1 - k)), (34 * (1 - k), -58 * (1 - k)), (0, -6))
        shape(p, ground, (-34, 62), (34, 62), (34 * (1 - k), 62 - 44 * k), (-34 * (1 - k), 62 - 44 * k))
    elif row.sort == "who":
        for i, (u, size) in enumerate(((-44, 78), (44, 78))):
            up = 14 * abs(math.sin(t * 4 + i * 1.6))
            box(p, ink, u - size / 2, -size / 2 - up + 10, size, size, 18)
            for e in (-14, 14):
                dot(p, ground, u + e, -up + 2, 9)
    elif row.sort == "share":
        dot(p, ink, 0, 0, 96)
        dot(p, ground, 0, 0, 76)
        p.setBrush(C(ink) if isinstance(ink, str) else ink)
        p.drawPie(R(-76, -76, 152, 152), 90 * 16, -int(360 * 16 * (row.part or 0.75)))
    elif row.sort == "box":
        box(p, ink, -92, -52, 184, 104, 50)
        box(p, ground, -62, -10, 52, 18, 4)
        box(p, ground, -45, -27, 18, 52, 4)
        for u, v in ((28, 14), (58, -12)):
            dot(p, ground, u, v, 13)
    elif row.sort == "age":
        box(p, ink, -80, 0, 160, 78, 14)
        box(p, ink, -9, -46, 18, 50, 4)
        dot(p, ink, 0, -68, 13, 20 + 4 * math.sin(t * 9))
        for i in range(4):
            dot(p, ground, -60 + i * 40, 12, 17)
    else:
        p.rotate(12 * math.sin(t * 2.4))
        p.setPen(Qt.NoPen)
        p.setBrush(C(ink) if isinstance(ink, str) else ink)
        p.drawPath(star(100))
    p.restore()


class Dress:
    """on what a row stands, and how it comes. Drawn around its middle, `wide` by `high`"""

    ink, note = CREAM, CREAM  # of the words, and of the line under them
    shade, paper = INK, CREAM
    AT = 0.3  # seconds until the words come
    UP = 0.0  # how much higher they stand, in heights
    SETTLED = 0.7  # seconds until the board stands still

    def __init__(self, page):
        self.page, self.c = page, page.c

    def life(self, p, t):
        """what moves in the background"""

    def come(self, p, i, s):
        """before anything of the row is drawn"""
        k = back(s / 0.4, 1.3)
        p.scale(k, k)

    def board(self, p, i, s, w, h):
        pass

    def over(self, p, i, s, t, w, h):
        """what goes on moving on it"""


class Tickets(Dress):
    """for all that has no dress of its own"""

    ink, note, shade = INK, "#4A4266", None

    def come(self, p, i, s):
        k = back(s / 0.4, 1.4)
        p.rotate((-1.3, 1.1, -0.8, 1.4)[i % 4] - 14 * (1 - k))
        p.scale(k, k)

    def board(self, p, i, s, w, h):
        for colour, x, y in ((tint(INK, 90), 10, 12), (C(CREAM), 0, 0)):
            q = QtGui.QPainterPath()
            q.addRoundedRect(R(-w / 2 + x, -h / 2 + y, w, h), 20, 20)
            for side in (-1, 1):
                hole = QtGui.QPainterPath()
                hole.addEllipse(P(side * w / 2 + x, y), 24, 24)
                q = q.subtracted(hole)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            p.drawPath(q)
        for n in range(int(h / 26)):
            box(p, (PINK, "#3FA9FF", ORANGE, look.SAVER)[i % 4], -w / 2 + h + 2, -h / 2 + 10 + n * 26, 6, 14, 3)


class Signs(Dress):
    """racing: they come up out of the distance"""

    SETTLED = 2.4

    def come(self, p, i, s):
        k = ease(s / 0.5) ** 2.4
        p.translate(-520 * (1 - k), (120 - 60 * i) * (1 - k))
        p.scale(max(0.02, k), max(0.02, k))
        p.rotate(1.6 * math.sin((s - 0.5) * 9) * math.exp(-(s - 0.5) * 3) if s > 0.5 else 0)

    def board(self, p, i, s, w, h):
        for x in (-w * 0.36, w * 0.36):
            box(p, INK, x - 13, 0, 26, h / 2 + 40)
        box(p, INK, -w / 2, -h / 2, w, h, 30)
        box(p, CREAM, -w / 2 + 8, -h / 2 + 8, w - 16, h - 16, 24)
        box(p, (GREEN, BLUE)[i % 2], -w / 2 + 17, -h / 2 + 17, w - 34, h - 34, 18)


class Rounds(Dress):
    """fighting: the red corner and the blue one"""

    def come(self, p, i, s):
        k = part(s / 0.18)
        p.translate((1300 if i % 2 == 0 else -1500) * (1 - k * k), 0)

    def board(self, p, i, s, w, h):
        lean = 34
        for colour, grow in ((INK, 12), ((RED, BLUE)[i % 2], 0)):
            a, b = w / 2 + grow, h / 2 + grow
            shape(p, colour, (-a + lean, -b), (a + lean, -b), (a - lean, b), (-a - lean, b))
        shape(p, tint(CREAM, 40), (-w / 2 + lean, -h / 2), (w / 2 + lean, -h / 2), (w / 2, 0), (-w / 2, 0))

    def over(self, p, i, s, t, w, h):
        k = (s - 0.16) / 0.45
        if 0 < k < 1:
            p.save()
            p.translate((w / 2 - 40) * (1 if i % 2 else -1), 0)
            p.rotate(i * 40)
            p.scale(0.5 + 1.1 * ease(k), 0.5 + 1.1 * ease(k))
            p.setBrush(tint(YELLOW, 255 * (1 - k * k)))
            p.drawPath(star(150, 9, 0.55))
            p.restore()


class Scroll(Dress):
    """role-playing and adventure: it unrolls"""

    ink, note, shade, paper, AT = "#3B2412", "#6B4524", None, "#F1DFB2", 0.45

    def come(self, p, i, s):
        self.open = back(s / 0.55, 0.8)

    def board(self, p, i, s, w, h):
        k = max(0.03, self.open)
        half = w / 2 * k
        top = [(-half + j * half / 9, -h / 2 + 9 + 4 * math.sin(j * 2.3 + i)) for j in range(19)]
        foot = [(half - j * half / 9, h / 2 - 9 + 4 * math.sin(j * 1.9 + i)) for j in range(19)]
        shape(p, tint(INK, 80), *((x + 8, y + 12) for x, y in (*top, *foot)))
        shape(p, "#F1DFB2", *top, *foot)
        for side in (-1, 1):
            box(p, "#8A5A2B", side * half - 11, -h / 2 - 12, 22, h + 24, 10)
            box(p, "#D9B878", side * half - 21, -h / 2, 42, h, 18)


class Scoreboard(Dress):
    """sports: it flips over, as on the big board"""

    ink, note, shade = YELLOW, CREAM, None

    def come(self, p, i, s):
        k = part(s / 0.45)
        p.scale(1, max(0.02, abs(math.cos(k * math.pi * 1.5 - math.pi * 1.5))))

    def board(self, p, i, s, w, h):
        box(p, INK, -w / 2, -h / 2, w, h, 22)
        box(p, "#232046", -w / 2 + 10, -h / 2 + 10, w - 20, h - 20, 14)
        for x in range(int(-w / 2) + 34, int(w / 2) - 20, 30):
            for y in range(int(-h / 2) + 28, int(h / 2) - 14, 30):
                dot(p, "#2E2A57", x, y, 4)
        box(p, INK, -w / 2, -2, w, 4)


class Blocks(Dress):
    """platform: a jump against the block, and there it is"""

    def come(self, p, i, s):
        k = part(s / 0.4)
        p.translate(0, 70 * (1 - bounce(k)) - 26 * math.sin(math.pi * part(s / 0.22)))
        p.scale(ease(s / 0.2), ease(s / 0.2))

    def board(self, p, i, s, w, h):
        box(p, INK, -w / 2, -h / 2, w, h, 16)
        box(p, "#C8622B", -w / 2 + 8, -h / 2 + 8, w - 16, h - 16, 10)
        for row in range(3):
            y = -h / 2 + 8 + (h - 16) * row / 3
            p.fillRect(R(-w / 2 + 8, y, w - 16, 5), C("#A54A1C"))
            for n in range(5):
                x = -w / 2 + (n + 0.5 + row % 2 / 2) * w / 5
                if x < w / 2 - 20:
                    p.fillRect(R(x, y, 5, (h - 16) / 3), C("#A54A1C"))
        # the block with the sign
        box(p, YELLOW, -w / 2 + 14, -h / 2 + 14, h - 28, h - 28, 12)
        for u in (0, 1):
            for v in (0, 1):
                dot(p, "#B9820B", -w / 2 + 30 + u * (h - 60), -h / 2 + 30 + v * (h - 60), 6)


class Sights(Dress):
    """shooters: found, and locked on"""

    note = CREAM

    def come(self, p, i, s):
        pass

    def board(self, p, i, s, w, h):
        k = ease(s / 0.35)
        box(p, tint(INK, 215 * k), -w / 2, -h / 2, w, h, 6)
        p.fillRect(
            R(-w / 2, -h / 2 + (h - 8) * part(s / 0.7), w, 8), tint(self.c.pop, 150 * (1 - part((s - 0.5) / 0.3)))
        )
        out = 90 * (1 - k)
        for u in (-1, 1):
            for v in (-1, 1):
                x, y = u * (w / 2 + out), v * (h / 2 + out)
                box(p, self.c.pop, x - 5 - 25 * (u + 1), y - 5 - 1 * (v + 1), 60, 12)
                box(p, self.c.pop, x - 5 - 1 * (u + 1), y - 5 - 25 * (v + 1), 12, 60)


class Slabs(Dress):
    """puzzles: they fall into their places"""

    SOME = "#7A4DFF", "#0FA38C", "#E8622C", "#D93A6A"

    def come(self, p, i, s):
        k = part(s / 0.32)
        p.translate(0, -1150 * (1 - k * k))
        n = s - 0.32
        p.scale(1, 1 - 0.12 * math.exp(-n * 12) * math.cos(n * 24) if n > 0 else 1)

    def board(self, p, i, s, w, h):
        colour, n = self.SOME[i % 4], round(w / h)
        cell = w / n
        box(p, INK, -w / 2 - 6, -h / 2 - 6, w + 12, h + 12, 20)
        for j, wide in ((0, 1), (1, n - 1)):  # the block with the sign, and the rest of them as one
            box(p, mix(colour, INK, 0.0 if j else 0.2), -w / 2 + j * cell + 2, -h / 2 + 2, wide * cell - 4, h - 4, 14)
        for j in range(n):
            box(p, mix(colour, CREAM, 0.22), -w / 2 + j * cell + 14, -h / 2 + 12, cell - 28, 10, 5)
            if j > 1:
                p.fillRect(R(-w / 2 + j * cell - 3, -h / 2 + 2, 6, h - 4), mix(colour, INK, 0.16))


class Lamps(Dress):
    """music and party: a board with lamps that run around it"""

    UP = 0.03

    def board(self, p, i, s, w, h):
        box(p, INK, -w / 2, -h / 2, w, h, 34)
        box(p, mix(self.c.ground, INK, 0.55), -w / 2 + 32, -h / 2 + 27, w - 64, h - 54, 16)

    def over(self, p, i, s, t, w, h):
        across, down = int((w - 60) / 58), int((h - 50) / 48)
        spots = [(-w / 2 + 34 + j * (w - 68) / across, -h / 2 + 14) for j in range(across + 1)]
        spots += [(w / 2 - 17, -h / 2 + 16 + (j + 1) * (h - 32) / (down + 1)) for j in range(down)]
        spots += [(w / 2 - 34 - j * (w - 68) / across, h / 2 - 14) for j in range(across + 1)]
        spots += [(-w / 2 + 17, h / 2 - 16 - (j + 1) * (h - 32) / (down + 1)) for j in range(down)]
        run = int(t * 9)
        for j, (x, y) in enumerate(spots):
            dot(p, YELLOW if (j - run) % 3 == 0 else "#6E5A2A", x, y, 9)


DRESS = {
    worlds.Road: Signs,
    worlds.Ring: Rounds,
    worlds.Land: Scroll,
    worlds.Field: Scoreboard,
    worlds.Steps: Blocks,
    worlds.Space: Sights,
    worlds.Pieces: Slabs,
    worlds.Stage: Lamps,
}


class Close(Page):
    """g: the game. own: rows that a file in extras/ has for it, and own_picture what it draws in place of the cover, or
    None. told: what other pages say already"""

    theme, long, FIRST, EACH = "favourite", 8.8, 0.9, 1.05
    g, own, own_picture, told = None, (), None, ()

    @classmethod
    def least(cls, y):
        """how much has to be known. The first game has its page with a little less"""
        return favourite.LEAST - (cls.g.key == y.games[0].key)

    @classmethod
    def fits(cls, y):
        return len(cls.some(y)) >= cls.least(y)

    @classmethod
    def some(cls, y):
        return favourite.choose(favourite.rows(y, cls.g, cls.told), cls.own)

    @classmethod
    def worth(cls, y):
        return 0.92 if cls.g.key == y.games[0].key else 0.62 + 0.3 * cls.g.seconds / max(1, y.games[0].seconds)

    @classmethod
    def says(cls, y):
        return "favourite", cls.g.key

    def make(self):
        self.rows = self.some(self.y)
        world = worlds.SCENES.get(self.g.family, worlds.Rays)
        self.scene = world(self)
        self.c = self.scene.c
        self.ground = self.c.ground
        self.dress = DRESS.get(world, Tickets)(self)
        self.near = 1.75
        make = self.shown if self.g.image else self.card
        self.art, self.large = make(1), make(self.near)
        self.sign = plate(self.g, 420, 120, self.scale) if self.g.logo or self.own_picture else None
        self.at, self.boards = self.spots(), {}
        n = len(self.rows)
        self.high, self.step = (206, 238) if n == 4 else (236, 292)
        self.top = 540 - (n - 1) * self.step / 2
        self.words = [word(r.big, 104 if n == 4 else 118, WIDE - self.high - 60) for r in self.rows]
        a = self.area

        def far(p):
            """its world, nearer than on the page before and out of the way"""
            p.save()
            p.translate(-150, -190)
            p.scale(1.32, 1.32)
            self.scene.behind(p, 9.0, 1.0)
            p.restore()
            p.fillRect(a, tint(self.c.deep, 96))

        self.far = once(a, self.scale, far)

    def shown(self, k):
        """its cover, k times as large"""
        return cover(self.g, 690 * k, 800 * k, self.scale, CREAM, edge=16 * k)

    def card(self, k):
        """for a game without a cover: its name, and the sign of its kind"""
        w, h = 560 * k, 760 * k
        out = QtGui.QPixmap(math.ceil(w * self.scale), math.ceil(h * self.scale))
        out.fill(Qt.transparent)
        p = QtGui.QPainter(out)
        p.setRenderHints(p.Antialiasing | p.TextAntialiasing)
        p.scale(k * self.scale, k * self.scale)
        colour = PAPERS[sum(map(ord, self.g.name)) % len(PAPERS)]
        box(p, CREAM, 0, 0, 560, 760, 14)
        box(p, colour, 16, 16, 528, 728, 6)
        rows, px = lines(self.g.name, 74, 470, 3)
        for i, name in enumerate(rows):
            small(p, name, 280, 110 + i * px * 1.12, px, CREAM, 0.5, 490)
        middle = 760 - 70 - 170
        dot(p, mix(colour, CREAM, 0.16), 280, middle, 170)
        if self.g.family:
            icon(p, self.g.family, 280, middle, 105, C(CREAM), mix(colour, CREAM, 0.16))
        else:
            sign(p, favourite.Row("box", 0, "", ""), 280, middle, 118, CREAM, mix(colour, CREAM, 0.16), 0)
        p.end()
        return out, w, h

    def spots(self):
        """the places of the cover with the most to see, as (x, y) from the middle of its foot, one after the other"""
        w, h = self.art[1:]
        wide, high = 60, max(16, round(60 * h / w))
        im = self.art[0].toImage().scaled(wide, high, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        light = [[QtGui.qGray(im.pixel(x, y)) / 255 for x in range(wide)] for y in range(high)]
        # how much it changes from one point to the next. One hard edge is no detail
        change = [
            [min(0.16, abs(a - b)) + min(0.16, abs(a - c)) for a, b, c in zip(row, row[1:], under)]
            for row, under in zip(light, light[1:])
        ]
        r = round(105 * wide / w)
        found = []
        for y in range(r + 2, max(r + 3, high - r - 2), 2):
            for x in range(r + 2, max(r + 3, wide - r - 2), 2):
                some = [sum(row[max(0, x - r) : x + r]) for row in change[max(0, y - r) : y + r]]
                found.append((sum(some), (x / wide - 0.5) * w, (y / high - 1) * h))
        out = []
        for _, x, y in sorted(found, reverse=True):
            if all(math.hypot(x - u, y - v) > 180 for u, v in out):
                out.append((x, y))
        return out[:4] or [(0, -h / 2)]

    def lens(self, t, foot):
        """where the glass is: it goes from one of these places to the next, and stays there for a while"""
        n = (t - 0.45) / 1.9
        i, k = int(max(0, n)), smooth((max(0, n) % 1 - 0.68) / 0.32)
        (a, b), (c, d) = (self.at[j % len(self.at)] for j in (i, i + 1))
        come = ease((t - 0.45) / 0.6)
        x = 470 + a + (c - a) * k + 5 * math.sin(t * 1.7)
        y = foot + b + (d - b) * k + 5 * math.sin(t * 2.3)
        return min(x, 640) - 700 * (1 - come), min(y, 690) + 500 * (1 - come)

    def draw(self, p, t):
        lay(p, self.far)
        self.dress.life(p, t)
        if not self.drawn(p, t):
            self.looked_at(p, t)
        for i, (row, big) in enumerate(zip(self.rows, self.words)):
            s = t - self.FIRST - i * self.EACH
            if s > 0:
                self.row(p, i, row, big, s, t)

    def drawn(self, p, t):
        """the game's own picture. When it breaks, the cover is there again"""
        if not self.own_picture:
            return False
        p.save()
        try:
            self.own_picture(p, t)
            if t > 0.8:
                put(p, self.sign, 470, 1056 + 200 * (1 - back((t - 0.8) / 0.4, 1.4)))
            return True
        except Exception as e:
            print("extras: %s: %r" % (self.g.name, e), file=sys.stderr)
            self.own_picture = None
            return False
        finally:
            p.restore()

    def looked_at(self, p, t):
        """the cover, its name and the glass"""
        w, h = self.art[1:]
        foot = 530 + h / 2
        k = back(t / 0.5, 1.2)
        turn = -3.5 * k
        p.save()
        p.translate(470, foot)
        p.scale(0.6 + 0.4 * k, 0.6 + 0.4 * k)
        p.rotate(turn)
        put(p, self.art, 0, 0)
        p.restore()
        if self.sign and t > 0.35:
            put(p, self.sign, 330, min(1010, foot + 62) + 400 * (1 - back((t - 0.35) / 0.4, 1.4)))
        self.glass(p, t, foot, turn)

    def glass(self, p, t, foot, turn):
        x, y = self.lens(t, foot)
        r = 158
        hand = x + 170, y + 262
        p.setPen(QtGui.QPen(C(INK), 46, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(P(x + r * 0.68, y + r * 0.74), P(*hand))
        p.setPen(QtGui.QPen(C(RED), 26, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(P(x + r * 0.68, y + r * 0.74), P(*hand))
        p.setPen(Qt.NoPen)
        dot(p, INK, x, y, r + 24)
        dot(p, CREAM, x, y, r + 13)
        p.save()
        q = QtGui.QPainterPath()
        q.addEllipse(P(x, y), r, r)
        p.setClipPath(q)
        p.fillRect(R(x - r, y - r, 2 * r, 2 * r), mix(self.c.ground, self.c.deep, 0.5))
        # the same place of the cover, larger
        p.translate(x, y)
        p.scale(self.near, self.near)
        p.translate(470 - x, foot - y)
        p.rotate(turn)
        p.scale(1 / self.near, 1 / self.near)
        put(p, self.large, 0, 0)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QtGui.QPen(tint(CREAM, 170), 12, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(R(x - r * 0.78, y - r * 0.78, r * 1.56, r * 1.56), 110 * 16, 50 * 16)
        p.setPen(Qt.NoPen)
        up = 6 * abs(math.sin(t * 5))
        pip(
            p,
            hand[0] + 6,
            hand[1] + 104 - up,
            126,
            t,
            1 + 0.03 * math.sin(t * 10),
            (-0.9, -0.6),
            "open",
            look.SAVER,
            face=-1,
        )

    def row(self, p, i, row, big, s, t):
        """when all of it has come, only its sign and what the dress adds still move: the rest is a picture then"""
        d, h = self.dress, self.high
        x, y = LEFT + WIDE / 2, self.top + i * self.step
        ready = s >= max(d.SETTLED, d.AT + 1.4)
        if ready:
            if i not in self.boards:
                seen = R(LEFT - 70, y - h / 2 - 60, WIDE + 140, h + 150)

                def still(q):
                    q.translate(x, y)
                    d.come(q, i, 9.0)
                    d.board(q, i, 9.0, WIDE, h)
                    self.write(q, row, big, 9.0)

                self.boards[i] = once(self.area, self.scale, still, seen)
            lay(p, self.boards[i])
        p.save()
        p.translate(x, y)
        d.come(p, i, s)
        if not ready:
            d.board(p, i, s, WIDE, h)
        d.over(p, i, s, t, WIDE, h)
        z = s - d.AT
        if z > 0:
            if not ready:
                self.write(p, row, big, z)
            k, plain = back(z / 0.3, 2), d.ink not in (CREAM, YELLOW)
            ink, on = (d.ink, d.paper) if plain else (INK, YELLOW)
            sign(p, row, -WIDE / 2 + h * 0.5, 0, h * (0.32 if plain else 0.23) * k, ink, on, t, self.g.family)
        p.restore()

    def write(self, p, row, big, z):
        """z: seconds since the words come"""
        d, h = self.dress, self.high
        if d.ink in (CREAM, YELLOW):
            dot(p, YELLOW, -WIDE / 2 + h * 0.5, 0, h * 0.34 * back(z / 0.3, 2))
        left = -WIDE / 2 + h + 22
        say(p, big, left, big.cap / 2 - h * (0.13 + d.UP), d.ink, z, 0.03, d.shade, "pop")
        fade = tint(d.note, 255 * part((z - 0.25) / 0.25))
        small(p, row.small, left, h * (0.335 - d.UP), 46, fade, 0, WIDE - h - 56)


def of(game, own=(), picture=None):
    """the page for this game. own, picture: what a file in extras/ has for it"""
    its = {"g": game, "own": tuple(own), "own_picture": picture and staticmethod(picture), "__doc__": Close.__doc__}
    return type("Close", (Close,), its)
