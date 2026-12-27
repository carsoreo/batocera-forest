#!/usr/bin/env python3
"""The page while a game loads: its logo over a dark scene of it, and "Starting" in the letters of this start. It is there
0.2 seconds after the press, and the game loads behind it: nothing waits for this page but the controls picture.

  start.py <rom>                                      started by game-start.sh
  start.py --png <file> <rom> [letters [seconds]]     the page as a picture; needs no screen

It goes when it has been seen for as long as the setting `starting` says and the game has its window, or when the controls
picture lies over it. A Steam game has a page of its own (steam-games), and with no controller awake the question for one
comes in place of this page. Before an entry of Ports that only starts something else, it stays until that is there."""

import glob
import html
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

for up in ("..", "."):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), up))
from forest import accent, letters, look, menu, motion, process, qt, settings, starting  # noqa: E402

ROMS = "/userdata/roms/"
LONGEST, LIMIT = 15, 20  # seconds: no window came; all in all
FIRST = 0.4  # from the game's window to its first picture
CARD = 1.5  # so long the controls picture may take to come
FILLS = 3  # seconds until the letters that fill up are two thirds full
SCENE = 0.45  # of the short video: where the scene behind the logo is taken from
# entries of Ports that have ended before the menu is back, and what they leave behind to go on from there
LEADS = {"Surprise Me.sh": b"surprise.py", "Your Year in Games.sh": b"year.py"}
AHEAD = 12  # seconds that this may take, from the end of the entry on
PADS, CHECK, CARD_PID = (
    "/run/udev/data/c13:*",
    "/userdata/system/controls-card/players.py",
    "/var/run/controls-card.pid",
)
OFF = "/userdata/system/controller-check.off", "/userdata/system/controls-card.off"


# ---- what is known of the game


def of_menu(rom):
    """(name, logo, video, a scene of scenes.py or a tile) from the menu's list, which is only searched: it can have
    thousands of games, and there is no time"""
    console = rom[len(ROMS) :].split("/")[0] if rom.startswith(ROMS) else ""
    top = accent.ROOT + ROMS + console
    name = menu.plain(os.path.splitext(os.path.basename(rom))[0])
    try:
        with open(top + "/gamelist.xml", "rb") as f:
            data = f.read()
    except OSError:
        return name, "", "", ""
    path = "./" + rom[len(ROMS) + len(console) + 1 :]
    at = -1
    for one in dict.fromkeys((html.escape(path, False), html.escape(path).replace("&#x27;", "&apos;"), path)):
        at = data.find(("<path>%s</path>" % one).encode("utf-8", "surrogateescape"))
        if at >= 0:
            break
    start, end = data.rfind(b"<game", 0, max(at, 0)), data.find(b"</game>", at)
    if at < 0 or start < 0 or end < 0:
        return name, "", "", ""
    said = data[start:end].decode("utf-8", "surrogateescape")

    def tag(what):
        found = re.search("<%s>([^<]+)</%s>" % (what, what), said)
        return html.unescape(found[1]).strip() if found else ""

    def file(what):
        value = tag(what)
        where = os.path.join(top, value) if value else ""
        return where if os.path.isfile(where) else ""

    shot = file("titleshot")
    if "/forest-scenes/" not in shot:
        # an entry of Ports has no video. A tile is made to lie under a logo, so no name is on it; of any other picture
        # that is not known
        shot = file("image") if console == "ports" and re.search(r"[/-]tile\.png$", tag("image")) else ""
    return menu.plain(tag("name")) or name, file("marquee"), file("video"), shot


def scene(video, shot, run=subprocess.run):
    """a picture of the game as what a file holds, or None"""
    if shot:
        try:
            with open(shot, "rb") as f:
                return f.read()
        except OSError:
            pass
    if not video:
        return None
    ask = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video]
    try:
        long = float(run(ask, stdin=subprocess.DEVNULL, capture_output=True, timeout=2).stdout)
        cut = ["-frames:v", "1", "-vf", "scale=960:-2", "-f", "image2pipe", "-c:v", "bmp", "-"]
        make = ["ffmpeg", "-v", "error", "-ss", "%.2f" % (long * SCENE), "-i", video, *cut]
        return run(make, stdin=subprocess.DEVNULL, capture_output=True, timeout=4).stdout or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


# ---- when. Knows no windows, so it can be tested


class Way:
    """how long the page stays"""

    def __init__(self, now, least):
        self.at, self.least, self.came, self.asked = now, least, None, None

    def look(self, now, window, card, hidden):
        """window: the game has one; card: the controls picture is on its way; hidden: it is there. "wait" while the page is
        to be seen, "over" when others may come, "out" when it goes by itself, "gone" when nobody would see that"""
        t = now - self.at
        self.came = (self.came or now) if window else None
        if t < self.least:
            return "wait"
        self.asked = self.asked or now
        if hidden:
            return "gone"
        if card and now - self.asked < CARD:
            return "over"
        if self.came and now - self.came >= FIRST or t > LONGEST:
            return "out"
        return "over"


class Lead:
    """the same for an entry that only starts something else (LEADS), a game or a show: until that has the screen"""

    def __init__(self, now, least):
        self.at, self.least, self.ran = now, least, False
        # since when the entry has ended, since when the game that comes next is on its way, and since when nothing is
        self.back = self.next = self.idle = None

    def look(self, now, hidden, launcher, mine):
        """hidden: a page of the other one lies over this; launcher: Batocera's launcher runs, first for the entry, then for
        the game that it has picked; mine: what the entry has left behind runs"""
        t = now - self.at
        self.ran |= launcher
        self.back = self.back or (now if self.ran and not launcher else None)
        self.next = (self.next or now) if self.back and launcher else None
        self.idle = None if launcher or mine else self.idle or now
        if hidden:
            return "gone"
        if t < self.least:
            return "wait"
        # the game's own page would be there by now; or nothing comes
        late = self.next and now - self.next > CARD or self.idle and now - self.idle > FIRST
        return "out" if late or self.back and now - self.back > AHEAD else "wait"


def leads(rom):
    """what an entry of LEADS leaves behind, or None"""
    return LEADS.get(rom[len(ROMS + "ports/") :]) if rom.startswith(ROMS + "ports/") else None


def skips(rom, awake=None):
    """is there another page for this start, or none needed?"""
    if rom.startswith(ROMS + "steam/"):
        return True
    if leads(rom):
        return False
    if any(os.path.exists(CARD_PID + mark) for mark in (".held", ".again")) and card():
        return True  # it asks for a controller, or has just had the game started once more for one
    if any(os.path.exists(accent.ROOT + p) for p in OFF) or not os.path.exists(accent.ROOT + CHECK):
        return False
    return not (controller() if awake is None else awake) and asks(rom)


def asks(rom):
    """is a controller asked for with this game? Not where one plays with the mouse, for example"""
    folder = os.path.dirname(accent.ROOT + CHECK)
    sys.path.append(folder)
    try:
        import players

        with open(folder + "/mapping.json", encoding="utf-8") as f:
            known = json.load(f)
        return players.needs_one(rom[len(ROMS) :].split("/")[0] if rom.startswith(ROMS) else "", known, rom)
    except (ImportError, AttributeError, OSError, ValueError):
        return True


def controller():
    """is one awake? Without it players.py asks for one. Where that cannot be known it does not ask"""
    files = glob.glob(PADS)
    for path in files:
        try:
            with open(path, errors="replace") as f:
                if "ID_INPUT_JOYSTICK=1" in f.read():
                    return True
        except OSError:
            pass
    return not files


def card(path=CARD_PID):
    try:
        with open(path) as f:
            pid = f.read().strip()
    except OSError:
        return False
    return pid.isdigit() and any(w.endswith(b"/controls-card/card.py") for w in process.words(pid)[:3])


# ---- the page


class Scene:
    """what is on it. The word is drawn over `under`, which is made once, and once more when the scene of the game comes"""

    def __init__(self, w, h, name, sign, style):
        from forest import letters_in, logo

        self.w, self.h, self.u, self.name = w, h, h / 1080, name
        self.logo = logo.load(sign, 1000 * self.u, 430 * self.u) if sign else None
        self.word = letters_in.make(style, "Starting", w, h)
        self.under, self.old, self.whole = self.make(None), None, False

    def turn(self, under):
        """another picture under the word, which comes over the one before"""
        self.under, self.old, self.whole = under, self.under, False

    def follow(self, page, goes_on):
        """this page comes over another one. goes_on: with the same word in the same place, which has to be there once"""
        from PyQt5 import QtGui

        if goes_on:
            at = self.word.area
            p = QtGui.QPainter(page)
            p.fillRect(at, page.copy(at.x(), at.y(), 1, 1).toImage().pixelColor(0, 0))
            p.end()
        self.old, self.whole = page, not goes_on

    def make(self, shot):
        """the page without the word. shot: a scene of the game, or None"""
        from PyQt5 import QtCore, QtGui

        Qt, R, w, h = QtCore.Qt, QtCore.QRectF, self.w, self.h
        dark = lambda alpha: QtGui.QColor(*look.rgb(look.BG, alpha))
        im = QtGui.QPixmap(w, h)
        im.fill(QtGui.QColor(look.BG))
        p = QtGui.QPainter(im)
        p.setRenderHints(p.Antialiasing | p.TextAntialiasing | p.SmoothPixmapTransform)
        if shot is not None and not shot.isNull():
            size = QtCore.QSizeF(w, h).scaled(QtCore.QSizeF(shot.size()), Qt.KeepAspectRatio)
            x, y = (shot.width() - size.width()) / 2, (shot.height() - size.height()) / 2
            p.drawImage(R(0, 0, w, h), shot, R(x, y, size.width(), size.height()))
            p.fillRect(0, 0, w, h, dark(175))
            for centre, reach, alpha in ((0.46, 0.7, 120), (0.9, 0.35, 130)):  # behind the logo, and behind the word
                g = QtGui.QRadialGradient(w / 2, h * centre, h * reach)
                g.setColorAt(0, dark(alpha))
                g.setColorAt(1, dark(0))
                p.fillRect(0, 0, w, h, g)
        if self.logo:
            p.drawImage(int((w - self.logo.width()) / 2), int(h * 0.46 - self.logo.height() / 2), self.logo)
        else:
            p.setPen(QtGui.QColor(look.CREAM))
            room = R(w * 0.1, h * 0.3, w * 0.8, h * 0.32)
            # smaller for a very long name: what is higher or wider than its room would be cut through
            for px in 80, 60, 46, 36:
                p.setFont(qt.font(int(px * self.u), bold=True))
                m = QtGui.QFontMetricsF(p.font())
                most = int(room.height() / m.lineSpacing())
                lines = qt.wrap(self.name, lambda line: m.horizontalAdvance(line) <= room.width())
                if len(lines) <= most and all(m.horizontalAdvance(line) <= room.width() for line in lines):
                    break
            if len(lines) > most:
                lines[most - 1 :] = [" ".join(lines[most - 1 :])]
            p.drawText(room, int(Qt.AlignCenter), "\n".join(qt.short(m, line, room.width()) for line in lines))
        p.end()
        return im

    def paint(self, p, t, seen=1.0, new=1.0):
        """t: seconds since this start; seen: how far the page has come, 0 to 1; new: how far the scene has"""
        from PyQt5 import QtGui

        if self.old and new < 1:
            p.drawPixmap(0, 0, self.old)
        p.setOpacity(new if self.old else 1)
        p.drawPixmap(0, 0, self.under)
        p.setOpacity(new if self.whole else 1)
        self.word.draw(p, t, 1 - pow(2.718, -t / FILLS))
        p.setOpacity(1)
        if seen < 1:
            p.fillRect(0, 0, self.w, self.h, QtGui.QColor(0, 0, 0, int(255 * (1 - seen))))


def picture(data):
    from PyQt5 import QtGui

    shot = QtGui.QImage()
    return shot if data and shot.loadFromData(data) else None


def png(target, rom, style="hop", t=1.2):
    qt.offscreen()
    from PyQt5 import QtGui, QtWidgets

    app = QtWidgets.QApplication(sys.argv[:1])
    name, sign, video, shot = of_menu(rom)
    page = Scene(1920, 1080, name, sign, style)
    page.under = page.make(picture(scene(video, shot)))
    out = QtGui.QImage(1920, 1080, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(out)
    page.paint(p, float(t))
    p.end()
    out.save(target)
    del app


def main(rom):
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    rom = re.sub(r"\\(.)", r"\1", rom)  # the menu writes "Stardew\ Valley"
    least = settings.get("starting")
    lock = process.only_copy("/var/run/forest-start.lock")
    if not lock or not least or skips(rom):
        return
    other = leads(rom)
    process.time_limit(LIMIT + AHEAD if other else LIMIT)
    if other:
        starting.over(said="leads")
    qt.screen()
    from PyQt5 import QtCore, QtWidgets
    from forest import pads
    from forest.x11 import Screen

    screen, buttons = Screen(), pads.Presses()
    before = screen.windows(0, 0)
    app = QtWidgets.QApplication(sys.argv[:1])
    area = app.primaryScreen().geometry()
    name, sign, video, shot = of_menu(rom)
    found = []
    threading.Thread(target=lambda: found.append(scene(video, shot)), daemon=True).start()

    class Page(qt.window()):
        def __init__(self):
            super().__init__()
            self.setCursor(QtCore.Qt.BlankCursor)
            self.style = letters.begin(rom)
            self.fit(area)
            self.at = time.monotonic()
            self.since = letters.since(rom, self.at)  # the screensaver's page has begun with the same word already
            self.way, self.looked, self.told = (Lead if other else Way)(self.at, least), 0.0, bool(other)
            self.asked, self.runs = 0.0, (True, True)
            # since when another picture comes, was the scene of the game there, and since when the page goes
            self.new, self.had, self.out = None, False, None
            self.over = screen.hidden()  # the page of the entry that has picked this game, or the screensaver's
            if self.over:
                self.scene.follow(app.primaryScreen().grabWindow(0), self.since > 0.3)
                self.new = self.at
            if other:
                letters.over(rom)  # picked once more in a minute, it is a new start
            self.clock = QtCore.QTimer(self)
            self.clock.setTimerType(QtCore.Qt.PreciseTimer)
            self.clock.timeout.connect(self.tick)
            self.clock.start(16)

        def fit(self, size):
            self.area, self.had = size, False
            self.setGeometry(size)
            self.scene = Scene(size.width(), size.height(), name, sign, self.style)

        def tick(self):
            now = time.monotonic()
            if found and not self.had and (self.new is None or now - self.new > 0.45):
                self.had = True
                if data := picture(found[0]):
                    self.new = now
                    self.scene.turn(self.scene.make(data))
            if self.out is not None:
                if now - self.out >= motion.OUT:
                    process.leave()
                self.update()
                return
            if now - self.looked >= 0.05:
                self.look(now)
            moves = now - self.at < motion.IN + 0.05 or self.new is not None and now - self.new < 0.45
            self.update() if moves else self.update(self.scene.word.area)
            if not moves and now - self.at > 1.2 and self.clock.interval() == 16:
                self.clock.setInterval(33)  # the game loads

        def look(self, now):
            self.looked = now
            size = app.primaryScreen().geometry()
            if size != self.area and size.width() >= 320:  # less: the screen is just being switched
                if not other:  # a video mode of the game: it is there
                    process.leave()
                self.fit(size)  # that of the entry, and back again
            hidden = screen.hidden(int(self.winId()))
            if other:
                if now - self.asked >= 0.25:
                    self.asked, self.runs = now, (process.busy(), process.find((other,), 3) is not None)
                    # the menu is back under this page. It must not hear of a button: with its own menu open it starts
                    # no game
                    alone = self.way.back and not self.runs[0]
                    buttons.watch([p.device for p in pads.awake()] if alone else ())
                buttons.keep()
                said = self.way.look(now, hidden, *self.runs)
            else:
                windows = screen.windows(size.width(), size.height()) - before
                said = self.way.look(now, bool(windows), card(), hidden)
            if said == "gone":
                process.leave()
            if said == "wait":
                self.raise_()
            elif not self.told:
                self.told = True
                starting.over()
            if said == "out":
                self.out = now

        def paintEvent(self, _):
            from PyQt5 import QtGui

            now = time.monotonic()
            seen = 1 - (now - self.out) / motion.OUT if self.out is not None else (now - self.at) / motion.IN
            if self.out is None and self.over:
                seen = 1
            new = 1.0 if self.new is None else (now - self.new) / 0.4
            p = QtGui.QPainter(self)
            self.scene.paint(p, now - self.at + self.since, motion.part(seen), motion.part(new))
            p.end()

    page = Page()
    page.show()
    page.raise_()
    if other:
        lock.close()  # the page of the game that comes takes the place of this one
    app.exec_()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--png"] and len(sys.argv) > 3:
        png(*sys.argv[2:6])
    elif len(sys.argv) == 2:
        main(sys.argv[1])
    else:
        sys.exit(__doc__)
