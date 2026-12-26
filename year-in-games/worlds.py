"""The most played game, in a world of its own kind: a road for a racing game, a ring for a fighting game, a land with a castle for a role-playing game.
The colours are those of its cover. A kind without a world gets the rays. What does not move is painted once."""

import math
import random

from PyQt5 import QtGui

from forest import look
from kit import (
    Bits,
    C,
    P,
    Qt,
    R,
    back,
    ball,
    band,
    bounce,
    count,
    cover,
    dress,
    ease,
    flat,
    glove,
    jump,
    knock,
    lay,
    mix,
    once,
    part,
    pip,
    plate,
    put,
    rays,
    say,
    scaled,
    shake,
    small,
    smooth,
    star,
    sword,
    tint,
    word,
)
from pages import CREAM, INK, ORANGE, PINK, RED, YELLOW, Page, long


def box(p, colour, x, y, w, h, r=0):
    p.setPen(Qt.NoPen)
    p.setBrush(C(colour) if isinstance(colour, str) else colour)
    p.drawRoundedRect(R(x, y, w, h), r, r) if r else p.drawRect(R(x, y, w, h))


def dot(p, colour, x, y, r, tall=None):
    p.setPen(Qt.NoPen)
    p.setBrush(C(colour) if isinstance(colour, str) else colour)
    p.drawEllipse(P(x, y), r, tall or r)


def shape(p, colour, *points):
    p.setPen(Qt.NoPen)
    p.setBrush(C(colour) if isinstance(colour, str) else colour)
    p.drawPolygon(QtGui.QPolygonF([P(*q) for q in points]))


class Scene:
    """where things stand: the middle of the cover, its foot, and its room; the middle of the logo and its top; the middle
    of the time and its line"""

    ART, SIGN, TIME = (560, 880, 860, 640), (1400, 110, 640, 210), (1400, 560)
    ROOM = 760  # for the time
    GROUND, POP = RED, YELLOW  # for a game without a cover

    def __init__(self, page):
        self.page, self.area, self.scale, self.g = page, page.area, page.scale, page.g
        self.c = dress(self.g, self.GROUND, self.POP)
        x, foot, wide, high = self.ART
        self.art = cover(self.g, wide, high, self.scale, CREAM if self.g.image else self.c.pop, edge=14)
        # without any picture its name is on the tile already
        self.sign = plate(self.g, *self.SIGN[2:], self.scale) if self.g.logo or self.g.image else None
        self.make()

    def make(self):
        pass

    def once(self, draw, *seen):
        return once(self.area, self.scale, draw, R(*seen) if seen else None)

    def draw(self, p, s, t):
        """s: seconds since the world can be seen; t: those of the page"""
        self.behind(p, s, t)
        self.stand(p, s)
        self.words(p, s)
        self.front(p, s, t)

    def behind(self, p, s, t):
        pass

    def front(self, p, s, t):
        pass

    def stand(self, p, s):
        """the cover comes in from the side"""
        put(p, self.art, self.ART[0] - 1300 * (1 - back(s / 0.5, 1.2)), self.ART[1])

    def words(self, p, s, ink=CREAM, shade=None):
        shade = shade or self.c.deep
        x, top, *_ = self.SIGN
        if self.sign and s > 0.25:
            put(p, self.sign, x, top + self.sign[2] - 700 * (1 - back((s - 0.25) / 0.45, 1.2)))
        self.time(p, s, *self.TIME, self.ROOM, ink, shade)

    def time(self, p, s, x, y, room, ink, shade, px=170, note=90):
        """how long, and how often it was started"""
        if s > 0.6:
            w = word(long(count(s - 0.6, self.g.seconds)), px, room, True)
            p.save()
            scaled(p, knock(s - 0.6), x, y - 50)
            say(p, w, x, y, ink, shade=shade, align=0.5)
            p.restore()
        if s > 2.4:
            small(p, self.often() or "", x, y + note, 56, tint(ink, 255 * part((s - 2.4) / 0.3)), 0.5)

    def often(self):
        """how often it was started; of a mobile device's totals nobody knows"""
        n = self.g.times
        return n and (
            "played "
            + "at least " * self.g.open
            + ("once" if n == 1 else "twice" if n == 2 else "%s times" % format(n, ","))
        )


class Rays(Scene):
    """for all that has no world of its own"""

    def behind(self, p, s, t):
        p.fillRect(self.area, C(self.c.ground))
        rays(p, self.area, mix(self.c.ground, self.c.deep, 0.45), t, 960, 560)

    def front(self, p, s, t):
        j = jump((s - 0.9) % 0.7, 0.56, 60) if s > 0.9 else (0, -700 * (1 - part(s / 0.9)), 1)
        pip(p, 1400, 1010 - j[1], 190, t, j[2], (-0.8, -0.8), "open", look.SAVER, extra="crown")


class Road(Scene):
    """racing: a road into the sun, and the cover on a board beside it"""

    ART, SIGN, TIME, GROUND = (470, 800, 760, 640), (1480, 40, 560, 140), (1480, 408), "#8A2BC9"
    SKY, STEPS, ROOM = 540, 15, 690

    def make(self):
        a, c = self.area, self.c

        def sky(p):
            for i in range(8):
                y = a.top() + (self.SKY - a.top()) * i / 8
                p.fillRect(R(a.left(), y, a.width(), self.SKY - y + 1), mix(c.ground, c.light, i / 13))
            dot(p, c.pop, 960, self.SKY, 230)
            for i in range(5):
                p.fillRect(R(700, self.SKY - 40 - i * 38, 520, 13 - 2 * i), mix(c.ground, c.light, (7 - i / 2) / 13))
            r = random.Random(3)
            x = a.left() - 100
            while x < a.right():
                w = r.uniform(220, 460)
                shape(
                    p,
                    mix(c.ground, c.deep, 0.75),
                    (x, self.SKY),
                    (x + w / 2, self.SKY - r.uniform(60, 170)),
                    (x + w, self.SKY),
                )
                x += w * 0.7

        self.sky = self.once(sky, a.left(), a.top(), a.width(), self.SKY - a.top())

    def behind(self, p, s, t):
        a, c = self.area, self.c
        lay(p, self.sky)
        p.fillRect(R(a.left(), self.SKY - 1, a.width(), a.bottom() - self.SKY + 1), mix(c.deep, "#0E3B23", 0.35))
        run = t * 4.2
        step, foot = run % 1, a.bottom() - self.SKY
        at = lambda i: self.SKY + foot * part((i + step) / self.STEPS) ** 2.3
        wide = lambda y: 26 + (y - self.SKY) * 1.75
        grass = mix(c.deep, "#0E3B23", 0.35), mix(c.deep, "#17603A", 0.5)
        for i in range(-1, self.STEPS):
            y, z = at(i), at(i + 1)
            if z - y < 0.4:
                continue
            odd = (i - int(run)) % 2
            p.fillRect(R(a.left(), y, a.width(), z - y + 1), grass[odd])
            for k, colour in ((1.16, RED if odd else CREAM), (1.0, "#3A3648" if odd else "#444054")):
                flat(
                    p,
                    (
                        (960 - wide(y) * k, y),
                        (960 + wide(y) * k, y),
                        (960 + wide(z) * k, z + 1),
                        (960 - wide(z) * k, z + 1),
                    ),
                    colour,
                    a,
                )
            if odd:
                flat(
                    p,
                    (
                        (960 - wide(y) * 0.03, y),
                        (960 + wide(y) * 0.03, y),
                        (960 + wide(z) * 0.03, z),
                        (960 - wide(z) * 0.03, z),
                    ),
                    CREAM,
                    a,
                )

    def stand(self, p, s):
        """it comes up to us out of the distance"""
        k = ease(s / 0.7) ** 3
        x, foot = self.ART[:2]
        w = self.art[1]
        p.save()
        p.translate(900 * (1 - k), self.SKY * (1 - k))
        p.scale(max(0.02, k), max(0.02, k))
        for side in (-1, 1):
            box(p, INK, x + side * w * 0.3 - 14, foot - 30, 28, 200)
        put(p, self.art, x, foot)
        p.restore()

    def front(self, p, s, t):
        x = 1390 + 70 * math.sin(t * 1.9)
        y = 1010 + 5 * math.sin(t * 31)
        lean = 7 * math.cos(t * 1.9)
        if s < 0.5:
            y += 500 * (1 - ease(s / 0.5))
        p.save()
        p.translate(x, y)
        p.rotate(lean)
        for side in (-1, 1):
            box(p, INK, side * 150 - 34, -78, 68, 92, 16)
        pip(
            p,
            0,
            -44,
            150,
            t,
            looks=(0.2, -0.6),
            mouth="open" if int(t * 1.3) % 3 else "smile",
            colour=look.SAVER,
            extra="shades",
        )
        box(p, self.c.deep, -132, -74, 264, 74, 24)
        box(p, self.c.pop, -132, -86, 264, 70, 24)
        box(p, CREAM, -44, -72, 88, 42, 10)
        say(p, word("1", 44), 0, -36, INK, align=0.5)
        p.restore()


class Ring(Scene):
    """fighting: under the lamps, and every blow counts"""

    ART, SIGN, TIME, GROUND = (520, 920, 780, 690), (1400, 150, 600, 170), (1400, 530), "#A3123A"
    BLOWS = (1.3, 1.75, 2.9, 3.35, 4.6, 5.05)

    def make(self):
        a, c = self.area, self.c

        def hall(p):
            p.fillRect(a, mix(c.deep, INK, 0.45))
            r = random.Random(5)
            for row in range(5):
                y = 560 + row * 62
                x = a.left() - r.uniform(0, 50)
                while x < a.right() + 40:
                    size = 34 + row * 4
                    dot(p, mix(c.deep, INK, 0.62 - row * 0.09), x, y - r.uniform(0, 14), size, size * 1.15)
                    x += size * 1.9
            for x, far in ((300, -260), (960, 0), (1620, 260)):
                shape(
                    p,
                    tint(c.light, 34),
                    (x - 50, a.top()),
                    (x + 50, a.top()),
                    (x - far + 420, 900),
                    (x - far - 420, 900),
                )
            shape(
                p,
                mix(c.light, CREAM, 0.55),
                (a.left(), 880),
                (a.right(), 880),
                (a.right() + 9, a.bottom()),
                (a.left() - 9, a.bottom()),
            )
            p.fillRect(R(a.left(), 880, a.width(), 16), C(c.pop))
            for x in (a.left() + 40, a.right() - 40):
                box(p, INK, x - 22, 640, 44, 260, 10)

        self.hall = self.once(hall)

    def since(self, s):
        return min((s - b for b in self.BLOWS if s >= b), default=9)

    def behind(self, p, s, t):
        lay(p, self.hall)
        a = self.area
        for i in range(3):  # the ropes
            y = 682 + i * 72
            sway = 7 * math.sin(self.since(s) * 26) * math.exp(-self.since(s) * 5)
            q = QtGui.QPainterPath(P(a.left() + 40, y))
            q.quadTo(P(960, y + 26 + sway), P(a.right() - 40, y))
            p.setBrush(Qt.NoBrush)
            p.setPen(QtGui.QPen(C((RED, CREAM, self.c.pop)[i]), 13))
            p.drawPath(q)
        p.setPen(Qt.NoPen)

    def stand(self, p, s):
        x, foot = self.ART[:2]
        k = part(s / 0.4)
        n = self.since(s)
        dx, dy = shake(n, 20, 0.35)
        put(p, self.art, x + dx, foot + dy - 1100 * (1 - k * k), turn=-3 * math.exp(-n * 7) if n < 1 else 0)

    def words(self, p, s, ink=CREAM, shade=None):
        # its strength, as in the game: it goes down while the time goes up
        a = self.area
        k = ease(s / 0.4)
        y = max(a.top() + 66, 66)
        for x, wide, full, right in ((90, 800, 1 - 0.82 * part((s - 0.8) / 4.4), True), (1030, 800, 1.0, False)):
            top = y - 200 * (1 - k)
            box(p, INK, x - 8, top - 8, wide + 16, 58, 12)
            box(p, "#6B1020", x, top, wide, 42, 6)
            w = wide * full
            box(p, YELLOW if full > 0.4 else ORANGE, x + (wide - w if right else 0), top, w, 42, 6)
        dot(p, INK, 960, y + 21 - 200 * (1 - k), 58)
        say(p, word("1", 76), 960, y + 48 - 200 * (1 - k), self.c.pop, align=0.5)
        super().words(p, s, ink, INK)

    def front(self, p, s, t):
        n = self.since(s)
        hit = math.exp(-n * 9) if n < 1 else 0
        hop = 14 * abs(math.sin(t * 6))
        x = 1330 - 170 * hit
        y = 1030 - hop + (700 * (1 - ease(s / 0.5)))
        reach = self.ART[0] + self.art[1] / 2
        pip(p, x, y, 210, t, 1.0, (-0.9, -0.3), "open" if hit > 0.2 else "flat", look.SAVER, face=-1)
        for side, far in ((-1, 95 + 170 * hit), (1, 40)):
            glove(p, x - far, y - 118 + side * 20, 52, self.c.pop if self.c.pop != CREAM else RED)
        if 0 <= n < 0.32:  # where it lands
            p.save()
            p.translate(
                min(reach + 20, x - 250), 740 - 160 * (self.BLOWS.index(max(b for b in self.BLOWS if s >= b)) % 2)
            )
            k = back(n / 0.12, 2)
            p.scale(k, k)
            p.rotate(20 * n * 9)
            p.setBrush(C(INK))
            p.drawPath(star(128, 9, 0.62))
            p.setBrush(C(YELLOW))
            p.drawPath(star(108, 9, 0.6))
            p.setBrush(C(CREAM))
            p.drawPath(star(56, 9, 0.6))
            p.restore()


class Land(Scene):
    """role-playing and adventure: a castle under the moon, and somebody who has something to say"""

    ART, SIGN, TIME, GROUND = (500, 700, 760, 560), (1400, 90, 620, 200), (640, 948), "#3A2C8F"
    SAYS = R(110, 746, 1700, 292)

    def make(self):
        a, c = self.area, self.c
        night = mix(c.deep, "#0B0E2A", 0.55).name()

        def land(p):
            for i in range(7):
                y = a.top() + (760 - a.top()) * i / 7
                p.fillRect(R(a.left(), y, a.width(), a.bottom() - y), mix(night, c.ground, i / 6))
            r = random.Random(8)
            for _ in range(80):
                k = r.choice((3, 3, 4, 6))
                p.fillRect(
                    R(r.uniform(a.left(), a.right()), r.uniform(a.top(), 520), k, k), tint(CREAM, r.uniform(90, 230))
                )
            dot(p, tint("#FFE9A8", 30), 1010, 210, 150)
            dot(p, "#FFE9A8", 1010, 210, 96)
            dot(p, mix("#FFE9A8", c.ground, 0.22), 985, 190, 18)
            dot(p, mix("#FFE9A8", c.ground, 0.22), 1040, 236, 26)
            for colour, base, high, wide, seed in ((0.35, 700, 260, 420, 1), (0.62, 790, 230, 330, 4)):
                r = random.Random(seed)
                x = a.left() - 200
                while x < a.right() + 100:
                    w = r.uniform(0.7, 1.3) * wide
                    shape(
                        p,
                        mix(c.ground, night, colour),
                        (x, base),
                        (x + w * 0.5, base - r.uniform(0.6, 1) * high),
                        (x + w, base),
                        (x + w, 1300),
                        (x, 1300),
                    )
                    x += w * 0.55
            # the castle
            wall, lit = mix(night, INK, 0.35), "#FFD36B"
            for x, w, h in ((1500, 330, 150), (1470, 70, 250), (1790, 70, 230), (1600, 120, 300)):
                box(p, wall, x, 720 - h, w, h + 200)
                for k in range(int(w // 24)):
                    box(p, wall, x + k * w / (w // 24) + 2, 720 - h - 16, 13, 18)
            for x, h in ((1505, 250), (1825, 230), (1660, 300)):
                shape(
                    p,
                    c.pop,
                    (x - 4, 720 - h - 18),
                    (x - 4, 720 - h - 92),
                    (x + 54, 720 - h - 74),
                    (x - 4, 720 - h - 56),
                )
                p.fillRect(R(x - 6, 720 - h - 92, 5, 80), C(wall))
            for x, y in ((1498, 540), (1818, 560), (1640, 500), (1660, 580), (1560, 640), (1740, 640), (1498, 620)):
                box(p, lit, x, y, 20, 32, 8)

        self.land = self.once(land)

        def hill(p):
            q = QtGui.QPainterPath(P(a.left() - 10, 1400))
            q.lineTo(P(a.left() - 10, 690))
            q.quadTo(P(520, 610), P(1240, 740))
            q.quadTo(P(1560, 690), P(a.right() + 10, 730))
            q.lineTo(P(a.right() + 10, 1400))
            q.closeSubpath()
            p.setBrush(mix("#14503A", night, 0.5))
            p.drawPath(q)
            r = random.Random(2)
            for _ in range(46):
                x, y = r.uniform(a.left(), a.right()), r.uniform(745, a.bottom())
                box(p, mix("#1F7A53", night, 0.45), x, y, 26, 7, 3)

        self.hill = self.once(hill, a.left(), 600, a.width(), a.bottom() - 600)

    def behind(self, p, s, t):
        lay(p, self.land)

    def stand(self, p, s):
        """it rises behind the hill, as the sun does"""
        put(p, self.art, self.ART[0], self.ART[1] + 760 * (1 - back(s / 0.7, 0.9)))
        lay(p, self.hill)

    def words(self, p, s, ink=CREAM, shade=None):
        x, top, *_ = self.SIGN
        if self.sign and s > 0.25:
            put(p, self.sign, x, top + self.sign[2] - 700 * (1 - back((s - 0.25) / 0.45, 1.2)))
        k = back((s - 0.3) / 0.35, 1.1)
        if s <= 0.3:
            return
        b = self.SAYS
        b = R(b.left(), b.center().y() - b.height() / 2 * k, b.width(), b.height() * k)
        box(p, CREAM, b.left() - 8, b.top() - 8, b.width() + 16, b.height() + 16, 26)
        box(p, INK, b.left(), b.top(), b.width(), b.height(), 20)
        p.setPen(QtGui.QPen(C(self.c.pop), 5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(b.adjusted(14, 14, -14, -14), 12, 12)
        p.setPen(Qt.NoPen)
        if k < 0.98:
            return
        w = word(long(self.g.seconds), 176, 960, True)
        if s > 0.6:
            say(
                p,
                word(long(count(s - 0.6, self.g.seconds)), w.px, None, True),
                196,
                950,
                CREAM,
                shade=mix(INK, self.c.ground, 0.7),
            )
        said = self.often() or ""
        n = int(max(0, s - 2.4) * 22)
        small(p, said[:n], 196 + w.wide + 90, 936, 60, self.c.pop, room=1500 - w.wide)
        if n > len(said) and int(s * 2.4) % 2:
            shape(p, CREAM, (1716, 976), (1756, 976), (1736, 1004))

    def front(self, p, s, t):
        """the hero on the box"""
        k = back((s - 0.75) / 0.45, 1.3)
        if s < 0.75:
            return
        up = jump((s - 3.2) % 2.4, 0.6, 70) if s > 3.2 else (0, 0, 1)
        x, y = 1640, 738 + 400 * (1 - part(k)) - up[1]
        sword(p, x + 84, y - 70, 100, 24 + 14 * math.sin(t * 3), self.c.pop)
        shape(p, RED, (x - 40, y - 150), (x - 112 - 10 * math.sin(t * 5), y - 14), (x - 20, y - 8))
        pip(p, x, y, 158, t, up[2], (-0.6, 0.5), "open" if s < 4 and int(t * 7) % 2 else "smile", look.SAVER)


class Field(Scene):
    """sports: the ground is full, and the board shows the time"""

    ART, SIGN, TIME, GROUND = (500, 800, 780, 600), (1390, 150, 560, 170), (1390, 520), "#0F6FB8"
    BOARD = R(1000, 96, 780, 530)

    def make(self):
        a, c = self.area, self.c

        def ground(p):
            p.fillRect(a, C(c.ground))
            for i in range(4):
                y = a.top() + (380 - a.top()) * i / 4
                p.fillRect(R(a.left(), y, a.width(), 500 - y), mix(c.ground, c.light, i / 10))
            r = random.Random(6)
            p.fillRect(R(a.left(), 380, a.width(), 300), mix(c.deep, INK, 0.3))
            for row in range(8):
                x = a.left() + (row % 2) * 17
                while x < a.right():
                    colour = r.choice((c.pop, CREAM, c.light, c.ground, c.ground, c.deep))
                    dot(p, mix(colour, INK, 0.25), x, 402 + row * 34, 13)
                    x += 34
            p.fillRect(R(a.left(), 664, a.width(), 44), C(CREAM))
            far = a.bottom() - 700
            y, i = 700.0, 0
            while y < a.bottom():
                h = far * (0.09 + 0.045 * i)
                p.fillRect(R(a.left(), y, a.width(), h + 1), C("#2F9E55" if i % 2 else "#268A48"))
                y += h
                i += 1
            p.setPen(QtGui.QPen(C(CREAM), 9))
            p.setBrush(Qt.NoBrush)
            p.drawLine(P(a.left(), 760), P(a.right(), 760))
            p.drawEllipse(P(1290, 1030), 480, 130)
            p.setPen(Qt.NoPen)
            for x in (a.left() + 120, a.right() - 60):
                box(p, INK, x - 10, a.top() + 60, 20, 420 - a.top())
                box(p, INK, x - 90, a.top() + 40, 180, 90, 10)
                for k in range(8):
                    dot(p, "#FFF6C8", x - 64 + (k % 4) * 43, a.top() + 64 + (k // 4) * 42, 16)

        self.ground = self.once(ground)

    def behind(self, p, s, t):
        lay(p, self.ground)

    def stand(self, p, s):
        """a banner that is let down"""
        x, foot = self.ART[:2]
        k = back(s / 0.55, 1.1)
        w, h = self.art[1:]
        for side in (-1, 1):
            box(p, INK, x + side * (w / 2 - 40) - 5, self.area.top(), 10, foot - h - self.area.top() - 1000 * (1 - k))
        put(p, self.art, x, foot - 1000 * (1 - k), turn=1.4 * math.sin(s * 2.4) * math.exp(-s * 0.5))

    def words(self, p, s, ink=CREAM, shade=None):
        k = back((s - 0.15) / 0.5, 1.1)
        b = self.BOARD.translated(0, -800 * (1 - k))
        for x in (b.left() + 90, b.right() - 110):
            box(p, INK, x, self.area.top(), 20, b.top() - self.area.top() + 20)
        box(p, INK, b.left(), b.top(), b.width(), b.height(), 30)
        box(p, "#231C40", b.left() + 20, b.top() + 20, b.width() - 40, b.height() - 40, 18)
        for i in range(13):  # its lamps go around
            on = (int(s * 7) + i) % 3 == 0
            for y in (b.top() + 10, b.bottom() - 10):
                dot(p, YELLOW if on else "#5A4A1A", b.left() + 36 + i * (b.width() - 72) / 12, y, 6)
        if k < 0.9:
            return
        if self.sign and s > 0.5:
            put(p, self.sign, 1390, 140 + self.sign[2], part((s - 0.5) / 0.15) * 0.99 + 0.01)
        self.time(
            p,
            s,
            1390,
            500 if self.sign else 400,
            690,
            self.c.pop if self.c.pop != CREAM else YELLOW,
            "#0E0A1E",
            150,
            84,
        )

    def front(self, p, s, t):
        """he keeps it up"""
        beat = 0.62
        k = (s % beat) / beat
        high = 4 * k * (1 - k)
        x = 1290
        kick = math.exp(-k * 7)
        y = 1040 + 500 * (1 - ease(s / 0.5))
        pip(p, x, y - 10 * kick, 190, t, 1 - 0.12 * kick, (0.1, -0.9 + high * 0.2), "open", look.SAVER)
        ball(p, x + 12 * math.sin(s * 1.7), y - 262 - 170 * high, 56, s * 200)


class Steps(Scene):
    """platform: up the steps to the flag"""

    ART, SIGN, TIME, GROUND = (510, 830, 760, 600), (1360, 84, 600, 190), (1360, 440), "#1F7FD6"
    LEFT, STEP, RISE = 1010, 140, 62

    def make(self):
        a, c = self.area, self.c
        r = random.Random(7)
        self.clouds = [(r.uniform(0, 1), r.uniform(a.top() + 60, 420), r.uniform(0.7, 1.4)) for _ in range(9)]

        def hills(p):
            for colour, y, size in ((0.25, 1010, 620), (0.5, 1080, 460)):
                x = a.left() - 200
                while x < a.right() + 100:
                    dot(p, mix(c.ground, c.deep, colour), x + size / 2, y, size / 2 * 1.1, size / 2)
                    x += size * 1.2

        self.hills = self.once(hills, a.left(), 640, a.width(), a.bottom() - 640)

        def ground(p):
            p.fillRect(R(a.left(), 990, a.width(), a.bottom() - 990), C("#C4511B"))
            p.fillRect(R(a.left(), 990, a.width(), 16), C(ORANGE))
            for i in range(6):
                for k in range(i + 1):
                    self.block(p, self.LEFT + i * self.STEP, 990 - (k + 1) * self.RISE)
            # the pipe under the cover
            x = self.ART[0]
            box(p, "#0E6B35", x - 190, 900, 380, 100)
            box(p, look.RING, x - 180, 900, 300, 100)
            box(p, look.SAVER, x - 150, 900, 40, 100)
            box(p, "#0E6B35", x - 226, 836, 452, 78, 12)
            box(p, look.RING, x - 214, 844, 360, 62, 8)
            box(p, look.SAVER, x - 180, 844, 44, 62)

        self.ground = self.once(ground, a.left(), 600, a.width(), a.bottom() - 600)

    def block(self, p, x, y):
        w, h = self.STEP, self.RISE
        box(p, "#C98A00", x, y, w, h)
        box(p, YELLOW, x, y, w - 6, h - 6)
        box(p, "#FFE58A", x, y, w - 6, 8)

    def behind(self, p, s, t):
        a, c = self.area, self.c
        p.fillRect(a, C(c.ground))
        white = mix(c.light, "#FFFFFF", 0.7)
        for x, y, k in self.clouds:
            x = a.left() - 300 + (x * (a.width() + 400) - t * 26 * k) % (a.width() + 400)
            box(p, white, x, y, 190 * k, 44 * k, 22 * k)
            box(p, white, x + 40 * k, y - 34 * k, 100 * k, 60 * k, 30 * k)
        lay(p, self.hills)

    def stand(self, p, s):
        """it comes up out of the pipe"""
        put(p, self.art, self.ART[0], self.ART[1] + 14 + 760 * (1 - back((s - 0.1) / 0.55, 1.1)))
        lay(p, self.ground)

    def front(self, p, s, t):
        steps = 6
        gone = (s - 0.5) / 0.52
        n = max(-1, min(steps - 1, math.floor(gone) - 1))
        flag = self.LEFT + steps * self.STEP + 24
        top = 990 - steps * self.RISE
        # the flag goes up when he is there
        up = ease((s - 0.5 - (steps + 1) * 0.52) / 0.6)
        box(p, INK, flag - 6, top - 60, 12, 990 - top + 60)
        dot(p, self.c.pop, flag, top - 64, 16)
        y = 900 - (900 - top + 40) * up
        shape(p, self.c.pop, (flag - 4, y - 8), (flag - 104, y + 26 + 6 * math.sin(t * 6)), (flag - 4, y + 60))
        at = lambda i: (
            (self.LEFT + (i + 0.5) * self.STEP, 990 - (i + 1) * self.RISE) if i >= 0 else (self.LEFT - 80, 990)
        )
        for i in range(steps):  # a coin over each step
            x, y = at(i)
            if n < i:
                k = abs(math.cos(t * 4 + i))
                dot(p, "#D9860B", x, y - 90, max(4, 26 * k), 28)
                dot(p, YELLOW, x, y - 90, max(3, 21 * k), 23)
        if n < steps - 1:
            k = max(0.0, gone) - math.floor(max(0.0, gone)) if gone > 0 else 0
            a, b = at(n), at(n + 1)
            j = jump(k * 0.52, 0.44, 120)
            x, y, q = a[0] + (b[0] - a[0]) * j[0], a[1] + (b[1] - a[1]) * j[0] - j[1], j[2]
            if gone <= 0:
                x, y, q = a[0] - 900 * (1 - part(s / 0.5)), a[1], 1
        else:
            j = jump((s - 4.3) % 0.8, 0.6, 60)
            (x, y), q = at(n), j[2]
            y -= j[1]
        pip(
            p,
            x,
            y,
            118,
            t,
            q,
            (0.6, -0.3),
            "open" if n < steps - 1 else "smile",
            look.SAVER,
            legs=s * 5 if gone <= 0 else 0,
        )


class Space(Scene):
    """shooters: the last boss, and one small ship"""

    ART, SIGN, TIME, GROUND = (520, 850, 700, 560), (1400, 120, 600, 190), (1400, 490), "#4B1E9E"

    def make(self):
        a, c = self.area, self.c
        r = random.Random(12)
        self.stars = [
            (r.uniform(0, a.width()), r.uniform(a.top(), a.bottom()), r.choice((3, 4, 5, 8)), r.uniform(60, 420))
            for _ in range(90)
        ]
        self.night = mix(c.deep, "#07061A", 0.55)

        def planet(p):
            dot(p, mix(c.ground, self.night.name(), 0.25), 1640, 1010, 420)
            dot(p, mix(c.ground, c.light, 0.18), 1610, 980, 380)
            for x, y, k in ((1500, 860, 60), (1720, 800, 38), (1660, 960, 80), (1420, 1000, 34)):
                dot(p, mix(c.ground, self.night.name(), 0.18), x, y, k)
            p.setBrush(Qt.NoBrush)
            p.setPen(QtGui.QPen(tint(c.pop, 190), 26))
            p.save()
            p.translate(1620, 900)
            p.rotate(-14)
            p.drawArc(R(-540, -100, 1080, 200), 180 * 16, 180 * 16)  # what is behind it cannot be seen
            p.restore()
            p.setPen(Qt.NoPen)

        self.planet = self.once(planet, 1100, 560, a.right() - 1100 + 1, a.bottom() - 560)
        w, h = self.art[1:]
        x, y = self.ART[0], self.ART[1] - h / 2

        def ship(p):  # what the cover is fixed to
            for k in (-1, 1):
                shape(
                    p,
                    mix(c.ground, c.light, 0.3),
                    (x + k * w * 0.4, y - h * 0.36),
                    (x + k * (w / 2 + 130), y - h * 0.62),
                    (x + k * (w / 2 + 170), y + h * 0.1),
                    (x + k * w * 0.4, y + h * 0.42),
                )
                shape(
                    p,
                    c.pop,
                    (x + k * (w / 2 + 96), y - h * 0.5),
                    (x + k * (w / 2 + 130), y - h * 0.62),
                    (x + k * (w / 2 + 150), y - h * 0.24),
                    (x + k * (w / 2 + 104), y - h * 0.2),
                )
                box(p, INK, x + k * (w / 2 + 128) - 16, y - 20, 32, h * 0.42, 10)
            box(p, mix(c.ground, c.light, 0.18), x - w * 0.36, y - h / 2 - 46, w * 0.72, h + 92, 36)

        self.ship = self.once(ship, x - w / 2 - 200, y - h * 0.62 - 40, w + 400, h * 1.24 + 90)

    def behind(self, p, s, t):
        a = self.area
        p.fillRect(a, self.night)
        p.setPen(Qt.NoPen)
        for x, y, k, fast in self.stars:
            x = a.left() + (x - t * fast) % a.width()
            p.fillRect(R(x, y, k * (1 + fast / 160), k * 0.8), tint(CREAM, 70 + fast * 0.4))
        lay(p, self.planet)

    def hover(self, s):
        return -1300 * (1 - back(s / 0.7, 0.9)) + 12 * math.sin(s * 1.3), 18 * math.sin(s * 2.1)

    def stand(self, p, s):
        x, foot, *_ = self.ART
        dx, dy = self.hover(s)
        w, h = self.art[1:]
        for k in (-1, 1):  # its fire
            f = 50 + 26 * math.sin(s * 40 + k)
            shape(
                p,
                ORANGE,
                (x + dx + k * w * 0.2 - 40, foot + dy + 40),
                (x + dx + k * w * 0.2 + 40, foot + dy + 40),
                (x + dx + k * w * 0.2, foot + dy + 60 + f),
            )
        lay(p, self.ship, dx, dy)
        n = min((s - 1.0 - i * 0.42 - 0.38 for i in range(12) if s > 1.0 + i * 0.42 + 0.38), default=9)
        put(p, self.art, x + dx + (6 * math.sin(n * 80) if n < 0.12 else 0), foot + dy)
        # how much is left of it
        full = 1 - 0.8 * part((s - 1.3) / 4.4)
        top = foot + dy - h - 104
        box(p, INK, x + dx - 262, top, 524, 34, 10)
        box(p, RED, x + dx - 256, top + 6, 512 * full, 22, 6)

    def front(self, p, s, t):
        y = 800 + 70 * math.sin(s * 1.9)
        x = 1420 + 900 * (1 - ease(s / 0.6)) + 16 * math.sin(s * 3.1)
        dx, dy = self.hover(s)
        goal = self.ART[0] + dx + self.art[1] / 2
        for i in range(12):
            k = (s - 1.0 - i * 0.42) / 0.38
            from_y = 800 + 70 * math.sin((1.0 + i * 0.42) * 1.9)
            if 0 < k < 1:
                bx = 1300 + (goal - 1300) * k
                box(p, YELLOW, bx - 34, from_y - 9, 68, 18, 9)
                box(p, CREAM, bx - 20, from_y - 4, 40, 8, 4)
            elif 1 <= k < 1.7:
                e = (k - 1) / 0.7
                dot(p, tint(YELLOW, 255 * (1 - e)), goal, from_y, 20 + 70 * e)
                dot(p, tint(CREAM, 255 * (1 - e)), goal, from_y, 12 + 34 * e)
        f = 60 + 24 * math.sin(s * 50)
        shape(p, ORANGE, (x + 108, y - 24), (x + 108, y + 24), (x + 120 + f, y))
        shape(p, self.c.pop, (x - 20, y + 10), (x + 100, y + 96), (x + 120, y + 20))
        shape(p, self.c.pop, (x + 10, y - 20), (x + 104, y - 84), (x + 116, y - 10))
        p.save()
        p.setClipRect(R(x - 80, y - 180, 170, 180))
        pip(p, x + 6, y + 40, 128, t, looks=(0.9, 0.1), mouth="open", colour=look.SAVER, face=-1)
        p.restore()
        box(p, INK, x - 134, y - 4, 262, 62, 30)
        box(p, CREAM, x - 130, y - 10, 254, 56, 28)
        box(p, RED, x - 40, y + 14, 150, 14, 7)


class Pieces(Scene):
    """puzzles: the cover has to be put together"""

    ART, SIGN, TIME, GROUND = (560, 880, 840, 660), (1410, 110, 620, 200), (1410, 520), "#0E8A7D"

    def make(self):
        a, c = self.area, self.c
        shapes = (
            ((0, 0), (1, 0), (2, 0), (1, 1)),
            ((0, 0), (0, 1), (1, 1), (1, 2)),
            ((0, 0), (1, 0), (2, 0), (3, 0)),
            ((0, 0), (0, 1), (0, 2), (1, 2)),
            ((0, 0), (1, 0), (0, 1), (1, 1)),
        )

        def ground(p):
            p.fillRect(a, C(c.ground))
            r = random.Random(4)
            for i in range(26):
                x, y, k = (
                    r.uniform(a.left() - 100, a.right()),
                    r.uniform(a.top() - 100, a.bottom()),
                    r.choice((54, 70, 90)),
                )
                for u, v in r.choice(shapes):
                    box(p, mix(c.ground, c.deep, 0.2 + 0.18 * (i % 2)), x + u * k, y + v * k, k - 5, k - 5, 8)

        self.ground = self.once(ground)
        pix, w, h = self.art
        self.cols, self.rows = (4, 3) if w >= h else (3, 4)
        r = random.Random(9)
        order = [(i, j) for j in range(self.rows)[::-1] for i in range(self.cols)]
        self.pieces = [
            (i, j, 0.25 + n * 0.17, r.choice((-90, 90, 180)), r.uniform(-260, 260)) for n, (i, j) in enumerate(order)
        ]
        # the last one is brought by somebody
        i, j, _, _, _ = self.pieces.pop()
        self.last = i, j
        self.done = 0.25 + len(order) * 0.17 + 0.75

    def behind(self, p, s, t):
        lay(p, self.ground)

    def piece(self, p, i, j, x, y, turn=0.0, k=1.0):
        """(x, y): its middle"""
        pix, w, h = self.art
        a, b = w / self.cols, h / self.rows
        p.save()
        p.translate(x, y)
        p.rotate(turn)
        p.scale(k, k)
        kx, ky = pix.width() / w, pix.height() / h
        p.drawPixmap(R(-a / 2, -b / 2, a, b), pix, R(i * a * kx, j * b * ky, a * kx, b * ky))
        p.restore()

    def spot(self, i, j):
        _, w, h = self.art
        x, foot = self.ART[:2]
        return x - w / 2 + (i + 0.5) * w / self.cols, foot - h + (j + 0.5) * h / self.rows

    def stand(self, p, s):
        _, w, h = self.art
        x, foot = self.ART[:2]
        k = back(s / 0.35, 1.2)
        box(p, INK, x - (w / 2 + 26) * k, foot - h / 2 - (h / 2 + 26) * k, (w + 52) * k, (h + 52) * k, 26)
        if k > 0.98:
            for i in range(self.cols):
                for j in range(self.rows):
                    a, b = self.spot(i, j)
                    dot(p, mix(INK, self.c.ground, 0.5), a, b, 12)
        for i, j, at, turn, far in self.pieces:
            q = (s - at) / 0.32
            if q <= 0:
                continue
            e = ease(q)
            a, b = self.spot(i, j)
            self.piece(
                p,
                i,
                j,
                a + far * (1 - e),
                b - 1100 * (1 - e) ** 2,
                turn * (1 - e),
                1 + 0.12 * math.exp(-max(0, q - 1) * 3) * (q >= 1),
            )
        if s >= self.done:
            n = s - self.done
            self.piece(p, *self.last, *self.spot(*self.last), 0, 1 + 0.25 * math.exp(-n * 9))
            if n < 0.5:
                p.setPen(QtGui.QPen(tint(CREAM, 255 * (1 - n / 0.5)), 14))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(R(x - w / 2, foot - h, w, h).adjusted(-60 * n, -60 * n, 60 * n, 60 * n), 26, 26)
                p.setPen(Qt.NoPen)

    def front(self, p, s, t):
        gx, gy = self.spot(*self.last)
        _, w, h = self.art
        if s < self.done:  # he brings the last piece
            k = part((s - 0.7) / (self.done - 1.25))
            j = part((s - self.done + 0.55) / 0.55)
            x = 2100 - (2100 - 1180) * k
            y = 1020
            q = ease(j)
            pip(
                p, x, y, 170, t, legs=s * 5 if k < 1 else 0, looks=(0.6, -0.8), mouth="open", colour=look.SAVER, face=-1
            )
            a, b = x, y - 190 - h / self.rows / 2 * 0.8
            self.piece(
                p,
                *self.last,
                a + (gx - a) * q,
                b + (gy - b) * q - 160 * math.sin(q * math.pi),
                14 * math.sin(s * 9) * (1 - q),
                0.8 + 0.2 * q,
            )
        else:
            j = jump((s - self.done) % 0.75, 0.55, 90)
            pip(p, 1180, 1020 - j[1], 170, t, j[2], (0.5, -0.8), "open", look.SAVER, face=-1)


class Stage(Scene):
    """music and party: all lights on"""

    ART, SIGN, TIME, GROUND = (560, 850, 760, 600), (1400, 110, 620, 200), (1400, 520), "#7A1FA8"

    def make(self):
        a, c = self.area, self.c
        self.dark = mix(c.deep, INK, 0.5)
        self.bits = Bits(60, 960, 500, 21, 1000, (500, 1300), (c.pop, YELLOW, PINK, CREAM, look.SAVER))
        r = random.Random(3)
        self.beats = [(r.uniform(0.7, 1.6), r.uniform(0, 6)) for _ in range(28)]
        # beside the cover; next to a wide one it would stand behind the time, so that goes to the edge
        half = self.art[1] / 2 + 160
        right = self.ART[0] + half
        self.boxes = self.ART[0] - half, right if right < 890 else a.right() - 16

        def floor(p):
            p.fillRect(R(a.left(), 860, a.width(), a.bottom() - 860), mix(c.ground, INK, 0.25))
            p.fillRect(R(a.left(), 860, a.width(), 16), C(c.pop))
            n = 14
            for i in range(-6, n + 7):
                x = 960 + (i - n / 2) * 150
                far = 960 + (i - n / 2) * 260
                shape(
                    p,
                    mix(c.ground, INK, 0.38),
                    (x - 3, 876),
                    (x + 3, 876),
                    (far + 6, a.bottom()),
                    (far - 6, a.bottom()),
                )
            for x in self.boxes:
                box(p, INK, x - 116, 470, 232, 400, 22)
                box(p, "#2E2750", x - 100, 486, 200, 368, 14)

        self.floor = self.once(floor, a.left(), 460, a.width(), a.bottom() - 460)

    def behind(self, p, s, t):
        a, c = self.area, self.c
        p.fillRect(a, self.dark)
        for i in range(5):  # the beams
            x = a.left() + a.width() * (i + 0.5) / 5
            m = math.sin(t * 1.1 + i * 1.7)
            colour = tint((c.pop, PINK, c.light, YELLOW, look.SAVER)[i], 46 + 26 * math.sin(t * 5 + i))
            flat(
                p, ((x - 24, a.top()), (x + 24, a.top()), (x + 380 * m + 190, 880), (x + 380 * m - 190, 880)), colour, a
            )
        n = len(self.beats)
        step = a.width() / n
        for i, (k, at) in enumerate(self.beats):  # the music, as bars
            high = 60 + 230 * abs(math.sin(t * 3.4 * k + at)) * (0.4 + 0.6 * math.sin(math.pi * (i + 0.5) / n))
            box(
                p, mix(c.ground, c.light, 0.15 if i % 2 else 0.35), a.left() + i * step + 5, 862 - high, step - 10, high
            )
        lay(p, self.floor)
        beat = abs(math.sin(t * 2.6 * math.pi))
        for x in self.boxes:
            for y, r in ((570, 48), (738, 80)):
                dot(p, INK, x, y, r + 8)
                dot(p, mix(c.pop, INK, 0.25), x, y, r * (0.84 + 0.16 * beat))
                dot(p, INK, x, y, r * 0.42)
        # the ball
        x, y = 1010, max(a.top(), 0) + 130
        box(p, INK, x - 3, a.top(), 6, y - a.top())
        dot(p, mix(CREAM, c.ground, 0.3), x, y, 84)
        for i in range(-3, 4):
            for j in range(-3, 4):
                u, v = i * 24 + 6, j * 24
                if u * u + v * v < 76 * 76:
                    box(
                        p,
                        mix(CREAM, c.pop, abs(math.sin(t * 3 + i * 2.1 + j * 1.3))),
                        x + u - 10,
                        y + v - 10,
                        19,
                        19,
                        3,
                    )

    def stand(self, p, s):
        k = part(s / 0.45)
        beat = 0.02 * abs(math.sin(s * 2.6 * math.pi))
        put(p, self.art, self.ART[0], self.ART[1] - 1200 * (1 - bounce(k)), 1 + beat)

    def front(self, p, s, t):
        beat = t * 2.6
        for i, (x, size, colour, extra) in enumerate(
            (
                (1190, 130, PINK, ""),
                (1400, 190, look.SAVER, "shades"),
                (1620, 140, self.c.pop if self.c.pop != CREAM else YELLOW, ""),
            )
        ):
            late = 0.35 + 0.15 * i
            if s < late:
                continue
            up = 46 * abs(math.sin((beat + i * 0.5) * math.pi))
            come = 700 * (1 - back((s - late) / 0.4, 1.2))
            pip(
                p,
                x + 14 * math.sin(beat * math.pi + i),
                1030 - up + come,
                size,
                t + i,
                1 - 0.1 * math.cos((beat + i * 0.5) * 2 * math.pi),
                (-0.3, -0.5),
                "open",
                colour,
                extra=extra,
                face=1 if int(beat / 2 + i) % 2 else -1,
            )
        self.bits.draw(p, s - 0.4)


SCENES = {
    "racing": Road,
    "fighting": Ring,
    "role": Land,
    "quest": Land,
    "sports": Field,
    "platform": Steps,
    "shooter": Space,
    "puzzle": Pieces,
    "music": Stage,
    "party": Stage,
}


class Boss(Page):
    """the most played one: a large 1 comes down, and behind it is the world of the game"""

    long, HIT, OPENS = 8.4, 0.32, 1.7

    @staticmethod
    def fits(y):
        return bool(y.games) and y.games[0].seconds > 0

    def make(self):
        self.g = self.y.games[0]
        self.scene = SCENES.get(self.g.family, Rays)(self)
        self.c = self.scene.c
        self.ground = self.c.ground
        self.one = word("1", 1000)
        # it says so when another one can have been played for longer
        rest = max((g.seconds + g.more for g in self.y.games[1:]), default=0)
        rest = max(rest, self.y.more - sum(g.more for g in self.y.games))
        self.words = "NUMBER ONE", "AS FAR AS WE KNOW" if rest > self.g.seconds else "NUMBER ONE"

    def draw(self, p, t):
        out = smooth((t - self.OPENS) / 0.5)
        if out > 0:
            p.save()
            self.scene.draw(p, max(0.0, t - self.OPENS - 0.3), t)
            p.restore()
        if out < 1:
            p.save()
            p.translate(0, -self.area.height() * 1.04 * out)
            self.slam(p, t)
            p.restore()

    def slam(self, p, t):
        a, c = self.area, self.c
        p.setClipRect(a)
        p.fillRect(a, C(c.ground))
        rays(p, a, mix(c.ground, c.deep, 0.5), t, 960, 560)
        dx, dy = shake(t - self.HIT, 40, 0.6)
        p.translate(dx, dy)
        k = 1 + 1.6 * (1 - part(t / self.HIT) ** 2)
        if t > self.HIT:  # a band with words runs through behind it
            for text, y, ground, ink, way in zip(self.words, (70, 850), (INK, c.pop), (CREAM, INK), (340, -340)):
                p.fillRect(R(a.left() - 60, y, a.width() + 120, 160), C(ground))
                band(p, a.adjusted(-60, 0, 60, 0), text, ink, y + 142, t + 9, way)
        p.save()
        p.translate(960, 560)
        p.scale(k, k)
        say(p, self.one, 0, self.one.cap / 2, c.pop, shade=c.deep, align=0.5)
        p.restore()
        p.setClipping(False)
        p.fillRect(R(a.left() - 60, a.bottom() - 4, a.width() + 120, 30), C(INK))
