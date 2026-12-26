"""The word while a game closes, one ending for each of the styles in letters_in.py, and a little sad: the sign burns out, the letters wilt,
the shutters come down, the blocks crumble, the letters run empty.

  word = make("hop", w, h);  word.draw(painter, t);  word.area

t: seconds since the game was left. The word can be read in the first second, and something moves for as long as the page is there, so that
nothing looks stuck."""

import math
import random

from . import look, motion
from .letters_in import (
    Blocks,
    Boxes,
    Colour,
    Fill,
    Letters,
    Path,
    Plain,
    Point,
    QtGui,
    Qt,
    Rect,
    clear,
    filled,
    mix,
    picture,
    put,
)

GREY = "#8A908C"  # of what has given up


class BurnOut(Letters):
    """a neon sign that dies letter by letter. One comes loose and hangs, the last one glimmers on"""

    SIZE, GAP, HEAVY = 66, 11, 2.6
    UP, DOWN, ASIDE = 80, 92, 70
    # when each letter goes, which one hangs, which one glimmers
    ORDER, LOOSE, LAST = (4, 0, 5, 2, 1, 3, 6), 5, 6

    def prepare(self):
        self.lit, self.dead = (
            [filled(path, colour) for path, _, _ in self.letters] for colour in (look.CREAM, clear("#4A504C", 150))
        )
        self.glow = [self.halo(path) for path, _, _ in self.letters]

    def halo(self, path):
        def draw(p):
            for width, alpha in ((15, 16), (8, 30)):
                p.setPen(QtGui.QPen(clear(look.GLOW, alpha), width * self.u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)

        room = 9 * self.u
        return picture(path.boundingRect().adjusted(-room, -room, room, room), draw)

    def since(self, i, t):
        return t - 0.35 - self.ORDER.index(i) * 0.27

    def light(self, i, t):
        """how bright a letter is, 0 to 1"""
        s = self.since(i, t)
        if s < 0:
            return 1.0 if s < -0.5 or int(s * 30) % 7 else 0.55
        if s < 0.24:
            return (0.2, 0.9, 0.1, 0.65, 0.05, 0.4)[int(s / 0.04)]
        if i != self.LAST:
            return 0.0
        k = (s - 0.5) % 1.7
        return (
            (0.75, 0.15, 0.6, 0.1, 0.35, 0.5, 0.2)[int(k / 0.07)] * max(0.45, math.exp(-s * 0.12))
            if s > 0.5 and k < 0.49
            else 0.02
        )

    def paint(self, p, t, light):
        for i, (_, x, wide) in enumerate(self.letters):
            bright, s = self.light(i, t), self.since(i, t)
            p.save()
            p.translate(x, self.line)
            if i == self.LOOSE and s > 0:
                p.setRenderHint(p.SmoothPixmapTransform)
                p.translate(-wide / 2, -self.cap)
                p.rotate(34 * (1 - math.exp(-2.1 * s) * math.cos(6.5 * s)))
                p.translate(wide / 2, self.cap)
            self.fade(p, 1 - bright)
            put(p, self.dead[i], 0, 0)
            self.fade(p, bright)
            if bright > 0.3:
                put(p, self.glow[i], 0, 0)
            put(p, self.lit[i], 0, 0)
            p.restore()
            if 0 < s < 0.55:
                self.sparks(p, i, x, s)

    def sparks(self, p, i, x, s):
        r, u = random.Random(i), self.u
        p.setBrush(clear(look.LIGHT, 255 * (1 - s / 0.55)))
        for _ in range(5):
            a, v = r.uniform(-1.3, 1.3), r.uniform(40, 120)
            p.drawEllipse(
                Point(x + a * v * s * u, self.line - self.cap * 0.6 + (-v * 0.6 * s + 420 * s * s) * u),
                2.4 * u,
                2.4 * u,
            )


class Wilt(Letters):
    """the letters lose heart: they sink and lean, sigh, and one of them weeps. The last one falls over"""

    UP, DOWN, ASIDE = 100, 60, 60
    LEAN, WEEPS = (-7, 6, -4, 9, -12, 7, 0), 2
    # seconds: from one tear to the next, and the parts of it
    TEAR, GROWS, FALLS, SPLASH = 2.1, 0.5, 0.35, 0.35

    def paint(self, p, t, light):
        u = self.u
        for i, (path, x, wide) in enumerate(self.letters):
            s = max(0, t - 0.4 - i * 0.11)
            sinks = 1 - math.exp(-2.6 * s) * math.cos(3.4 * s)
            up = 14 * math.sin(motion.part(s / 0.34) * math.pi)
            sigh = math.sin(max(0, t - 2.1 - i * 0.05) * 2.5) * 0.028 * motion.part((t - 2.1) / 0.6)
            tall = 1 - 0.15 * sinks + sigh
            p.save()
            p.translate(x, self.line - up * u)
            if i == len(self.word) - 1:
                f = motion.part((t - 1.5) / 0.5)
                lies = 78 * f**2.4 - (9 * math.sin(motion.part((t - 2) / 0.28) * math.pi) if t > 2 else 0)
                p.translate(wide * (0.42 - 0.5 * f * f), 0)
                p.rotate(lies)
                p.translate(-wide * 0.42, 0)
            else:
                p.rotate(self.LEAN[i] * sinks)
            p.scale(1 / math.sqrt(tall), tall)
            p.setBrush(mix(look.CREAM, GREY, 1 - math.exp(-1.5 * s)))
            p.drawPath(path)
            p.restore()
        if t > 1.7:
            self.weep(p, (t - 1.7) % self.TEAR)

    def weep(self, p, k):
        """k: seconds since this tear began"""
        u = self.u
        _, x, wide = self.letters[self.WEEPS]
        x += wide * 0.3
        y, floor = self.line - self.cap * 0.2, self.line + 46 * u
        if k < self.GROWS + self.FALLS:
            size = 9 * u * motion.part(k / self.GROWS)
            at = y + (floor - y) * motion.part((k - self.GROWS) / self.FALLS) ** 2
            drop = Path(Point(x, at - 2.3 * size))
            drop.cubicTo(x + 0.3 * size, at - 1.1 * size, x + size, at - 0.6 * size, x + size, at)
            drop.arcTo(Rect(x - size, at - size, 2 * size, 2 * size), 0, -180)
            drop.cubicTo(x - size, at - 0.6 * size, x - 0.3 * size, at - 1.1 * size, x, at - 2.3 * size)
            p.setBrush(Colour(look.LIGHT))
            p.drawPath(drop)
            return
        z = (k - self.GROWS - self.FALLS) / self.SPLASH
        if z >= 1:
            return
        p.setBrush(clear(look.LIGHT, 255 * (1 - z)))
        for d in (-1, -0.4, 0.5, 1.1):
            p.drawEllipse(
                Point(x + d * 26 * z * u, floor - 40 * z * (1 - z) * (1.4 - abs(d) * 0.5) * u), 2.6 * u, 2.6 * u
            )
        p.setBrush(Qt.NoBrush)
        p.setPen(QtGui.QPen(clear(look.LIGHT, 150 * (1 - z)), 2 * u))
        p.drawEllipse(Point(x, floor), 24 * z * u, 5 * z * u)
        p.setPen(Qt.NoPen)


class Shutters(Boxes):
    """closed for tonight: a shutter comes down over every letter; now and then one looks out once more"""

    SLATS, LOOKS, EVERY = 8, (4, 1, 5), 1.9  # on a shutter; which letters look out, and how often

    def prepare(self):
        super().prepare()
        self.empty = self.frame(self.EDGE, clear(self.INSIDE, 230))
        self.cream = [filled(path, look.CREAM) for path, _, _ in self.letters]
        self.shutters = [
            picture(Rect(0, 0, *self.box), lambda p, path=path: self.shutter(p, path))[0] for path, _, _ in self.letters
        ]

    def shutter(self, p, path):
        """the word is painted on them"""
        wide, high = self.box
        self.clipped(p)
        slat = high / self.SLATS
        for n in range(self.SLATS):
            g = QtGui.QLinearGradient(0, slat * n, 0, slat * (n + 1))
            for at, colour in ((0, "#3B423E"), (0.75, "#242A27"), (1, "#121614")):
                g.setColorAt(at, Colour(colour))
            p.fillRect(Rect(0, slat * n, wide, slat), g)
        p.setBrush(clear(look.CREAM, 95))
        p.drawPath(path.translated(wide / 2, self.foot - self.top))
        p.fillRect(Rect(0, high - 5 * self.u, wide, 5 * self.u), Colour(look.RING))

    def down(self, i, t):
        """how far the shutter has come, 0 to 1"""
        s = t - 0.4 - i * 0.17
        if s < 0.34:
            return motion.part(s / 0.34) ** 2
        s -= 0.34
        up = 0.13 * math.sin(motion.part(s / 0.16) * math.pi) + 0.04 * math.sin(motion.part((s - 0.16) / 0.1) * math.pi)
        n, k = divmod(t - 2.6, self.EVERY)
        if n >= 0 and i == self.LOOKS[int(n) % len(self.LOOKS)]:
            up = max(up, 0.42 * motion.ease(k / 0.45) if k < 0.95 else 0.42 * (1 - motion.part((k - 0.95) / 0.18) ** 2))
        return 1 - up

    def paint(self, p, t, light):
        wide, high = self.box
        for i in range(len(self.word)):
            x, shown = self.place(i), round(high * self.down(i, t))
            put(p, self.empty, x, self.top)
            put(p, self.cream[i], x + wide / 2, self.foot)
            if shown:
                p.drawImage(x, self.top, self.shutters[i], 0, high - shown, wide, shown)


class Crumble(Blocks):
    """the blocks come loose and fall into a heap, and the snake goes home over it, again and again"""

    UP, DOWN, ASIDE = 100, 72, 130
    # the snake; the row where all ends up; when it comes, and how often
    LONG, SPEED, FLOOR, FIRST, EVERY = 9, 13, 12, 1.9, 6.5

    def prepare(self):
        super().prepare()
        self.top = round(self.line - 7.6 * self.cell)
        r = random.Random(8)
        self.falls, high = [], {}
        for late, (x, y) in sorted((0.75 + r.random() * 1.1 + (6 - b[1]) * 0.045, b) for b in self.blocks):
            to = min(self.columns, max(-1, x + r.choice((-2, -1, 0, 0, 1, 2))))
            to = min((to - 1, to, to + 1), key=lambda c: high.get(c, 0))
            high[to] = high.get(to, 0) + 1
            row = self.FLOOR - high[to]
            self.falls.append((late, x, y, to, row, math.sqrt((row - y) / 34), r.uniform(-1, 1)))

    def paint(self, p, t, light):
        word = look.CREAM, GREY
        self.fade(p, 0.18 * motion.part((t - 0.7) / 1.6))
        # where the word was
        for x, y in self.blocks:
            self.block(p, x, y, word, 0)
        self.fade(p, 1)
        for late, x, y, to, row, long, shake in self.falls:
            d = t - late
            if d < 0:
                self.block(p, x + (0.13 * math.sin(t * 60 + shake * 9) if d > -0.25 else 0), y, word, 0)
                continue
            k = min(1, d / long)
            hop = 0.7 * math.sin(motion.part((d - long) / 0.16) * math.pi)
            self.block(p, x + (to - x) * k, y + (row - y) * k * k - hop, word, d / 1.4)
        if t < self.FIRST:
            return
        head = (t - self.FIRST) % self.EVERY * self.SPEED - 4
        for n in range(self.LONG):
            if -4 < head - n < self.columns + 8:
                self.block(
                    p,
                    int(head) - n,
                    self.FLOOR,
                    (look.SAVER, look.RING),
                    n / self.LONG,
                    1.2 if n == 0 else 1.05 - n * 0.03,
                )


class Drain(Fill):
    """what filled the letters runs out again, and drips"""

    DOWN = 88
    LONG, DEEP = 2.3, 62  # seconds until they are empty; how far a drop falls

    def prepare(self):
        super().prepare()
        self.dim = self.whole(lambda p: p.setPen(QtGui.QPen(Colour(20, 26, 23), 3 * self.u)))

    def paint(self, p, t, light):
        k = motion.part((t - 0.3) / self.LONG)
        super().paint(p, t + 9, 1 - k * k * (3 - 2 * k))
        self.fade(p, 0.5 * motion.part((t - 1.6) / 1.4))
        p.drawImage(self.sheet.topLeft(), self.dim)
        self.fade(p, 1)
        for i, (_, x, wide) in enumerate(self.letters):
            s, every = t - 0.55 - (i * 3 % 7) * 0.19, 1.05 + (i % 3) * 0.2
            if s < 0:
                continue
            n, z = divmod(s, every)
            n = int(n)
            # in the end only one here and there
            if n > 2 and (n + i) % 4:
                continue
            self.drop(p, x + wide * (0.2, -0.22, 0.05)[(i + n) % 3], z, max(2.8, 4.8 - n) * self.u)

    def drop(self, p, x, z, size):
        """z: seconds since it began to hang there"""
        alpha = 1 - motion.part((z - 0.6) / 0.14)
        foot = self.line + 3 * self.u + self.DEEP * self.u * (max(0, z - 0.3) / 0.42) ** 2
        grown = size * motion.part(z / 0.3)
        if alpha > 0:
            p.setBrush(clear(look.RING, 255 * alpha))
            p.drawEllipse(Point(x, foot), grown * 0.85, grown * (1 + 0.5 * motion.part((z - 0.3) / 0.3)))


STYLES = {"neon": BurnOut, "hop": Wilt, "reels": Shutters, "snake": Crumble, "fill": Drain}


def make(style, w, h, line=None, size=1.0):
    """Closing in this style; any other name: as it is, without motion"""
    from . import letters_season

    return {**STYLES, **letters_season.OUT}.get(style, Plain)("CLOSING", w, h, line, size)
