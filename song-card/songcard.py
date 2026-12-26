#!/usr/bin/env python3
"""What the games menu is playing: a card that slides up in the bottom right corner at each new song.
EmulationStation's own notice cannot be moved or styled, so it is off (audio.display_titles) and this takes its place.
The song is the music file EmulationStation holds open. No compositor runs on the box, so the card is opaque with cut corners.
Runs all the time as one copy; a look at a few links under /proc once a second while nothing is on screen."""

import os, re, sys, time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import look, motion, process, qt, settings, x11
from forest.look import CREAM, DIM, LINE, PANEL

LOCK = "/var/run/songcard.lock"
STAY = 4.0  # seconds
# ms between looks: nothing shown, shown and still. None while it moves: they cost time
IDLE, SEEN = 1000, 200
# a song has to last this long: the menu changes songs as it starts and as a game does
SETTLE = 0.8
MUSIC = (".mp3", ".ogg", ".flac", ".wav", ".mod", ".xm", ".it", ".s3m", ".stm")
MARGIN, HIGH, PAD, WIDEST = 48, 112, 28, 860  # px at 1080p


# ---- words


def tags(path):
    """title and artist from an ID3v2 tag"""
    out = {}
    try:
        with open(path, "rb") as f:
            head = f.read(10)
            if head[:3] != b"ID3" or head[3] not in (3, 4):
                return out
            seven = lambda b: b[0] << 21 | b[1] << 14 | b[2] << 7 | b[3]
            data, at = f.read(min(seven(head[6:10]), 65536)), 0
    except (OSError, IndexError):
        return out
    while at + 10 <= len(data) and data[at]:
        key, raw = data[at : at + 4], data[at + 4 : at + 8]
        size = seven(raw) if head[3] == 4 else int.from_bytes(raw, "big")
        body = data[at + 10 : at + 10 + size]
        at += 10 + size
        if key in (b"TIT2", b"TPE1") and len(body) > 1 and body[0] < 4:
            # no card shows more, and names() would take a minute for 60000 spaces
            words = (
                body[1:]
                .decode(("latin-1", "utf-16", "utf-16-be", "utf-8")[body[0]], "replace")
                .split("\0")[0]
                .strip()[:200]
            )
            if words:
                out[key.decode()] = words
    return out


def names(path, tag=None):
    """(title, game, arranger): from the tags, else from the file's name, "Title - Game OC ReMix.mp3"."""
    tag = tags(path) if tag is None else tag
    stem = re.sub(r"\.[^.]+$", "", os.path.basename(path))
    title, _, rest = stem.partition(" - ")
    if tag.get("TIT2") and tag.get("TPE1"):
        title, rest = tag["TIT2"], tag["TPE1"]
    m = re.match(r"(.*?)\s*\bOC ?ReMix\b(?:\s+by\s+(.*))?$", rest, re.I)
    game, by = (m.group(1), "OC ReMix by " + m.group(2) if m.group(2) else "OC ReMix") if m else (rest, "")
    clean = lambda s: re.sub(r"\s+", " ", s).strip(" -")
    return clean(title.replace("_", " ")), clean(game.replace("_", " ")).replace(" - ", ": "), clean(by)


# ---- what runs


def links(pid, proc="/proc"):
    try:
        return [os.readlink("%s/%s/fd/%s" % (proc, pid, n)) for n in os.listdir("%s/%s/fd" % (proc, pid))]
    except OSError:
        return []


def song(pid, proc="/proc"):
    for path in links(pid, proc):
        if path.lower().endswith(MUSIC) and "/music/" in path:
            return path
    return None


def blocked():
    # Your Year in Games lies over the menu, and would lie over half of the card
    return process.busy() or process.off("song-card") or process.find((b"year.py",), 3) is not None


# ---- when the card is where. Knows nothing of windows, so it can be tested


class Card(motion.Slide):
    """look() gets the song that plays, or None, and gives "show" when a new one is to be drawn, "gone" when it must go
    at once."""

    def __init__(self):
        super().__init__(STAY)
        self.last, self.next, self.since = None, None, 0

    def due(self, since):
        """is it time for a look? Not while the card moves: a look costs time"""
        return self.phase == "off" or self.phase == "stay" and since >= SEEN / 1000

    def look(self, now, playing, blocked):
        """blocked() is asked only when it matters: just before a card, and while one is up"""
        if playing is None:
            self.next = None
            if self.phase != "off":
                self.drop()
                return "gone"
            return None
        if playing != self.last:
            if playing != self.next:
                self.next, self.since = playing, now
            if self.phase == "off" and now - self.since >= SETTLE:
                self.last, self.next = playing, None
                if blocked():
                    return None
                self.start(now)
                return "show"
            self.go(now)
        if self.phase != "off" and blocked():
            self.drop()
            return "gone"
        return None


# ---- the window


def draw(QtCore, QtGui, words, unit):
    """the card as a picture, and its shape"""
    Qt = QtCore.Qt
    look.refresh()
    title, game, by = words
    q = lambda v: int(round(v * unit))
    big, small = qt.font(q(30), bold=True), qt.font(q(look.SMALL))
    a, b = QtGui.QFontMetrics(big), QtGui.QFontMetrics(small)
    under = "  \u00b7  ".join(w for w in (game, by) if w)
    left = q(PAD + 52 + 22)
    room = q(WIDEST) - left - q(PAD)
    title, under = qt.short(a, title, room), qt.short(b, under, room)
    wide = left + max(a.horizontalAdvance(title), b.horizontalAdvance(under)) + q(PAD)
    high = q(HIGH)
    box, r = QtCore.QRectF(0, 0, wide, high), 14 * unit
    shape = QtGui.QBitmap(wide, high)
    shape.fill(Qt.color0)
    p = QtGui.QPainter(shape)
    p.setBrush(Qt.color1)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(box, r, r)
    p.end()
    picture = QtGui.QPixmap(wide, high)
    picture.fill(QtGui.QColor(LINE))
    p = QtGui.QPainter(picture)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)
    e = max(1.5 * unit, 1)
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(PANEL))
    p.drawRoundedRect(box.adjusted(e, e, -e, -e), r - e, r - e)
    # the note: a disc with two heads, two stems and a beam
    p.translate(PAD * unit, high / 2 - 26 * unit)
    p.scale(unit, unit)
    p.setBrush(QtGui.QColor(look.GREEN))
    p.drawEllipse(QtCore.QRectF(0, 0, 52, 52))
    p.setBrush(QtGui.QColor(CREAM))
    for x, y in ((15, 32), (28.5, 29.5)):
        p.drawEllipse(QtCore.QRectF(x, y, 8.5, 7))
    p.drawRect(QtCore.QRectF(21, 17.5, 2.5, 18))
    p.drawRect(QtCore.QRectF(34.5, 15, 2.5, 18))
    p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*c) for c in ((21, 17.5), (37, 14.5), (37, 19.5), (21, 22.5))]))
    p.resetTransform()
    two = bool(under)
    top = (high - a.height() - (b.height() + q(2) if two else 0)) // 2
    p.setFont(big)
    p.setPen(QtGui.QColor(CREAM))
    p.drawText(left, top + a.ascent(), title)
    if two:
        p.setFont(small)
        p.setPen(QtGui.QColor(DIM))
        p.drawText(left, top + a.height() + q(2) + b.ascent(), under)
    p.end()
    return picture, shape


def main():
    lock = process.only_copy(LOCK)
    # one runs already: the service stops trying
    if not lock:
        return 3
    qt.screen()
    x11.wait()
    from PyQt5 import QtCore, QtGui, QtWidgets

    Qt = QtCore.Qt
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)

    class Window(qt.window(click_through=True)):
        def __init__(self):
            super().__init__()
            self.card, self.pid, self.picture, self.looked, self.frame = Card(), None, None, 0.0, 16
            self.clock = QtCore.QTimer(self)
            self.clock.timeout.connect(self.tick)
            self.pace(IDLE)

        def pace(self, ms):
            if self.clock.isActive() and self.clock.interval() == ms:
                return
            self.clock.setTimerType(Qt.PreciseTimer if ms == self.frame else Qt.CoarseTimer)
            self.clock.start(ms)

        def paintEvent(self, _):
            if self.picture:
                QtGui.QPainter(self).drawPixmap(0, 0, self.picture)

        def tick(self):
            now, card = time.monotonic(), self.card
            if card.due(now - self.looked):
                self.looked = now
                if self.pid is None or not process.is_menu(self.pid):
                    self.pid = process.menu()
                playing = song(self.pid) if self.pid else None
                act = card.look(now, playing, blocked)
                # drawing took some of the time
                if act == "show":
                    self.dress(playing)
                    card.at = time.monotonic()
            if card.phase == "off":
                if self.isVisible():
                    self.hide()
                    self.picture = None
                return self.pace(IDLE)
            part = card.part(time.monotonic())
            if card.phase == "off":
                return self.tick_off()
            y = self.under - int(round(self.way * part))
            if y != self.y():
                self.move(self.x(), y)
            if not self.isVisible():
                self.show()
            if card.phase == "stay":
                self.pace(max(1, min(SEEN, int((card.at + STAY - time.monotonic()) * 1000) + 1)))
            else:
                self.pace(self.frame)

        def tick_off(self):
            self.hide()
            self.picture = None
            self.pace(IDLE)

        def dress(self, path):
            size = app.primaryScreen().geometry()
            unit = size.height() / 1080 * settings.larger()
            self.frame = motion.frame(app.primaryScreen().refreshRate())
            self.picture, shape = draw(QtCore, QtGui, names(path), unit)
            w, h = self.picture.width(), self.picture.height()
            m = int(round(MARGIN * unit))
            self.under, self.way = size.y() + size.height(), h + m
            self.resize(w, h)
            self.setMask(shape)
            self.move(size.x() + size.width() - m - w, self.under)
            self.raise_()
            self.update()

    window = Window()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
