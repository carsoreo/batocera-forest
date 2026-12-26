"""The word on the page while a game starts, in five styles, and what they are made of. Each is one word at one place:

  word = make("hop", "STARTING", w, h);  word.draw(painter, t, light);  word.area

t: seconds since the page came; light: how far the game has loaded, 0 to 1; area: nothing is ever drawn outside of it, so that is all that has to be
painted anew. The page paints what is behind the word. What does not change is drawn once, as a picture: the box has a game to load meanwhile."""

import math
import random

from PyQt5 import QtCore, QtGui

from . import look, motion, qt

Qt, Point, Rect, Colour, Path = QtCore.Qt, QtCore.QPointF, QtCore.QRectF, QtGui.QColor, QtGui.QPainterPath


def mix(a, b, x, alpha=255):
    """from colour a to colour b, x: 0 to 1"""
    a, b, x = look.rgb(a), look.rgb(b), motion.part(x)
    return Colour(*(int(m + (n - m) * x) for m, n in zip(a, b)), int(alpha))


def clear(colour, alpha):
    """a colour, see-through"""
    return Colour(*look.rgb(colour, int(alpha)))


def beyond(x, s=1.7):
    """0..1 -> 0..1, a little too far and back again"""
    x = motion.part(x) - 1
    return 1 + (s + 1) * x**3 + s * x**2


def outline(path, width, cap=Qt.FlatCap):
    """the line around a shape, as a shape"""
    pen = QtGui.QPainterPathStroker()
    pen.setWidth(width)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen.createStroke(path)


def picture(box, draw):
    """(image, its corner): what draw(painter) paints around the point 0, 0. box: the room that this takes"""
    box = box.toAlignedRect()
    image = QtGui.QImage(box.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QtGui.QPainter(image)
    p.setRenderHint(p.Antialiasing)
    p.setPen(Qt.NoPen)
    p.translate(-box.x(), -box.y())
    draw(p)
    p.end()
    return image, box.topLeft()


def put(p, made, x, y):
    """a picture with its point 0, 0 at x, y, on whole pixels: that is what makes it cheap"""
    image, corner = made
    p.drawImage(round(x) + corner.x(), round(y) + corner.y(), image)


def filled(path, colour, room=2):
    """the picture of a shape in one colour"""

    def draw(p):
        p.setBrush(Colour(colour))
        p.drawPath(path)

    return picture(path.boundingRect().adjusted(-room, -room, room, room), draw)


class Letters:
    """What all styles share: the word in bold letters, at its place. All sizes are px on a screen of 1080 lines"""

    # the font; between two letters; the line around each that makes it bolder than the font is
    SIZE, GAP, HEAVY = 74, 9, 3.4
    # how far it draws above and below the line of the word, and beside it
    UP, DOWN, ASIDE = 80, 20, 20

    def __init__(self, word, w, h, line=None, size=1.0):
        """line: where the letters stand; size: 1 is that of the page of a Steam game"""
        self.word, self.middle, self.line = word, w / 2, h * 0.9 if line is None else line
        self.u = u = h / 1080 * size
        self.font = qt.font(round(self.SIZE * u), bold=True, hinting=False)
        m = QtGui.QFontMetricsF(self.font)
        self.cap = m.capHeight()
        self.wide = m.horizontalAdvance(word) + self.GAP * u * (len(word) - 1)
        left = self.middle - self.wide / 2
        self.letters = []  # (shape, middle, width) of each; the shape stands on 0, 0
        for i, letter in enumerate(word):
            wide = m.horizontalAdvance(letter)
            path = Path()
            path.addText(Point(-wide / 2, 0), self.font, letter)
            path = path.united(outline(path, self.HEAVY * u)).simplified()
            self.letters.append((path, left + m.horizontalAdvance(word[:i]) + self.GAP * u * i + wide / 2, wide))
        # blocks have a least size
        self.prepare()
        u = self.u
        across = self.wide / 2 + self.ASIDE * u
        self.area = Rect(
            self.middle - across, self.line - self.UP * u, 2 * across, (self.UP + self.DOWN) * u
        ).toAlignedRect()

    def prepare(self):
        """what is drawn once"""

    def draw(self, p, t, light=0.0):
        p.save()
        p.setRenderHint(p.Antialiasing)
        p.setPen(Qt.NoPen)
        self.seen = p.opacity()
        self.paint(p, t, light)
        p.restore()

    def fade(self, p, x):
        """what comes now is seen so much, 0 to 1, of what the page allows"""
        p.setOpacity(self.seen * motion.part(x))

    def paint(self, p, t, light):
        raise NotImplementedError


class Plain(Letters):
    """the word, and nothing moves"""

    SIZE = 60

    def paint(self, p, t, light):
        p.setBrush(Colour(look.CREAM))
        for path, x, _ in self.letters:
            p.drawPath(path.translated(x, self.line))


def tube_light(t, i, n):
    """how bright the i-th of n letters is, 0 to 1: they come on one after the other with a flicker, as a neon sign
    does; then a shimmer goes through them"""
    since = t - 0.5 - i * 0.11
    if since < 0:
        return 0.0
    if since < 0.16:
        return (0.75, 0.15, 0.55, 0.3)[int(since / 0.04)]
    wave = max(0.0, 1 - abs((t - 1.6) % 2.4 / 2.4 * (n + 8) - 4 - i) / 2.6)
    settled = min(1.0, 0.3 + (since - 0.16) / 0.3)
    return settled * (0.62 + 0.38 * wave * wave * (3 - 2 * wave))


class Neon(Letters):
    """a sign that is switched on"""

    SIZE, HEAVY = 54, 2.4

    def paint(self, p, t, light):
        for i, (path, x, _) in enumerate(self.letters):
            p.setBrush(clear(look.CREAM, 255 * tube_light(t, i, len(self.word))))
            p.drawPath(path.translated(x, self.line))


class Hop(Letters):
    """the letters drop in and bounce; then a jump goes through the word again and again"""

    UP = 260
    DROP, FALL = 170, 0.26  # from how high, and how long that takes
    BOUNCES = (0.24, 30), (0.16, 9)  # how long, how high
    REST, EVERY, CROUCH, JUMP, HIGH = 2.3, 2.5, 0.1, 0.36, 46

    def pose(self, i, t):
        """(up, tall, lit) of a letter: how high it is, how tall it is drawn, how green; None before it comes"""
        s = t - 0.45 - i * 0.075
        if s < 0:
            return None
        if s < self.FALL:
            return self.DROP * (1 - (s / self.FALL) ** 2), 1.12, 1
        s -= self.FALL
        for long, high in self.BOUNCES:
            if s < long:
                x = s / long
                return high * 4 * x * (1 - x), 1 - 0.26 * math.exp(-s * 26), 1 - x * 0.5
            s -= long
        k = t - self.REST - i * 0.07
        if k < 0:
            return 0, 1 - 0.1 * math.exp(-s * 20), max(0, 0.5 - s * 2)
        k %= self.EVERY
        if k < self.CROUCH:
            return 0, 1 - 0.2 * math.sin(k / self.CROUCH * math.pi / 2), k / self.CROUCH * 0.4
        k -= self.CROUCH
        if k < self.JUMP:
            x = k / self.JUMP
            return self.HIGH * 4 * x * (1 - x), 0.8 + 0.34 * min(1, x * 5) - 0.1 * x, 1
        k -= self.JUMP
        return 0, 1 - 0.24 * math.exp(-k * 13) * math.cos(k * 24), max(0, 1 - k * 2.6)

    def paint(self, p, t, light):
        u = self.u
        for i, (path, x, wide) in enumerate(self.letters):
            pose = self.pose(i, t)
            if not pose:
                continue
            up, tall, lit = pose
            near = max(0, 1 - up / 70)
            # its shadow
            p.setBrush(Colour(0, 0, 0, int(120 * near)))
            p.drawEllipse(Point(x, self.line + 9 * u), wide * 0.5 * (1.25 - 0.35 * near), 4 * u)
            p.save()
            p.translate(x, self.line - up * u)
            p.scale(1 / math.sqrt(tall), tall)
            p.setBrush(mix(look.CREAM, look.LIGHT, lit))
            p.drawPath(path)
            p.restore()


class Boxes(Letters):
    """each letter in a box of its own"""

    SIZE, UP, DOWN, ASIDE = 66, 84, 28, 4
    WIDE, HIGH, STEP, ROUND = 70, 100, 78, 12
    INSIDE, EDGE = "#0C0F0D", "#3A3F3C"

    def prepare(self):
        u = self.u
        self.box = round(self.WIDE * u), round(self.HIGH * u)
        self.step = round(self.STEP * u)
        self.wide = self.step * len(self.word)
        self.left, self.top = (
            round(self.middle - self.wide / 2 + (self.step - self.box[0]) / 2),
            round(self.line - self.HIGH * 0.78 * u),
        )
        # where a letter stands that is in the middle of its box
        self.foot = self.top + (self.box[1] + self.cap) / 2

    def frame(self, colour, inside=None):
        """the picture of a box"""

        def draw(p):
            p.setPen(QtGui.QPen(Colour(colour), 2.5 * self.u))
            p.setBrush(inside or Qt.NoBrush)
            p.drawRoundedRect(Rect(0, 0, *self.box), self.ROUND * self.u, self.ROUND * self.u)

        return picture(Rect(0, 0, *self.box).adjusted(-3, -3, 3, 3), draw)

    def clipped(self, p):
        """only inside of the box now, without the corners"""
        path = Path()
        path.addRoundedRect(
            Rect(0, 0, *self.box).adjusted(2, 2, -2, -2), (self.ROUND - 2) * self.u, (self.ROUND - 2) * self.u
        )
        p.setClipPath(path)

    def place(self, i):
        return self.left + self.step * i


class Reels(Boxes):
    """a slot machine: every letter spins past buttons and other letters until it stands. Then two of them now and then
    have another go"""

    START, FIRST, AGAIN, SPIN = 0.5, 3.1, 1.15, 0.85
    PAIRS = (2, 6), (0, 4), (5, 7), (1, 3)

    def prepare(self):
        super().prepare()
        r = random.Random(5)
        self.dark, self.lit = self.frame(self.EDGE, clear(self.INSIDE, 225)), self.frame(look.LIGHT)
        self.shade = picture(Rect(0, 0, *self.box), self.shadow)
        self.cream, self.green = ([filled(path, c) for path, _, _ in self.letters] for c in (look.CREAM, look.LIGHT))
        others = [filled(shape, mix("#8E938F", look.RING, 0.5)) for shape in self.shapes()]
        self.rolls = [[r.choice(others) for _ in range(40)] for _ in self.word]

    def shapes(self):
        """the buttons of a controller, and its letters; the point 0, 0 is their middle"""
        u, found = self.u, []
        for points in (
            (((0, -20), (20, 15), (-20, 15), (0, -20)),),
            (((-16, -16), (16, 16)), ((16, -16), (-16, 16))),
            (((0, -19), (0, 19)), ((-19, 0), (19, 0))),
            (((-16, -16), (16, -16), (16, 16), (-16, 16), (-16, -16)),),
        ):
            path = Path()
            for line in points:
                path.addPolygon(QtGui.QPolygonF([Point(x * u, y * u) for x, y in line]))
            found.append(outline(path, 7 * u, Qt.RoundCap))
        ring = Path()
        ring.addEllipse(Point(0, 0), 18 * u, 18 * u)
        found.append(outline(ring, 7 * u))
        for letter in "ABXY":
            path = Path()
            path.addText(
                Point(-QtGui.QFontMetricsF(self.font).horizontalAdvance(letter) / 2, self.cap / 2), self.font, letter
            )
            found.append(path)
        return found

    def shadow(self, p):
        """a reel is round: it is darker above and below"""
        self.clipped(p)
        g = QtGui.QLinearGradient(0, 0, 0, self.box[1])
        for at, dark in ((0, 215), (0.24, 0), (0.86, 0), (1, 190)):
            g.setColorAt(at, clear(self.INSIDE, dark))
        p.fillRect(Rect(0, 0, *self.box), g)

    def turn(self, i, t):
        """(how many places the reel is from its letter, seconds since it stands or -1)"""
        s, long, far = t - self.START, 0.75 + i * 0.17, 9 + i * 2
        if s < long:
            return far * (1 - beyond(s / long, 1.1)) if s > 0 else far, -1
        if t > self.FIRST:
            n, k = divmod(t - self.FIRST, self.AGAIN)
            if i in self.PAIRS[int(n) % len(self.PAIRS)]:
                return (5 * (1 - beyond(k / self.SPIN, 1.3)), -1) if k < self.SPIN else (0, k - self.SPIN)
        return 0, s - long

    def paint(self, p, t, light):
        wide, high = self.box
        self.fade(p, motion.ease((t - 0.4) / 0.3))
        seen = p.opacity()
        for i in range(len(self.word)):
            x = self.place(i)
            off, still = self.turn(i, t)
            lit = math.exp(-still * 3.5) if still >= 0 else 0
            put(p, self.dark, x, self.top)
            p.setClipRect(QtCore.QRect(x + 2, self.top + 2, wide - 4, high - 4))
            for n in range(math.floor(off) - 1, math.floor(off) + 3):
                y = (off - n) * high * 0.92
                if abs(y) > high:
                    continue
                if n:
                    put(p, self.rolls[i][n % 40], x + wide / 2, self.top + high / 2 + y)
                else:
                    put(p, self.cream[i], x + wide / 2, self.foot + y)
                    if lit > 0.01:
                        p.setOpacity(seen * lit)
                        put(p, self.green[i], x + wide / 2, self.foot + y)
                        p.setOpacity(seen)
            put(p, self.shade, x, self.top)
            p.setClipping(False)
            if lit > 0.01:
                p.setOpacity(seen * lit)
                put(p, self.lit, x, self.top)
                p.setOpacity(seen)


BLOCKS = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "C": "01111 10000 10000 10000 10000 10000 01111",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "G": "01111 10000 10000 10111 10001 10001 01111",
    "I": "111 010 010 010 010 010 111",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "N": "10001 11001 11001 10101 10011 10011 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
}


class Blocks(Letters):
    """the word in blocks, as in an old game"""

    CELL, ROWS = 11, 7
    SHADES = 12  # so many steps from one colour to another

    def prepare(self):
        # blocks: (column, row)
        self.cell = max(3, round(self.CELL * self.u))
        self.u = max(self.u, self.cell / self.CELL)
        self.blocks, self.made, x = [], {}, 0
        for letter in self.word:
            rows = BLOCKS[letter].split()
            self.blocks += [(x + c, y) for y, row in enumerate(rows) for c, on in enumerate(row) if on == "1"]
            x += len(rows[0]) + 1
        self.columns = x - 1
        self.wide = self.columns * self.cell
        self.left, self.top = round(self.middle - self.wide / 2), round(self.line - 6.6 * self.cell)

    def block(self, p, x, y, colours, step, size=1.0):
        """one at column x and row y. colours: (from, to); step: how far, 0 to 1; size: 1 is its cell"""
        side = round((self.cell - max(1, self.cell // 11)) * size)
        step = round(motion.part(step) * self.SHADES)
        if side < 1:
            return
        if (colours, step, side) not in self.made:

            def draw(p):
                p.setBrush(mix(*colours, step / self.SHADES))
                p.drawRoundedRect(Rect(0, 0, side, side), 2 * self.u, 2 * self.u)

            self.made[colours, step, side] = picture(Rect(0, 0, side, side), draw)[0]
        p.drawImage(
            self.left + round((x + 0.5) * self.cell - side / 2),
            self.top + round((y + 0.5) * self.cell - side / 2),
            self.made[colours, step, side],
        )


class Snake(Blocks):
    """the blocks fall into place, and then a snake eats its way through; what it ate pops up again"""

    UP, DOWN, ASIDE = 246, 20, 230
    # its length; blocks a second; when it comes; from how many rows above the blocks fall
    LONG, SPEED, FIRST, FALL = 11, 42, 2.2, 14

    def prepare(self):
        super().prepare()
        r = random.Random(3)
        self.late = {(x, y): x * 0.017 + (self.ROWS - 1 - y) * 0.035 + r.random() * 0.12 for x, y in self.blocks}
        # up and down through the word, three columns further each time
        self.way, column, down = [], -4, True
        while column < self.columns + 6 + self.LONG:
            self.way += [(column, y) for y in (range(self.ROWS) if down else reversed(range(self.ROWS)))]
            end = self.ROWS - 1 if down else 0
            self.way += [(column + 1, end), (column + 2, end)]
            column += 3
            down = not down
        first = {}
        for n, cell in enumerate(self.way):
            first.setdefault(cell, n)
        # when each block goes
        self.eaten = {
            (x, y): min((first[c, y] for c in (x - 1, x, x + 1) if (c, y) in first), default=len(self.way))
            for x, y in self.blocks
        }
        self.round = len(self.way) / self.SPEED + 1.2

    def paint(self, p, t, light):
        since = t - self.FIRST
        head = since % self.round * self.SPEED if since > 0 else -1
        word, body = (look.CREAM, look.LIGHT), (look.SAVER, look.RING)
        for x, y in self.blocks:
            d = t - 0.45 - self.late[x, y]
            if d < 0:
                continue
            high = -self.FALL * (1 - motion.part(d / 0.3) ** 2) - (
                1.1 * math.sin(motion.part((d - 0.3) / 0.2) * math.pi) if d > 0.3 else 0
            )
            size, lit = 1.0, 1 - d
            gone = head - self.eaten[x, y]
            if head >= 0 and gone >= 0:
                back = (gone - self.LONG) / self.SPEED - 0.12
                size, lit = beyond(back / 0.3, 3) if back > 0 else 0, 1 - back * 1.6
            if size > 0:
                self.block(p, x, y + high, word, lit, size)
        for n in range(self.LONG):
            at = int(head) - n
            if head >= 0 and 0 <= at < len(self.way):
                self.block(p, *self.way[at], body, n / self.LONG, 1.3 if n == 0 else 1.12 - n * 0.03)


class Fill(Letters):
    """empty letters that fill up as the game loads"""

    SIZE, GAP, HEAVY = 88, 10, 3
    UP, DOWN, ASIDE = 80, 38, 24
    RISE = 26  # the letters come from so far below

    def prepare(self):
        u = self.u
        self.sheet = Rect(
            self.middle - self.wide / 2 - 20 * u, self.line - self.cap - 8 * u, self.wide + 40 * u, self.cap + 20 * u
        ).toAlignedRect()
        self.inside = self.whole(lambda p: p.setBrush(Qt.white))
        self.edge = self.whole(lambda p: p.setPen(QtGui.QPen(Colour(look.CREAM), 3 * u)))
        self.room = self.whole(lambda p: p.setBrush(Colour(10, 13, 11, 150)))
        self.water = QtGui.QImage(self.sheet.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
        self.drops = [(i, k) for i in range(len(self.word)) for k in range(4)]

    def whole(self, how):
        """a picture of all the letters"""

        def draw(p):
            how(p)
            for path, x, _ in self.letters:
                p.drawPath(path.translated(x, self.line))

        return picture(Rect(self.sheet), draw)[0]

    def paint(self, p, t, light):
        self.pour(t, light)
        u, sheet = self.u, self.sheet
        if t > 0.45 + 0.05 * len(self.word) + 0.3:
            parts = [(1.0, 0, sheet.width())]
        else:
            parts = [
                (
                    motion.ease((t - 0.45 - i * 0.05) / 0.3),
                    x - (wide + self.GAP * u) / 2 - sheet.x(),
                    wide + self.GAP * u,
                )
                for i, (_, x, wide) in enumerate(self.letters)
            ]  # one after the other
        for on, left, wide in parts:
            if on <= 0:
                continue
            self.fade(p, on)
            part = QtCore.QRect(round(left), 0, round(left + wide) - round(left), sheet.height())
            for image in (self.room, self.water, self.edge):
                p.drawImage(
                    sheet.x() + part.x(),
                    sheet.y() + round(self.RISE * u * (1 - on)),
                    image,
                    part.x(),
                    0,
                    part.width(),
                    part.height(),
                )

    def pour(self, t, light):
        """what is in the letters, up to where the light is, with waves and bubbles"""
        u, sheet = self.u, self.sheet
        level, foot = self.line - (self.cap + 3 * u) * light + u, self.line + 12 * u
        left, right = sheet.x(), sheet.x() + sheet.width()
        waves = [
            (
                a,
                level
                + (5 * math.sin(a / u * 0.031 + t * 5.2) + 3.2 * math.sin(a / u * 0.058 - t * 7.4))
                * u
                * min(1, light * 8),
            )
            for a in range(left, right + round(14 * u), round(14 * u))
        ]
        top = QtGui.QPolygonF([Point(*xy) for xy in waves])
        whole = QtGui.QPolygonF([*top, Point(right, foot), Point(left, foot)])
        self.water.fill(0)
        q = QtGui.QPainter(self.water)
        q.setRenderHint(q.Antialiasing)
        q.translate(-left, -sheet.y())
        q.setPen(Qt.NoPen)
        g = QtGui.QLinearGradient(0, level - 6 * u, 0, foot)
        g.setColorAt(0, Colour(look.RING))
        g.setColorAt(1, Colour(look.GREEN))
        q.setBrush(g)
        q.drawPolygon(whole)
        for i, k in self.drops:
            _, x, wide = self.letters[i]
            a = (t * (0.45 + 0.13 * k) + k * 0.37 + i * 0.21) % 1
            y = foot - a * (foot - level)
            size = (2.2 + k % 3) * u
            if y > level + 6 * u:
                q.setBrush(clear(look.FLASH, 170 * (1 - a * 0.5)))
                q.drawEllipse(
                    Point(x + wide * (0.32 * math.sin(k * 2.4 + i) + 0.05 * math.sin(t * 4 + k)), y), size, size
                )
        q.setPen(QtGui.QPen(Colour(look.FLASH), 4 * u))
        q.setBrush(Qt.NoBrush)
        q.drawPolyline(top)
        q.resetTransform()
        q.setCompositionMode(q.CompositionMode_DestinationIn)
        q.drawImage(0, 0, self.inside)
        q.end()


STYLES = {"neon": Neon, "hop": Hop, "reels": Reels, "snake": Snake, "fill": Fill}


def make(style, word, w, h, line=None, size=1.0):
    """the word in this style; any other name: as it is, without motion"""
    from . import letters_season

    return {**STYLES, **letters_season.IN}.get(style, Plain)(word.upper(), w, h, line, size)
