#!/usr/bin/env python3
"""The way out of a game. At the press that quits, the game's last picture shrinks to a card on the menu's own background, with
the game's logo and "Closing" in the letters that belong to the ones it started with. It grows dark while the emulator saves and closes; when the menu is
there it goes out like an old TV.

  close.py <pid of the launcher> [game]     started with the game by game-close.sh; sleeps until the press, ends with the game
  close.py --png <file> [picture [name [logo [dark [off [letters [seconds]]]]]]]    the page as a picture; needs no screen

No compositor runs on the box, so nothing here is see-through: the picture is a copy of the screen at the press. If the game
does not close (an emulator may ask something), the picture grows back and the game is there again."""

import json
import os
import re
import signal
import struct
import sys
import time

for up in ("..", "."):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), up))
from forest import letters, logo, look, motion, process, qt, settings
from forest.menu import plain

GO, OFF = 0.28, 0.45  # seconds: the picture to its card, and from the card to nothing
# the menu's window is there just before its first picture; so long the page is there at least, or nobody can read it
SETTLE, READ = 0.25, 0.8
STUCK, LATE, LIMIT = 10, 3, 40  # the game has not closed; the menu shows no window; all in all
DIM, NIGHT = 2.5, 0.72  # seconds until the picture is as dark as it gets, and how dark that is
MOVES = 30  # pictures of the word a second, while the emulator still works
LETTERS = 0.74  # how large they are: 1 is the page in front of a Steam game
CARD, TOP, ROUND = 0.58, 0.078, 22  # of the screen's width and height; the card's corners at 1080 lines
KEYBOARD = "batocera hotkeys"  # the keyboard that presses them
# RetroArch looks at the keys once for each of its pictures, and only at how they are then: it misses half of the presses
# of 0.05 seconds, and more when something holds it up in that moment, as a page may that comes up. Seconds: the page
# comes so long after the press; if RetroArch still runs after so long, the same keys are pressed once more; for so long
READY, AGAIN, FIRM = 0.06, 0.3, 0.25
LEFT_ON = 6 * 60  # minutes
RETROARCH = "/userdata/system/configs/retroarch/retroarchcustom.cfg"
EVENT = struct.Struct("llHHi")
# optional: a path in each line; that file is written when its game is about to quit
FILES = "/userdata/system/game-close/quit-files"


def exit_keys(does, codes):
    """the key codes that quit this game, all held together, in the order in which they go down; empty when it is quit by
    a command. does: {"exit": [names]}; codes: name -> number"""
    keys = does.get("exit") or []
    names = [keys] if isinstance(keys, str) else keys
    return tuple(codes[n] for n in names) if all(isinstance(n, str) and n in codes for n in names) else ()


def once_more(said, codes, config=RETROARCH, there=lambda: process.find((b"retroarch",), 1)):
    """the keys to press again for a game that still runs, or (). said: what process.hotkeys() says. Only RetroArch loses
    a press; another program may have asked something, and this would be the answer. And one that wants two presses gets
    the second from the player"""
    if said["name"] != "retroarch" or not there():
        return ()
    try:
        with open(config, encoding="utf-8", errors="replace") as f:
            if re.search(r'^\s*quit_press_twice\s*=\s*"?(true|1)\b', f.read(), re.M):
                return ()
    except OSError:
        pass
    return exit_keys(said["keys"], codes)


def events(keys, down):
    """what a keyboard says when these go down, or up in the other order"""
    return b"".join(
        EVENT.pack(0, 0, 1, k, int(down)) + EVENT.pack(0, 0, 0, 0, 0) for k in (keys if down else keys[::-1])
    )


def keyboard(text, name=KEYBOARD):
    """its /dev/input/event..., from /proc/bus/input/devices"""
    for block in text.split("\n\n"):
        if 'N: Name="%s"' % name in block:
            for word in block.split():
                if word.replace("Handlers=", "").startswith("event"):
                    return "/dev/input/" + word.replace("Handlers=", "")
    return None


class Held:
    """which keys are down"""

    def __init__(self):
        self.down = set()

    def press(self, code, value, wanted):
        """True when this press completes `wanted`, and nothing else is down"""
        (self.down.add if value else self.down.discard)(code)
        return value == 1 and code in wanted and set(wanted) == self.down


class Second:
    """the second press, one at most for each of the player's; what it gives is for the keyboard to say"""

    def __init__(self):
        self.armed, self.keys, self.until = False, (), 0.0

    def look(self, now, start, runs, held, keys):
        """start: when the page came; held: does the player hold a key? keys(): which they are, or ()"""
        if self.keys:
            return self.let_go() if now >= self.until else b""
        if not (self.armed and runs and not held and now - start >= AGAIN):
            return b""
        self.armed, self.keys, self.until = False, keys(), now + FIRM
        return events(self.keys, True)

    def let_go(self):
        keys, self.keys = self.keys, ()
        return events(keys, False)


class Way:
    """phase: "in", "wait", "out" and then "gone", or "back" and then "off" when the game stays"""

    def __init__(self, now):
        self.phase, self.at, self.start, self.free, self.seen, self.was = "in", now, now, None, None, 0.0

    def _to(self, phase, now):
        self.phase, self.at = phase, now

    def look(self, now, running, menu):
        t = now - self.at
        if self.phase == "in" and t >= GO:
            self._to("wait", now)
        elif self.phase == "wait":
            if running:
                self.free = self.seen = None
                if t > STUCK:
                    self.was = self.dark(now)
                    self._to("back", now)
                return self.phase
            if self.free is None:
                self.free = now
            if menu and self.seen is None:
                self.seen = now
            if t >= READ and ((self.seen is not None and now - self.seen >= SETTLE) or now - self.free > LATE):
                self.was = self.dark(now)
                self._to("out", now)
        elif self.phase == "out" and t >= OFF:
            self._to("gone", now)
        elif self.phase == "back" and t >= GO:
            self._to("off", now)
        return self.phase

    def small(self, now):
        """0: the picture fills the screen, 1: it is the card"""
        if self.phase == "in":
            return 1.0 if settings.calm() else motion.ease((now - self.at) / GO)
        if self.phase == "back":
            return 0.0 if settings.calm() else 1 - motion.ease((now - self.at) / GO)
        return 0.0 if self.phase == "off" else 1.0

    def dark(self, now):
        """how much of the picture's light has gone, 0 to 1: half of it soon, the rest slowly"""
        if self.phase == "wait":
            return motion.ease((now - self.at) / DIM)
        return (
            self.was * self.small(now) if self.phase == "back" else self.was if self.phase in ("out", "gone") else 0.0
        )

    def word(self, now):
        """seconds since the word came: when the picture has become the card"""
        return max(0.0, now - self.start - GO)

    def off(self, now):
        """how far the picture has gone out"""
        return motion.part((now - self.at) / OFF) if self.phase == "out" else 1.0 if self.phase == "gone" else 0.0


def card(w, h, small):
    """(x, y, width, height, radius) of the picture"""
    x, y = w * (1 - CARD) / 2, h * TOP
    return x * small, y * small, w * (1 - (1 - CARD) * small), h * (1 - (1 - CARD) * small), ROUND * h / 1080 * small


class Files:
    """the files that a game writes when it is about to quit"""

    def __init__(self, paths):
        self.stamps = {p: self._stamp(p) for p in paths}

    @staticmethod
    def _stamp(path):
        """None: not there or empty, as it is between being opened and being written"""
        try:
            s = os.stat(path)
        except OSError:
            return None
        return s.st_mtime_ns if s.st_size else None

    def new(self):
        """has one been written since the last look?"""
        now = {p: self._stamp(p) for p in self.stamps}
        found = any(s is not None and s != self.stamps[p] for p, s in now.items())
        self.stamps.update((p, s) for p, s in now.items() if s is not None)
        return found


def game():
    """(the name in the game list, what the file with the logo holds or None)"""
    from urllib.request import urlopen

    menu = "http://127.0.0.1:1234"
    try:
        with urlopen(menu + "/runningGame", timeout=3) as f:
            said = json.load(f)
        name, at = plain(str(said.get("name") or "")), said.get("marquee")
    except (OSError, ValueError, AttributeError):
        return "", None
    try:
        with urlopen(menu + at, timeout=5) as f:
            return name, f.read(20000000)
    except (OSError, ValueError, TypeError):
        return name, None


def caption(launcher):
    """(how long it was played, what time it is). Not what it stood still, and nothing of a game that was left on"""
    minutes = int(process.age(launcher) - process.stood(launcher)) // 60
    return settings.long(minutes) if 1 <= minutes < LEFT_ON else "", settings.clock(time.localtime())


class Scene:
    """the page. small: 0 the picture fills the screen, 1 it is the card; dark: how much of its light has gone; t:
    seconds since "Closing" came; off: how far it has gone out"""

    def __init__(self, QtCore, QtGui, w, h, picture, name, sign):
        self.Core, self.Gui, self.w, self.h, self.picture = QtCore, QtGui, w, h, picture
        self.unit = u = h / 1080
        self.good = None
        x, y, cw, ch, _ = card(w, h, 1)
        self.card = QtCore.QRectF(x, y, cw, ch).toAlignedRect()
        below = y + ch
        self.logo = logo.load(sign, 620 * u, 150 * u)
        self.name = name
        self.room = QtCore.QRect(int(x), int(below + 36 * u), int(cw), int(150 * u))
        self.lines = self.split()
        self.line = below + 254 * u
        self.said = self.below = QtCore.QRect(0, self.room.bottom() + 1, w, h - self.room.bottom() - 1)
        self.closing, self.under = None, ()
        self.caption = QtCore.QRect(int(x + 4 * u), int(below + 28 * u), int(cw - 8 * u), int(40 * u))
        self.words = self.room.united(self.said).united(self.caption)

    def write(self, style):
        """in which letters it says Closing. They are made at the press, in the colour that is set then"""
        from forest import letters_out

        self.closing = letters_out.make(style, self.w, self.h, self.line, LETTERS)
        self.said = self.closing.area & self.below

    def free(self):
        """is there room beside the name for the caption, as under a photograph: how long it was played, and the time?"""
        wide = max(map(self.Gui.QFontMetricsF(self.font).horizontalAdvance, self.lines.split("\n")))
        return bool(self.logo) or wide < self.caption.width() - 2 * 230 * self.unit * settings.larger()

    def split(self):
        """the name where there is no logo: on one line, or a smaller one on two. A third is not needed for any name
        that we know of"""
        for px, most in ((52, 1), (44, 2)):
            self.font = qt.font(int(px * self.unit * settings.larger()), bold=True)
            m, out = self.Gui.QFontMetricsF(self.font), [""]
            for word in (self.name or "").split():
                if out[-1] and m.horizontalAdvance(out[-1] + " " + word) > self.room.width() and len(out) < most:
                    out.append(word)
                else:
                    out[-1] = (out[-1] + " " + word).strip()
            if all(m.horizontalAdvance(line) <= self.room.width() for line in out):
                break
        return "\n".join(qt.short(m, line, self.room.width()) for line in out)

    def paint(self, p, small, dark=0.0, t=0.0, off=0.0, still=True):
        """still: the picture is at rest and may take the time to look good"""
        Core, Gui, u, w, h = self.Core, self.Gui, self.unit, self.w, self.h
        Qt, back = Core.Qt, Gui.QColor(look.BG)
        x, y, cw, ch, r = card(w, h, small)
        box = Core.QRectF(x, y, cw, ch).toAlignedRect()
        calm = off and settings.calm()  # then it only grows dark
        if off and not calm:
            p.fillRect(self.card, back)
            self.out(p, dark, off)
        else:
            for a in (
                (0, 0, w, box.top()),
                (0, box.bottom() + 1, w, h - box.bottom() - 1),
                (0, box.top(), box.left(), box.height()),
                (box.right() + 1, box.top(), w - box.right() - 1, box.height()),
            ):
                p.fillRect(*(int(v) for v in a), back)
            if still:
                if not self.good:
                    self.good = self.picture.scaled(box.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                p.drawPixmap(box.topLeft(), self.good)
            else:
                p.drawPixmap(box, self.picture)
            if dark:
                self.shade(p, box, dark)
            p.setRenderHint(Gui.QPainter.Antialiasing)
            if r > 1:  # the corners, in the colour of the page, and a thin edge
                whole, inside = Gui.QPainterPath(), Gui.QPainterPath()
                whole.addRect(Core.QRectF(box))
                inside.addRoundedRect(Core.QRectF(box), r, r)
                p.fillPath(whole.subtracted(inside), back)
                p.setPen(Gui.QPen(Gui.QColor(look.LINE), 2 * u))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(Core.QRectF(box).adjusted(1, 1, -1, -1), r, r)
        if calm:
            veil = Gui.QColor(look.BG)
            veil.setAlphaF(motion.part(off * 1.5))
            p.fillRect(self.card.adjusted(-1, -1, 1, 1), veil)
        seen = motion.part((small - 0.86) / 0.14) * motion.part(1 - off / 0.5)
        if off:
            p.fillRect(self.words, back)
        if not seen:
            return
        p.setRenderHints(Gui.QPainter.Antialiasing | Gui.QPainter.TextAntialiasing)
        p.setOpacity(seen)
        if self.logo:
            p.drawImage(
                self.room.x() + (self.room.width() - self.logo.width()) // 2,
                self.room.y() + (self.room.height() - self.logo.height()) // 2,
                self.logo,
            )
        elif self.name:
            p.setFont(self.font)
            p.setPen(Gui.QColor(look.CREAM))
            p.drawText(self.room, int(Qt.AlignCenter), self.lines)
        p.setFont(qt.font(int(look.SMALL * u * settings.larger())))
        p.setPen(Gui.QColor(look.DIM))
        for words, side in zip(self.under if self.free() else (), (Qt.AlignLeft, Qt.AlignRight)):
            p.drawText(self.caption, int(side | Qt.AlignVCenter), words)
        # only there is it painted anew
        if self.closing:
            p.setClipRect(self.said)
            self.closing.draw(p, t)
            p.setClipping(False)
        p.setOpacity(1)

    def shade(self, p, box, dark):
        c = self.Gui.QColor(look.BG)
        c.setAlphaF(NIGHT * motion.part(dark))
        p.fillRect(box, c)

    def out(self, p, dark, off):
        """an old TV that is switched off: the picture falls to a bright line, and the line to a point"""
        a, b = motion.tube(1 - off)
        c = self.Core.QRectF(self.card)
        wide, high = c.width() * a, max(c.height() * b, 3 * self.unit)
        box = self.Core.QRectF(c.center().x() - wide / 2, c.center().y() - high / 2, wide, high)
        if b > 0.02:
            p.drawPixmap(box, self.good or self.picture, self.Core.QRectF((self.good or self.picture).rect()))
            self.shade(p, box, dark)
        # only what is thin is bright: a large bright area hurts in a dark room
        glow = self.Gui.QColor(look.FLASH)
        glow.setAlphaF(motion.part(1 - b) ** 2)
        p.fillRect(box, glow)


def png(target, source=None, name="Super Mario World", sign=None, dark=0, off=0, style="neon", t=0.3):
    qt.offscreen()
    from PyQt5 import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication(sys.argv[:1])
    w, h = 1920, 1080
    picture = QtGui.QPixmap(source) if source else QtGui.QPixmap(w, h)
    if not source:
        picture.fill(QtGui.QColor("#5C94FC"))
    scene = Scene(QtCore, QtGui, w, h, picture, name, sign)
    out = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(out)
    scene.write(style)
    scene.under = ("1 h 12 min", "10:41 PM") if name else ()
    scene.paint(p, 1, float(dark), float(t))
    if float(off):
        scene.paint(p, 1, float(dark), float(t), float(off))
    p.end()
    out.save(target)
    del app


def main(launcher, rom=""):
    # the kernel ends it, whatever Python is doing
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGUSR1, signal.SIG_DFL)
    if not process.is_game(launcher):
        return
    qt.screen()
    from PyQt5 import QtCore, QtGui, QtWidgets
    from evdev import ecodes
    from forest.x11 import Screen

    app = QtWidgets.QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    with open("/proc/bus/input/devices") as f:
        path = keyboard(f.read())
    style = letters.begin(rom)
    (name, sign), held = game(), Held()
    scenes, fd = {}, None

    class Page(qt.window()):
        def __init__(self):
            super().__init__()
            self.setCursor(QtCore.Qt.BlankCursor)
            self.way, self.x, self.asked, self.state, self.shade, self.beat = None, Screen(), 0, (True, False), 0.0, 0
            self.second, self.under = Second(), ()
            g = app.primaryScreen().geometry()
            self.fit(g.width(), g.height(), None)
            self.clock = QtCore.QTimer(self)
            self.clock.setTimerType(QtCore.Qt.PreciseTimer)
            self.clock.timeout.connect(self.tick)

        def go(self, pressed=False):
            """pressed: by the keys that quit, not because of a file"""
            if self.way:
                return
            # a game that was started again: this one belongs to the first start
            if not process.is_game(launcher):
                os._exit(0)
            signal.signal(signal.SIGUSR1, signal.SIG_IGN)
            process.time_limit(LIMIT)
            screen = app.primaryScreen()
            g = screen.geometry()
            picture = screen.grabWindow(0)
            look.refresh()
            letters.over(rom)
            self.under = caption(launcher)
            self.fit(g.width(), g.height(), picture)
            self.shade = 0.0
            self.way = Way(time.monotonic())
            self.asked = 0
            self.second.armed = pressed
            self.state = (True, False)
            self.show()
            self.raise_()
            self.clock.start(motion.frame(screen.refreshRate()))

        def fit(self, w, h, picture):
            """a page of this size; made before the press, for the logo takes a moment"""
            scene = scenes.get((w, h)) or Scene(QtCore, QtGui, w, h, None, name, sign)
            scenes[w, h] = self.scene = scene
            if picture:
                scene.picture, scene.good, self.area = picture, None, (w, h)
                scene.write(style)
                scene.under = self.under
                self.setGeometry(0, 0, w, h)

        def say(self, what):
            if what:
                os.write(fd, what)

        def paintEvent(self, _):
            now = time.monotonic()
            p = QtGui.QPainter(self)
            w = self.way
            if w:
                self.scene.paint(p, w.small(now), self.shade, w.word(now), w.off(now), w.phase not in ("in", "back"))

        def tick(self):
            now, w = time.monotonic(), self.way
            before = w.phase
            if before == "wait" and now - self.asked >= 0.05:
                self.asked = now
                runs = process.is_game(launcher)
                g = app.primaryScreen().geometry()
                self.state = runs, not runs and bool(self.x.windows(g.width(), g.height()))
                # the menu can have another size than the game
                if (g.width(), g.height()) != self.area:
                    self.fit(g.width(), g.height(), self.scene.picture)
                    self.update()
            keys = lambda: once_more(process.hotkeys(), ecodes.ecodes)
            self.say(self.second.look(now, w.start, before == "wait" and self.state[0], held.down, keys))
            phase = w.look(now, *self.state)
            # the menu comes to the front when it is back; while the game is there the quick panel may lie above
            if not self.state[0]:
                self.raise_()
            if phase in ("gone", "off"):
                self.say(self.second.let_go())
            if phase == "gone":
                os._exit(0)
            if phase == "off":
                self.clock.stop()
                self.hide()
                process.no_time_limit()
                signal.signal(signal.SIGUSR1, signal.SIG_DFL)
                self.way = None
                return
            # the emulator needs the processor more than we do
            dark = w.dark(now)
            step = abs(dark - self.shade) >= 0.015 or phase in ("in", "out", "back")
            if step:
                self.shade = dark
            if phase != before or phase in ("in", "back"):
                self.update()
            elif phase == "out":
                self.update(self.scene.card)
                self.update(self.scene.words)
            else:
                if step:
                    self.update(self.scene.card)
                if int(now * MOVES) != self.beat:
                    self.beat = int(now * MOVES)
                    self.update(self.scene.said)

    page = Page()
    notes = []

    def key():
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            return
        except OSError:
            os._exit(0)  # the keyboard is gone: nothing left to wait for
        for _, _, kind, code, value in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size]):
            if kind != 1:
                continue
            if held.press(code, value, exit_keys(process.hotkeys()["keys"], ecodes.ecodes)):
                QtCore.QTimer.singleShot(int(READY * 1000), lambda: page.go(True))

    if path:
        fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        notes.append(QtCore.QSocketNotifier(fd, QtCore.QSocketNotifier.Read))
        notes[-1].activated.connect(key)
    try:
        with open(FILES) as f:
            files = [line.strip() for line in f if line.strip() and os.path.isdir(os.path.dirname(line.strip()))]
    except OSError:
        files = []
    if files:
        seen = Files(files)
        watch = QtCore.QFileSystemWatcher([os.path.dirname(p) for p in files] + [p for p in files if os.path.exists(p)])

        def written(*_):
            for p in files:
                if p not in watch.files() and os.path.exists(p):
                    watch.addPath(p)
            if seen.new():
                page.go()

        watch.directoryChanged.connect(written)
        watch.fileChanged.connect(written)
        notes.append(watch)
    beat = QtCore.QTimer()
    beat.timeout.connect(lambda: None if page.way or process.is_game(launcher) else os._exit(0))
    beat.start(5000)
    app.exec_()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--png"] and len(sys.argv) > 2:
        png(*sys.argv[2:10])
    elif len(sys.argv) in (2, 3) and sys.argv[1].isdigit():
        main(int(sys.argv[1]), *sys.argv[2:])
    else:
        sys.exit(__doc__)
