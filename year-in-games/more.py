"""Pages for a year of any kind. There are more of them than one show has room for: choice.py takes those that say the most of the year at hand. worth(y) is how
much that is, 0 to 1, and 0 when there is nothing to say; `theme` is what a page is about, and says(y) what it tells: no two that tell the same."""

import collections
import math
import random
import time

from PyQt5 import QtGui

import facts
import genres
from forest import look
from kit import (
    POPS,
    Bits,
    C,
    P,
    Qt,
    R,
    back,
    bounce,
    count,
    cover,
    ease,
    flat,
    jump,
    knock,
    lay,
    lines,
    mix,
    once,
    part,
    pip,
    put,
    say,
    scaled,
    small,
    smooth,
    star,
    tint,
    wide_of,
    word,
)
from pages import CREAM, INK, ORANGE, PINK, PLACES, RED, VIOLET, YELLOW, Page, long, many, pill
from worlds import box, dot, shape

MANY_PIPS = look.SAVER, PINK, YELLOW, "#3FA9FF", ORANGE, VIOLET


class More(Page):
    theme = "what"
    long = 7.2

    @staticmethod
    def worth(y):
        return 0.0

    @staticmethod
    def says(y):
        return None

    @classmethod
    def fits(cls, y):
        return cls.worth(y) > 0

    def once(self, draw, *seen):
        return once(self.area, self.scale, draw, R(*seen) if seen else None)

    def line(self, p, text, x, y, px, colour, s, align=0.5, room=1500):
        """small words that come up"""
        k = part(s / 0.3)
        if k:
            small(p, text, x, y + 18 * (1 - ease(k)), px, tint(colour, 255 * k), align, room)


def named(y, key):
    return next((g for g in y.games if g.key == key), None)


# ---- a small sign for each family


def icon(p, key, x, y, s, ink, ground, t=0.0):
    """inside of a circle with the radius s around (x, y)"""
    p.save()
    p.translate(x, y)
    p.scale(s / 100, s / 100)
    if key == "racing":
        p.rotate(18 * math.sin(t * 2.2))
        dot(p, ink, 0, 0, 92)
        dot(p, ground, 0, 0, 66)
        for a in (0, 120, 240):
            p.save()
            p.rotate(a)
            box(p, ink, -12, 0, 24, 76)
            p.restore()
        dot(p, ink, 0, 0, 26)
    elif key == "sports":
        p.rotate(t * 60)
        dot(p, ink, 0, 0, 90)
        dot(p, ground, 0, 0, 28)
        for i in range(5):
            a = i * 2 * math.pi / 5
            dot(p, ground, 66 * math.cos(a), 66 * math.sin(a), 19)
    elif key == "fighting":
        p.rotate(-10)
        box(p, ink, -66, -78, 128, 116, 46)
        box(p, ink, -92, -34, 60, 58, 26)
        box(p, ink, -46, 48, 92, 34, 8)
        box(p, ground, -30, -78, 7, 60, 3)
    elif key == "platform":
        box(p, ink, -88, 30, 80, 60, 6)
        box(p, ink, 0, -20, 88, 110, 6)
        shape(p, ink, (-62, -84), (-14, -32), (-44, -32), (-44, 6), (-80, 6), (-80, -32), (-110, -32))
    elif key == "shooter":
        shape(p, ink, (0, -92), (34, 20), (90, 70), (30, 62), (0, 84), (-30, 62), (-90, 70), (-34, 20))
        dot(p, ground, 0, -8, 13, 24)
    elif key == "role":
        p.rotate(45)
        shape(p, ink, (-15, -78), (0, -102), (15, -78), (15, 26), (-15, 26))
        box(p, ink, -50, 26, 100, 20, 8)
        box(p, ink, -10, 46, 20, 50, 8)
    elif key == "quest":
        dot(p, ink, 0, 0, 92)
        dot(p, ground, 0, 0, 72)
        p.rotate(35 + 12 * math.sin(t * 1.7))
        shape(p, ink, (0, -60), (20, 0), (-20, 0))
        shape(p, mix(ink, ground, 0.5), (0, 60), (20, 0), (-20, 0))
    elif key == "music":
        dot(p, ink, -48, 58, 34, 27)
        dot(p, ink, 52, 38, 34, 27)
        box(p, ink, -30, -66, 15, 126)
        box(p, ink, 70, -86, 15, 126)
        shape(p, ink, (-30, -66), (85, -86), (85, -50), (-30, -30))
    elif key == "puzzle":
        for u, v in ((-1.5, 0), (-0.5, 0), (0.5, 0), (-0.5, -1)):
            box(p, ink, u * 60, v * 60 + 4, 56, 56, 8)
    elif key == "party":
        p.rotate(-12)
        box(p, ink, -76, -76, 152, 152, 28)
        for u, v in ((-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)):
            dot(p, ground, u * 40, v * 40, 15)
    elif key == "arcade":
        box(p, ink, -72, 40, 144, 48, 14)
        p.rotate(12 * math.sin(t * 3))
        box(p, ink, -9, -50, 18, 96)
        dot(p, ink, 0, -60, 33)
    elif key == "strategy":
        dot(p, ink, 0, -56, 32)
        shape(p, ink, (-24, -30), (24, -30), (46, 56), (-46, 56))
        box(p, ink, -62, 54, 124, 32, 10)
    elif key == "sim":
        shape(p, ink, (0, -88), (92, -8), (-92, -8))
        box(p, ink, -62, -10, 124, 92, 6)
        box(p, ground, -17, 26, 34, 56, 4)
    else:
        shape(p, ink, (20, -96), (-56, 14), (-6, 14), (-22, 94), (58, -22), (8, -22))
    p.restore()


class Taste(More):
    """the kind of game: a hall full of machines, and the light stops at one of them"""

    ground, long, STOP = "#0C4650", 7.6, 2.0

    @staticmethod
    def lead(y):
        """(1: by time or 2: by number, the kinds as far as each place is sure). What nobody knows the kind of could be
        of any of them"""
        more = collections.Counter()
        for g in y.games:
            more[g.family] += g.more
        told = {f[0] for f in y.families}
        dark = y.seconds - sum(f[1] for f in y.families) + y.more - sum(s for f, s in more.items() if f in told)
        rows = [(*f, more[f[0]]) for f in y.families]
        return facts.ranked(rows, (dark, len(y.games) + y.missing - sum(f[2] for f in y.families)))

    @staticmethod
    def worth(y):
        at, them = Taste.lead(y)
        if not them or len(y.games) < 3 or them[0][2] < 2:
            return 0.0
        share = them[0][1] / y.seconds if at == 1 else them[0][2] / len(y.games)
        # when there is hardly another kind, the number one and the kind of player say it already
        return 0.55 + 0.4 * share if 0.3 <= share <= 0.8 else 0.5 if share > 0.8 else 0.0

    @staticmethod
    def says(y):
        return "family", Taste.lead(y)[1][0][0]

    def make(self):
        at, ((key, self.sec, self.n), *self.next) = self.lead(self.y)
        self.sec = self.sec if at == 1 else 0
        others = sum(g.more for g in self.y.games if g.family not in (key, ""))
        self.least = "at least " * (self.y.more - others >= 60)
        its = [key, *(k for k, _, _ in self.y.families if k != key)]
        # what was not played stands there too, in the dark
        rest = [f.key for f in genres.ALL if f.key not in its and f.key != "action"]
        keys = (its + rest)[:5]
        self.keys = [keys[i] for i in (3, 1, 0, 2, 4)]
        self.known = set(its)
        self.colours = dict(zip(keys, (YELLOW, PINK, "#3FA9FF", ORANGE, "#A78BFF")))
        self.name = word(genres.LABELS[key].upper(), 230, 880)
        self.bits = Bits(40, 1380, 420, 17, 700, (400, 1200))
        a = self.area

        def hall(p):
            p.fillRect(a, C(self.ground))
            for i in range(-2, 22):
                x = 960 + (i - 10) * 130
                shape(p, "#0F5660", (x, a.top()), (x + 60, a.top()), (x + 60, 860), (x, 860))
            p.fillRect(R(a.left(), 860, a.width(), a.bottom() - 860), C("#072B33"))
            p.fillRect(R(a.left(), 860, a.width(), 12), C(PINK))
            for i in range(-12, 13):
                shape(
                    p,
                    "#0D3D47",
                    (960 + i * 90, 872),
                    (960 + i * 90 + 40, 872),
                    (960 + i * 190 + 80, a.bottom()),
                    (960 + i * 190, a.bottom()),
                )

        self.hall = self.once(hall)

    def machine(self, p, key, x, foot, k, lit, t):
        """an arcade machine, k times as large"""
        colour = self.colours[key]
        p.save()
        p.translate(x, foot)
        p.scale(k, k)
        side = mix(colour, INK, 0.1 if lit else 0.62)
        shape(p, INK, (-124, 0), (-124, -470), (124, -470), (124, 0))
        shape(p, side, (-114, 0), (-114, -460), (114, -460), (114, 0))
        box(p, mix(CREAM, colour, 0.25) if lit else mix(colour, INK, 0.72), -100, -450, 200, 56, 8)
        box(p, INK, -100, -384, 200, 176, 12)
        ground = mix(colour, INK, 0.72 if lit else 0.9).name()
        box(p, ground, -90, -374, 180, 156, 8)
        icon(p, key, 0, -296, 62, C(colour) if lit else mix(colour, INK, 0.6), C(ground), t if lit else 0)
        shape(p, INK, (-114, -196), (114, -196), (130, -146), (-130, -146))
        box(p, RED, -70, -196, 10, 30, 4)
        dot(p, RED, -65, -200, 15)
        for i in range(3):
            dot(p, (YELLOW, PINK, CREAM)[i] if lit else "#4A4660", 10 + i * 36, -172, 11, 8)
        box(p, INK, -34, -112, 68, 84, 8)
        box(p, YELLOW if lit else "#4A4660", -5, -94, 10, 30, 3)
        p.restore()

    def draw(self, p, t):
        lay(p, self.hall)
        s = t - self.STOP
        go = smooth((s - 0.35) / 0.5)
        run = ease(t / self.STOP) * 12
        at = 2 if s >= 0 else int(run) % 5
        for i in (0, 4, 1, 3, 2):
            key = self.keys[i]
            k = bounce((t - 0.05 * i) / 0.5)
            x = 960 + (i - 2) * 330
            foot = 960
            size = 1.0
            if i == 2:
                x, size, foot = x - 500 * go, 1 + 0.78 * go, foot + 70 * go
            else:
                x += (-1300 if i < 2 else 1500) * go
            if abs(x - 960) < 1500 + (self.area.width() - 1920) / 2:
                self.machine(p, key, x, foot - 1100 * (1 - k), size, i == at, t)
        if s < 0.35:
            say(p, word("WHAT DO YOU PLAY?", 118), 960, 300, CREAM, t - 0.1, 0.02, INK, align=0.5)
        else:
            z = s - 0.75
            say(p, self.name, 1380, 420, YELLOW, z, 0.04, INK, align=0.5, wave=24)
            text = many(self.n, "game") + ("  \u00b7  " + self.least + long(self.sec) if self.sec >= 600 else "")
            pill(p, text, 1380, 540, 58, INK, CREAM, -2, back((z - 0.8) / 0.3, 2) if z > 0.8 else 0)
            for i, (key, sec, n) in enumerate(self.next[:3]):
                self.line(
                    p,
                    "%s  %s" % (PLACES[i + 1], genres.LABELS[key]),
                    1180,
                    690 + i * 74,
                    50,
                    CREAM,
                    z - 1.3 - i * 0.18,
                    0,
                    560,
                )
            self.bits.draw(p, z)
            if z > 0:
                j = jump(z % 0.8, 0.55, 70)
                pip(p, 1780, 1020 - j[1], 130, t, j[2], (-0.8, -0.4), "open", look.SAVER, face=-1)


class Series(More):
    """games that belong together: a train of them"""

    ground, ink, long = "#FF9D3C", INK, 7.4

    @staticmethod
    def worth(y):
        s = y.series
        if not s or len(s.games) >= len(y.games) and len(y.games) > 3:
            return 0.86 if s else 0.0
        return min(0.95, 0.55 + 0.06 * len(s.games) + 0.25 * (s.seconds / y.seconds if y.seconds else 0))

    @staticmethod
    def says(y):
        return "series", y.series.name

    def make(self):
        s = self.y.series
        some = s.games[:6]
        self.step = min(300, 1360 / len(some))
        self.cars = [cover(g, self.step - 34, 300, self.scale, POPS[i % 5]) for i, g in enumerate(some)]
        self.name = word(s.name.upper(), 250, 1560)
        self.text = many(len(s.games), "game") + (
            "  \u00b7  " + "at least " * (sum(g.more for g in s.games) >= 60) + long(s.seconds)
            if s.seconds >= 600
            else ""
        )
        a = self.area

        def land(p):
            p.fillRect(a, C(self.ground))
            dot(p, "#FFC063", 1500, 560, 330)
            for colour, y, size, seed in (("#F0802A", 900, 760, 2), ("#D9641B", 1000, 560, 5)):
                r = random.Random(seed)
                x = a.left() - 300
                while x < a.right() + 200:
                    w = size * r.uniform(0.8, 1.3)
                    dot(p, colour, x + w / 2, y, w / 2, w * 0.36)
                    x += w * 0.75
            p.fillRect(R(a.left(), 940, a.width(), a.bottom() - 940), C("#8E3B12"))
            p.fillRect(R(a.left(), 926, a.width(), 14), C(INK))

        self.land = self.once(land)

    def draw(self, p, t):
        lay(p, self.land)
        a = self.area
        n = len(self.cars)
        # it comes from the left, brakes, and stands
        whole = n * self.step + 330
        front = 960 + whole / 2 - 20
        x = front - (a.width() * 0.5 + whole) * (1 - ease((t - 0.2) / 2.0))
        speed = 1 - ease((t - 0.2) / 2.0)
        x0 = a.left() - x % 96
        while x0 < a.right():
            box(p, "#5E240A", x0, 944, 44, 26)
            x0 += 96
        shaking = 4 * math.sin(t * 34) * min(1, speed * 3)
        for i, car in enumerate(self.cars):
            cx = x - 330 - (i + 0.5) * self.step
            if cx < a.left() - 300 or cx > a.right() + 300:
                continue
            up = shaking * (1 if i % 2 else -1) + (9 * abs(math.sin((t * 2.4 + i * 0.3) * math.pi)) if t > 2.4 else 0)
            put(p, car, cx, 838 - up)
            box(p, INK, cx - self.step / 2 + 4, 836, self.step - 8, 40, 8)
            box(p, POPS[(i + 2) % 5], cx - self.step / 2 + 10, 842, self.step - 20, 24, 6)
            for side in (-0.28, 0.28):
                self.wheel(p, cx + side * self.step, 892, 34, x)
        self.engine(p, x, shaking, t, speed)
        s = t - 1.6
        say(p, self.name, 960, 330, CREAM, s, 0.045, INK, align=0.5, wave=26)
        pill(p, self.text, 960, 450, 60, INK, YELLOW, -2, back((s - 1.2) / 0.3, 2) if s > 1.2 else 0)

    def wheel(self, p, x, y, r, far):
        dot(p, INK, x, y, r)
        dot(p, "#D9D3E8", x, y, r * 0.62)
        p.setPen(QtGui.QPen(C(INK), 6))
        turn = far / r
        for k in range(2):
            dx, dy = r * 0.6 * math.cos(turn + k * math.pi / 2), r * 0.6 * math.sin(turn + k * math.pi / 2)
            p.drawLine(P(x - dx, y - dy), P(x + dx, y + dy))
        p.setPen(Qt.NoPen)

    def engine(self, p, x, up, t, speed):
        for i in range(6):  # its smoke stays behind
            k = (t * 0.9 + i / 6) % 1
            dot(p, tint(CREAM, 210 * (1 - k)), x - 84 - 260 * k * (0.25 + speed), 596 - 190 * k, 20 + 50 * k)
        box(p, INK, x - 300, 620 + up, 120, 236, 10)
        box(p, RED, x - 292, 628 + up, 104, 220, 8)
        box(p, "#FFE9A8", x - 276, 648 + up, 72, 92, 8)
        p.save()
        p.setClipRect(R(x - 276, 600 + up, 74, 140))
        pip(p, x - 240, 762 + up, 84, t, looks=(0.8, 0), mouth="smile", colour=look.SAVER)
        p.restore()
        box(p, INK, x - 196, 700 + up, 196, 156, 40)
        box(p, look.GREEN, x - 200, 708 + up, 190, 140, 36)
        box(p, INK, x - 106, 610 + up, 44, 100, 6)
        box(p, YELLOW, x - 114, 604 + up, 60, 22, 6)
        dot(p, YELLOW, x - 8, 776 + up, 20)
        shape(p, INK, (x - 40, 850), (x + 44, 906), (x - 40, 906))
        for dx, r in ((-246, 44), (-140, 34), (-60, 34)):
            self.wheel(p, x + dx, 926 - r, r, x)


class Finds(More):
    """new games against old loves, on a pair of scales"""

    ground, ink, long = "#BBA9F5", INK, 7.2

    @staticmethod
    def worth(y):
        a, b = len(y.new), len(y.old)
        if y.whole or min(a, b) < 2 or a + b < 0.6 * len(y.games):
            return 0.0
        return 0.72 + 0.15 * abs(a - b) / (a + b)

    def make(self):
        y = self.y
        self.sides = []
        for keys in (y.new, y.old):
            some = [g for g in y.games if g.key in keys]
            tiles = [cover(g, 94, 120, self.scale, POPS[i % 5], True, 5) for i, g in enumerate(some[:8])]
            self.sides.append((len(some), tiles))
        a, b = (n for n, _ in self.sides)
        # the side that goes up, with two rows on it, ends below its own words
        self.lean = max(-8, min(8, 14 * (b - a) / (a + b)))

    def draw(self, p, t):
        a = self.area
        p.fillRect(a, C(self.ground))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#C7B8F8"))
        for i in range(int(a.width() // 240) + 2):
            for j in range(int(a.height() // 240) + 2):
                p.drawEllipse(P(a.left() + i * 240 + 120 * (j % 2), a.top() + j * 240), 62, 62)
        p.fillRect(R(a.left(), 960, a.width(), a.bottom() - 960), C("#6A52C7"))
        steps = max(len(self.sides[0][1]), len(self.sides[1][1]))
        done = 0.7 + steps * 0.16
        landed = [sum(t > 0.6 + i * 0.16 + 0.3 for i in range(len(tiles))) for _, tiles in self.sides]
        lean = 3 * math.sin(t * 5) * math.exp(-max(0, t - 0.6)) + (landed[1] - landed[0]) * 0.8 if t < done + 0.3 else 0
        if t >= done + 0.3:
            k = t - done - 0.3
            lean = self.lean * (1 - math.exp(-k * 5) * math.cos(k * 11))
        came = back(t / 0.5, 1.1)
        p.save()
        p.translate(960, 760 + 700 * (1 - came))
        shape(p, INK, (-96, 200), (0, 0), (96, 200))
        shape(p, RED, (-74, 200), (0, 34), (74, 200))
        p.rotate(lean)
        box(p, INK, -760, -16, 1520, 32, 16)
        for side, (_, tiles) in zip((-1, 1), self.sides):
            box(p, (YELLOW, PINK)[side > 0], side * 470 - 270, -34, 540, 22, 8)
            for i, tile in enumerate(tiles):
                s = t - 0.6 - i * 0.16
                if s <= 0:
                    continue
                k = part(s / 0.3)
                row, col = divmod(i, 4)
                put(
                    p,
                    tile,
                    side * 470 + (col - 1.5) * 102,
                    -34 - row * 125 - 900 * (1 - k * k),
                    1 - 0.14 * math.exp(-(s - 0.3) * 12) * math.cos((s - 0.3) * 24) if k >= 1 else 1,
                )
        dot(p, INK, 0, 0, 34)
        dot(p, YELLOW, 0, 0, 20)
        if t > 0.5:
            j = jump((t - done - 0.9) % 1.1, 0.55, 60) if t > done + 0.9 else (0, 0, 1)
            pip(p, 0, -20 - j[1], 120, t, j[2], (math.copysign(0.9, lean or 1), 0.2), "open", look.SAVER)
        p.restore()
        for side, (n, _), text, colour in zip(
            (-1, 1), self.sides, ("NEW FINDS" if self.sides[0][0] != 1 else "NEW FIND", "OLD LOVES"), (YELLOW, PINK)
        ):
            x = 960 + side * 470
            s = t - done
            if s > 0:
                say(
                    p,
                    word(format(max(1, count(s, n, 0.6)), ","), 250, 500, True),
                    x,
                    250,
                    colour if colour != YELLOW else CREAM,
                    shade=INK,
                    align=0.5,
                )
                say(p, word(text, 84, 700), x, 352, INK, s - 0.3, 0.03, how="pop", align=0.5)


class Ages(More):
    """the oldest game and the newest one: a tunnel through the years between them"""

    ground, long = "#5B1A6B", 7.2

    @staticmethod
    def ends(y):
        known = sorted((g for g in y.games if g.born), key=lambda g: g.born)
        return (known[0], known[-1]) if len(known) >= 2 else None

    @staticmethod
    def worth(y):
        ends = Ages.ends(y)
        far = ends[1].born - ends[0].born if ends else 0
        return min(0.9, 0.4 + far / 80) if far >= 10 else 0.0

    def make(self):
        a, b = self.ends(self.y)
        self.two = a, b
        self.art = [cover(g, 430, 470, self.scale, POPS[i]) for i, g in enumerate(self.two)]
        self.far = b.born - a.born
        self.bits = Bits(40, 960, 560, 19, 800, (400, 1300))

    def draw(self, p, t):
        a = self.area
        p.fillRect(a, C(self.ground))
        self.way = t * 0.9 if t < 0.4 else 0.36 + (t - 0.4) * 0.35 + 0.9 * ease((t - 0.4) / 2.6)
        n = 9
        far = math.hypot(a.width(), a.height()) / 2
        sizes = [(i - int(self.way), 40 + 2700 * ((i + self.way % 1) / n) ** 2.4) for i in range(n)]
        # what is larger than the screen is only its colour
        whole = next((i for i, (_, size) in enumerate(sizes) if size / 2 > far), n - 1)
        for i, size in sizes[whole::-1]:
            colour = ("#6E2380", "#5B1A6B", "#7F2C93")[i % 3]
            if size / 2 > far:
                p.fillRect(a, C(colour))
                continue
            p.save()
            p.translate(960, 540)
            p.rotate(12 * math.sin(t * 0.7) + i * 5)
            box(p, colour, -size / 2, -size / 2, size, size, size * 0.12)
            p.restore()
        s = t - 0.3
        year = self.two[0].born + count(s, self.far, 2.4)
        stop = 2.7
        if s < stop:
            say(p, word(str(year), 290, None, True), 960, 645, CREAM, shade=INK, align=0.5)
        else:
            q = s - stop
            p.save()
            scaled(p, knock(q, 0), 960, 500)
            say(p, word(str(self.far), 360, 620, True), 960, 610, YELLOW, shade=INK, align=0.5)
            p.restore()
            say(p, word("YEARS APART", 84, 620), 960, 730, CREAM, q - 0.1, 0.03, INK, "pop", align=0.5)
            self.bits.draw(p, q)
        for side, g, art, at in zip((-1, 1), self.two, self.art, (0.4, 2.2)):
            z = s - at
            if z > 0:
                x = 960 + side * 640
                put(p, art, x + side * 900 * (1 - back(z / 0.5, 1.2)), 540 + art[2] / 2, turn=side * 3)
                pill(
                    p,
                    str(g.born),
                    x,
                    540 + art[2] / 2 + 64,
                    64,
                    (PINK, "#3FA9FF")[side > 0],
                    INK,
                    side * -3,
                    back((z - 0.35) / 0.3, 2) if z > 0.35 else 0,
                )
        # Pip runs all the way
        pip(p, 960, 1040, 140, t, legs=s * 5 if 0 < s < stop else 0, looks=(0, -0.6), mouth="open", colour=look.SAVER)


class Sitting(More):
    """the longest one: the clock runs, and the cups pile up"""

    ground, long, theme = "#1E3A5F", 7.2, "when"

    @staticmethod
    def worth(y):
        return min(0.92, 0.45 + y.longest.seconds / (10 * 3600)) if y.longest and y.longest.seconds >= 4500 else 0.0

    @staticmethod
    def says(y):
        return "one evening", time.strftime("%Y%m%d", facts.evening(y.longest)), y.longest.game

    def make(self):
        self.g = named(self.y, self.y.longest.game) or self.y.games[0]
        self.sec = self.y.longest.seconds
        self.art = cover(self.g, 420, 330, self.scale, CREAM if self.g.image else PINK, edge=8)
        a = self.area

        def room(p):
            p.fillRect(a, C(self.ground))
            for i in range(int(a.width() // 120) + 2):
                p.fillRect(R(a.left() + i * 120, a.top(), 52, 860 - a.top()), C("#224269"))
            p.fillRect(R(a.left(), 860, a.width(), a.bottom() - 860), C("#6B3B2A"))
            p.fillRect(R(a.left(), 860, a.width(), 14), C("#8A5038"))
            p.setBrush(C("#C8454F"))
            p.drawEllipse(P(640, 990), 620, 74)
            p.setBrush(C("#DB6A62"))
            p.drawEllipse(P(640, 990), 520, 54)
            box(p, INK, 84, 846, 520, 44, 8)
            box(p, "#A5673F", 92, 850, 504, 30, 6)

        self.room = self.once(room)

        def light(p):
            g = QtGui.QLinearGradient(600, 0, 1240, 0)
            g.setColorAt(0, tint("#9FD8FF", 86))
            g.setColorAt(1, tint("#9FD8FF", 0))
            p.setBrush(QtGui.QBrush(g))
            p.drawPolygon(QtGui.QPolygonF([P(600, 470), P(600, 830), P(1240, 1060), P(1240, 340)]))

        self.light = self.once(light, 590, 330, 660, 740)

    def draw(self, p, t):
        lay(p, self.room)
        k = part((t - 0.5) / 3.0)
        # the light of the screen
        p.setOpacity(0.72 + 0.16 * math.sin(t * 13) + 0.1 * math.sin(t * 29))
        lay(p, self.light)
        p.setOpacity(1)
        w, h = self.art[1:]
        box(p, INK, 344 - w / 2 - 34, 846 - h - 74, w + 68, h + 74, 26)
        box(p, "#2E2A44", 344 - w / 2 - 22, 846 - h - 62, w + 44, h + 44, 18)
        put(p, self.art, 344, 846 - 40)
        dot(p, RED, 344 + w / 2 + 14, 846 - 18, 7)
        # the clock on the wall
        x, y = 930, 210
        dot(p, INK, x, y, 118)
        dot(p, CREAM, x, y, 102)
        for i in range(12):
            u = i * math.pi / 6
            dot(p, INK, x + 84 * math.cos(u), y + 84 * math.sin(u), 6 if i % 3 else 10)
        hours = self.sec / 3600 * ease(k)
        for turn, far, wide in ((hours / 12, 50, 14), (hours, 76, 9)):
            u = turn * 2 * math.pi - math.pi / 2
            p.setPen(QtGui.QPen(C(INK), wide, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(P(x, y), P(x + far * math.cos(u), y + far * math.sin(u)))
        p.setPen(Qt.NoPen)
        dot(p, RED, x, y, 12)
        # a cup for each half hour or so
        cups = min(12, max(2, round(self.sec / 1800)))
        for i in range(cups):
            s = t - 0.6 - (i + 1) * 2.8 / cups
            if s > 0:
                col, row = divmod(i, 4)
                cx = 1210 + col * 86 + 7 * math.sin(i * 2.4)
                cy = 1010 - row * 66 - 240 * (1 - part(s / 0.2) ** 2)
                box(p, INK, cx - 32, cy - 70, 64, 72, 10)
                box(p, (CREAM, PINK, YELLOW)[i % 3], cx - 26, cy - 64, 52, 60, 6)
                box(p, RED, cx - 26, cy - 44, 52, 13)
        # who sits there
        dot(p, INK, 990, 1012, 176, 76)
        dot(p, VIOLET, 990, 1004, 168, 70)
        dot(p, "#A78BFF", 960, 984, 96, 34)
        tired = t > 4.6
        pip(
            p,
            990,
            996,
            200,
            t,
            1 + 0.02 * math.sin(t * 3),
            (-0.9, -0.1),
            "flat" if not tired else "open",
            look.SAVER,
            face=-1,
        )
        s = t - 0.4
        n = count(s, self.sec, 3.1)
        w = word(long(n), 170, 760, True)
        p.save()
        scaled(p, knock(s, 3.1), 1480, 330)
        say(p, w, 1480, 380, YELLOW, shade=INK, align=0.5)
        p.restore()
        say(p, word("IN ONE GO", 110, 700), 1480, 520, CREAM, t - 3.4, 0.04, INK, "pop", align=0.5)
        self.line(p, self.g.name, 1480, 620, 54, CREAM, t - 4.0, room=760)


class Together(More):
    """who sat beside you"""

    ground, long, theme = "#E2553D", 7.0, "who"

    @staticmethod
    def worth(y):
        c = y.company
        return min(0.95, 0.5 + 0.5 * c.rounds / (c.known or 2 * c.rounds)) if c and c.rounds >= 3 else 0.0

    def make(self):
        c = self.c = self.y.company
        self.n = max(2, min(6, self.y.pads))
        self.g = named(self.y, c.key)
        self.big = word("TOGETHER", 230, 1500)
        self.text = (
            many(c.rounds, "session")
            if not c.known
            else "every time"
            if c.rounds == c.known
            else "%s of %s sessions" % (format(c.rounds, ","), format(c.known, ","))
        )
        a = self.area

        def wall(p):
            p.fillRect(a, C(self.ground))
            for i in range(int(a.width() // 150) + 2):
                for j in range(int(a.height() // 150) + 2):
                    p.save()
                    p.translate(a.left() + i * 150 + 75 * (j % 2), a.top() + j * 150)
                    p.setBrush(C("#EA6850"))
                    p.drawPath(star(34, 4, 0.42))
                    p.restore()
            p.fillRect(R(a.left(), 930, a.width(), a.bottom() - 930), C("#7A2418"))
            p.fillRect(R(a.left(), 930, a.width(), 14), C("#A83A28"))

        self.wall = self.once(wall)

    def draw(self, p, t):
        lay(p, self.wall)
        wide = 300 + self.n * 190
        left = 960 - wide / 2
        down = 0
        for i in range(self.n):
            s = t - 0.7 - i * 0.42 - 0.3
            down += 16 * math.exp(-s * 8) * abs(math.cos(s * 18)) if s > 0 else 0
        box(p, INK, left - 26, 560 + down, wide + 52, 330, 60)
        box(p, "#2447E8", left - 12, 574 + down, wide + 24, 300, 50)
        for i in range(self.n):
            x = left + 150 + (i + 0.5) * 190
            s = t - 0.7 - i * 0.42
            if s <= 0:
                continue
            k = part(s / 0.3)
            y = 846 + down
            up = 1000 * (1 - k * k)
            hop = 34 * abs(math.sin((t * 1.5 + i * 0.27) * math.pi)) if t > 3.2 else 0
            pip(
                p,
                x,
                y - up - hop,
                158,
                t + i * 0.7,
                1 - 0.25 * math.exp(-(s - 0.3) * 9) * math.cos((s - 0.3) * 20) if k >= 1 else 1.1,
                (0.7 if i < self.n / 2 else -0.7, 0.1),
                "open" if t > 3.2 and (i + int(t * 2)) % 3 else "smile",
                MANY_PIPS[i],
            )
        box(p, INK, left - 40, 838 + down, wide + 80, 124, 40)
        box(p, "#3F63F5", left - 26, 850 + down, wide + 52, 100, 32)
        for x in (left - 66, left + wide - 26):
            box(p, INK, x, 670 + down, 92, 300, 40)
            box(p, "#2447E8", x + 12, 682 + down, 68, 276, 30)
        say(p, self.big, 960, 300, CREAM, t - 0.2, 0.05, INK, align=0.5, wave=26)
        s = t - 0.7 - self.n * 0.42 - 0.4
        pill(p, self.text, 960, 420, 62, YELLOW, INK, -2, back(s / 0.3, 2) if s > 0 else 0)
        if self.g:
            self.line(p, "mostly %s" % self.g.name, 960, 1040, 48, CREAM, s - 0.6, room=1700)


class Comeback(More):
    """a game that was away for months: somebody digs it out"""

    ground, ink, long = "#8FD6EE", INK, 7.4

    @staticmethod
    def worth(y):
        return min(0.88, 0.45 + y.comeback[1] / 900) if y.comeback else 0.0

    def make(self):
        key, self.days, self.when = self.y.comeback
        self.g = named(self.y, key) or self.y.games[0]
        self.art = cover(self.g, 620, 480, self.scale, CREAM if self.g.image else YELLOW)
        self.bits = Bits(34, 560, 640, 23, 500, (500, 1100), ("#8A5230", "#6B3F22", "#B5713F", YELLOW))
        a = self.area

        def earth(p):
            r = random.Random(3)
            for i, (y, colour) in enumerate(((640, "#8A5230"), (760, "#774526"), (900, "#63381E"))):
                p.fillRect(R(a.left(), y, a.width(), a.bottom() - y), C(colour))
            p.fillRect(R(a.left(), 620, a.width(), 34), C("#4FAE55"))
            for x in range(int(a.left()), int(a.right()), 46):
                shape(p, "#4FAE55", (x, 650), (x + 46, 650), (x + 23, 672))
            for _ in range(46):
                x, y = r.uniform(a.left(), a.right()), r.uniform(690, a.bottom())
                dot(p, r.choice(("#A5673F", "#5A3118", "#94582F")), x, y, r.uniform(7, 19), r.uniform(6, 12))
            for x, y in ((1130, 1000), (300, 960)):  # a bone
                for k in (-1, 1):
                    dot(p, CREAM, x + k * 46, y - 9, 13)
                    dot(p, CREAM, x + k * 46, y + 9, 13)
                box(p, CREAM, x - 46, y - 9, 92, 18)

        self.earth = self.once(earth, a.left(), 600, a.width(), a.bottom() - 600)

    def draw(self, p, t):
        a = self.area
        p.fillRect(a, C(self.ground))
        dot(p, YELLOW, 1720, max(150, a.top() + 150), 92)
        for x, y, k in ((240, 150, 1.2), (1240, 110, 1.0), (760, 240, 0.8)):
            x = a.left() - 200 + (x - a.left() + t * 16) % (a.width() + 400)
            box(p, "#FFFFFF", x, y, 190 * k, 44 * k, 22 * k)
            box(p, "#FFFFFF", x + 40 * k, y - 34 * k, 100 * k, 60 * k, 30 * k)
        dig = part((t - 0.4) / 2.2)
        s = t - 2.7
        out = back(s / 0.5, 1.4) if s > 0 else 0
        x = 560
        h = self.art[2]
        lay(p, self.earth)
        deep = 300 * dig
        p.setClipRect(R(a.left(), a.top(), a.width(), a.height()))
        flat(p, ((x - 380, 640), (x + 380, 640), (x + 300, 652 + deep), (x - 300, 652 + deep)), "#3E2010", a)
        if t > 0.4:
            p.save()  # only what looks out of the hole
            foot = 652 + 300 + h * 0.55 * (1 - out) - (330 - 40) * out
            p.setClipRect(R(a.left(), a.top(), a.width(), 652 + deep - a.top()))
            put(p, self.art, x, foot, turn=-4 * out)
            p.restore()
        p.setClipping(False)
        if s > 0:
            self.bits.draw(p, s)
        # the one who digs
        work = t * 2.6
        if t < 2.7:
            sx = x + 436
            sy = 640
            swing = math.sin(work * math.pi)
            pip(p, sx, sy, 170, t, 1 - 0.08 * swing, (-0.8, 0.8), "flat", look.SAVER, face=-1)
            p.save()
            p.translate(sx - 90, sy - 70)
            p.rotate(-34 + 40 * swing)
            box(p, "#8A4B2A", -9, -150, 18, 190, 6)
            box(p, "#C9CED6", -34, 36, 68, 78, 14)
            p.restore()
            for i in range(3):
                k = (work / 2 + i / 3) % 1
                dot(p, "#6B3F22", sx - 60 + 330 * k, 560 - 420 * k * (1 - k) * 2 + 80 * k, 15 - 6 * k)
        else:
            j = jump(s % 0.8, 0.55, 90)
            pip(p, x + 436, 640 - j[1], 156, t, j[2], (-0.9, -0.5), "open", look.SAVER, face=-1)
        n = count(t - 0.4, self.days, 2.3)
        p.save()
        scaled(p, knock(t - 0.4, 2.3), 1450, 330)
        w = word(format(n, ","), 290, 640, True)
        say(p, w, 1450, 420, INK, t - 0.2, shade=CREAM, align=0.5)
        p.restore()
        say(p, word("DAYS LATER", 104, 640), 1450, 552, RED, t - 0.6, 0.03, CREAM, "pop", align=0.5)
        k = back((s - 0.7) / 0.35, 2) if s > 0.7 else 0
        if k:
            rows, px = lines(self.g.name, 54, 720, 2)
            p.save()
            p.translate(1450, 830)
            p.rotate(-2)
            p.scale(k, k)
            wide, high = min(720, max(wide_of(r, px) for r in rows)) + 60, len(rows) * px * 1.14 + 36
            box(p, INK, -wide / 2, -high / 2, wide, high, 16)
            for i, row in enumerate(rows):
                small(p, row, 0, (i - (len(rows) - 1) / 2) * px * 1.14 + px * 0.36, px, YELLOW, 0.5, 720)
            p.restore()


class Months(More):
    """the year as a city: a tower for each month"""

    ground, long, theme = "#F2704E", 7.2, "when"

    @staticmethod
    def worth(y):
        some = [m for m in y.months if m]
        return min(0.85, 0.36 + max(some) / sum(some) + 0.015 * len(some)) if len(some) >= 4 else 0.0

    @staticmethod
    def says(y):
        return "month", max(range(12), key=lambda i: y.months[i])

    def make(self):
        self.top = max(range(12), key=lambda i: self.y.months[i])
        self.most = self.y.months[self.top]
        self.least = "at least " * (self.y.seconds + self.y.more - sum(self.y.months) >= 60)
        day = lambda m: time.localtime(time.mktime((2031, m + 1, 15, 12, 0, 0, 0, 0, -1)))
        self.name = word(time.strftime("%B", day(self.top)).upper(), 220, 1000)
        self.letters = [word(time.strftime("%B", day(m))[0].upper(), 54) for m in range(12)]
        r = random.Random(4)
        self.lights = [[r.random() < 0.7 for _ in range(80)] for _ in range(12)]
        a = self.area

        def sky(p):
            for i in range(7):
                y = a.top() + (960 - a.top()) * i / 7
                p.fillRect(R(a.left(), y, a.width(), a.bottom() - y), mix("#C73E6B", "#FFB45E", i / 6))
            dot(p, "#FFE9A8", 1540, 640, 210)
            x = a.left()
            while x < a.right():
                h = r.uniform(80, 260)
                p.fillRect(R(x, 960 - h, 84, h + 20), C("#B23E5C"))
                x += 78
            p.fillRect(R(a.left(), 960, a.width(), a.bottom() - 960), C("#2A1638"))

        self.sky = self.once(sky)

    def draw(self, p, t):
        lay(p, self.sky)
        step, left = 146, 960 - 6 * 146
        for m, sec in enumerate(self.y.months):
            k = back((t - 0.3 - m * 0.09) / 0.5, 1.3) if t > 0.3 + m * 0.09 else 0
            high = (30 + 470 * sec / self.most) * max(0, k) if sec else 14 * max(0, k)
            x = left + m * step + 10
            best = m == self.top and t > 2.0
            box(p, INK, x - 5, 960 - high - 5, step - 10, high + 5)
            box(p, YELLOW if best else "#4B2A63", x, 960 - high, step - 20, high)
            n = 0
            y = 960 - high + 18
            while y < 940:
                for c in range(4):
                    on = self.lights[m][n % 80]
                    n += 1
                    if on:
                        box(p, INK if best else "#FFD36B", x + 14 + c * 27, y, 15, 20)
                y += 36
            say(p, self.letters[m], x + step / 2 - 10, 1028, YELLOW if best else CREAM, align=0.5)
        s = t - 2.0
        x = left + (self.top + 0.5) * step
        roof = 960 - 500
        if s > 0:
            j = jump((s - 0.6) % 0.9, 0.55, 60) if s > 0.6 else (0, 0, 1)
            k = part(s / 0.35)
            pip(
                p,
                x,
                roof - 900 * (1 - k * k) - j[1],
                118,
                t,
                j[2] if s > 0.6 else 1.05,
                (0, 0.4),
                "open",
                look.SAVER,
                extra="crown",
            )
        # the words go where the towers are low
        right = self.top < 6
        at = 1300 if right else 620
        say(p, self.name, at, 260, CREAM, s - 0.2, 0.05, INK, align=0.5, wave=24)
        pill(p, self.least + long(self.most), at, 372, 62, INK, YELLOW, -2, back((s - 0.8) / 0.3, 2) if s > 0.8 else 0)


class Streak(More):
    """one day after the other: from stone to stone"""

    ground, long, theme = "#0E9AA7", 6.8, "when"

    @staticmethod
    def worth(y):
        return min(0.9, 0.42 + 0.035 * y.streak[2]) if y.streak and y.streak[2] >= 5 else 0.0

    def make(self):
        a, b, self.n = self.y.streak
        said = lambda d: time.strftime("%B ", d) + str(d.tm_mday)
        self.text = "%s to %s" % (said(a), said(b))
        self.show = min(self.n, 9)
        self.water = [self.wave(i) for i in range(9)]
        self.days = [
            time.localtime(
                time.mktime((*a[:2], a.tm_mday + (i if self.n <= 9 else self.n - 9 + i), 12, 0, 0, 0, 0, -1))
            )
            for i in range(self.show)
        ]

    def still(self, t):
        """he stands on the last stone, and does not hop"""
        return 0.8 + 2.9 + 0.9 * 2 + 0.75

    def wave(self, i):
        a = self.area
        high = (a.bottom() - 700) / 9
        y = 700 + i * high

        def draw(p):
            q = QtGui.QPainterPath(P(a.left() - 160, y))
            x = a.left() - 160
            while x < a.right() + 160:
                q.quadTo(P(x + 40, y - 26), P(x + 80, y))
                q.quadTo(P(x + 120, y + 26), P(x + 160, y))
                x += 160
            q.lineTo(P(a.right() + 200, y + high + 30))
            q.lineTo(P(a.left() - 160, y + high + 30))
            q.closeSubpath()
            p.setBrush(mix("#0C8693", "#084F5C", i / 8))
            p.drawPath(q)

        return self.once(draw, a.left() - 80, y - 16, a.width() + 160, high + 34)

    def draw(self, p, t):
        a = self.area
        p.fillRect(a, C(self.ground))
        for i, wave in enumerate(self.water):
            lay(p, wave, 60 * math.sin(t * 0.9 + i * 0.8))
        step = min(210, 1700 / self.show)
        left = 960 - step * (self.show - 1) / 2
        beat = 2.9 / self.show
        at = (t - 0.8) / beat
        now = min(self.show - 1, math.floor(at))
        top = lambda i: 830 - 34 * math.sin((i + 0.5) / self.show * math.pi) + 7 * math.sin(t * 2 + i)
        for i, d in enumerate(self.days):
            x, y = left + i * step, top(i)
            hit = i <= now
            since = t - 0.8 - i * beat
            y += 16 * math.exp(-since * 6) * math.cos(since * 14) if hit else 0
            w = min(step - 22, 168)
            box(p, INK, x - w / 2 - 6, y - 6, w + 12, 116, 24)
            box(p, YELLOW if hit else "#BFE9E2", x - w / 2, y, w, 100, 20)
            say(p, word(str(d.tm_mday), 68), x, y + 76, INK, align=0.5)
        if at < 0:
            j = jump(t - 0.35, 0.45, 260)
            x, y, q = a.left() - 80 + (left - a.left() + 80) * j[0], 900 + (top(0) - 900) * j[0] - j[1], j[2]
        elif now < self.show - 1:
            j = jump((at - now) * beat, beat * 0.92, 130)
            x, y, q = left + (now + j[0]) * step, top(now) + (top(now + 1) - top(now)) * j[0] - j[1], j[2]
        else:
            j = jump((t - 0.8 - self.show * beat) % 0.9, 0.6, 80) if at >= self.show else (0, 0, 1)
            x, y, q = left + now * step, top(now) - j[1], j[2]
        pip(p, x, y, 128, t, q, (0.8, 0), "open", look.SAVER)
        shown = self.n if at >= self.show - 1 else max(0, round((now + 1) * self.n / self.show))
        if shown:
            since = (t - 0.8) % beat if at < self.show else 9
            p.save()
            scaled(p, 1 + 0.08 * math.exp(-since * 9), 960, 260)
            w = word(str(shown), 330, None, True)
            tail = word("DAY" if shown == 1 else "DAYS", 120)
            whole = w.wide + 50 + tail.wide
            say(p, w, 960 - whole / 2, 380, CREAM, shade=INK)
            say(p, tail, 960 - whole / 2 + w.wide + 50, 380, YELLOW, shade=INK)
            p.restore()
        say(p, word("IN A ROW", 110), 960, 520, CREAM, t - 3.9, 0.04, INK, "pop", align=0.5)
        self.line(p, self.text, 960, 610, 54, CREAM, t - 4.4)


class Away(More):
    """on a mobile device: the land goes by"""

    ground, long, theme = "#2D6BB0", 7.0, "where"

    @staticmethod
    def worth(y):
        return min(0.9, 0.55 + 0.3 * y.away[0] / y.seconds) if y.away and y.away[0] >= 3600 and y.seconds else 0.0

    def make(self):
        self.sec, self.n, _ = self.y.away
        share = facts.part_of(self.sec, self.y.seconds, self.y.more)
        self.text = "%s of your time" % (share if share != "100%" else "all") if share else ""
        r = random.Random(5)
        self.hills = [(r.uniform(0.6, 1.4), r.uniform(0.6, 1.2)) for _ in range(12)]
        a = self.area

        def car(p):  # the wall of the carriage, with a window cut out of it
            q = QtGui.QPainterPath()
            q.addRect(a.adjusted(-2, -2, 2, 2))
            q.addRoundedRect(R(110, 130, 1010, 560), 60, 60)
            p.setBrush(C("#F0D9A8"))
            p.drawPath(q)
            p.setBrush(Qt.NoBrush)
            p.setPen(QtGui.QPen(C(INK), 22))
            p.drawRoundedRect(R(110, 130, 1010, 560), 60, 60)
            p.setPen(Qt.NoPen)
            p.fillRect(R(a.left(), 800, a.width(), a.bottom() - 800), C("#B0503A"))
            p.fillRect(R(a.left(), 800, a.width(), 14), C(INK))
            box(p, INK, 240, 640, 760, 330, 60)
            box(p, "#B03A6E", 256, 656, 728, 298, 48)
            box(p, INK, 200, 850, 840, 150, 44)
            box(p, "#CF4C84", 214, 864, 812, 122, 34)

        self.car = self.once(car)

    def draw(self, p, t):
        a = self.area
        p.fillRect(a, C("#8FD6EE"))
        p.save()
        p.setClipRect(R(110, 130, 1010, 560))
        dot(p, YELLOW, 900, 260, 60)
        for speed, colour, base, size in ((120, "#66B7A0", 620, 330), (300, "#3E9C6A", 700, 260)):
            x = -((t * speed) % (size * 1.1)) - size
            i = int(t * speed // (size * 1.1))
            while x < 1300:
                u, v = self.hills[i % 12]
                dot(p, colour, x + size, base, size * 0.62 * u, size * 0.55 * v)
                x += size * 1.1
                i += 1
        for i in range(3):  # poles
            x = 1300 - (t * 900 + i * 520) % 1560
            box(p, INK, x, 220, 16, 480)
            box(p, INK, x - 40, 260, 96, 12)
        p.restore()
        lay(p, self.car)
        rock = 5 * math.sin(t * 7)
        pip(
            p,
            600,
            880 + rock * 0.6,
            250,
            t,
            1 + 0.015 * math.sin(t * 14),
            (0, 0.9),
            "smile" if int(t) % 3 else "open",
            look.SAVER,
        )
        p.save()  # what is in the hands
        p.translate(626, 838 + rock)
        glow = 0.5 + 0.5 * math.sin(t * 11)
        box(p, INK, -128, -52, 256, 118, 40)
        box(p, "#3B3550", -118, -44, 236, 102, 34)
        box(p, mix("#9FD8FF", CREAM, glow * 0.5), -62, -32, 124, 78, 8)
        dot(p, CREAM, -90, 6, 14)
        for u, v in ((78, 6), (100, 6), (89, -6), (89, 18)):
            dot(p, YELLOW, u, v, 7)
        p.restore()
        say(p, word("ON THE GO", 170, 660), 1490, 300, INK, t - 0.3, 0.05, align=0.5, wave=20)
        s = t - 0.8
        if s > 0:
            w = word(long(count(s, self.sec)), 170, 660, True)
            p.save()
            scaled(p, knock(s), 1490, 460)
            say(p, w, 1490, 510, RED, shade=INK, align=0.5)
            p.restore()
        rows = [r for r in (self.text, many(self.n, "game")) if r]
        for i, row in enumerate(rows):
            self.line(p, row, 1490, 620 + 80 * i, 56 - 6 * i, INK, t - 2.6 - 0.3 * i, room=660)


ALL = Taste, Series, Finds, Ages, Together, Comeback, Months, Streak, Sitting, Away
