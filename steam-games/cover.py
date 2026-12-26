#!/usr/bin/env python3
"""The screen in front of Steam: from the moment a game is picked until it is there, and again from its end until the menu is back.
Steam runs in between and opens windows of its own, and the window manager makes every one of them full screen.
The game's artwork fills the screen in the dark. It powers up like an old TV, a line that opens, and light goes over it from left to
right while the game loads. At the end it grows dark and collapses to a line and a point.

  cover.py <file of the entry>       started by game-start.sh; ends with the game
  cover.py --png <file> <entry> <loading|closing|on|off> <0 to 1> [style]      one moment as a picture

way.py says what is on the screen when, steam.py what Steam does, windows.py whose the windows are; hand.py reads keys, mouse and controller,
scene.py draws. Here is what brings them together.

If the game does not come within PATIENCE the cover goes, for Steam may ask something. When Steam starts a game before it has signed in, the
saves are not synced and it waits for an answer that it never asks for: then Steam is ended and the game started again, once. Off switch: /userdata/system/steam-games.off"""

import glob
import os
import re
import signal
import subprocess
import sys
import threading
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forest import letters, menu, process, qt  # noqa: E402
import config  # noqa: E402
import steam  # noqa: E402
from hand import FORCE, Hand, Mouse, Quit, Still  # noqa: E402
from way import LONGEST, OFF, ON, PATIENCE, REDO, Way  # noqa: E402
from windows import NAMELESS, OTHERS, STEAMS, Windows  # noqa: E402

OFTEN = 0.2  # seconds between two looks at the programs and the windows
AGAIN, TOLD = 10, 4  # seconds until Steam is told again to end, and how often
WORKS = 300  # seconds for Steam's own work before the start
TOO_LONG = PATIENCE + 60  # the cover ends itself then, whatever hangs
DIM = 2.5  # seconds: growing dark


class Card:
    """The controls card (feature controls-card) comes first: with no controller awake it asks for one and holds the
    start, then it shows the game's buttons for a while. Its hook writes who that is; .held while it asks, .again while
    the game is started a second time for it"""

    PID, OFF = (
        "/var/run/controls-card.pid",
        ("/userdata/system/controller-check.off", "/userdata/system/controls-card.off"),
    )

    def __init__(self, proc="/proc", pid=PID, udev="/run/udev/data/c13:*", off=OFF):
        self.proc, self.pid, self.udev, self.off = proc, pid, udev, off

    def up(self):
        try:
            with open(self.pid) as f:
                p = f.read().strip()
        except OSError:
            return False
        return p.isdigit() and any(w.endswith(b"/controls-card/card.py") for w in process.words(p, self.proc)[:3])

    def awake(self):
        for path in glob.glob(self.udev):
            try:
                with open(path, errors="replace") as f:
                    if "ID_INPUT_JOYSTICK=1" in f.read():
                        return True
            except OSError:
                pass
        return False

    def wait(self, started, clock=time.monotonic, sleep=time.sleep):
        """until nobody is asked for a controller any more. False when the start was called off meanwhile"""
        held, again = self.pid + ".held", self.pid + ".again"
        there = lambda: os.path.exists(held) or os.path.exists(again)
        if not self.awake() and not any(map(os.path.exists, self.off)):
            end = clock() + 1
            while not there() and clock() < end:
                sleep(0.05)
        if not there():
            return True
        end, alone = clock() + 40, None
        while there() and clock() < end:
            if os.path.exists(again) or self.up():
                alone = None
            elif alone is None:
                alone = clock()
            elif clock() - alone > 0.5:
                break  # left behind by a card that died
            sleep(0.05)
        end = clock() + 3
        while not started() and clock() < end:
            sleep(0.05)
        return started()


def later(f):
    threading.Thread(target=f, daemon=True).start()


def run(*words):
    subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Cover:
    """What is done when. The page is the window with the pictures; it and all the others are given, so that this can be
    tried without a screen, a box and Steam: tests/test_steam_games.py does"""

    def __init__(self, entry, page, programs, windows, questions, mouse, keys, card, still, hand=Hand):
        (
            self.entry,
            self.page,
            self.programs,
            self.windows,
            self.questions,
            self.mouse,
            self.keys,
            self.card,
            self.still,
            self.new_hand,
        ) = entry, page, programs, windows, questions, mouse, keys, card, still, hand
        # first: the controls card has the screen; has: the game has it
        self.way, self.first, self.hand, self.has = Way(time.monotonic()), card.up(), None, False
        # how often Steam was ended, and why; since when an update is complete; since when the game shows a small window
        self.tries, self.whole, self.since = {"cloud": 0, "update": 0}, None, None
        # since when there is a leftover, when nothing runs before the second start, and when something else than a
        # Steam game does
        self.left = self.idle = self.strange = None
        # for the second start; what the page's time limit was set for
        self.asked_menu, self.counted = False, self.way.waits
        # batocera-steam was there; since when it is gone and the launcher is not; what was told to end, and when
        self.served, self.held, self.told_to_end, self.at = False, None, {}, 0.0
        self.came = self.wished = False  # Steam itself was there; the keys that quit were pressed
        # the owner has called the start off: when Steam was last told, and how often
        self.quit, self.told = None, 0
        # when it looked, and what it saw: programs, the game's windows, a small one of its own, the menu's
        self.looked, self.box, self.mine, self.little, self.menu = None, steam.Running(started=True), [], None, False

    def word(self):
        """what the page says"""
        if self.way.phase == "loading":
            return "Updating" if self.questions.updates else "Starting"
        return "Steam is offline" if self.tries["cloud"] > 1 else "Closing"

    def look(self, now):
        """programs and windows, each asked once"""
        self.looked = now
        w, h = self.page.area
        box = self.box = self.programs.look(now)
        self.windows.cancel()
        seen = self.windows.look()
        shown = self.windows.all(seen, w, h)
        self.mine = [x for x, c in shown if c not in STEAMS | OTHERS and (c != NAMELESS or box.game)]
        self.menu = any(c == "emulationstation" for _, c in shown)
        self.little = (
            self.windows.small(seen, w, h, STEAMS)
            if box.game and not self.mine and self.way.phase in ("loading", "playing")
            else None
        )
        self.left = (self.left or now) if box.leftover else None
        if self.left and now - self.left > 3:
            try:
                os.kill(box.leftover, 15)
            except OSError:
                pass
        self.strange = (self.strange or now) if box.other and not box.started else None
        # Kodi, or another game: nothing may lie over it. Before a start it may only be about to go
        if self.strange and (self.way.redo is not None or now - self.strange > 1):
            self.page.end()
        self.left_behind(now)
        self.second(now)

    def left_behind(self, now):
        """A game that Steam starts at the very moment when it ends stays, without Steam, and what they ran in too. They
        hold the launcher, and the menu does not come back. They are ended when Steam and batocera-steam have been gone
        for a while; never while Steam still sends saves, and never a game that Steam's own starter still looks after"""
        box = self.box
        self.served = box.serves or self.served and box.started
        self.came = box.steam or self.came and box.started
        # batocera-steam itself waits for such a game when the owner quits as it starts
        waits = box.serves and not (self.wished and self.came)
        if not self.served or waits or box.steam or box.game:
            self.held, self.told_to_end = None, {}
            return
        self.held = self.held or now
        # Steam goes and comes back by itself when it renews itself
        if now - self.held < (6 if box.serves else 3):
            return
        if not self.told_to_end:
            self.told_to_end, self.at, how = steam.remains(), now, signal.SIGTERM
        elif now - self.at >= 2:
            self.told_to_end, how = (
                {p: t for p, t in self.told_to_end.items() if (s := steam.stat(p)) and s[1] == t},
                FORCE,
            )
        else:
            return
        for pid in self.told_to_end:
            try:
                os.kill(pid, how)
            except OSError:
                pass
        # and look again
        if how == FORCE or not self.told_to_end:
            self.held, self.told_to_end = now, {}

    def end_steam(self):
        self.questions.task, self.questions.step = None, ""
        run("flatpak", "run", "com.valvesoftware.Steam", "-shutdown")

    def quits(self, now):
        """the keys that quit a game. With none there yet the start is called off, and there is no second one. Steam may
        be too young to hear that: it is told again, and a game that comes all the same is ended"""
        way, runs = self.way, self.box.game
        pressed = self.keys.read(now)
        here = way.phase in ("loading", "playing")
        self.wished = self.wished or pressed
        if pressed and here and not runs and not way.there:
            self.quit = self.quit or -AGAIN
            self.whole = None
        # the menu starts it any moment, and cannot be told otherwise
        if self.quit and way.redo is not None and self.asked_menu:
            return
        if self.quit and not way.off:
            way.call_off(now)
        if (
            self.quit
            and not runs
            and self.told < TOLD
            and now - self.quit >= AGAIN
            and self.box.serves
            and (self.box.steam or not self.came)
        ):
            self.quit = now
            self.told += 1
            self.end_steam()
        if runs and (pressed and here or self.quit):
            self.keys.begin(now, bool(self.mine))
        if what := self.keys.due(now, runs and (here or bool(self.quit)), bool(self.mine)):
            for pid in steam.programs():
                try:
                    os.kill(pid, what)
                except OSError:
                    pass

    def again(self, why):
        """Steam waits for its cloud, or has forgotten the game over an update: end it as its own menu would, and start
        the game once more; the second time it only ends"""
        self.tries[why] += 1
        self.end_steam()
        if self.tries[why] > 1:
            return
        self.way.restart(time.monotonic())
        self.idle, self.asked_menu = None, False
        self.page.limit(TOO_LONG + REDO)

    def second(self, now):
        """ask the menu for the game when the first start is over. It keeps what it cannot start at once and starts it
        later, after another game for example: so it is asked once, only while nothing runs, and nobody presses anything
        meanwhile"""
        if self.way.redo is None or self.box.started:
            self.still.let_go()
            self.idle = None
            return
        self.still.hold()
        self.idle = self.idle or now
        if self.asked_menu or now - self.idle < 1.5:
            return
        self.asked_menu = True

        def ask():
            try:
                menu.ask("/launch", self.entry)
            except OSError:
                pass

        later(ask)

    def deaf(self):
        """do the keys go to nobody? From the start until the game has a window, and again when it has gone; not while
        Steam may ask something"""
        phase = self.way.phase
        return (
            phase == "closing"
            or phase == "loading"
            and not self.way.there
            or phase == "playing"
            and self.keys.at is not None
            and not self.mine
            and not self.hand
        )

    def asked(self, yes):
        """the controller has the pointer for as long as Steam wants an answer"""
        if yes and not self.hand:
            w, h = self.page.area
            self.mouse.shown = None
            self.mouse.show(True)
            # Steam's own "Starting game" may lie over it
            if self.little:
                self.windows.front(self.little[2])
            self.hand = self.new_hand(
                self.windows.s, (self.little or self.windows.small(self.windows.look(), w, h) or ((w // 2, h // 2),))[0]
            )
            self.page.moves(True)
        elif not yes and self.hand:
            self.page.moves(False)
            self.hand.close()
            self.hand = None

    def tick(self):
        way, page, questions, mouse = self.way, self.page, self.questions, self.mouse
        page.fit()
        now = time.monotonic()
        if self.looked is None or now - self.looked >= OFTEN:
            self.look(now)
        box, mine, little, before = self.box, self.mine, self.little, way.phase
        self.quits(now)
        # the card has the screen: black behind it, and the light begins when it has gone
        if self.first:
            if self.card.up() and box.started:
                self.windows.hold(True)
                return
            self.first = False
            way.at = way.begun = time.monotonic()
            page.limit(TOO_LONG)
            page.raise_()
            page.update()
        self.since = (self.since or time.monotonic()) if little else None
        # the game asks something itself, before it starts
        own = self.since and time.monotonic() - self.since > 4
        asks = (
            way.phase in ("loading", "playing")
            and way.redo is None
            and not (way.phase == "playing" and way.there and not own)
            and questions.look(time.monotonic())
            or bool(own)
        )
        if asks and not own and questions.sync:
            self.again("cloud")
            return
        if self.looked == now:
            self.whole = (
                (self.whole or now)
                if way.phase == "loading" and way.redo is None and questions.updates and steam.complete(self.entry)
                else None
            )
        if self.whole and time.monotonic() - self.whole > 6:
            self.whole = None
            self.again("update")
            return
        if (
            questions.works
            and way.phase == "loading"
            and way.waits - way.begun < (WORKS * 6 if questions.updates else WORKS)
            and time.monotonic() - way.waits > 5
        ):
            way.waits = time.monotonic()
        phase = way.look(time.monotonic(), box.game, bool(mine), box.started, self.menu, asks)
        self.asked(phase == "playing" and (way.asked or bool(own)))
        self.windows.hold(self.deaf())
        if way.waits != self.counted:
            self.counted = way.waits
            page.limit(TOO_LONG if page.isVisible() else None)
        if phase == "gone":
            if way.over or not box.started:
                page.end()
            elif before != phase:
                page.limit(None)
                mouse.show(True)
                page.away()
                page.every(1000)  # Steam does not end, and may ask why; what is left over of it still has to go
        elif phase == "playing":
            self.playing(before, mine)
        else:
            self.covered(before)

    def playing(self, before, mine):
        mouse = self.mouse
        if before != "playing":
            self.has = False
            self.page.away()
            self.page.limit(None)
            self.page.every(500)
        if self.hand:
            self.has = False
        elif mine and not self.has:
            self.has = True
            self.windows.away(*self.page.area)
            mouse.moved()
            mouse.shown = None
            mouse.show(False)
            self.windows.front(mine[0])  # without a game Steam asks something, and that takes a mouse
        elif mouse.shown is False and mouse.moved():
            mouse.show(True)

    def covered(self, before):
        """the page is on the screen"""
        way, page = self.way, self.page
        phase = way.phase
        if before != phase:
            page.every(60)
            page.limit(LONGEST + 15 if phase == "closing" else TOO_LONG)
        if phase == "off":
            page.raise_()
            page.frames(16)
            return
        if phase == "loading" and not page.isVisible():
            page.every(60)
            page.limit(TOO_LONG)
            page.put(33)
        if phase == "closing" and not page.isVisible():
            if self.windows.another_cover(*page.area, int(page.winId())):
                return
            way.at = time.monotonic()
            page.limit(LONGEST + 15)
            page.put(33)
            page.repaint()
        if self.windows.lower():
            page.repaint()
        # with the second start the card with the controls comes once more
        if (before != phase or time.monotonic() % 1 < 0.06) and not self.card.up():
            page.raise_()
        page.frames(16 if way.there else 33 if phase == "loading" and time.monotonic() - way.at > 2 else None)


def main(entry):
    # before Steam reads it
    config.overlay_for(config.number(os.path.splitext(os.path.basename(entry))[0]))
    card = Card()
    if not card.wait(steam.launcher):
        return
    end = time.monotonic() + 4
    # the one of the game before is about to go; the one that starts a game again stays
    while not (lock := process.only_copy("/var/run/steam-cover.lock")):
        if time.monotonic() > end:
            return
        time.sleep(0.1)
    qt.screen()
    from PyQt5 import QtCore, QtGui, QtWidgets
    from scene import Scene

    app = QtWidgets.QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    style = letters.begin(entry)

    class Page(qt.window()):
        """the window with the pictures, and the clocks"""

        def __init__(self):
            super().__init__()
            g = app.primaryScreen().geometry()
            self.area = g.width(), g.height()
            self.cover = None
            # old: made for another size
            self.scene, self.old = Scene(QtCore, QtGui, *self.area, entry, style), False
            self.told = False  # has it been written down that this start is over?
            # how far the light had come, and how dark it was, in the picture before
            self.seen = self.went = 0.0
            self.setCursor(QtCore.Qt.BlankCursor)
            self.setGeometry(0, 0, *self.area)
            self.drawing, self.clock, self.moving = QtCore.QTimer(), QtCore.QTimer(), QtCore.QTimer()
            self.drawing.setTimerType(QtCore.Qt.PreciseTimer)

        def begin(self, cover):
            self.cover = cover
            self.limit(TOO_LONG)
            self.show()
            self.raise_()
            self.drawing.timeout.connect(self.draw)
            self.clock.timeout.connect(cover.tick)
            self.moving.timeout.connect(lambda: cover.hand and cover.hand.step(self.area[1] / 1080))
            self.drawing.start(16)
            self.clock.start(60)

        def limit(self, seconds):
            process.time_limit(seconds) if seconds else process.no_time_limit()

        def every(self, ms):
            self.clock.setInterval(ms)

        def moves(self, on):
            self.moving.start(16) if on else self.moving.stop()

        def end(self):
            os._exit(0)

        def away(self):
            self.hide()
            self.drawing.stop()

        def frames(self, ms):
            """how often it draws; None: as it is"""
            if ms and not (self.drawing.isActive() and self.drawing.interval() == ms):
                self.drawing.start(ms)

        def put(self, ms):
            if self.old:
                self.scene, self.old = Scene(QtCore, QtGui, *self.area, entry, style), False
            self.seen = 0.0
            self.show()
            self.drawing.start(ms)

        def fit(self):
            """a game, or a video mode set for it, changes the resolution"""
            g = app.primaryScreen().geometry()
            now = g.width(), g.height()
            if now == self.area or now[0] < 320:
                return
            self.area = now
            self.setGeometry(0, 0, *now)
            self.seen = 0.0
            self.old = True
            if self.cover.way.phase != "playing":
                self.scene, self.old = Scene(QtCore, QtGui, *now, entry, style), False
                self.update()

        def paintEvent(self, e):
            way, s = self.cover.way, self.scene
            now = time.monotonic()
            t = now - way.at
            p = QtGui.QPainter(self)
            if self.cover.first:
                p.fillRect(self.rect(), QtGui.QColor(0, 0, 0))
                p.end()
                return
            p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, way.phase == "off")
            if way.phase == "loading" and t < ON:
                s.squeezed(p, s.dark, t / ON)
            elif way.phase == "loading":
                p.setClipRect(e.rect())
                s.loading(p, way.light(now))
                s.word(p, self.cover.word(), t, way.light(now))
            elif way.phase == "closing":
                self.went = t / DIM
                p.setClipRect(e.rect())
                s.closing(p, self.went)
                s.word(p, self.cover.word(), t)
            else:
                s.squeezed(p, s.lit, 1 - t / OFF, self.went)
            p.end()

        def draw(self):
            """the pictures in between. While the light goes on, only the strip that it goes through: the rest of the
            box has a game to load"""
            way, s = self.cover.way, self.scene
            if self.cover.first:
                return
            now = time.monotonic()
            t = now - way.at
            if way.phase == "closing" and not self.told:
                self.told = True
                letters.over(entry)
            if way.phase == "loading" and t > ON + 0.1:
                x = way.light(now) * self.area[0]
                a, self.seen = self.seen, x
                if x < a:
                    self.update()
                    return
                self.update(int(a) - s.glow - 4, 0, int(x - a) + s.glow + 10, self.area[1])
                self.update(s.sign(self.cover.word()))
            elif way.phase == "closing" and t > DIM + 0.1:
                self.update(s.sign(self.cover.word()))
            else:
                self.update()

    page = Page()
    page.begin(Cover(entry, page, steam.Programs(), Windows(), steam.Questions(), Mouse(), Quit(), card, Still()))
    app.exec_()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--png"]:
        import scene

        scene.png(sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), *sys.argv[6:7])
    elif len(sys.argv) == 2:
        main(re.sub(r"\\(.)", r"\1", sys.argv[1]))  # the menu writes "Stardew\\ Valley"
