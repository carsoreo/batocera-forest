"""The drawings of the controllers, one for each kind in forest/families.py: our own, plain lines without any maker's sign. The first is measured in a
photo of an 8BitDo Ultimate 2C; the others change what stands elsewhere on theirs. Loaded by card.py once Qt is there.

The origin is where the home button of the first one is, and S turns these units into pixels of the sheet. A control is named by its place, as in
mapping.json. LEADS says where the line to its label goes: to which column, and over which points; the last one is on the label's row."""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainterPath, QPen, QPolygonF, QTransform

from forest import look
from forest.look import BG, CREAM, DIM, PANEL

S, PAD_X, PAD_Y = 0.625, 960, 248
QUIET = "#4B4E4B"  # outline and letter of a button the system does not use
BIG, SMALL = 32, 26  # px of the letters: on the four buttons, on the shoulders


def pen(color, width):
    p = QPen(QColor(color), width)
    p.setCapStyle(Qt.RoundCap)
    p.setJoinStyle(Qt.RoundJoin)
    return p


def mirror(path):
    return QTransform().scale(-1, 1).map(path)


def ink(on):
    return CREAM if on else QUIET


def paint(q, on):
    q.setPen(pen(look.GREEN if on else QUIET, 2.5 / S))
    q.setBrush(QColor(look.GREEN if on else PANEL))


def half(*points):
    """an outline from its right half: the start, then curves (6 numbers) and lines (2), and the same mirrored"""
    p = QPainterPath(QPointF(*points[0]))
    for x in points[1:]:
        (p.cubicTo if len(x) == 6 else p.lineTo)(*x)
    p.closeSubpath()
    return p.united(mirror(p)).simplified()


def dpad_path():
    a, b = 41, 121
    p = QPainterPath()
    p.setFillRule(Qt.WindingFill)
    p.addRoundedRect(QRectF(-a, -b, 2 * a, 2 * b), 14, 14)
    p.addRoundedRect(QRectF(-b, -a, 2 * b, 2 * a), 14, 14)
    return p.simplified()


def bumper_path():
    p = QPainterPath(QPointF(248, 72))
    p.cubicTo(248, 40, 260, 23, 290, 21)
    p.cubicTo(400, 15, 482, 46, 527, 90)
    p.cubicTo(541, 104, 545, 130, 541, 158)
    p.cubicTo(480, 112, 380, 78, 250, 72)
    p.closeSubpath()
    return p


def trigger_path():
    """Reaches a little under the bumper, which is drawn over it."""
    p = QPainterPath(QPointF(288, 40))
    p.cubicTo(284, -10, 288, -50, 322, -52)
    p.cubicTo(420, -56, 500, -16, 512, 90)
    p.closeSubpath()
    return p


class Shape:
    """8BitDo"""

    LETTERS = True
    MARKED = "home", "select", "start"  # small buttons with a sign on them that says which one it is
    STICK_R, INNER, RING = 105, 82, 58
    FACE_R, SMALL_R, HOME_R = 47, 33, 44
    STICKS = {"lstick": (-402, 320), "rstick": (193, 549)}
    DPAD = (-190, 550, 1)
    FACE = {"north": (398, 220), "west": (300, 320), "east": (496, 320), "south": (398, 420)}
    FACE_ORDER = ("north", "west", "east", "south")
    SELECT, START, HOME = (-182, 200), (182, 200), (0, 200)
    TOP = SMALL_R  # from the middle of these two to where their lines begin
    LEADS = {
        # Lines run flat from the control to the column.
        "l2": ("left", (-490, 20)),
        "l1": ("left", (-541, 120)),
        "lstick": ("left", (-402 - STICK_R, 320)),
        "dpad": ("left", (-190 - 121, 550)),
        # Right column: seven rows 100 units apart, the pitch of the face buttons.
        "r2": ("right", (490, 20)),
        "r1": ("right", (541, 120)),
        "north": ("right", (398 + FACE_R, 220)),
        "east": ("right", (496 + FACE_R, 320)),
        "south": ("right", (398 + FACE_R, 420)),
        # this one sits behind the one on the right: its line drops between the lowest and the stick, then runs under
        # it.
        "west": ("right", (323, 320 + 41), (323, 520)),
        "rstick": ("right", (193 + 77, 620)),
    }

    def body(self):
        """Right half from the photo, then its mirror image."""
        return half(
            (0, 72),
            (250, 72),
            (380, 78, 480, 112, 541, 158),
            (625, 215, 660, 480, 661, 735),
            (661, 890, 610, 975, 520, 1012),
            (505, 1018, 494, 1013, 485, 1000),
            (420, 915, 385, 800, 325, 750),
            (305, 733, 280, 728, 250, 728),
            (0, 728),
        )

    def shoulders(self):
        """(place, its path, where its letters stand), the lower ones last: they lie over the others"""
        return [
            (side + n, path if way > 0 else mirror(path), (way * 376, cy))
            for n, path, cy in (("2", trigger_path(), -15), ("1", bumper_path(), 53))
            for side, way in (("l", -1), ("r", 1))
        ]

    def outline(self):
        """all of it, for a test: no label may lie on it"""
        out = self.body()
        for _, path, _ in self.shoulders():
            out = out.united(path)
        return QTransform().translate(PAD_X, PAD_Y).scale(S, S).map(out)

    def draw(self, q, used, its, dim=False):
        """gives the letters, which are written at the size of the sheet: (text, x, y, px, is it used)"""
        letters = []
        for place, path, (x, y) in self.shoulders():
            on = place in used
            q.setPen(pen(BG, 9 / S))  # a dark gap between the trigger and the bumper
            q.drawPath(path)
            paint(q, on)
            q.drawPath(path)
            letters.append((its.printed.get(place, ""), x, y, SMALL, on))
        q.setPen(pen(QUIET if dim else DIM, 2.5 / S))
        q.setBrush(QColor(PANEL))
        q.drawPath(self.body())
        for place, press in (("lstick", "l3"), ("rstick", "r3")):
            self.stick(q, place, bool(used.intersection((place, press))))
        self.dpad(q, "dpad" in used)
        for place in self.FACE_ORDER:
            letters += self.face(q, place, place in used, its)
        self.middle(q, used)
        self.home(q, "home" in used)
        self.rest(q)
        return letters if self.LETTERS else []

    def stick(self, q, place, on):
        c = QPointF(*self.STICKS[place])
        q.setBrush(QColor(BG))
        q.setPen(pen(DIM if on else QUIET, 2 / S))
        q.drawEllipse(c, self.STICK_R, self.STICK_R)
        paint(q, on)
        q.drawEllipse(c, self.INNER, self.INNER)
        q.setBrush(Qt.NoBrush)
        q.setPen(pen(ink(on), 2 / S))
        q.drawEllipse(c, self.RING, self.RING)

    def dpad(self, q, on):
        x, y, size = self.DPAD
        q.save()
        q.translate(x, y)
        q.scale(size, size)
        paint(q, on)
        q.drawPath(dpad_path())
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(ink(on)))
        for _ in range(4):
            q.drawPolygon(QPolygonF([QPointF(0, -96), QPointF(17, -70), QPointF(-17, -70)]))
            q.rotate(90)
        q.restore()

    def face(self, q, place, on, its):
        x, y = self.FACE[place]
        paint(q, on)
        q.drawEllipse(QPointF(x, y), self.FACE_R, self.FACE_R)
        return [(its.printed[place], x, y, BIG, on)]

    def middle(self, q, used):
        """minus and plus"""
        for place, (x, y) in (("select", self.SELECT), ("start", self.START)):
            on = place in used
            paint(q, on)
            q.drawEllipse(QPointF(x, y), self.SMALL_R, self.SMALL_R)
            self.mark(q, place, x, y, ink(on), look.GREEN if on else PANEL)

    def mark(self, q, place, x, y, line, ground):
        """what stands on one of the two"""
        q.setPen(pen(line, 3 / S))
        q.drawLine(QPointF(x - 13, y), QPointF(x + 13, y))
        if place == "start":
            q.drawLine(QPointF(x, y - 13), QPointF(x, y + 13))

    def key(self, q, place, r):
        """one of MARKED by itself, a ring of r px round the middle, for a line of text"""
        its = self.HOME_R if place == "home" else self.SMALL_R
        q.setPen(pen(CREAM, 2))
        q.setBrush(QColor(PANEL))
        q.drawEllipse(QPointF(0, 0), r, r)
        q.save()
        q.scale(r / its, r / its)
        self.sign(q, 0, 0) if place == "home" else self.mark(q, place, 0, 0, CREAM, PANEL)
        q.restore()

    def home(self, q, on):
        """Always lit: every hotkey starts with it."""
        x, y = self.HOME
        q.setPen(pen(CREAM, 3 / S))
        q.setBrush(QColor(look.GREEN if on else PANEL))
        q.drawEllipse(QPointF(x, y), self.HOME_R, self.HOME_R)
        self.sign(q, x, y)

    def sign(self, q, x, y):
        """a heart of pixels"""
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(CREAM))
        d, heart = 9, QPainterPath()
        heart.setFillRule(Qt.WindingFill)
        for row, cols in enumerate(((-2, -1, 1, 2), (-2, -1, 0, 1, 2), (-1, 0, 1), (0,))):
            for col in cols:
                heart.addRect(QRectF(x + (col - 0.5) * d, y + 1 + (row - 2) * d, d, d))
        q.drawPath(heart.simplified())

    def rest(self, q):
        """Two small buttons and the light that no system uses."""
        q.setPen(pen(QUIET, 2 / S))
        q.setBrush(QColor(PANEL))
        for x in (-95, 95):
            q.drawEllipse(QPointF(x, 306), self.SMALL_R, self.SMALL_R)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(QUIET))
        q.drawEllipse(QPointF(0, 306), 8, 8)


class Plain(Shape):
    """one that nobody knows: places, no letters"""

    LETTERS, MARKED = False, ()

    def middle(self, q, used):
        for place, (x, y) in (("select", self.SELECT), ("start", self.START)):
            paint(q, place in used)
            q.drawEllipse(QPointF(x, y), self.SMALL_R, self.SMALL_R)

    def sign(self, q, x, y):
        q.setBrush(Qt.NoBrush)
        q.setPen(pen(CREAM, 3 / S))
        q.drawEllipse(QPointF(x, y), self.HOME_R * 0.42, self.HOME_R * 0.42)

    def rest(self, q):
        pass


class Xbox(Plain):
    LETTERS, MARKED = True, ("select", "start")  # what we draw on its home button is on none of them
    HOME, HOME_R = (0, 170), 50
    SELECT, START, SMALL_R = (-112, 285), (112, 285), 31
    TOP = 31

    def middle(self, q, used):
        Shape.middle(self, q, used)

    def mark(self, q, place, x, y, line, ground):
        if place == "select":  # two pages, one behind the other
            q.setPen(pen(line, 2.4 / S))
            q.setBrush(QColor(ground))
            q.drawRect(QRectF(x - 14, y - 13, 18, 16))
            q.drawRect(QRectF(x - 5, y - 4, 18, 16))
        else:
            q.setPen(pen(line, 2.6 / S))
            for dy in (-10, 0, 10):
                q.drawLine(QPointF(x - 13, y + dy), QPointF(x + 13, y + dy))

    def rest(self, q):
        # shares pictures
        q.setPen(pen(QUIET, 2 / S))
        q.setBrush(QColor(PANEL))
        q.drawRoundedRect(QRectF(-24, 344, 48, 26), 13, 13)


class Nintendo(Plain):
    LETTERS, MARKED = True, Shape.MARKED
    HOME, HOME_R = (95, 306), 33

    def middle(self, q, used):
        Shape.middle(self, q, used)

    def sign(self, q, x, y):
        """a house"""
        p = QPainterPath(QPointF(x, y - 17))
        for dx, dy in ((18, 0), (11, 0), (11, 14), (-11, 14), (-11, 0), (-18, 0)):
            p.lineTo(x + dx, y + dy)
        p.closeSubpath()
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(CREAM))
        q.drawPath(p)

    def rest(self, q):
        # takes pictures
        q.setPen(pen(QUIET, 2 / S))
        q.setBrush(QColor(PANEL))
        q.drawRoundedRect(QRectF(-95 - 27, 306 - 27, 54, 54), 10, 10)
        q.drawEllipse(QPointF(-95, 306), 14, 14)


class PlayStation(Plain):
    LETTERS = True
    STICKS = {"lstick": (-193, 549), "rstick": (193, 549)}
    DPAD = (-398, 320, 1)
    HOME, HOME_R = (0, 455), 34
    SELECT, START, TOP = (-222, 172), (222, 172), 30
    CROSS = 48  # px: this sign is smaller than the other three
    LEADS = {**Shape.LEADS, "dpad": ("left", (-398 - 121, 320)), "lstick": ("left", (-193 - 77, 620))}

    def middle(self, q, used):
        # to stroke with a finger
        q.setPen(pen(QUIET, 2 / S))
        q.setBrush(QColor(PANEL))
        q.drawRoundedRect(QRectF(-172, 108, 344, 210), 22, 22)
        for place, (x, y) in (("select", self.SELECT), ("start", self.START)):
            paint(q, place in used)
            q.drawRoundedRect(QRectF(x - 14, y - 30, 28, 60), 14, 14)

    def face(self, q, place, on, its):
        return [
            (text, x, y, self.CROSS if place == "south" else px, on)
            for text, x, y, px, on in super().face(q, place, on, its)
        ]

    def rest(self, q):
        pass


class GameCube(Plain):
    """two sticks of different size, a large A with the others round it, and Z on the right shoulder alone"""

    LETTERS = True
    STICKS = {"lstick": (-398, 300), "rstick": (190, 560)}
    SMALLER = (92, 62, 40)
    DPAD = (-190, 560, 0.78)
    # A, B, X, Y
    FACE = {"east": (398, 312), "south": (283, 412), "north": (516, 288), "west": (372, 188)}
    FACE_ORDER = ("west", "north", "east", "south")
    HOME = SELECT = None
    START, SMALL_R, TOP = (0, 300), 28, 28
    LEADS = {
        "l1": ("left", (-500, 20)),
        "lstick": ("left", (-398 - 105, 300)),
        "dpad": ("left", (-190 - 95, 560)),
        "r1": ("right", (478, -5)),
        "select": ("right", (554, 90)),
        "west": ("right", (372 + 62, 180)),
        "north": ("right", (516 + 33, 270)),
        "east": ("right", (398 + 52, 312 + 52), (398 + 52, 380)),
        "south": ("right", (283, 412 + 44), (283, 475)),
        "rstick": ("right", (190 + 60, 607)),
    }

    def body(self):
        return half(
            (0, 82),
            (120, 82),
            (170, 60, 300, 66, 410, 92),
            (560, 128, 640, 260, 650, 430),
            (662, 640, 640, 900, 560, 985),
            (520, 1020, 470, 1000, 450, 940),
            (430, 860, 410, 760, 340, 690),
            (300, 655, 190, 690, 110, 690),
            (0, 690),
        )

    def shoulders(self):
        def big():
            p = QPainterPath(QPointF(268, 90))
            p.cubicTo(262, 0, 280, -58, 330, -58)
            p.cubicTo(430, -60, 520, 0, 545, 180)
            p.closeSubpath()
            return p

        z = QPainterPath(QPointF(256, 90))
        z.cubicTo(254, 48, 270, 26, 300, 24)
        z.cubicTo(430, 20, 545, 60, 592, 190)
        z.cubicTo(500, 130, 400, 100, 256, 90)
        z.closeSubpath()
        return [("l1", mirror(big()), (-392, 24)), ("r1", big(), (384, -18)), ("select", z, (412, 58))]

    def stick(self, q, place, on):
        was = self.STICK_R, self.INNER, self.RING
        if place == "rstick":
            self.STICK_R, self.INNER, self.RING = self.SMALLER
        super().stick(q, place, on)
        self.STICK_R, self.INNER, self.RING = was

    def face(self, q, place, on, its):
        x, y = self.FACE[place]
        paint(q, on)
        if place in ("east", "south"):
            r = 74 if place == "east" else 44
            q.drawEllipse(QPointF(x, y), r, r)
        else:  # beans that lie round A
            q.save()
            q.translate(x, y)
            q.rotate(78 if place == "north" else -12)
            q.drawRoundedRect(QRectF(-62, -32, 124, 64), 32, 32)
            q.restore()
        return [(its.printed[place], x, y, 40 if place == "east" else 28, on)]

    def middle(self, q, used):
        paint(q, "start" in used)
        q.drawEllipse(QPointF(*self.START), self.SMALL_R, self.SMALL_R)

    def home(self, q, on):
        pass


class N64(Plain):
    """three handles, one stick, and six buttons; Z is behind the handle in the middle"""

    LETTERS = True
    STICKS = {"lstick": (0, 470)}
    STICK_R, INNER, RING = 92, 60, 40
    DPAD = (-400, 330, 0.9)
    # B, A, and the four C
    FACE = {
        "east": (236, 330),
        "south": (318, 424),
        "north": (466, 210),
        "west": (398, 282),
        "r2": (534, 282),
        "l2": (466, 354),
    }
    FACE_ORDER = ("north", "west", "r2", "l2", "east", "south")
    WAY = {"north": 0, "r2": 90, "l2": 180, "west": 270}
    HOME = SELECT = None
    START, SMALL_R, TOP = (0, 250), 34, 34
    LEADS = {
        "l1": ("left", (-520, 88)),
        "dpad": ("left", (-400 - 109, 330)),
        "lstick": ("left", (-92, 470)),
        "select": ("left", (-226, 700)),
        "r1": ("right", (520, 88)),
        "north": ("right", (466 + 32, 194)),
        "r2": ("right", (534 + 32, 282)),
        "l2": ("right", (466 + 18, 354 + 26), (466 + 18, 392)),
        "west": ("right", (398, 282 + 32), (398, 490)),
        "south": ("right", (318, 424 + 44), (318, 580)),
        "east": ("right", (236, 330 + 44), (236, 670)),
    }

    def body(self):
        return half(
            (0, 120),
            (170, 120),
            (260, 118, 330, 100, 430, 104),
            (580, 112, 655, 230, 655, 350),
            (655, 560, 640, 830, 560, 890),
            (510, 925, 455, 900, 440, 830),
            (425, 760, 400, 660, 330, 610),
            (270, 575, 170, 580, 128, 620),
            (108, 760, 104, 900, 70, 960),
            (40, 1000, 20, 1004, 0, 1004),
        )

    def shoulders(self):
        p = QPainterPath(QPointF(250, 122))
        p.cubicTo(250, 70, 280, 46, 330, 44)
        p.cubicTo(440, 42, 520, 80, 560, 150)
        p.closeSubpath()
        z = QPainterPath()
        z.addRoundedRect(QRectF(-222, 650, 160, 100), 26, 26)
        return [("l1", mirror(p), (-376, 76)), ("r1", p, (376, 76)), ("select", z, (-168, 700))]

    def stick(self, q, place, on):
        if place in self.STICKS:
            super().stick(q, place, on)

    def face(self, q, place, on, its):
        x, y = self.FACE[place]
        way = self.WAY.get(place)
        r = 44 if way is None else 32
        paint(q, on)
        q.drawEllipse(QPointF(x, y), r, r)
        if way is None:
            return [(its.printed[place], x, y, 30, on)]
        q.save()
        q.translate(x, y)
        q.rotate(way)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(ink(on)))
        q.drawPolygon(QPolygonF([QPointF(0, -15), QPointF(14, 9), QPointF(-14, 9)]))
        q.restore()
        return []

    def middle(self, q, used):
        paint(q, "start" in used)
        q.drawEllipse(QPointF(*self.START), self.SMALL_R, self.SMALL_R)

    def home(self, q, on):
        pass


ALL = {
    "8bitdo": Shape(),
    "xbox": Xbox(),
    "playstation": PlayStation(),
    "nintendo": Nintendo(),
    "gamecube": GameCube(),
    "n64": N64(),
    "plain": Plain(),
}
