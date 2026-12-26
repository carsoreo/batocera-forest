"""Letters for some days of the year, among the others when the style is left to chance: snow around Christmas, fireworks at New Year, a pumpkin in
October. As in letters_in.py and letters_out.py, and all of it drawn: no picture files."""

import math
import random

from . import look, motion
from .letters_in import Colour, Letters, Path, Point, QtGui, Qt, Rect, clear, filled, mix, picture, put

SNOW, GOLD, ORANGE, RIB, STEM = "#FFFFFF", "#F2C14E", "#E8842C", "#B85C16", "#5E8C3A"


class Coming(Letters):
    """the letters come up one after the other"""

    def prepare(self):
        self.whole = [filled(path, self.colour()) for path, _, _ in self.letters]

    def colour(self):
        return look.CREAM

    def word_at(self, p, t):
        for i, (_, x, _) in enumerate(self.letters):
            on = motion.ease((t - 0.4 - i * 0.05) / 0.3)
            self.fade(p, on)
            put(p, self.whole[i], x, self.line + 14 * self.u * (1 - on))
        self.fade(p, 1)


# ---- Christmas


class Flakes:
    """snow that falls through a box of the page"""

    def __init__(self, box, u, many):
        r = random.Random(12)
        self.box, self.u = box, u
        # across, how far down at first, px a second, size, when it sways
        self.all = [
            (r.random(), r.random(), r.uniform(26, 58), r.uniform(1.4, 3.4), r.uniform(0, 6.3)) for _ in range(many)
        ]

    def draw(self, p, t):
        box, u = self.box, self.u
        for across, down, speed, size, sway in self.all:
            gone = (down + t * speed * u / box.height()) % 1
            edge = min(1, gone * 5, (1 - gone) * 5) * min(1, across * 8, (1 - across) * 8)
            p.setBrush(clear(SNOW, 210 * edge))
            p.drawEllipse(
                Point(
                    box.x() + 8 * u + across * (box.width() - 16 * u) + 5 * u * math.sin(t * 1.1 + sway),
                    box.y() + gone * box.height(),
                ),
                size * u,
                size * u,
            )


class Snowfall(Coming):
    """it snows, and the snow stays on the letters"""

    UP, DOWN, ASIDE = 190, 24, 60
    # how high it lies in the end; when it begins to, and how long that takes
    DEEP, FROM, LONG = 11, 1.2, 6

    def colour(self):
        return look.RING

    def prepare(self):
        super().prepare()
        u, across = self.u, self.wide / 2 + self.ASIDE * self.u
        self.caps = {}
        self.flakes = Flakes(
            Rect(self.middle - across, self.line - (self.UP - 5) * u, 2 * across, (self.UP + self.DOWN - 10) * u), u, 46
        )

    def lying(self, step):
        """the snow on all letters, so many px deep: what is left of a letter when the same one, a little lower, is
        taken away, and a bit above it. Each is made when it is needed, a few ms every half second"""
        if step in self.caps:
            return self.caps[step]
        deep = step * self.u

        def draw(p):
            p.setBrush(Colour(SNOW))
            p.setPen(QtGui.QPen(Colour(SNOW), 2 * self.u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            for path, x, _ in self.letters:
                p.drawPath(path.translated(x, self.line - deep * 0.35))
            p.setCompositionMode(p.CompositionMode_DestinationOut)
            for path, x, _ in self.letters:
                p.drawPath(path.translated(x, self.line + deep * 0.65))

        self.caps[step] = picture(
            Rect(
                self.middle - self.wide / 2 - 12 * self.u,
                self.line - self.cap - 14 * self.u,
                self.wide + 24 * self.u,
                self.cap + 20 * self.u,
            ),
            draw,
        )
        return self.caps[step]

    def paint(self, p, t, light):
        self.word_at(p, t)
        deep = math.ceil(motion.part((t - self.FROM) / self.LONG) * self.DEEP)
        if deep:
            put(p, self.lying(deep), 0, 0)
        self.fade(p, motion.part(t / 0.6))
        self.flakes.draw(p, t)
        self.fade(p, 1)


class SnowedIn(Snowfall):
    """it goes on snowing, and the word sinks into it"""

    UP, DOWN, HIGH = 100, 50, 0.8  # how much of the letters goes under

    def paint(self, p, t, light):
        u = self.u
        self.word_at(p, 9)
        put(p, self.lying(self.DEEP), 0, 0)
        k = motion.part((t - 0.5) / 3.6)
        level = self.cap * self.HIGH * k * (2 - k)
        half = self.wide / 2 + 44 * u
        foot = self.line + 12 * u
        drift = Path(Point(self.middle - half, foot))
        for n in range(1, 40):
            a = n / 40 * 2 - 1
            high = (level + 10 * u * k + 4 * u * k * math.sin(a * 9) + 3 * u * k * math.sin(a * 23)) * (1 - a**6)
            drift.lineTo(self.middle + a * half, foot - high)
        drift.lineTo(self.middle + half, foot)
        drift.closeSubpath()
        if k > 0:
            g = QtGui.QLinearGradient(0, foot - level - 14 * u, 0, foot)
            g.setColorAt(0, Colour("#F4F8F6"))
            g.setColorAt(1, Colour("#A9BBB2"))
            p.setBrush(g)
            p.drawPath(drift)
        self.flakes.draw(p, t + 7)


# ---- New Year


class Rockets(Coming):
    """rockets go up behind the word and burst over it"""

    UP, DOWN, ASIDE = 262, 44, 110
    # seconds from one to the next, on the way up, and in the air
    EVERY, RISE, BURST, SPARKS = 0.62, 0.5, 1.35, 34

    def prepare(self):
        super().prepare()
        r = random.Random(31)
        self.shows = []
        for _ in range(9):
            self.shows.append(
                (
                    r.uniform(-0.5, 0.5),
                    r.uniform(105, 165),
                    r.choice(("LIGHT", "SAVER", "GLOW", "GOLD", "GOLD")),
                    [
                        (math.tau * k / self.SPARKS + r.uniform(-0.1, 0.1), (1, 0.72, 0.42)[k % 3] * r.uniform(0.9, 1))
                        for k in range(self.SPARKS)
                    ],
                )
            )

    def paint(self, p, t, light):
        u = self.u
        last = int((t - 0.2) / self.EVERY) if t > 0.2 else -1
        for n in range(max(0, last - 3), last + 1):
            across, high, colour, sparks = self.shows[n % len(self.shows)]
            s = t - 0.2 - n * self.EVERY
            x = self.middle + across * self.wide
            colour = GOLD if colour == "GOLD" else getattr(look, colour)
            if s < self.RISE:
                k = motion.ease(s / self.RISE)
                for tail in range(4):
                    p.setBrush(clear(GOLD, 200 - 45 * tail))
                    p.drawEllipse(
                        Point(x, self.line - (high * max(0, k - tail * 0.05)) * u),
                        (2.4 - tail * 0.4) * u,
                        (4 - tail * 0.6) * u,
                    )
                continue
            s -= self.RISE
            if s >= self.BURST:
                continue
            wide = 82 * (1 - math.exp(-4.2 * s))
            left = 1 - s / self.BURST
            for angle, far in sparks:
                p.setBrush(
                    mix(
                        "#FFFFFF",
                        colour,
                        s * 5,
                        255 * min(1, left * 1.6) * (1 if s < 0.7 or int(s * 40 + angle * 9) % 2 else 0.3),
                    )
                )
                size = (1.4 + 2.4 * left) * u
                p.drawEllipse(
                    Point(
                        x + math.cos(angle) * wide * far * u,
                        self.line - high * u + (math.sin(angle) * wide * far + 34 * s * s) * u,
                    ),
                    size,
                    size,
                )
        self.word_at(p, t)


class Sparkler(Coming):
    """the word burns down from its first letter to its last, as a sparkler does"""

    UP, DOWN, ASIDE = 130, 80, 70
    FROM, LONG = 0.6, 2.6

    def prepare(self):
        super().prepare()
        self.burnt = [filled(path, "#4A4E4B") for path, _, _ in self.letters]

    def paint(self, p, t, light):
        u = self.u
        k = (t - self.FROM) / self.LONG
        left = self.middle - self.wide / 2
        at = left + self.wide * k
        for i, (_, x, wide) in enumerate(self.letters):
            gone = motion.part((at - x + wide / 2) / wide) if k > 0 else 0
            self.fade(p, gone)
            put(p, self.burnt[i], x, self.line)
            self.fade(p, 1 - gone)
            put(p, self.whole[i], x, self.line)
        self.fade(p, 1)
        if 0 < k < 1:
            r = random.Random(int(t * 30))
            for _ in range(26):
                a, far = r.uniform(0, math.tau), r.random() ** 0.6
                size = r.uniform(1.2, 2.8) * (1.2 - far) * u
                p.setBrush(clear(r.choice((GOLD, "#FFFFFF", GOLD)), 255 * (1 - far * 0.7)))
                p.drawEllipse(
                    Point(at + math.cos(a) * far * 50 * u, self.line - self.cap / 2 + math.sin(a) * far * 50 * u),
                    size,
                    size,
                )
        # what is left smokes for a while, and one letter glows again and again
        for i, (_, x, _) in enumerate(self.letters):
            s = t - self.FROM - self.LONG * (i + 1) / len(self.letters)
            if s > 0:
                smoke(p, x, self.line - self.cap, s + i, u, 0.5 if i % 2 else 0.3)
        if k > 1:
            self.fade(p, 0.5 * max(0, math.sin((t - self.FROM - self.LONG) * 2.2)) ** 2)
            put(p, self.whole[-1], self.letters[-1][1], self.line)


def smoke(p, x, y, t, u, strong):
    """a thin thread of smoke that rises from x, y"""
    for n in range(7):
        k = (t * 0.5 + n / 7) % 1
        p.setBrush(clear("#C9D0CC", 90 * strong * (1 - k) * min(1, k * 6)))
        p.drawEllipse(Point(x + 6 * u * math.sin(k * 5 + t * 0.8), y - 44 * k * u), (2 + 5 * k) * u, (2 + 5 * k) * u)


# ---- October


class Pumpkin:
    """a pumpkin with a face, a light in it. 0, 0 is the middle of its foot"""

    def __init__(self, high, u):
        self.high, self.u = high, u
        w, h = high * 1.24, high
        r = w / 2
        self.body = picture(Rect(-r - 2, -h * 1.25, w + 4, h * 1.3), lambda p: self.shape(p, w, h))
        self.out, self.lit = (
            picture(Rect(-r, -h, w, h), lambda p, c=c: self.face(p, w, h, c)) for c in ("#3A2110", "#FFE08A")
        )

    def shape(self, p, w, h):
        p.setBrush(Colour(STEM))
        p.drawRoundedRect(Rect(-w * 0.05, -h * 1.17, w * 0.12, h * 0.3), w * 0.03, w * 0.03)
        for off, wide in ((-0.27, 0.46), (0.27, 0.46), (-0.13, 0.46), (0.13, 0.46), (0, 0.42)):
            p.setPen(QtGui.QPen(Colour(RIB), max(1.0, w * 0.025)))
            p.setBrush(Colour(ORANGE))
            p.drawEllipse(Rect(w * (off - wide / 2), -h, w * wide, h))

    def face(self, p, w, h, colour):
        p.setBrush(Colour(colour))
        for side in (-1, 1):
            p.drawPolygon(
                QtGui.QPolygonF(
                    [
                        Point(side * w * 0.10, -h * 0.52),
                        Point(side * w * 0.28, -h * 0.52),
                        Point(side * w * 0.19, -h * 0.72),
                    ]
                )
            )
        p.drawPolygon(
            QtGui.QPolygonF(
                [
                    Point(w * x, h * y)
                    for x, y in (
                        (-0.32, -0.40),
                        (-0.2, -0.34),
                        (-0.13, -0.40),
                        (-0.05, -0.32),
                        (0.05, -0.32),
                        (0.13, -0.40),
                        (0.2, -0.34),
                        (0.32, -0.40),
                        (0.2, -0.17),
                        (0.08, -0.13),
                        (0.03, -0.2),
                        (-0.03, -0.2),
                        (-0.08, -0.13),
                        (-0.2, -0.17),
                    )
                ]
            )
        )

    def draw(self, word, p, x, y, light, tall=1.0, lean=0.0):
        """light: how bright its candle is; tall: how tall it is, when it lands on something"""
        p.save()
        p.setRenderHint(p.SmoothPixmapTransform)
        p.translate(x, y)
        p.rotate(lean)
        p.scale(1 / math.sqrt(tall), tall)
        put(p, self.body, 0, 0)
        put(p, self.out, 0, 0)
        word.fade(p, light)
        put(p, self.lit, 0, 0)
        word.fade(p, 1)
        p.restore()


def candle(t):
    return 0.82 + 0.12 * math.sin(t * 11) + 0.06 * math.sin(t * 27 + 1)


class Hopper(Coming):
    """a pumpkin hops over the letters, and each gives way a little"""

    UP, DOWN, ASIDE = 170, 20, 90
    # when it comes, seconds for a hop, until it comes again, how high it hops
    FROM, HOP, PAUSE, HIGH = 1.0, 0.4, 1.1, 40

    def prepare(self):
        super().prepare()
        self.pumpkin = Pumpkin(36 * self.u, self.u)
        self.round = (len(self.word) + 1) * self.HOP + self.PAUSE

    def paint(self, p, t, light):
        u = self.u
        spots = [x for _, x, _ in self.letters]
        s = (t - self.FROM) % self.round if t > self.FROM else -1
        n, k = divmod(s / self.HOP, 1) if s >= 0 else (-1, 0)
        n = int(n)
        low = [0.0] * len(spots)
        # it has just landed there
        if 1 <= n <= len(spots):
            low[n - 1] = 7 * math.sin(motion.part(k / 0.5) * math.pi)
        for i, (_, x, _) in enumerate(self.letters):
            on = motion.ease((t - 0.4 - i * 0.05) / 0.3)
            self.fade(p, on)
            put(p, self.whole[i], x, self.line + (14 * (1 - on) + low[i]) * u)
        self.fade(p, 1)
        if n < 0 or n > len(spots):
            return
        way = [self.middle - self.wide / 2 - 60 * u, *spots, self.middle + self.wide / 2 + 60 * u]
        x = way[n] + (way[n + 1] - way[n]) * k
        top = self.line - self.cap - 2 * u
        edge = motion.part(k * 4) if n == 0 else motion.part((1 - k) * 4) if n == len(spots) else 1
        self.fade(p, edge)
        p.save()
        seen, self.seen = self.seen, self.seen * edge
        self.pumpkin.draw(
            self,
            p,
            x,
            top - self.HIGH * 4 * k * (1 - k) * u + (low[n - 1] * u if 1 <= n and k < 0.5 else 0),
            candle(t),
            1 - 0.22 * math.exp(-k * 9) * (n > 0),
            14 * math.sin(k * math.pi * 2),
        )
        self.seen = seen
        p.restore()


class CandleOut(Coming):
    """the O is a pumpkin, and its light goes out"""

    UP, DOWN, ASIDE = 130, 24, 20
    O, OUT = 2, 1.35  # which letter it is; when that happens

    def prepare(self):
        super().prepare()
        self.grey = [filled(path, "#7C827E") for path, _, _ in self.letters]
        self.pumpkin = Pumpkin(self.cap * 1.05, self.u)

    def paint(self, p, t, light):
        s = t - self.OUT
        dim = motion.part(s / 1.2)
        for i, (_, x, _) in enumerate(self.letters):
            if i != self.O:
                self.fade(p, dim)
                put(p, self.grey[i], x, self.line)
                self.fade(p, 1 - dim)
                put(p, self.whole[i], x, self.line)
        self.fade(p, 1)
        lit = (
            candle(t)
            if s < -0.35
            else (0.2, 0.9, 0.15, 0.7, 0.4, 0.1, 0.3)[int((s + 0.35) / 0.05) % 7]
            if s < 0
            else 0.35 * max(0, math.sin(s * 2.4 - 3.5)) ** 8
            if s > 2
            else 0
        )
        x = self.letters[self.O][1]
        self.pumpkin.draw(
            self, p, x, self.line + 2 * self.u, lit, 1 - 0.05 * motion.part(s) + 0.012 * math.sin(max(0, s) * 2.2)
        )
        if s > 0:
            smoke(p, x, self.line - self.cap * 1.25, s, self.u, 1.6 * math.exp(-s * 0.25))


IN, OUT = (
    {"snow": Snowfall, "fireworks": Rockets, "pumpkin": Hopper},
    {"snow": SnowedIn, "fireworks": Sparkler, "pumpkin": CandleOut},
)
