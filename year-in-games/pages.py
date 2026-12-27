"""The pages of the year. Each has a colour world and a game of its own: reels, falling blocks, a round eater's track, a level to jump through, a boss, a
guitar's lanes, a cartridge, a year of little squares, a night sky, a fight, a block with coins, a choice of fighters, and the high scores. A page
that there is not enough for is left out. draw(p, t): t seconds since it came, on a stage of 1920 x 1080; `area` is all of the screen around it."""

import math
import random
import time

from PyQt5 import QtGui

import facts as info
from facts import long
from forest import look, settings
from kit import (
    C,
    P,
    POPS,
    R,
    Bits,
    Qt,
    back,
    ball,
    band,
    bounce,
    count,
    cover,
    ease,
    glove,
    grown,
    jump,
    knock,
    lines,
    mix,
    part,
    pip,
    plate,
    put,
    say,
    scaled,
    shake,
    shape,
    small,
    smooth,
    stripes,
    sword,
    tint,
    wide_of,
    word,
)

INK, YELLOW, PINK, BLUE, ORANGE, VIOLET, RED = "#17132B", *POPS, "#E5243B"
CREAM = look.CREAM


def many(n, one, more=""):
    return "%s %s" % (format(n, ","), one if n == 1 else more or one + "s")


PLACES = "1st", "2nd", "3rd", "4th", "5th"


def pill(p, text, x, y, px, ground, ink, turn=0.0, k=1.0, align=0.5):
    """a word on a tilted label; (x, y) its middle"""
    if k <= 0:
        return
    px = grown(px)
    wide = wide_of(text, px) + px * 1.1
    p.save()
    p.translate(x + wide * (0.5 - align), y)
    p.rotate(turn)
    p.scale(k, k)
    p.setPen(Qt.NoPen)
    p.setBrush(C(ground))
    p.drawRoundedRect(R(-wide / 2, -px * 0.85, wide, px * 1.7), px * 0.3, px * 0.3)
    small(p, text, 0, px * 0.36, px, ink, 0.5)
    p.restore()


class Page:
    long = 7.0
    ground = "#000000"
    ink = CREAM  # of the little squares at the top that say how far the show is
    theme = "what"

    def __init__(self, year, scale, area):
        self.y, self.scale, self.area = year, scale, area
        self.make()

    @staticmethod
    def fits(year):
        """is there enough for it?"""
        return True

    @staticmethod
    def worth(year):
        """how much it says of this year, 0 to 1; see choice.py"""
        return 0.9

    @staticmethod
    def says(year):
        """what it tells, when another page could tell the same; or None"""
        return None

    def make(self):
        pass

    def still(self, t):
        """the moment that stands for t with less motion: when all has come to rest"""
        return self.long - 0.8


class Opening(Page):
    """a slot machine that stops at the year"""

    long, ground, STOP = 6.4, look.GREEN, (1.15, 1.6, 2.05, 2.6)

    def make(self):
        self.ground = look.GREEN
        self.said = "PLAY" if self.y.whole else str(self.y.number)
        r = random.Random(4)
        self.signs = [[r.choice("0123456789") for _ in range(30)] for _ in self.said]
        self.words = word("YOUR GAMES SO FAR" if self.y.whole else "YOUR YEAR IN GAMES", 128, 1560)
        self.bits = Bits(70, 960, 760, 3, 800, (900, 1700))

    def draw(self, p, t):
        stripes(p, self.area, self.ground, mix(look.GREEN, look.PRESSED, 0.8), t)
        wide, high, gap = 316, 460, 26
        left = 960 - 2 * wide - 1.5 * gap - 60
        top = 200
        came = back(t / 0.5, 1.2)
        p.save()
        p.translate(0, -900 * (1 - came))
        dx, dy = shake(t - self.STOP[-1])
        p.translate(dx, dy)
        p.setPen(Qt.NoPen)
        p.setBrush(C(INK))
        p.drawRoundedRect(R(left - 44, top - 44, 4 * wide + 3 * gap + 88, high + 88), 56, 56)
        for i in range(18):  # lamps around it
            on = (int(t * 8) + i) % 3 == 0 or t > self.STOP[-1] and int(t * 6) % 2
            p.setBrush(C(YELLOW) if on else mix(YELLOW, INK, 0.7))
            p.drawEllipse(P(left + 4 + i * (4 * wide + 3 * gap - 8) / 17, top - 22), 7, 7)
            p.drawEllipse(P(left + 4 + i * (4 * wide + 3 * gap - 8) / 17, top + high + 22), 7, 7)
        for i, letter in enumerate(self.said):
            box = R(left + i * (wide + gap), top, wide, high)
            s = t - 0.35
            end = self.STOP[i] - 0.35
            far = 14 + 5 * i
            off = far * (1 - back(s / end, 0.9)) if s > 0 else far
            since = t - self.STOP[i]
            p.setBrush(mix(CREAM, YELLOW, math.exp(-since * 4)) if since >= 0 else C(CREAM))
            p.drawRoundedRect(box, 26, 26)
            p.save()
            p.setClipRect(box)
            p.setBrush(C(INK))
            for n in range(math.floor(off) - 1, math.floor(off) + 2):
                y = (off - n) * high * 0.96
                if abs(y) >= high:
                    continue
                path = shape(letter if n == 0 else self.signs[i][n % 30], 430)[0]
                p.translate(box.center().x(), box.center().y() + 156 + y)
                p.drawPath(path)
                p.translate(-box.center().x(), -box.center().y() - 156 - y)
            p.setClipping(False)
            p.restore()
        # the lever, and who pulls it
        x, down = left + 4 * wide + 3 * gap + 104, math.sin(part((t - 0.1) / 0.5) * math.pi)
        p.setBrush(C(INK))
        p.drawRoundedRect(R(x - 60, top + 190, 60, 90), 14, 14)
        p.setPen(QtGui.QPen(C(CREAM), 22, Qt.SolidLine, Qt.RoundCap))
        knob = P(x + 30, top + 20 + 330 * down)
        p.drawLine(P(x - 12, top + 235), knob)
        p.setPen(Qt.NoPen)
        p.setBrush(C(RED))
        p.drawEllipse(knob, 40, 40)
        p.restore()
        s = t - self.STOP[-1]
        pip(
            p,
            1700,
            1010,
            170,
            t,
            1 - 0.2 * down,
            (-1, -0.6),
            "open" if s < 0 or s > 0.1 and s < 2 else "smile",
            look.SAVER,
            legs=0,
        ) if s < 0.1 else pip(
            p,
            1700,
            1010 - jump((s - 0.1) % 0.62, 0.5, 130)[1],
            170,
            t,
            jump((s - 0.1) % 0.62, 0.5, 130)[2],
            (-1, -0.4),
            "open",
            look.SAVER,
        )
        say(p, self.words, 830, 960, CREAM, t - self.STOP[-1] - 0.1, 0.04, look.PRESSED, align=0.5, wave=26)
        if s > 0:
            self.bits.draw(p, s)


class Stack(Page):
    """how many games: they fall like blocks"""

    ground, long = "#2B1B5A", 7.4

    @staticmethod
    def fits(y):
        return len(y.games) >= 2

    def make(self):
        n = min(len(self.y.games), 24)
        self.cols = 3 if n <= 9 else 4 if n <= 16 else 6
        self.rows = math.ceil(n / self.cols)
        high = min(265, 790 / max(self.rows, 3))
        wide = min(high * 0.76, 810 / self.cols)
        self.cell = wide, high
        self.all = [
            cover(g, wide - 10, high - 10, self.scale, POPS[i % 5], True, 8) for i, g in enumerate(self.y.games[:n])
        ]
        r = random.Random(2)
        self.left = 475 - self.cols * wide / 2
        self.when, at, step = [], 0.35, 2.9 / max(n, 1)
        for i in range(n):
            self.when.append(at + i * min(step, 0.3))
        self.order = list(range(n))
        [r.shuffle(self.order[a : a + self.cols]) for a in range(0, n, self.cols)]
        self.done = self.when[-1] + 0.5
        self.label = word("GAME" if len(self.y.games) == 1 else "GAMES", 190, 800)
        only = self.y.consoles[0] if self.y.tried == 1 else None
        self.under = (
            "or more"
            if self.y.missing
            else "on %s" % many(self.y.tried, "console")
            if self.y.tried > 1
            else "on " + only[0]
            if only and only[2] == len(self.y.games)
            else ""
        )

    def draw(self, p, t):
        # a field of squares
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        wide, high = self.cell
        foot = 990
        size = 60
        p.setBrush(C("#33216B"))
        for i in range(int(self.area.left() // size), int(self.area.right() // size) + 1):
            for j in range(int(self.area.top() // size), int(self.area.bottom() // size) + 1):
                if (i + j) % 2:
                    p.drawRect(R(i * size, j * size, size, size))
        a, b = self.left - 26, self.left + self.cols * wide + 26
        p.setBrush(C(CREAM))
        p.drawRect(R(a - 18, 90, 18, foot - 90 + 18))
        p.drawRect(R(b, 90, 18, foot - 90 + 18))
        p.drawRect(R(a - 18, foot, b - a + 36, 18))
        landed = 0
        for i, thing in enumerate(self.all):
            s = t - self.when[i]
            row, col = divmod(i, self.cols)
            if s < 0:
                break
            k = part(s / 0.42)
            landed += k >= 1
            y = foot - row * high
            x = self.left + (col + 0.5) * wide
            put(
                p,
                thing,
                x,
                y - (y + 200) * (1 - k * k),
                1 - 0.16 * math.exp(-(s - 0.42) * 13) * math.cos((s - 0.42) * 24) if k >= 1 else 1.0,
            )
        n = len(self.y.games)
        show = n if t >= self.done else min(n, int(n * landed / len(self.all)))
        since = min((t - w - 0.42 for w in self.when if t > w + 0.42), default=9)
        if show:
            w = word(format(show, ","), 640, 850, True)
            p.save()
            scaled(p, 1 + 0.1 * math.exp(-since * 9), 1400, 420)
            say(p, w, 1400, 590, YELLOW, shade="#B8860B", align=0.5)
            p.restore()
        say(p, self.label, 1400, 830, CREAM, t - 0.5, shade=INK, align=0.5, wave=30)
        if self.under:
            small(p, self.under, 1400, 930, 54, tint(CREAM, 255 * part((t - self.done) / 0.3)), 0.5, 860)
        # Pip comes down on the heap
        top = foot - math.ceil(len(self.all) / self.cols) * high
        s = t - self.done
        if s > 0:
            last = (len(self.all) - 1) % self.cols
            k = part(s / 0.4)
            y = top - (top + 200) * (1 - k * k) - (jump((s - 1.2) % 1.3, 0.5, 60)[1] if s > 1.2 else 0)
            pip(
                p,
                self.left + wide * (last + 0.5),
                y,
                min(120, wide * 0.7),
                t,
                1 - 0.3 * math.exp(-(s - 0.4) * 9) * math.cos((s - 0.4) * 22) if k >= 1 else 1.1,
                (1, 0),
                "open" if s < 1.2 else "smile",
                look.SAVER,
            )


class Hours(Page):
    """how long: Pip eats dots, once around"""

    ground, ink, long, AT = "#FFC91F", INK, 7.2, 2.4

    @staticmethod
    def fits(y):
        """the time of one game is on its own page"""
        return y.seconds >= 1800 and sum(g.seconds > 0 for g in y.games) > 1

    def make(self):
        s = self.y.seconds
        self.wit = (
            "or %d songs" % round(s / 210)
            if s < 5400
            else "or a movie"
            if s < 9000
            else "or a very long movie"
            if s < 3 * 3600
            else "or %d movies" % round(s / 7200)
            if s < 24 * 3600
            else "or %s without sleep" % many(round(s / 86400), "day")
            if s < 21 * 86400
            else "or %s to the Moon" % many(int(s / (76 * 3600)), "flight")
        )
        x0, y0, x1, y1 = self.box = 120, 130, 1800, 960
        self.round = 2 * (x1 - x0) + 2 * (y1 - y0)
        self.dots = [self.at(i * self.round / 76) for i in range(76)]

    def at(self, far):
        """(x, y, turn) on the track"""
        x0, y0, x1, y1 = self.box
        far %= self.round
        w, h = x1 - x0, y1 - y0
        if far < w:
            return x0 + far, y0, 0
        if far < w + h:
            return x1, y0 + far - w, 90
        if far < 2 * w + h:
            return x1 - (far - w - h), y1, 180
        return x0, y1 - (far - 2 * w - h), 270

    def draw(self, p, t):
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        x0, y0, x1, y1 = self.box
        far = self.round * smooth((t - 0.3) / (self.long - 1.6)) * 1.0
        p.setBrush(C("#F2B200"))
        p.drawRoundedRect(R(x0 - 62, y0 - 62, x1 - x0 + 124, y1 - y0 + 124), 90, 90)
        p.setBrush(C(self.ground))
        p.drawRoundedRect(R(x0 + 62, y0 + 62, x1 - x0 - 124, y1 - y0 - 124), 40, 40)
        for i, (x, y, _) in enumerate(self.dots):
            if i * self.round / 76 > far + 30:
                big = i % 19 == 0
                p.setBrush(C(RED if big else INK))
                s = (24 + 5 * math.sin(t * 9)) if big else 11
                p.drawEllipse(P(x, y), s, s)
        h, m = divmod(round(self.y.seconds / 60), 60)
        whole = h >= 100 or m == 0  # 82 h, and not 82 h 00 min
        n = count(t - 0.5, h if whole else h * 60 + m, self.AT)
        parts = (
            [(str(n // 60), "h"), ("%02d" % (n % 60) if h else str(n % 60), "min")]
            if not whole
            else [(format(n, ","), "h")]
        )
        parts = parts if h else parts[1:]
        px = 400
        big = [(word(a, px, even=True), word(b, 130)) for a, b in parts]
        wide = sum(a.wide + b.wide + 24 for a, b in big) + 50 * (len(big) - 1)
        fit = min(1, 1360 / wide)
        p.save()
        scaled(p, knock(t - 0.5, self.AT) * fit, 960, 560)
        x = 960 - wide / 2
        for a, b in big:
            say(p, a, x, 690, INK, t - 0.1, 0.06, "#D99A00")
            x += a.wide + 24
            say(p, b, x, 690, RED, t - 0.3)
            x += b.wide + 50
        p.restore()
        if self.y.open:
            pill(p, "at least", 960, 300, 62, RED, CREAM, -4, back((t - self.AT - 0.4) / 0.3, 2.4))
        k = part((t - self.AT - 1.2) / 0.3)
        if k:
            small(p, self.wit, 960, 830 + 20 * (1 - ease(k)), 62, tint(INK, 255 * k), 0.5, 1400)
        x, y, turn = self.at(far)
        p.save()
        p.translate(x, y)
        p.rotate(turn if turn != 180 else 0)
        pip(
            p,
            0,
            62,
            118,
            t,
            mouth="eat" if t < self.long - 1.4 else "smile",
            colour=look.RING,
            legs=far / 130,
            looks=(1, 0),
            face=-1 if turn == 180 else 1,
        )
        p.restore()


class Level(Page):
    """places five to two: Pip jumps from block to block"""

    ground, ink, STEP, theme = "#5AB4FF", INK, 2.5, "the best"

    @staticmethod
    def fits(y):
        return sum(g.seconds > 0 for g in y.games) >= 3

    @staticmethod
    def worth(y):
        return 0.87

    @classmethod
    def long_of(cls, y):
        return 0.5 + cls.STEP * (min(5, sum(g.seconds > 0 for g in y.games)) - 1)

    def make(self):
        found = [g for g in self.y.games if g.seconds][:5]
        self.all = []
        for i, g in list(enumerate(found))[:0:-1]:
            # the front of a box has the name on it, and so has a tile without artwork
            art = cover(g, 680, 480, self.scale, POPS[i % 5])
            box = art[2] > art[1] * 0.9 or not g.image
            self.all.append(
                (
                    i + 1,
                    g,
                    cover(g, 680, 640, self.scale, POPS[i % 5]) if box and g.image else art,
                    None if box else plate(g, 460, 130, self.scale),
                )
            )
        self.long = self.long_of(self.y)
        self.gap = self.area.width() - 420
        r = random.Random(7)
        self.clouds = [(r.uniform(-400, 4200), r.uniform(120, 420), r.uniform(0.7, 1.5)) for _ in range(14)]

    def still(self, t):
        return 0.5 + self.STEP * (min(int(max(0, t - 0.5) / self.STEP), len(self.all) - 1) + 1) - 0.02

    # the blocks go up
    def top(self, i):
        return 800 - 45 * i

    def draw(self, p, t):
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        n = len(self.all)
        at = max(0, t - 0.5) / self.STEP
        i = min(int(at), n - 1)
        s = (at - i) * self.STEP if at < n else self.STEP
        walk = i - (1 - smooth(s / 0.7)) if i else -0.35 * (1 - smooth(t / 0.9))
        cam = walk * self.gap
        left, right = self.area.left(), self.area.right()
        p.setBrush(C(255, 255, 255, 225))
        for x, y, k in self.clouds:
            x -= cam * 0.35 + t * 14
            if left - 300 < x < right + 100:
                p.drawRoundedRect(R(x, y, 190 * k, 44 * k), 22 * k, 22 * k)
                p.drawRoundedRect(R(x + 40 * k, y - 34 * k, 100 * k, 60 * k), 30 * k, 30 * k)
        for far, colour, y, size in ((0.45, "#3C93EA", 1000, 560), (0.7, "#2C77D0", 1100, 420)):
            step = size * 1.35
            x = left - size - (cam * far) % step
            p.setBrush(C(colour))
            while x < right + size:
                p.drawEllipse(P(x + size / 2, y), size / 2 * 1.1, size / 2)
                x += step
        p.fillRect(R(left, 1000, right - left, self.area.bottom() - 1000), C("#C4511B"))
        p.fillRect(R(left, 1000, right - left, 14), C("#FF8A2B"))
        x = left - 90 - cam % 180
        p.setBrush(C("#A33F10"))
        while x < right:
            p.drawRect(R(x, 1040, 84, 14))
            p.drawRect(R(x + 90, 1070, 84, 14))
            x += 180
        for k, (place, g, art, sign) in enumerate(self.all):
            x = 560 + k * self.gap - cam
            top = self.top(k)
            if x < left - 900 or x > right + 500:
                continue
            since = s - 0.55 if k == i and i else t - 0.95 if k == i == 0 else 9 if k < i else -1
            dy = 16 * math.sin(part(since / 0.16) * math.pi) if since > 0 else 0
            p.setBrush(C("#C98A00"))
            p.drawRect(R(x - 170, top + dy, 340, 1000 - top))
            p.setBrush(C(YELLOW))
            p.drawRect(R(x - 180, top + dy, 360, 330))
            p.setBrush(C("#FFE58A"))
            p.drawRect(R(x - 180, top + dy, 360, 16))
            p.setBrush(C("#C98A00"))
            [p.drawRect(R(x + a, top + dy + b, 18, 18)) for a in (-162, 144) for b in (34, 294)]
            say(p, word(str(place), 300), x, top + dy + 270, INK, align=0.5)
            if since > 0:  # the game comes out of the ground, with its name and its time
                e = back(since / 0.38, 1.4)
                foot = 750 if sign is None else 640
                put(p, art, x + 640, foot + 900 * (1 - e))
                say(p, word(long(g.seconds), 150, 800), x + 640, 940, CREAM, since - 0.3, 0.04, INK, "pop", align=0.5)
                if sign:
                    put(p, sign, x + 640, 640 + sign[2] * 0.55 + 900 * (1 - e))
        # Pip
        if i == 0:
            a = jump(t - 0.45, 0.5, 330)
            x = -520 + 1080 * a[0]
            y = 1000 + (self.top(0) - 1000) * a[0] - a[1]
            q = a[2]
            x -= cam
        else:
            a = jump(s - 0.02, 0.55, 380)
            x = 560 + (i - 1 + a[0]) * self.gap - cam
            y = self.top(i - 1) + (self.top(i) - self.top(i - 1)) * a[0] - a[1]
            q = a[2]
        pip(p, x, y, 170, t, q, (0.6, 0), "open" if a[1] > 0 else "smile", look.SAVER)


class Console(Page):
    """the console of the year: its cartridge goes in"""

    ground, ink, long = "#FF6FAE", INK, 7.2

    @staticmethod
    def fits(y):
        """the only one stands under the number of games already"""
        return y.tried > 1 and bool(y.consoles) and (y.consoles[0][1] >= 600 or y.consoles[0][2] >= 3)

    @staticmethod
    def worth(y):
        share = y.consoles[0][1] / y.seconds if y.seconds else 0
        return 0.5 + 0.3 * min(1, share)

    def make(self):
        self.name, self.sec, self.n = self.y.consoles[0]
        self.rows, self.px = lines(self.name.upper(), 250, 1560, 1)
        self.rows, self.px = (
            (self.rows, int(self.px))
            if self.px > 170
            else (lambda rows, px: (rows, int(px)))(*lines(self.name.upper(), 200, 1560, 2))
        )
        self.bits = Bits(30, 960, 700, 5, 700, (500, 1100), (CREAM, YELLOW, INK))

    def draw(self, p, t):
        dx, dy = shake(t - 1.05, 34)
        p.fillRect(self.area, C(self.ground))
        more = int((self.area.height() - 1080) / 380) + 1  # its name as wallpaper
        for i in range(-more, 5 + more):
            band(p, self.area, self.name.upper(), "#FF82BA", 150 + i * 190, t + 9 + i * 3, 60 if i % 2 else -60)
        p.save()
        p.translate(dx, dy)
        p.setPen(Qt.NoPen)
        foot = 1010
        top = 700
        # it stands on the slot, and is pushed in
        fall = part((t - 0.35) / 0.4)
        inn = part((t - 0.95) / 0.1)
        y = -520 + (top - 330 + 520) * bounce(fall) if fall < 1 else top - 330 + 190 * inn
        p.setBrush(C("#3B3550"))
        p.drawRoundedRect(R(960 - 300, y, 600, 420), 34, 34)
        p.setBrush(C("#524A70"))
        [p.drawRect(R(960 - 270 + k * 40, y + 14, 20, 50)) for k in range(14)]
        p.setBrush(C(YELLOW))
        p.drawRoundedRect(R(960 - 250, y + 84, 500, 250), 18, 18)
        rows, px = lines(self.name, 74, 440, 2)
        [
            small(p, r, 960, y + 209 + (i - (len(rows) - 1) / 2) * px * 1.1 + px * 0.36, px, INK, 0.5)
            for i, r in enumerate(rows)
        ]
        p.setPen(Qt.NoPen)
        p.setBrush(C("#D9D3E8"))
        p.drawRoundedRect(R(420, top, 1080, foot - top), 46, 46)
        p.setBrush(C("#B9B1D0"))
        p.drawRoundedRect(R(420, foot - 90, 1080, 90), 46, 46)
        p.setBrush(C(INK))
        p.drawRoundedRect(R(620, top + 18, 680, 26), 13, 13)
        p.setBrush(C(RED if t > 1.05 else "#6A2030"))
        p.drawEllipse(P(520, top + 31), 16, 16)  # level with the slot: under it stand the consoles that follow
        [
            (p.setBrush(C("#8D84AA")), p.drawRoundedRect(R(1180 + k * 130, top + 90, 100, 44), 12, 12))
            for k in range(2 * (len(self.y.consoles) == 1))
        ]
        if inn >= 1:
            self.front(p, t - 1.15)
        # Pip jumps on it
        k = part((t - 0.75) / 0.2)
        s = t - 1.05
        up = 330 if t < 0.75 else 330 * (1 - k * k)
        land = 9 if t < 0.95 else t - 0.95
        if t > 0.5:
            pip(
                p,
                960,
                y - (up + 260 * (1 - part((t - 0.5) / 0.25)) if t < 0.95 else 0),
                150,
                t,
                1 - 0.35 * math.exp(-land * 8) * math.cos(land * 20) if t >= 0.95 else 1.1,
                (0, 0.6),
                "open" if s < 0.8 else "smile",
                look.SAVER,
            ) if t < 1.3 else None
        p.restore()

    def front(self, p, s):
        """the name jumps out of the slot, large"""
        step = self.px * 1.02
        first = 330 - (len(self.rows) - 1) * step * 0.5 + self.px * 0.36
        say_ = [(word(r, self.px, 1700), first + i * step) for i, r in enumerate(self.rows)]
        for i, (w, y) in enumerate(say_):
            say(p, w, 960, y, CREAM, s - i * 0.15, 0.04, INK, align=0.5, wave=26)
        self.bits.draw(p, s)
        k = back((s - 1.1) / 0.35, 2)
        if s > 1.1:
            text = (
                "%s of your %s games" % (format(self.n, ","), format(len(self.y.games), ","))
                if self.n < len(self.y.games)
                else many(self.n, "game")
            )
            pill(p, text + ("  \u00b7  " + long(self.sec) if self.sec >= 600 else ""), 960, 600, 56, INK, YELLOW, -2, k)
        for i, (name, sec, n) in enumerate(self.y.consoles[1:3]):
            if s > 1.8 + i * 0.2:
                small(
                    p,
                    "%s  %s" % (PLACES[i + 1], name),
                    620,
                    810 + i * 78,
                    50,
                    tint(INK, 255 * part((s - 1.8 - i * 0.2) / 0.3)),
                    0,
                    760,
                )
        if len(self.y.consoles) == 1 and s > 1.5:
            j = jump((s - 1.5) % 0.8, 0.55, 70)
            pip(p, 1680, 1010 - j[1], 170, s, j[2], (-0.8, -0.5), "open", look.SAVER)


class Day(Page):
    """the busiest day: a year of little squares, and one of them is it"""

    ground, ink, long, theme = CREAM, INK, 7.4, "when"

    @staticmethod
    def fits(y):
        return bool(y.day)

    @staticmethod
    def worth(y):
        return min(0.85, 0.44 + 0.05 * len(y.day[1]) + y.day[2] / (20 * 3600))

    @staticmethod
    def says(y):
        """with one game only it is that game's longest evening"""
        key = next((g.key for g in y.games if g.name == y.day[1][0]), "")
        return ("one evening", time.strftime("%Y%m%d", y.day[0]), key) if len(y.day[1]) == 1 else None

    def make(self):
        # Sunday is the first row
        self.when, self.names, self.sec = self.y.day
        n = self.y.number if not self.y.whole else self.when.tm_year
        self.first = time.localtime(time.mktime((n, 1, 1, 12, 0, 0, 0, 0, -1))).tm_wday
        self.first = (self.first + 1) % 7
        self.days = 366 if n % 4 == 0 and (n % 100 or n % 400 == 0) else 365
        self.lit = dict(self.y.days)
        self.most = max([*self.lit.values(), 1])
        by = {g.name: g for g in self.y.games}
        some = [by[x] for x in self.names[:5] if x in by]
        self.step = min(260, 900 / max(1, len(some)))
        wide, high = (420, 430) if len(some) == 1 else (min(230, self.step - 12), 320)
        self.art = [cover(g, wide, high, self.scale, POPS[i % 5]) for i, g in enumerate(some)]
        self.foot = 960 if len(some) == 1 else 900
        self.cell = 34
        self.left, self.top = 960 - 26.5 * self.cell, 540
        self.month = word(time.strftime("%B", self.when).upper(), 150, 560)
        self.number = word(str(self.when.tm_mday), 440, 580)

    def spot(self, day):
        n = day - 1 + self.first
        return self.left + n // 7 * self.cell, self.top + n % 7 * self.cell

    def draw(self, p, t):
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        s = t - 2.3
        x, y = self.spot(self.when.tm_yday)
        grow = smooth(s / 0.45)
        goes = 1 - part(s / 0.35)
        if goes > 0:
            size = self.cell - 6
            p.setOpacity(goes)
            grey, lit = [], []
            for d in range(1, self.days + 1):
                k = part((t - 0.15 - (d - 1) / self.days * 0.9) / 0.16)
                if k > 0:
                    a, b = self.spot(d)
                    (lit if d in self.lit else grey).append(
                        (R(a + size / 2 * (1 - k), b + size / 2 * (1 - k), size * k, size * k), d)
                    )
            p.setBrush(C("#D8D3C4"))
            p.drawRects([r for r, _ in grey])
            for r, d in lit:
                j = part((t - 1.2 - d / self.days * 0.3) / 0.25)
                far = 8 * math.sin(j * math.pi)
                p.setBrush(mix("#D8D3C4", ORANGE, j) if d != self.when.tm_yday else mix("#D8D3C4", RED, j))
                p.drawRect(r.adjusted(-far, -far, far, far))
            p.setOpacity(1)
            say(p, word("THE BIG DAY", 190), 960, 330, INK, t - 0.1, 0.03, align=0.5)
            q = smooth((t - 0.2) / 1.5)
            pip(
                p,
                self.left - 60 + (x - self.left + 60 + 12) * q,
                self.top - 10 + (y - self.top) * (q > 0.98),
                90,
                t,
                legs=q * 14 if q < 1 else 0,
                looks=(1, 0) if q < 1 else (0, 1),
                colour=look.RING,
            )
        if s > 0:  # the square becomes a sheet of a calendar
            w, h = 660, 780
            box = R(x + (170 - x) * grow, y + (150 - y) * grow, 26 + (w - 26) * grow, 26 + (h - 26) * grow)
            p.setBrush(C("#D8D3C4"))
            p.drawRoundedRect(box.translated(0, 18 * grow), 40 * grow, 40 * grow)
            p.setBrush(C(RED))
            p.drawRoundedRect(box, 40 * grow, 40 * grow)
            if grow >= 0.98:
                p.setBrush(C("#FFFFFF"))
                p.drawRoundedRect(R(box.left(), 390, box.width(), box.bottom() - 390), 40, 40)
                p.drawRect(R(box.left(), 390, box.width(), 80))
                say(p, self.month, 500, 330, CREAM, s - 0.45, 0.03, align=0.5)
                k = back((s - 0.55) / 0.35, 2)
                if s > 0.55:
                    p.save()
                    scaled(p, k, 500, 600)
                    say(p, self.number, 500, 760, INK, align=0.5)
                    p.restore()
                small(p, time.strftime("%A", self.when), 500, 870, 62, RED, 0.5)
                n = len(self.names)
                middle = 1360
                if n == 1:  # its time says more than "1 game"
                    say(p, word(long(self.sec), 190, 860), middle, 330, ORANGE, s - 0.8, shade=INK, align=0.5)
                    small(p, self.names[0], middle, 440, 60, INK, 0.5, 900) if s > 1.3 else None
                else:
                    big, tail = word(str(n), 330), word("GAMES", 130)
                    left = middle - (big.wide + 30 + tail.wide) / 2
                    say(p, big, left, 370, ORANGE, s - 0.8, shade=INK)
                    say(p, tail, left + big.wide + 30, 370, INK, s - 0.9)
                    if self.sec >= 1800 and s > 1.3:
                        small(p, long(self.sec), middle, 480, 64, RED, 0.5)
                step = self.step
                pill(p, "the big day", 500, 150, 54, YELLOW, INK, -4, back((s - 0.9) / 0.3, 2) if s > 0.9 else 0)
                first = middle - 60 * (len(self.art) > 1) - step * (len(self.art) - 1) / 2
                for i, a in enumerate(self.art):
                    z = s - 1.1 - i * 0.16
                    if z > 0:
                        k = part(z / 0.3)
                        put(
                            p,
                            a,
                            first + i * step,
                            self.foot - 900 * (1 - k * k),
                            1 - 0.16 * math.exp(-(z - 0.3) * 12) * math.cos((z - 0.3) * 22) if k >= 1 else 1.0,
                        )
                if self.art and s > 2:
                    j = jump((s - 2) % 1.1, 0.6, 60)
                    pip(
                        p,
                        first + step * (len(self.art) - 1) + max(step * 0.5, 160 if len(self.art) == 1 else 0) + 70,
                        1010 - j[1],
                        120,
                        t,
                        j[2],
                        (-1, -0.5),
                        "open",
                        look.RING,
                        face=-1,
                    )


class Night(Page):
    """how late it got"""

    ground, long, theme = "#101545", 6.6, "when"

    @staticmethod
    def fits(y):
        return bool(y.night)

    @staticmethod
    def worth(y):
        """after midnight it gets worth a word"""
        at = y.night[0]
        hour = at.tm_hour + at.tm_min / 60
        return min(0.88, 0.62 + 0.06 * hour) if hour < 12 else 0.42 + 0.08 * (hour - 22)

    def make(self):
        r = random.Random(6)
        a = self.area
        self.stars = [
            (r.uniform(a.left(), a.right()), r.uniform(a.top(), 820), r.choice((3, 4, 6, 9)), r.uniform(0, 6))
            for _ in range(70)
        ]
        self.at, self.name = self.y.night
        said = settings.clock(self.at).split(" ")
        self.half = said[1] if len(said) > 1 else ""
        h, m = map(int, said[0].split(":"))
        self.minutes = h * 60 + m
        self.kick = word("GOOD NIGHT", 120)

    def draw(self, p, t):
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        for x, y, s, z in self.stars:
            p.setBrush(tint("#FFFFFF", 120 + 120 * math.sin(t * 2.2 + z)))
            p.drawRect(R(x, y, s, s))
        k = ease(t / 1.6)
        mx, my = 1690, 250 + 550 * (1 - k)
        p.setBrush(C(255, 233, 168, 26))
        p.drawEllipse(P(mx, my), 250, 250)
        p.setBrush(C("#FFE9A8"))
        p.drawEllipse(P(mx, my), 170, 170)
        p.setBrush(C("#EFD285"))
        [
            p.drawEllipse(P(mx + a, my + b), c, c)
            for a, b, c in ((-60, -40, 34), (50, 60, 44), (70, -70, 20), (-50, 80, 18))
        ]
        p.setBrush(C("#1B2366"))
        a = self.area
        for i, h in enumerate((150, 260, 190, 320, 210, 280, 170, 240, 300, 180, 250, 140)):
            w = a.width() / 12
            p.drawRect(R(a.left() + i * w, 900 - h * 0.8, w + 1, a.bottom() - 900 + h * 0.8))
        # the windows go dark
        p.setBrush(C("#FFC91F"))
        [
            p.drawRect(R(a.left() + (i + 0.3) * a.width() / 12, 780 + 50 * (i % 3), 22, 28))
            for i in range(12)
            if t * 2.4 < i * 0.8 + 2.5
        ]
        p.fillRect(R(a.left(), 940, a.width(), a.bottom() - 940), C("#0A0E33"))
        back_ = int(100 * (1 - ease((t - 0.4) / 1.7)))
        now = self.minutes - back_ if self.minutes > back_ else self.minutes - back_ + 720
        text = "%d:%02d" % (now // 60, now % 60) if self.half else "%02d:%02d" % (now // 60, now % 60)
        w = word(text, 380 if self.half else 430, 1300, True)
        p.save()
        scaled(p, knock(t - 0.4, 1.7), 760, 480)
        say(p, w, 130, 640, CREAM, t - 0.1, 0.05, "#2B35A0")
        p.restore()
        if self.half:
            say(p, word(self.half, 130), 130 + w.wide + 34, 640, YELLOW, t - 0.5)
        say(p, self.kick, 140, 260, "#8C9BFF", t - 0.2, 0.04, wave=14)
        k = part((t - 2.3) / 0.3)
        if k:
            small(p, "one more round of", 142, 750, 44, tint(CREAM, 190 * k))
            small(p, self.name, 142, 830, 66, tint(CREAM, 255 * k), room=1240)
        pip(p, 1560, 1010, 220, t, 1 + 0.03 * math.sin(t * 2), mouth="sleep", colour=look.SAVER, extra="cap")
        for i in range(3):
            z = (t * 0.45 + i / 3) % 1
            say(
                p,
                word("Z", 70),
                1690 + 130 * z + 20 * math.sin(z * 9),
                800 - 260 * z,
                tint(CREAM, 255 * math.sin(z * math.pi)),
            )


class Fighter(Page):
    """what kind of player: the reel stops at one"""

    ground, long = "#1583C7", 8.2
    ALL = info.KINDS

    @staticmethod
    def fits(y):
        return bool(y.kind) and (len(y.games) >= 2 or len(y.plays) >= 5)

    def make(self):
        k = self.k = self.y.kind
        r = random.Random(9)
        others = [n for n in self.ALL if n != k.name]
        self.reel = [k.name] + [
            others[r.randrange(len(others))] if i % 3 else others[i % len(others)] for i in range(1, 24)
        ]
        self.extra = {"Night Owl": "cap", "Trophy Hunter": "crown", "One True Love": "crown"}.get(k.name, "")
        if k.name in ("Rock Star", "The Racer", "Action Star", "Pocket Player"):
            self.extra = "shades"
        self.family = next((f for f, (name, _) in info.BY_FAMILY.items() if name == k.name), None)
        self.bits = Bits(50, 960, 560, 12, 900, (500, 1300))

    def holds(self, p, x, y, t, s):
        """what goes with this kind of player; (x, y): where he stands"""
        from more import icon

        if self.family == "role":
            sword(p, x + 190, y - 110, 175, 20 + 8 * math.sin(t * 3))
        elif self.family == "fighting":
            glove(p, x - 170, y - 150 + 14 * math.sin(t * 7), 82, RED)
            glove(p, x + 190, y - 170 - 14 * math.sin(t * 7), 82, RED)
        elif self.family == "sports":
            ball(p, 716, 900 - 150 * abs(math.sin(t * 3.4)), 74, t * 160)
        elif self.family:
            k = back((s - 0.4) / 0.3, 2.4)
            for colour, r in ((INK, 92 * k), (YELLOW, 82 * k)):
                p.setPen(Qt.NoPen)
                p.setBrush(C(colour))
                p.drawEllipse(P(700, 690), r, r)
            icon(p, self.family, 700, 690, 52 * k, C(INK), C(YELLOW), t) if k > 0 else None

    def draw(self, p, t):
        stripes(p, self.area, self.ground, "#127AB9", t, 60, 30, 0)
        STOP = 2.5
        s = t - STOP
        high = 250
        box = R(120, 130, 1680, high)
        rise = back(t / 0.45, 1.2)
        p.save()
        p.translate(0, -500 * (1 - rise))
        dx, dy = shake(s, 22)
        p.translate(dx, dy)
        p.setPen(Qt.NoPen)
        p.setBrush(C(INK))
        p.drawRoundedRect(box.adjusted(-26, -26, 26, 26), 50, 50)
        p.setBrush(mix(CREAM, YELLOW, math.exp(-max(s, 0) * 3)) if s > 0 else C(CREAM))
        p.drawRoundedRect(box, 30, 30)
        p.setClipRect(box)
        off = 22 * (1 - back((t - 0.3) / (STOP - 0.3), 0.7)) if t > 0.3 else 22
        for n in range(math.floor(off) - 1, math.floor(off) + 2):
            y = (off - n) * high
            if abs(y) < high and 0 <= n < 24:
                w = word(self.reel[n].upper(), 190, 1560)
                say(p, w, 960, box.center().y() + w.cap / 2 + y, RED if n == 0 else mix(INK, CREAM, 0.35), align=0.5)
        p.setClipping(False)
        p.restore()
        if s > 0.35:
            k = part((s - 0.35) / 0.3)
            small(p, self.k.line, 960, 500, 60, tint(CREAM, 255 * k), 0.5, 1600)
        j = jump((s - 0.1) % 0.8, 0.5, 110) if s > 0.1 else (0, 0, 1 + 0.04 * math.sin(t * 20))
        p.setPen(Qt.NoPen)
        p.setBrush(tint(INK, 70))
        p.drawEllipse(P(470, 985), 190, 26)
        pip(
            p,
            470,
            980 - j[1],
            330,
            t,
            j[2],
            (0.3, -0.8 if s < 0 else 0),
            "open" if s < 0.1 else "smile",
            look.SAVER,
            extra=self.extra if s > 0 else "",
        )
        if s > 0.4:
            self.holds(p, 470, 980 - j[1], t, s)
        for i, (name, level) in enumerate(self.k.bars):
            b = s - 0.7 - i * 0.22
            y = 600 + i * 104
            if b <= 0:
                continue
            k = ease(b / 0.25)
            small(p, name, 880 - 60 * (1 - k), y + 48, 50, tint(CREAM, 255 * k))
            for n in range(10):
                on = n < level and b > 0.15 + n * 0.05
                g = back((b - 0.15 - n * 0.05) / 0.18, 3) if on else 1
                c = R(1200 + n * 60, y, 48, 60)
                q = c.center()
                p.setPen(Qt.NoPen)
                p.setBrush(C(YELLOW if on else "#0D5F94"))
                p.drawRoundedRect(R(q.x() - 24 * g, q.y() - 30 * g, 48 * g, 60 * g), 8, 8)
        self.bits.draw(p, s)


class Scores(Page):
    """everything once more. It stays"""

    ground, long = "#14102B", 9.0

    @staticmethod
    def fits(y):
        return bool(y.games)

    def make(self):
        y = self.y
        self.top = y.games[:5]
        self.art = [cover(g, 92, 104, self.scale, POPS[i % 5], True, 5) for i, g in enumerate(self.top)]
        self.bits = Bits(90, 960, 800, 14, 1000, (900, 1700))
        facts = [(format(len(y.games), ","), "game" if len(y.games) == 1 else "games", PINK)]
        if y.seconds >= 1800:
            facts.append((long(y.seconds), "at least" if y.open else "played", YELLOW))
        if y.consoles and (y.consoles[0][1] >= 600 or y.consoles[0][2] >= 3):
            facts.append((y.consoles[0][0], "console of the year" if not y.whole else "most played console", BLUE))
        for name in y.extras:
            said = info.two(name, "tile", y)
            if said:
                facts.append((*said, VIOLET))
        if y.day:
            facts.append((time.strftime("%B ", y.day[0]) + str(y.day[0].tm_mday), "the big day", ORANGE))
        if Fighter.fits(y):
            facts.append((y.kind.name, "that is you", RED))
        self.facts = facts[:6]
        self.title = word("HIGH SCORES", 118)

    def still(self, t):
        return 99

    def draw(self, p, t):
        p.fillRect(self.area, C(self.ground))
        p.setPen(Qt.NoPen)
        p.setBrush(C("#1B1638"))
        a = self.area
        y = a.top()
        while y < a.bottom():
            p.drawRect(R(a.left(), y, a.width(), 6))
            y += 24
        say(p, self.title, 110, 210, YELLOW, t - 0.1, 0.03, "#8A5A00")
        w = word("SO FAR" if self.y.whole else str(self.y.number), 118)
        say(p, w, 1810, 210, CREAM, t - 0.3, 0.05, look.PRESSED, align=1)
        for i, g in enumerate(self.top):
            s = t - 0.5 - (len(self.top) - 1 - i) * 0.16
            y = 270 + i * 128
            if s <= 0:
                continue
            k = ease(s / 0.3)
            x = 110 - 900 * (1 - k)
            p.setPen(Qt.NoPen)
            p.setBrush(C(YELLOW if i == 0 else "#2A2350"))
            p.drawRoundedRect(R(x, y, 1010, 116), 20, 20)
            ink = INK if i == 0 else CREAM
            say(p, word(str(i + 1), 78), x + 52, y + 86, ink, align=0.5)
            put(p, self.art[i], x + 160, y + 110)
            time_ = long(g.seconds) if g.seconds else ""
            wide = small(p, time_, x + 980, y + 74, 44, ink, 1) if time_ else 0
            rows, px = lines(g.name, 42, 690 - wide, 2)
            for n, row in enumerate(rows):
                small(
                    p,
                    row,
                    x + 232,
                    y + 58 + (n - (len(rows) - 1) / 2) * px * 1.08 + px * 0.36,
                    px,
                    ink,
                    room=730 - wide,
                )
        wide, n = 640, len(self.facts)
        high = min(148, (628 - 12 * (n - 1)) / n)
        for i, (big, under, colour) in enumerate(self.facts):
            s = t - 1.3 - i * 0.14
            if s > 0:
                k = back(s / 0.35, 1.6)
                box = R(1170, 270 + i * (high + 12), wide, high)
                c = box.center()
                p.save()
                p.translate(c)
                p.scale(k, k)
                p.translate(-c)
                p.setPen(Qt.NoPen)
                p.setBrush(C(colour))
                p.drawRoundedRect(box, 20, 20)
                ink = INK if colour in (YELLOW, ORANGE, BLUE, PINK) else CREAM
                if high > 110:
                    rows, px = lines(big, int(high * 0.4), wide - 60, 1)
                    small(p, rows[0], 1200, box.top() + high * 0.49, px, ink, room=wide - 60)
                    small(p, under, 1200, box.top() + high * 0.85, max(36, int(high * 0.27)), ink, room=wide - 60)
                else:
                    px = min(48, int(48 * (wide - 90 - wide_of(under, 28)) / max(1, wide_of(big, 48))))
                    small(p, big, 1196, box.top() + 66, max(26, px), ink, room=wide - 80 - wide_of(under, 28))
                    small(p, under, 1786, box.top() + 63, 28, ink, 1)
                p.restore()
        dark = sum(not g.seconds for g in self.y.games)
        if dark and t > 2.2:
            small(p, "+ %s, time unknown" % many(dark, "game"), 112, 965, 36, tint(CREAM, 170 * part((t - 2.2) / 0.3)))
        if t > 1:
            j = jump((t - 1) % 1.0, 0.6, 60) if t < 9 else (0, 0, 1)
            pip(
                p,
                1066,
                266 - j[1],
                96,
                t if t < 9 else 0.5,
                j[2],
                (-0.4, 0.6),
                "open" if t < 9 else "smile",
                look.SAVER,
                extra="crown",
            )
        self.bits.draw(p, t - 0.2)
