"""What the pages of the year are made of: letters that hop, numbers that count, tiles with a game on them, Pip who runs through all of it, and the
ways from one page to the next. Qt has to be loaded first. All in px of a stage of 1920 x 1080."""

import colorsys
import math
import random
from typing import NamedTuple

from PyQt5 import QtCore, QtGui

from forest import logo, look, motion, qt

P, R, C, Qt = QtCore.QPointF, QtCore.QRectF, QtGui.QColor, QtCore.Qt
W, H = 1920, 1080
MOST = 40e6  # points of a picture: a small file can hold one that takes gigabytes
part, ease = motion.part, motion.ease


# ---- how things move


def back(x, s=1.7):
    x = part(x) - 1
    return 1 + (s + 1) * x**3 + s * x**2


def bounce(x):
    """0 to 1 as a thing that falls: down, and up again twice, less each time"""
    x = part(x)
    if x < 0.5:
        return (x / 0.5) ** 2
    for start, long, high in ((0.5, 0.3, 0.2), (0.8, 0.2, 0.05)):
        if x < start + long:
            k = (x - start) / long
            return 1 - high * 4 * k * (1 - k)
    return 1.0


def smooth(x):
    x = part(x)
    return x * x * (3 - 2 * x)


def shake(t, far=26, long=0.45):
    """(x, y) of the whole page, t seconds after something heavy came down"""
    return (
        (0, 0)
        if not 0 <= t < long
        else (far * 0.4 * math.sin(t * 71) * (1 - t / long) ** 2, far * math.cos(t * 58) * (1 - t / long) ** 2)
    )


def mix(a, b, x, alpha=255):
    a, b = (look.rgb(c.name() if isinstance(c, C) else c) for c in (a, b))
    x = part(x)
    return C(*(int(m + (n - m) * x) for m, n in zip(a, b)), int(alpha))


def tint(colour, alpha):
    return C(*look.rgb(colour.name() if isinstance(colour, C) else colour, int(alpha)))


# ---- letters

_shapes, _words = {}, {}


def shape(letter, px):
    """(its path around x = 0, how wide) of a heavy letter"""
    if (letter, px) not in _shapes:
        font = qt.font(px, bold=True, hinting=False)
        m = QtGui.QFontMetricsF(font)
        wide = m.horizontalAdvance(letter)
        path = QtGui.QPainterPath()
        path.addText(P(-wide / 2, 0), font, letter)
        pen = QtGui.QPainterPathStroker()
        pen.setWidth(px * 0.045)
        pen.setJoinStyle(Qt.RoundJoin)
        _shapes[letter, px] = path.united(pen.createStroke(path)).simplified(), wide
    return _shapes[letter, px]


class Word:
    """letters that can move one by one"""

    def __init__(self, text, px, room=None, even=False):
        """room: it gets smaller until it fits. even: all digits are equally wide, for a number that counts"""
        self.text = text
        wide = self._lay(px, even)
        if room and wide > room:
            wide = self._lay(max(12, int(px * room / wide)), even)
        self.wide = wide
        self.cap = shape("H", self.px)[0].boundingRect().height()

    def _lay(self, px, even):
        self.px, self.gap = px, px * 0.035
        self.spots, x = [], 0
        digit = shape("0", px)[1] if even else 0
        for letter in self.text:
            path, wide = shape(letter, px)
            wide = digit if letter.isdigit() and digit else wide
            self.spots.append((path, x + wide / 2, wide))
            x += wide + self.gap
        return x - self.gap if self.text else 0


def word(text, px, room=None, even=False):
    key = text, px, room, even
    if key not in _words:
        if len(_words) > 400:
            _words.clear()
        _words[key] = Word(*key)
    return _words[key]


def hop(s, high=1.0):
    """(up, how tall) of a letter, s seconds after its turn came: it drops in, is squashed and jumps up a little. None:
    not there yet"""
    if s < 0:
        return None
    if s < 0.24:
        return high * (1 - (s / 0.24) ** 2), 1.14
    s -= 0.24
    up = 0
    for long, far in ((0.22, 0.2), (0.15, 0.06)):
        if s < long:
            k = s / long
            up = high * far * 4 * k * (1 - k)
            break
        s -= long
    return up, 1 - 0.3 * math.exp(-s * 24) if up else 1.0


def say(p, w, x, y, colour, t=9.0, each=0.045, shade=None, how="hop", wave=0.0, align=0.0):
    """draw a Word on the line y. align: 0 it begins at x, .5 its middle is there, 1 it ends there. shade: the colour of
    a hard shadow. wave: how high (px) a jump that goes through the word again and again is"""
    x -= w.wide * align
    p.setPen(Qt.NoPen)
    deep = max(3, w.px * 0.055)
    for layer in ((shade, deep), (colour, 0)) if shade else ((colour, 0),):
        p.setBrush(C(layer[0]) if isinstance(layer[0], str) else layer[0])
        for i, (path, at, wide) in enumerate(w.spots):
            s = t - i * each
            up, tall = 0, 1.0
            if how == "hop":
                pose = hop(s, w.px * 2.2)
                if pose is None:
                    continue
                up, tall = pose
            elif how == "pop":
                if s <= 0:
                    continue
                tall = back(s / 0.28, 2.6)
            if wave and s > 1.2:
                k = (s - 1.2) % 2.6
                up += wave * 4 * (k / 0.4) * (1 - k / 0.4) if k < 0.4 else 0
            if up > H:
                continue
            if tall == 1.0:
                p.translate(x + at, y - up + layer[1])
                p.drawPath(path)
                p.translate(-x - at, -y + up - layer[1])
                continue
            p.save()
            p.translate(x + at, y - up + layer[1])
            a = tall if how == "pop" else 1 / math.sqrt(tall)
            if how == "pop":
                p.translate(0, -w.cap / 2)
                p.scale(a, tall)
                p.translate(0, w.cap / 2)
            else:
                p.scale(a, tall)
            p.drawPath(path)
            p.restore()


# with the setting "text" on "large" more. Only for what is small: the large letters are that already
GROW = 1.0


class Drawn(float):
    """a size that has grown already"""


def grown(px):
    return px if isinstance(px, Drawn) else Drawn(px * GROW if px <= 66 else px)


def small(p, text, x, y, px, colour, align=0.0, room=None, bold=True):
    """a plain line of text; one that is too long ends in dots"""
    f = qt.font(round(grown(px)), bold=bold, hinting=False)
    m = QtGui.QFontMetricsF(f)
    text = qt.short(m, text, room) if room else text
    p.setFont(f)
    p.setPen(C(colour) if isinstance(colour, str) else colour)
    p.drawText(P(x - m.horizontalAdvance(text) * align, y), text)
    return m.horizontalAdvance(text)


def wide_of(text, px):
    return QtGui.QFontMetricsF(qt.font(round(grown(px)), bold=True, hinting=False)).horizontalAdvance(text)


def lines(text, px, room, most=2):
    """a name in as few lines as it needs, `most` of them, about equally long, and how large it can be: (lines, px as
    they are drawn)"""
    words = text.split() or [""]
    while True:
        for n in range(1, most + 1):
            tries = [
                [" ".join(words[a:b]) for a, b in zip((0, *cut), (*cut, len(words)))] for cut in _cuts(len(words), n)
            ]
            if tries:
                wide, rows = min(
                    ((max(wide_of(r, px) for r in rows) * 1.05, rows) for rows in tries), key=lambda x: x[0]
                )
            if wide <= room:
                return rows, grown(px)
        if px <= 26:
            return rows, grown(px)
        px = max(26, int(px * max(0.8, room / wide)))


def _cuts(many, parts):
    if parts == 1:
        return [()]
    if parts == 2:
        return [(i,) for i in range(1, many)]
    return [(i, j) for i in range(1, many) for j in range(i + 1, many)][:200]


# ---- numbers

LAND = 1.5  # seconds until a number stands


def count(t, value, long=LAND):
    """what a number shows after t seconds: fast at first, and the last steps one by one"""
    if t <= 0:
        return 0
    return value if t >= long else int(value * (1 - (1 - t / long) ** 3.2))


def knock(t, at=LAND):
    """how much larger a number is when it has come to stand"""
    k = t - at
    return 1 + 0.14 * math.exp(-k * 9) * math.cos(k * 20) if 0 <= k < 0.6 else 1.0


def scaled(p, k, x, y):
    """larger around a point"""
    p.translate(x, y)
    p.scale(k, k)
    p.translate(-x, -y)


# ---- pictures


def picture(path, wide, high, fill=False):
    """a game's artwork as large as fits, or filling all of wide x high; None without one"""
    if not path:
        return None
    reader = QtGui.QImageReader(path)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > MOST:
        return None
    to = size.scaled(int(wide), int(high), Qt.KeepAspectRatioByExpanding if fill else Qt.KeepAspectRatio)
    if size.width() > 3 * to.width():
        reader.setScaledSize(to * 2)
    im = reader.read()
    if im.isNull():
        return None
    im = im.scaled(to, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return im.copy((im.width() - int(wide)) // 2, (im.height() - int(high)) // 2, int(wide), int(high)) if fill else im


class Dress(NamedTuple):
    """the colours of a page that is about one game"""

    ground: str  # cream letters can be read on it
    deep: str
    light: str
    pop: str  # what has to be seen on the ground


def bright(colour):
    """how light a colour is to the eye, 0 to 1"""
    r, g, b = (c / 255 for c in look.rgb(colour)[:3])
    r, g, b = (c / 12.92 if c <= 0.04 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    a, b = sorted((bright(a), bright(b)))
    return (b + 0.05) / (a + 0.05)


def _hex(h, s, v):
    return "#%02X%02X%02X" % tuple(round(255 * c) for c in colorsys.hsv_to_rgb(h % 1, s, v))


def hues(path):
    """[(hue, how strong a colour it is, how much of the picture)], the most of it first; without grey, black and white"""
    im = picture(path, 48, 48)
    if im is None:
        return []
    im = im.convertToFormat(QtGui.QImage.Format_ARGB32)
    rooms = [[0.0, 0.0, 0.0, 0.0] for _ in range(24)]
    for y in range(im.height()):
        for x in range(im.width()):
            c = im.pixelColor(x, y)
            if c.alpha() < 128 or c.saturationF() < 0.3 or c.valueF() < 0.25:
                continue
            much = c.saturationF() * c.valueF()
            r = rooms[int(c.hueF() * 24) % 24]
            r[0] += math.cos(c.hueF() * 2 * math.pi) * much
            r[1] += math.sin(c.hueF() * 2 * math.pi) * much
            r[2] += c.saturationF() * much
            r[3] += much
    whole = im.width() * im.height()
    found = [
        ((math.atan2(r[1], r[0]) / (2 * math.pi)) % 1, r[2] / r[3], r[3] / whole) for r in rooms if r[3] > 0.01 * whole
    ]
    return sorted(found, key=lambda h: -h[2])


def dress(game, ground, pop="#FFC91F"):
    """colours out of the game's own cover, or its logo; those that are given where there are none"""
    found = hues(game.image) or hues(game.logo)
    if found:
        # yellow that is dark enough for cream letters is mud: then the next colour, or a warm brown
        yellow = lambda h: 0.1 < h < 0.2
        found.sort(key=lambda f: yellow(f[0]) and any(not yellow(o[0]) and o[2] > 0.2 * f[2] for o in found))
        h, s, _ = found[0]
        h = 0.06 if yellow(h) else h
        s, v = min(0.92, max(0.78, s)), 0.82
        while contrast(_hex(h, s, v), look.CREAM) < 4.6 and v > 0.2:
            v -= 0.02
        ground = _hex(h, s, v)
        others = [
            _hex(a, 0.86, 1.0) for a, b, much in found[1:] if min(abs(a - h), 1 - abs(a - h)) > 0.14 and much > 0.02
        ]
        pop = next((c for c in others if contrast(c, ground) >= 3), pop)
    if contrast(pop, ground) < 3:
        pop = "#FFC91F" if contrast("#FFC91F", ground) >= 3 else look.CREAM
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in look.rgb(ground)[:3]))
    return Dress(ground, _hex(h, min(1, s * 1.08), v * 0.55), _hex(h, s * 0.62, min(1, v * 1.5)), pop)


POPS = "#FFC91F", "#FF4F8B", "#3FA9FF", "#FF8A2B", "#8C6BFF"  # what has no picture gets one of these


def cover(game, wide, high, scale, colour, fill=False, edge=10):
    """a game as a tile with a thick edge, ready made: its artwork, or its name on a colour. scale: px of the screen for
    one of the stage"""
    art = picture(game.image, (wide - 2 * edge) * scale, (high - 2 * edge) * scale, fill)
    w, h = (art.width() / scale + 2 * edge, art.height() / scale + 2 * edge) if art else (wide, high)
    out = QtGui.QPixmap(math.ceil(w * scale), math.ceil(h * scale))
    out.fill(Qt.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHints(p.Antialiasing | p.SmoothPixmapTransform)
    p.scale(scale, scale)
    p.setPen(Qt.NoPen)
    p.setBrush(C(colour))
    p.drawRoundedRect(R(0, 0, w, h), edge * 1.6, edge * 1.6)
    if art:
        p.drawImage(R(edge, edge, w - 2 * edge, h - 2 * edge), art)
    else:
        p.setBrush(mix(colour, "#101020", 0.35))
        p.drawRoundedRect(R(edge, edge, w - 2 * edge, h - 2 * edge), edge, edge)
        rows, px = lines(game.name, int(h * 0.16), w - 5 * edge, 3)
        step = px * 1.12
        for i, row in enumerate(rows):
            small(
                p, row, w / 2, h / 2 + (i - (len(rows) - 1) / 2) * step + px * 0.36, px, look.CREAM, 0.5, w - 4 * edge
            )
    p.end()
    return out, w, h


def is_dark(im):
    """is there nothing bright in this logo that would be seen on a dark ground? What counts is its brightest fifth"""
    im = im.scaled(48, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QtGui.QImage.Format_ARGB32)
    seen = sorted(bright(c.name()) for x in range(48) for y in range(24) if (c := im.pixelColor(x, y)).alpha() > 128)
    return bool(seen) and seen[int(len(seen) * 0.8)] < 0.225


def plate(game, wide, high, scale, ink="#17132B"):
    """a game's logo on a plate on which it can be read, a dark one if that will do, or its name; (picture, width,
    height)"""
    sign = logo.load(game.logo, wide * scale, high * scale) if game.logo else None
    pad = 26
    if sign:
        w, h = sign.width() / scale, sign.height() / scale
        ink = look.CREAM if is_dark(sign) else ink
    else:
        rows, px = lines(game.name, int(min(high * 0.52, 84)), wide, 2)
        w, h = max(wide_of(r, px) for r in rows) + 8, len(rows) * px * 1.12
    w, h = min(w, wide) + 2 * pad, h + 2 * pad
    out = QtGui.QPixmap(math.ceil(w * scale), math.ceil(h * scale))
    out.fill(Qt.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHints(p.Antialiasing | p.SmoothPixmapTransform)
    p.scale(scale, scale)
    p.setPen(Qt.NoPen)
    p.setBrush(C(ink))
    p.drawRoundedRect(R(0, 0, w, h), 24, 24)
    if sign:
        p.drawImage(R(pad, pad, w - 2 * pad, h - 2 * pad), sign)
    else:
        for i, row in enumerate(rows):
            small(p, row, w / 2, pad + px * 1.12 * (i + 0.5) + px * 0.36, px, look.CREAM, 0.5, wide)
    p.end()
    return out, w, h


def put(p, thing, x, y, squash=1.0, turn=0.0):
    """a ready-made picture with its foot in the middle at (x, y)"""
    pix, w, h = thing
    if squash == 1.0 and not turn:
        p.drawPixmap(R(x - w / 2, y - h, w, h), pix, R(pix.rect()))
        return
    p.save()
    p.translate(x, y)
    if turn:
        p.rotate(turn)
    p.scale(1 / math.sqrt(squash), squash)
    p.drawPixmap(R(-w / 2, -h, w, h), pix, R(pix.rect()))
    p.restore()


# ---- backgrounds


def once(area, scale, draw, seen=None):
    """what does not move, as a picture: draw(p) paints it on the stage. seen: only this part of it"""
    seen = seen or area
    out = QtGui.QPixmap(math.ceil(seen.width() * scale), math.ceil(seen.height() * scale))
    out.fill(Qt.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHints(p.Antialiasing | p.TextAntialiasing | p.SmoothPixmapTransform)
    p.scale(scale, scale)
    p.translate(-seen.left(), -seen.top())
    p.setPen(Qt.NoPen)
    draw(p)
    p.end()
    return out, seen


def lay(p, thing, dx=0.0, dy=0.0):
    """a picture of once() where it belongs, or moved"""
    pix, seen = thing
    p.drawPixmap(seen.translated(dx, dy), pix, R(pix.rect()))


def flat(p, points, colour, area):
    """a large area with straight edges. Qt takes ten times as long to fill one with soft edges: so it is filled hard,
    and only its edge is drawn soft"""
    shape_ = QtGui.QPolygonF([P(*q) for q in points]).intersected(QtGui.QPolygonF(area))
    colour = colour if isinstance(colour, C) else C(colour)
    p.setRenderHint(p.Antialiasing, False)
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawPolygon(shape_)
    p.setRenderHint(p.Antialiasing, True)
    if colour.alpha() == 255:
        p.setPen(QtGui.QPen(colour, 1.6))
        [
            p.drawLine(P(*a), P(*b))
            for a, b in zip(points, (*points[1:], points[0]))
            if area.top() - 1 < max(a[1], b[1]) and min(a[1], b[1]) < area.bottom() + 1
        ]
    p.setPen(Qt.NoPen)


_tiles = {}


def stripes(p, area, ground, colour, t, wide=130, speed=40, lean=0.45):
    """broad slanting stripes that wander, over all of the area. They are drawn once, one stripe and one gap wide"""
    step, k = wide * 2, p.transform().m11()
    w, h = max(1, round(step * k)), math.ceil(area.height() * k)
    key = str(ground), C(colour).name(), w, h, lean
    if key not in _tiles:
        if len(_tiles) > 8:
            _tiles.clear()
        out = QtGui.QPixmap(w, h)
        out.fill(C(ground))
        q = QtGui.QPainter(out)
        q.setRenderHint(q.Antialiasing)
        q.setPen(Qt.NoPen)
        q.setBrush(C(colour))
        far = h * lean
        x = -far - w
        x -= x % w
        while x < 2 * w + far:
            q.drawPolygon(QtGui.QPolygonF([P(x, h), P(x + far, 0), P(x + far + w / 2, 0), P(x + w / 2, h)]))
            x += w
        q.end()
        _tiles[key] = out
    p.save()
    p.resetTransform()
    p.drawTiledPixmap(R(0, 0, area.width() * k, area.height() * k), _tiles[key], P(-(t * speed * k) % w, 0))
    p.restore()


def band(p, area, text, colour, y, t, speed):
    """a word again and again, all across the area, drawn once and then moved along"""
    k = p.transform().m11()
    w = word(text, 170)
    step = w.wide + 70
    key = text, C(colour).name(), round(k, 4)
    if key not in _tiles:
        out = QtGui.QPixmap(max(1, round(step * k)), math.ceil(200 * k))
        out.fill(Qt.transparent)
        q = QtGui.QPainter(out)
        q.setRenderHint(q.Antialiasing)
        q.scale(k, k)
        say(q, w, 0, 160, colour)
        q.end()
        _tiles[key] = out
    tile = _tiles[key]
    p.save()
    at = p.transform().map(P(area.left(), y - 160))
    p.resetTransform()
    p.drawTiledPixmap(
        R(round(at.x()), round(at.y()), area.width() * k, tile.height()),
        tile,
        P(round(t * speed * k) % tile.width(), 0),
    )
    p.restore()


def rays(p, area, colour, t, x, y, many=14, speed=0.12):
    far = area.width() + area.height()
    for i in range(many):
        a = 2 * math.pi * i / many + t * speed
        b = a + math.pi / many
        flat(
            p,
            ((x, y), (x + far * math.cos(a), y + far * math.sin(a)), (x + far * math.cos(b), y + far * math.sin(b))),
            colour,
            area,
        )


def star(size, points=5, inner=0.45):
    path = QtGui.QPainterPath()
    for i in range(points * 2):
        a = math.pi * i / points - math.pi / 2
        r = size * (inner if i % 2 else 1)
        q = P(r * math.cos(a), r * math.sin(a))
        path.lineTo(q) if i else path.moveTo(q)
    path.closeSubpath()
    return path


class Bits:
    """little squares, crosses and rings that fly up and fall down again"""

    def __init__(self, many, x, y, seed=1, wide=700, high=(900, 1500), colours=POPS):
        r = random.Random(seed)
        self.x, self.y = x, y
        self.all = [
            (
                r.uniform(-1, 1) * wide,
                r.uniform(*high),
                r.uniform(0, 0.25),
                r.choice(colours),
                r.uniform(9, 20),
                r.uniform(-300, 300),
                r.randrange(3),
            )
            for _ in range(many)
        ]

    def draw(self, p, t):
        for side, up, late, colour, size, turn, kind in self.all:
            s = t - late
            if not 0 < s < 2.6:
                continue
            y = self.y - up * s + 950 * s * s
            if y > H + 100:
                continue
            p.save()
            p.translate(self.x + side * s, y)
            p.rotate(turn * s)
            p.setPen(Qt.NoPen)
            p.setBrush(C(colour))
            if kind == 0:
                p.drawRect(R(-size, -size, 2 * size, 2 * size))
            elif kind == 1:
                p.drawRect(R(-size, -size / 3, 2 * size, 2 * size / 3))
                p.drawRect(R(-size / 3, -size, 2 * size / 3, 2 * size))
            else:
                p.drawEllipse(P(0, 0), size, size)
            p.restore()


def coin(p, x, y, size, turn, face="#FFC91F", edge="#D9860B"):
    """turn: 0 to 1, once around"""
    k = abs(math.cos(turn * 2 * math.pi))
    p.setPen(Qt.NoPen)
    p.setBrush(C(edge))
    p.drawEllipse(P(x, y), max(size * 0.16, size * k), size)
    p.setBrush(C(face))
    p.drawEllipse(P(x, y), max(size * 0.06, size * k * 0.8), size * 0.82)
    p.setBrush(C(edge))
    p.drawRect(R(x - size * 0.1 * k, y - size * 0.42, size * 0.2 * k, size * 0.84))


def ball(p, x, y, r, turn=0.0, ink="#17132B"):
    p.save()
    p.translate(x, y)
    p.rotate(turn)
    p.scale(r / 56, r / 56)
    p.setPen(Qt.NoPen)
    for colour, size in ((ink, 56), (look.CREAM, 50), (ink, 17)):
        p.setBrush(C(colour))
        p.drawEllipse(P(0, 0), size, size)
    for i in range(5):
        a = i * 2 * math.pi / 5
        p.drawEllipse(P(38 * math.cos(a), 38 * math.sin(a)), 11, 11)
    p.restore()


def sword(p, x, y, size, turn, hilt="#FFC91F"):
    """(x, y): where the hand is"""
    p.save()
    p.translate(x, y)
    p.rotate(turn)
    p.scale(size / 100, size / 100)
    p.setPen(Qt.NoPen)
    for colour, box in (
        (look.CREAM, R(-10, -170, 20, 150)),
        ("#BDBAB9", R(0, -170, 10, 150)),
        (hilt, R(-38, -26, 76, 16)),
        ("#8A4B2A", R(-8, -12, 16, 46)),
    ):
        p.setBrush(C(colour))
        p.drawRoundedRect(box, 6, 6)
    p.restore()


def glove(p, x, y, r, colour, ink="#17132B"):
    p.setPen(Qt.NoPen)
    for c, a, k in ((ink, 4, 1.12), (colour, 0, 1.0)):
        p.setBrush(C(c))
        p.drawEllipse(P(x - a, y + 1.5 * a), r * k, r * k)
    p.setBrush(C(look.CREAM))
    p.drawRoundedRect(R(x + r * 0.73, y - r * 0.42, r * 0.46, r * 0.85), r * 0.15, r * 0.15)


# ---- Pip


def pip(
    p,
    x,
    y,
    size,
    t=0.0,
    squash=1.0,
    looks=(0, 0),
    mouth="smile",
    colour=None,
    ink="#17132B",
    extra="",
    legs=0.0,
    face=1,
):
    """a square one with two eyes, who runs, eats and sleeps his way through the year. (x, y): where he stands. legs:
    how far he has run. face: -1 he looks to the left. mouth: smile, open, eat, flat, sleep"""
    colour = colour or look.RING
    s = size
    p.save()
    p.translate(x, y)
    p.scale(face / math.sqrt(squash), squash)
    p.setPen(Qt.NoPen)
    lift = abs(math.sin(legs * math.pi)) if legs else 0
    for side in (-1, 1):
        k = max(0, math.sin(legs * math.pi + (side > 0) * math.pi)) if legs else 0
        p.setBrush(C(ink))
        p.drawRoundedRect(
            R(side * s * 0.24 - s * 0.11, -s * 0.16 - k * s * 0.16, s * 0.24, s * 0.16), s * 0.05, s * 0.05
        )
    top = -s * 1.08 - lift * s * 0.05
    p.setBrush(mix(colour, ink, 0.35))
    p.drawRoundedRect(R(-s * 0.5, top + s * 0.06, s, s * 0.94), s * 0.2, s * 0.2)
    p.setBrush(C(colour))
    p.drawRoundedRect(R(-s * 0.5, top, s, s * 0.9), s * 0.2, s * 0.2)
    blink = (t % 3.1) > 2.98 or mouth == "sleep"
    ey = top + s * 0.36
    if extra == "shades":
        p.setBrush(C(ink))
        p.drawRoundedRect(R(-s * 0.3, ey - s * 0.13, s * 0.38, s * 0.24), s * 0.06, s * 0.06)
        p.drawRoundedRect(R(s * 0.14, ey - s * 0.13, s * 0.38, s * 0.24), s * 0.06, s * 0.06)
        p.drawRect(R(-s * 0.5, ey - s * 0.1, s, s * 0.06))
    else:
        for ex in (-s * 0.08, s * 0.28):
            if blink:
                p.setBrush(C(ink))
                p.drawRoundedRect(R(ex - s * 0.1, ey, s * 0.2, s * 0.045), s * 0.02, s * 0.02)
                continue
            p.setBrush(C("#FFFFFF"))
            p.drawEllipse(P(ex, ey), s * 0.125, s * 0.15)
            p.setBrush(C(ink))
            p.drawEllipse(P(ex + looks[0] * s * 0.05, ey + looks[1] * s * 0.06), s * 0.062, s * 0.078)
    my = top + s * 0.66
    p.setBrush(C(ink))
    if mouth == "smile":
        q = QtGui.QPainterPath(P(-s * 0.06, my - s * 0.04))
        q.quadTo(P(s * 0.1, my + s * 0.2), P(s * 0.28, my - s * 0.04))
        q.closeSubpath()
        p.drawPath(q)
    elif mouth == "open":
        p.drawEllipse(P(s * 0.11, my + s * 0.02), s * 0.1, s * 0.13)
    elif mouth == "eat":
        k = abs(math.sin(t * 9))
        p.drawRoundedRect(
            R(-s * 0.02, my - s * 0.05 - s * 0.12 * k, s * 0.5, s * (0.05 + 0.26 * k)), s * 0.04, s * 0.04
        )
    elif mouth == "sleep":
        p.drawEllipse(P(s * 0.11, my + s * 0.02), s * 0.05, s * 0.05 + s * 0.015 * math.sin(t * 2))
    else:
        p.drawRect(R(-s * 0.02, my, s * 0.26, s * 0.045))
    if extra == "crown":
        q = QtGui.QPainterPath(P(-s * 0.34, top + s * 0.04))
        [
            q.lineTo(P(s * a, top - s * b))
            for a, b in ((-0.4, 0.3), (-0.18, 0.12), (0, 0.36), (0.18, 0.12), (0.4, 0.3), (0.34, -0.04))
        ]
        q.closeSubpath()
        p.setBrush(C("#FFC91F"))
        p.drawPath(q)
    elif extra == "cap":
        q = QtGui.QPainterPath(P(-s * 0.46, top + s * 0.06))
        q.quadTo(P(-s * 0.1, top - s * 0.5), P(-s * 0.74, top - s * 0.12))
        q.quadTo(P(s * 0.1, top - s * 0.66), P(s * 0.46, top + s * 0.06))
        q.closeSubpath()
        p.setBrush(C("#FF4F8B"))
        p.drawPath(q)
        p.setBrush(C(look.CREAM))
        p.drawEllipse(P(-s * 0.74, top - s * 0.08), s * 0.1, s * 0.1)
    p.restore()


def jump(t, long, high):
    """(how far over, how high, squash) of a jump that takes `long` seconds"""
    k = part(t / long)
    if t >= long:
        s = t - long
        return 1.0, 0, 1 - 0.3 * math.exp(-s * 14) * math.cos(s * 26)
    return k, high * 4 * k * (1 - k), 1.12 - 0.18 * k


# ---- from one page to the next. Each: (p, the page before as a picture, x 0 to 1, area, colour). The new page is there
# already

CHANGE = 0.62  # seconds


def tiles(p, old, x, area, colour):
    """the old page is made of blocks, and they go one after the other"""
    many = 12
    size = area.width() / many
    rows = math.ceil(area.height() / size)
    stay, flash = QtGui.QRegion(), []
    for i in range(many):
        for j in range(rows):
            k = x * 1.45 - (i / many + j / rows) * 0.5 + 0.05 * ((i * 7 + j * 5) % 3 - 1)
            box = R(area.left() + i * size, area.top() + j * size, size + 1, size + 1)
            if k < 0.2:
                stay += QtGui.QRegion(box.toAlignedRect())
            elif k < 0.42:
                flash.append((box, (k - 0.2) / 0.22))
    p.setClipRegion(stay)
    p.drawPixmap(area, old, R(old.rect()))
    p.setClipping(False)
    p.setPen(Qt.NoPen)
    p.setBrush(C(colour))
    for box, k in flash:
        c = box.center()
        a = size * (1 - k)
        p.drawRect(R(c.x() - a / 2, c.y() - a / 2, a, a))


def fall(p, old, x, area, colour):
    """it comes loose and falls off the screen"""
    y = -40 * math.sin(part(x / 0.3) * math.pi) + area.height() * 1.05 * part((x - 0.22) / 0.78) ** 2.2
    p.drawPixmap(area.translated(0, y), old, R(old.rect()))
    p.fillRect(R(area.left(), area.top() + y - 26, area.width(), 26), C(colour))


def slats(p, old, x, area, colour):
    """strips that fly out to the left and to the right"""
    many = 6
    h = area.height() / many
    ph = old.height() / many
    for i in range(many):
        k = part((x - i * 0.07) / 0.62)
        far = (area.width() + 80) * k * k * k * (-1 if i % 2 else 1)
        box = R(area.left() + far, area.top() + i * h, area.width(), h + 1)
        p.drawPixmap(box, old, R(0, i * ph, old.width(), ph + 1))
        p.fillRect(R(box.right() if far < 0 else box.left() - 30, box.top(), 30, box.height()), C(colour))


def iris(p, old, x, area, colour):
    """the round hole at the end of a cartoon"""
    c = area.center()
    far = math.hypot(area.width(), area.height()) / 2
    r = far * (part(x) ** 1.6) * 1.06
    hole = QtGui.QPainterPath()
    hole.addEllipse(c, r, r)
    p.setClipRegion(
        QtGui.QRegion(area.toAlignedRect())
        - QtGui.QRegion(R(c.x() - r, c.y() - r, 2 * r, 2 * r).toAlignedRect(), QtGui.QRegion.Ellipse)
    )
    p.drawPixmap(area, old, R(old.rect()))
    p.setClipping(False)
    p.setBrush(Qt.NoBrush)
    p.setPen(QtGui.QPen(C(colour), 34))
    p.drawEllipse(c, r + 8, r + 8)
    p.setPen(Qt.NoPen)


def snake(p, old, x, area, colour):
    """somebody eats it, row by row"""
    rows = 5
    h = area.height() / rows
    run = x * rows * 1.04
    stay = QtGui.QRegion(area.toAlignedRect())
    head = None
    for i in range(rows):
        k = part(run - i)
        wide = area.width() + h
        if k <= 0:
            break
        right = i % 2 == 0
        gone = wide * k
        box = R(area.left() if right else area.right() - gone + h * 0.5, area.top() + i * h, max(0, gone - h * 0.5), h)
        stay -= QtGui.QRegion(box.adjusted(0, -1, 0, 1).toAlignedRect())
        if k < 1:
            head = (
                area.left() + gone - h * 0.5 if right else area.right() - gone + h * 0.5,
                area.top() + i * h + h,
                1 if right else -1,
            )
    p.setClipRegion(stay)
    p.drawPixmap(area, old, R(old.rect()))
    p.setClipping(False)
    if head:
        pip(
            p,
            head[0],
            head[1] + h * 0.04,
            h * 0.98,
            x * CHANGE * 2.4,
            mouth="eat",
            legs=x * 14,
            face=head[2],
            looks=(1, 0),
        )


def tube(p, old, x, area, colour):
    """an old TV: the picture falls to a line, and the next page opens out of it"""
    c = area.center()
    if x < 0.5:
        a, b = motion.tube(1 - x / 0.5)
        p.fillRect(area, C(8, 8, 14))
        box = R(
            c.x() - area.width() * a / 2,
            c.y() - max(6, area.height() * b) / 2,
            area.width() * a,
            max(6, area.height() * b),
        )
        p.drawPixmap(box, old, R(old.rect()))
        p.fillRect(box, C(255, 250, 235, int(255 * (1 - b) ** 2)))
        return
    b = ease((x - 0.5) / 0.5)
    h = area.height() * b
    for top, high in ((area.top(), c.y() - h / 2 - area.top()), (c.y() + h / 2, area.bottom() - c.y() - h / 2)):
        p.fillRect(R(area.left(), top, area.width(), high), C(8, 8, 14))
    p.fillRect(R(area.left(), c.y() - h / 2 - 5, area.width(), 5), C(255, 250, 235))
    p.fillRect(R(area.left(), c.y() + h / 2, area.width(), 5), C(255, 250, 235))


WAYS = tiles, snake, fall, slats, iris, tube
