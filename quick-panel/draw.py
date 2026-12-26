"""How the panel looks. All sizes are px at 1080p; the painter is scaled. Import it after qt.screen() or qt.offscreen()."""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBitmap, QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from forest import look, qt, settings
from forest.families import SIGNS
from forest.look import BG, CREAM, DIM, LINE, PANEL

WIDE, EDGE, ROW, HIGH = 520, 80, 72, 1080  # the panel, the margin of what is in it, a row, the screen
BLEED = 28  # the lit pill reaches this far out of the margin
TITLE, LONG, TEXT, SMALL = 40, 32, 30, look.SMALL
GROUP = 25  # between two groups of rows, a thin line in the middle
ICON = 36
ROOM = WIDE - 2 * EDGE


def font(px, bold=False):
    return qt.font(px, bold, hinting=False)


def text(q, x, middle, words, px, colour, bold=False, right=False, room=None):
    """one line, its capitals centred on `middle`; gives its width"""
    f = font(px, bold)
    m = QFontMetricsF(f)
    if room:
        words = qt.short(m, words, room)
    wide = m.horizontalAdvance(words)
    q.setFont(f)
    q.setPen(QColor(colour))
    q.drawText(QPointF(x - wide if right else x, middle + m.capHeight() / 2), words)
    return wide


def lines(words, px, room, most=2):
    """the title on one line or two"""
    m, out = QFontMetricsF(font(px, True)), [""]
    for word in words.split():
        longer = (out[-1] + " " + word).strip()
        if m.horizontalAdvance(longer) <= room or not out[-1]:
            out[-1] = longer
        else:
            out.append(word)
    if len(out) > most:
        out[most - 1 :] = [qt.short(m, " ".join(out[most - 1 :]), room)]
    return out


# ---- icons, in a box of 36, lines of 2.6


def _path(*points, closed=False):
    p = QPainterPath(QPointF(*points[0]))
    for x in points[1:]:
        p.lineTo(QPointF(*x))
    if closed:
        p.closeSubpath()
    return p


def _pad_shape():
    p = QPainterPath(QPointF(11, 9))
    p.lineTo(25, 9)
    p.cubicTo(30, 9, 32, 13, 33.5, 20)
    p.cubicTo(34.6, 25.4, 33.4, 29, 30.4, 29)
    p.cubicTo(27.4, 29, 26.4, 24, 23.4, 24)
    p.lineTo(12.6, 24)
    p.cubicTo(9.6, 24, 8.6, 29, 5.6, 29)
    p.cubicTo(2.6, 29, 1.4, 25.4, 2.5, 20)
    p.cubicTo(4, 13, 6, 9, 11, 9)
    p.closeSubpath()
    return p


def icon(q, name, x, y, colour=CREAM):
    """x, y: its left top corner"""
    q.save()
    q.translate(x, y)
    ink = QColor(colour)
    pen = QPen(ink, 2.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    q.setPen(pen)
    q.setBrush(Qt.NoBrush)
    line = lambda *p: q.drawPath(_path(*p))

    def dots(r, *at):
        q.setPen(Qt.NoPen)
        q.setBrush(ink)
        for p in at:
            q.drawEllipse(QPointF(*p), r, r)
        q.setPen(pen)
        q.setBrush(Qt.NoBrush)

    if name == "resume":
        q.setBrush(ink)
        q.drawPath(_path((11, 7.5), (28, 18), (11, 28.5), closed=True))
    elif name in ("save", "load"):
        line((6, 22), (6, 30), (30, 30), (30, 22))
        line((18, 5), (18, 21.5))
        line(*(((11.5, 15.5), (18, 22), (24.5, 15.5)) if name == "save" else ((11.5, 11.5), (18, 5), (24.5, 11.5))))
    elif name == "controls":
        q.drawPath(_pad_shape())
        line((11, 12.8), (11, 19.2))
        line((7.8, 16), (14.2, 16))
        dots(1.9, (23.4, 18), (27, 14.4))
    elif name == "volume":
        q.drawPath(_path((5, 13.5), (10.5, 13.5), (18, 7), (18, 29), (10.5, 22.5), (5, 22.5), closed=True))
        q.drawArc(QRectF(16.5, 12, 9, 12), -60 * 16, 120 * 16)
        q.drawArc(QRectF(15.5, 6.5, 17, 23), -58 * 16, 116 * 16)
    elif name == "sleep":
        full, cut = QPainterPath(), QPainterPath()
        full.addEllipse(QPointF(17, 19), 12.5, 12.5)
        cut.addEllipse(QPointF(23.5, 13.5), 10.8, 10.8)
        q.drawPath(full.subtracted(cut))
    elif name == "quit":
        line((21, 6), (7, 6), (7, 30), (21, 30))
        line((15, 18), (31, 18))
        line((25, 12), (31, 18), (25, 24))
    elif name == "pads":
        for x_, r in ((13, 1), (25.5, 0.82)):
            q.drawEllipse(QPointF(x_, 12), 5 * r, 5 * r)
        p = QPainterPath(QPointF(3.5, 29.5))
        p.cubicTo(3.5, 17.5, 22.5, 17.5, 22.5, 29.5)
        q.drawPath(p)
        p = QPainterPath(QPointF(26, 20.8))
        p.cubicTo(30.8, 21, 33, 24, 33, 28.6)
        q.drawPath(p)
    elif name == "surprise":
        q.drawRoundedRect(QRectF(5.5, 5.5, 25, 25), 5.5, 5.5)
        dots(2.2, (12.3, 12.3), (23.7, 12.3), (18, 18), (12.3, 23.7), (23.7, 23.7))
    elif name == "kodi":
        q.drawRoundedRect(QRectF(3.5, 7, 29, 19.5), 3.5, 3.5)
        line((12, 31.5), (24, 31.5))
        q.setBrush(ink)
        q.setPen(Qt.NoPen)
        q.drawPath(_path((15.2, 12), (23, 16.8), (15.2, 21.6), closed=True))
    elif name == "games":
        for a in (6, 20.5):
            for b in (6, 20.5):
                q.drawRoundedRect(QRectF(a, b, 9.5, 9.5), 2.2, 2.2)
    elif name == "restart":
        q.drawArc(QRectF(6, 6.5, 24, 24), 40 * 16, 290 * 16)
        line((28.6, 4.2), (28.4, 11.4), (21.2, 11.2))
    elif name == "off":
        q.drawArc(QRectF(6, 7, 24, 24), 122 * 16, 296 * 16)
        line((18, 4.5), (18, 16.5))
    elif name == "check":
        pen.setWidthF(3)
        q.setPen(pen)
        line((8, 18.5), (15, 25.5), (28.5, 11))
    elif name == "cancel":
        line((10, 10), (26, 26))
        line((26, 10), (10, 26))
    q.restore()


# ---- the panel


def top(page):
    """(y of the first row's top, the title's lines, their size): a long name gets smaller letters and a third line"""
    px = TITLE
    head = lines(page.title, px, ROOM + BLEED, 9)
    if len(head) > 2:
        px = LONG
        head = lines(page.title, px, ROOM + BLEED, 3)
    return EDGE + 40 + (len(head) - 1) * (px + 8) + (42 if page.sub else 0) + 40, head, px


def places(page):
    """the middle of each row"""
    y = top(page)[0]
    out, group = [], None
    for row in page.rows:
        if group is not None and row.group != group:
            y += GROUP
        group = row.group
        out.append(y + ROW / 2)
        y += ROW
    return out


def larger(page):
    """how much larger the panel is drawn: as the owner wants it, as long as this page still fits on the screen with its
    hints"""
    return min(settings.larger(), HIGH / (places(page)[-1] + ROW / 2 + EDGE + 50))


def bar(q, right, middle, level, on):
    """how loud: a thin bar and the number"""
    text(q, right, middle, str(level), SMALL, CREAM, right=True)
    box = QRectF(right - 162, middle - 4, 104, 8)
    q.setPen(Qt.NoPen)
    q.setBrush(QColor(LINE))
    q.setOpacity(0.55 if on else 1)
    if on:
        q.setBrush(QColor(PANEL))
    q.drawRoundedRect(box, 4, 4)
    q.setOpacity(1)
    if level > 0:
        q.setBrush(QColor(CREAM))
        q.drawRoundedRect(QRectF(box.x(), box.y(), max(8.0, box.width() * min(level, 100) / 100), 8), 4, 4)


def hint(q, x, middle, letter, words):
    # four dots need no ring round them
    if len(letter) > 1:  # a button with a word on it
        letter = letter[0].upper() + letter[1:]
        wide = QFontMetricsF(font(20, True)).horizontalAdvance(letter) + 24
        q.setPen(QPen(QColor(DIM), 2))
        q.setBrush(Qt.NoBrush)
        q.drawRoundedRect(QRectF(x, middle - 17, wide, 34), 10, 10)
        text(q, x + 12, middle, letter, 20, DIM, True)
        return x + wide + 12 + text(q, x + wide + 12, middle, words, SMALL, DIM) + 32
    sign = letter in SIGNS
    size = 28 if sign else 20
    if not sign:
        q.setPen(QPen(QColor(DIM), 2))
        q.setBrush(Qt.NoBrush)
        q.drawEllipse(QPointF(x + 17, middle), 17, 17)
    f = font(size, True)
    wide = QFontMetricsF(f).horizontalAdvance(letter)
    text(q, x + 17 - wide / 2, middle, letter, size, DIM, True)
    return x + 46 + text(q, x + 46, middle, words, SMALL, DIM) + 32


def panel(q, page, focus, height=HIGH):
    """focus: which row the pill is on, may lie between two; None for no pill"""
    q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    q.fillRect(QRectF(0, 0, WIDE, height), QColor(PANEL))
    q.fillRect(QRectF(0, 0, 2, height), QColor(LINE))
    _, head, px = top(page)
    y = EDGE + 20
    for words in head:
        text(q, EDGE, y, words, px, CREAM, True, room=ROOM + BLEED)
        y += px + 8
    if page.sub:
        text(q, EDGE, y - 4 if px == TITLE else y + 3, page.sub, SMALL, DIM)
    middles = places(page)
    for a, b, r, s in zip(middles, middles[1:], page.rows, page.rows[1:]):
        if r.group != s.group:
            q.fillRect(QRectF(EDGE, (a + b) / 2 - 1, ROOM, 2), QColor(LINE))
    if focus is not None and middles:
        i = min(int(focus), len(middles) - 1)
        j = min(i + 1, len(middles) - 1)
        y = middles[i] + (middles[j] - middles[i]) * (focus - i)
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(look.GREEN))
        q.drawRoundedRect(QRectF(EDGE - BLEED, y - ROW / 2 + 3, ROOM + 2 * BLEED, ROW - 6), 16, 16)
    for i, (row, y) in enumerate(zip(page.rows, middles)):
        on = focus is not None and abs(focus - i) < 0.5
        right = EDGE + ROOM
        x = EDGE + ICON + 24
        ink = CREAM if row.live else DIM
        if row.icon.isdigit():
            q.setPen(QPen(QColor(ink), 2.6))
            q.setBrush(Qt.NoBrush)
            q.drawEllipse(QPointF(EDGE + ICON / 2, y), 16, 16)
            wide = QFontMetricsF(font(20, True)).horizontalAdvance(row.icon)
            text(q, EDGE + ICON / 2 - wide / 2, y, row.icon, 20, ink, True)
        elif row.icon:
            icon(q, row.icon, EDGE, y - ICON / 2, ink)
        if row.key == "volume":
            if isinstance(row.value, int):
                bar(q, right, y, row.value, on)
        elif row.key == "pad" and row.value:
            text(q, x, y - 16, row.label, TEXT - 2, ink, room=right - x + BLEED / 2)
            text(q, x, y + 16, row.value, SMALL, CREAM if on else look.WARN if row.low else DIM)
            continue
        elif row.value == "check":
            icon(q, "check", right - ICON + 4, y - ICON / 2)
        elif row.value:
            right -= text(q, right, y, str(row.value), SMALL, CREAM if on else DIM, right=True) + 16
        text(q, x, y, row.label, TEXT, ink, room=right - x + (0 if row.value else BLEED / 2))
    x, y = EDGE, height - EDGE - 15
    for letter, words in page.hints:
        x = hint(q, x, y, letter, words)


# ---- the page while the menu opens Kodi


def kodi(q, wide, high):
    q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    q.fillRect(QRectF(0, 0, wide, high), QColor(BG))
    q.save()
    q.translate(wide / 2 - 54, high / 2 - 116)
    q.scale(3, 3)
    icon(q, "kodi", 0, 0)
    q.restore()
    room = QFontMetricsF(font(44)).horizontalAdvance("Kodi")
    text(q, (wide - room) / 2, high / 2 + 44, "Kodi", 44, CREAM)


# ---- a notice, of the sleep timer or for somebody who is late: a card in the corner, like the one of the songs

NOTICE = (500, 108)


def notice(q, head, under, sign="sleep"):
    w, h = NOTICE
    q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    q.setPen(Qt.NoPen)
    q.fillRect(QRectF(0, 0, w, h), QColor(LINE))
    q.setBrush(QColor(PANEL))
    q.drawRoundedRect(QRectF(1.5, 1.5, w - 3, h - 3), 12.5, 12.5)
    q.setBrush(QColor(look.GREEN))
    q.drawEllipse(QRectF(24, h / 2 - 28, 56, 56))
    icon(q, sign, 34, h / 2 - 18.5)
    text(q, 104, h / 2 - 17, head, TEXT, CREAM, True)
    text(q, 104, h / 2 + 20, under, SMALL, DIM)


def shape(w, h, r):
    """the mask of a card with round corners: nothing on the box can draw half through"""
    m = QBitmap(w, h)
    m.fill(Qt.color0)
    q = QPainter(m)
    q.setPen(Qt.NoPen)
    q.setBrush(Qt.color1)
    q.drawRoundedRect(QRectF(0, 0, w, h), r, r)
    q.end()
    return m


def picture(w, h, paint, scale=1.0):
    img = QImage(int(w * scale), int(h * scale), QImage.Format_RGB32)
    img.fill(QColor(PANEL))
    q = QPainter(img)
    q.scale(scale, scale)
    paint(q)
    q.end()
    return img
