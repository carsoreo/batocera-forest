#!/usr/bin/env python3
"""Your year in games: a show in full-screen pages over the games menu, made of what the box knows (facts.py). It goes on by itself; on the pad right and left
turn the pages, A holds, B leaves; on a keyboard the arrows, Enter and Escape. The menu goes on behind it, with its music. Nothing runs when it is closed; the play log is kept by playlog.py.

  year.py                        this year; in January still the last one
  year.py 2025   year.py all     another year, or all that the box knows
  year.py --after                the same as without a word, once the entry in the menu that asked for it has ended
  year.py --text [year]          what is known, and how much of it is sure, in words; no screen needed
  year.py --png <folder> [year]  each page as a picture; no screen needed"""

import ctypes
import os
import struct
import sys
import time

for up in ("..", "."):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), up))
import facts  # noqa: E402
import playlog  # noqa: E402
from forest import menu, pads, process, qt, settings  # noqa: E402

LOCK, PICTURES = "/var/run/year-in-games.lock", "/userdata/screenshots"
# seconds that RetroAchievements gets to answer, the first time and later. It is asked only where achievement-sync has a
# key
SITE, AGAIN, SYNC = 4.0, 1.0, "/achievement-sync/sync.py"
# is there while the menu's screensaver is on; see game-saver/
SAVER = os.environ.get("GAME_SAVER_SHOWN", "/var/run/forest-saver")
# seconds until the last page goes by itself, and a page that is held
LAST, HELD = 120, 180
FRAME, CHANGE = 16, 0.62  # ms between two pictures; seconds from page to page


# ---- where the show is. Knows no windows


class Run:
    """longs: how long each page is"""

    def __init__(self, longs):
        self.longs, self.at, self.t, self.way, self.held, self.over, self.idle = longs, 0, 0.0, None, False, False, 0.0

    @property
    def last(self):
        return self.at == len(self.longs) - 1

    def step(self, seconds):
        """the time goes on. True when another page has come"""
        self.idle += seconds
        if self.held:
            if self.idle > HELD:
                self.over = True
            return False
        self.t += seconds
        if self.way is not None:
            self.way = self.way + seconds if self.way + seconds < CHANGE else None
        if self.last:
            self.over |= self.idle > LAST and self.t > LAST
            return False
        return self.t >= self.longs[self.at] and self.go(1)

    def go(self, by):
        """to the next page or the one before; back in the middle of one: to its start, as with a song"""
        to = self.at if by < 0 and self.t > 2.5 and not self.last else self.at + by
        if not 0 <= to < len(self.longs):
            return False
        self.at, self.t, self.way, self.held = to, 0.0, 0.0, False
        return True

    def press(self, what):
        """a button. True when another page has come"""
        self.idle = 0.0
        if what == "back":
            self.over = True
        elif what == "ok" and not self.last:
            self.held = not self.held
        elif what in ("left", "right"):
            return self.go(1 if what == "right" else -1)
        return False


# ---- the pads


class Buttons:
    """what is pressed, for us alone: the menu must not walk through its lists behind the show"""

    HAT, STICK, DRIFTS = 16, 0, pads.Presses.DRIFTS

    def __init__(self, dev=pads.DEV, clock=time.monotonic):
        self.dev, self.all, self.clock = dev, {}, clock

    def look(self):
        """which are awake; now and then"""
        now = {p.device for p in pads.awake()}
        for name in set(self.all) - now:
            os.close(self.all.pop(name)[0])
        for name in now - set(self.all):
            try:
                fd = os.open(self.dev + "/" + name, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
            except OSError:
                continue
            its = pads.codes(name)
            at = its.at or {}
            keys = {
                its.ok: "ok",
                its.back: "back",
                **{c: w for c, w in its.ways},
                **{
                    at[p][1]: w
                    for p, w in (("l1", "left"), ("r1", "right"), ("west", "picture"))
                    if p in at and at[p][0] == pads.KEY
                },
            }
            self.all[name] = [fd, keys, False, 0, self.range(fd), self.clock()]

    @staticmethod
    def range(fd):
        data = bytearray(24)
        try:
            pads.fcntl.ioctl(fd, 0x80184540, data)
            _, low, high, *_ = struct.unpack("6i", data)
        except OSError:
            low, high = 0, 0
        return low, high

    def still(self):
        return all(pads.quiet(pad[0], False) for pad in self.all.values())

    def wake(self):
        """the menu's screensaver came while the menu heard of no button: one press for it, which only ends that. True
        when there was a pad for it"""
        for fd, keys, mine, *_ in self.all.values():
            back = next((c for c, w in keys.items() if w == "back" and c), None)
            if not mine or back is None:
                continue
            try:
                pads.fcntl.ioctl(fd, pads.GRAB, 0)
                [
                    os.write(fd, pads.EVENT.pack(0, 0, pads.KEY, back, down) + pads.EVENT.pack(0, 0, 0, 0, 0))
                    for down in (1, 0)
                ]
                return True
            except OSError:
                pass
        return False

    def read(self):
        """[what]: ok, back, left, right, picture"""
        out = []
        for name, pad in list(self.all.items()):
            fd, keys, mine, stick, (low, high), since = pad
            try:
                if not mine and pads.quiet(fd, self.clock() - since < self.DRIFTS):
                    try:
                        pads.fcntl.ioctl(fd, pads.GRAB, 1)
                        pad[2] = True
                    except OSError as e:
                        # 16: another program has it, the quick panel for a moment
                        if e.errno != 16:
                            raise
                while data := os.read(fd, pads.EVENT.size * 64):
                    for *_, kind, code, value in pads.EVENT.iter_unpack(
                        data[: len(data) // pads.EVENT.size * pads.EVENT.size]
                    ):
                        # the menu hears that one
                        if not pad[2]:
                            continue
                        if kind == pads.KEY and value == 1 and code in keys:
                            out.append(keys[code])
                        elif kind == pads.ABS and code == self.HAT and value:
                            out.append("right" if value > 0 else "left")
                        elif kind == pads.ABS and code == self.STICK and high > low:
                            k = (2 * value - low - high) / (high - low)
                            now = (k > 0.6) - (k < -0.6) if abs(k) > 0.6 or abs(k) < 0.35 else pad[3]
                            if now and now != pad[3]:
                                out.append("right" if now > 0 else "left")
                            pad[3] = now
            except BlockingIOError:
                pass
            except OSError:
                os.close(self.all.pop(name)[0])  # it has gone to sleep
        return out


class Keys:
    """the keyboard, for us alone too. The show has no focus, so what is typed would go to the menu behind it, and Enter
    would start a game there"""

    # X's numbers: Escape and Backspace leave, S saves
    WHAT = {
        0xFF51: "left",
        0xFF53: "right",
        0xFF0D: "ok",
        0xFF8D: "ok",
        0x20: "ok",
        0xFF1B: "back",
        0xFF08: "back",
        0x73: "picture",
    }

    class Event(ctypes.Structure):  # XKeyEvent; the union is of 24 longs
        _fields_ = (
            [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("sent", ctypes.c_int), ("display", ctypes.c_void_p)]
            + [(n, ctypes.c_ulong) for n in ("window", "root", "under", "time")]
            + [(n, ctypes.c_int) for n in ("x", "y", "x_root", "y_root")]
            + [("state", ctypes.c_uint), ("code", ctypes.c_uint), ("same", ctypes.c_int), ("rest", ctypes.c_long * 24)]
        )

    WAITS = 3  # seconds for a key that is held when the show begins

    def __init__(self, screen, clock=time.monotonic):
        self.clock, self.late, self.down = clock, clock() + self.WAITS, set()
        self.s, self.held = screen, False
        x, ptr, win = screen.x, ctypes.c_void_p, ctypes.c_ulong
        x.XGrabKeyboard.argtypes = [ptr, win] + [ctypes.c_int] * 3 + [win]
        x.XPending.argtypes = [ptr]
        x.XNextEvent.argtypes = [ptr, ctypes.c_void_p]
        x.XkbKeycodeToKeysym.restype = win
        x.XkbKeycodeToKeysym.argtypes = [ptr, ctypes.c_uint, ctypes.c_int, ctypes.c_int]
        # a held key says "down" again and again, and "up" only once
        x.XQueryKeymap.argtypes = [ptr, ctypes.c_char_p]
        x.XkbSetDetectableAutoRepeat.argtypes = [ptr, ctypes.c_int, ctypes.c_void_p]
        x.XkbSetDetectableAutoRepeat(screen.display, 1, None)

    def up(self):
        """no key is down. One that is held when the keyboard is taken would never go up for the menu, and its list
        would scroll on behind the show"""
        down = ctypes.create_string_buffer(32)
        self.s.x.XQueryKeymap(self.s.display, down)
        return not any(down.raw)

    def read(self):
        """[what]. The screen says no for a moment when somebody else has the keyboard: then the next time. A key that
        is held counts once"""
        x, d, out = self.s.x, self.s.display, []
        if not self.held and (self.up() or self.clock() > self.late):
            self.held = x.XGrabKeyboard(d, self.s.root, 0, 1, 1, 0) == 0
        while x.XPending(d) > 0:
            e = self.Event()
            x.XNextEvent(d, ctypes.byref(e))
            if e.type == 3:
                self.down.discard(e.code)
            elif e.type == 2 and e.code not in self.down:
                self.down.add(e.code)
                if what := self.WHAT.get(x.XkbKeycodeToKeysym(d, e.code, 0, 0)):
                    out.append(what)
        return out

    def wake(self):
        """as Buttons.wake() does it, for whoever has no pad: Shift, which does nothing else"""
        x, d, ptr = self.s.x, self.s.display, ctypes.c_void_p
        try:
            test = ctypes.CDLL("libXtst.so.6")
        except OSError:
            return
        x.XUngrabKeyboard.argtypes = x.XKeysymToKeycode.argtypes = [ptr, ctypes.c_ulong]
        x.XSync.argtypes = [ptr, ctypes.c_int]
        test.XTestFakeKeyEvent.argtypes = [ptr, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        x.XUngrabKeyboard(d, 0)
        for down in (1, 0):
            test.XTestFakeKeyEvent(d, x.XKeysymToKeycode(d, 0xFFE1) & 255, down, 0)
        x.XSync(d, 0)


def awake(path=SAVER):
    """end the menu's screensaver, which would lie over the show: the menu hears of no button and thinks that nobody is
    there. True when there was one"""
    if not os.path.exists(path):
        return False
    # what the menu's own hook does when a button is pressed
    try:
        open(path + ".ended", "w").close()
    except OSError:
        pass
    return True


# ---- the show


class Show:
    """the pages on a screen of w x h"""

    def __init__(self, year, w, h):
        import choice
        import kit

        kit.GROW, self.calm = settings.larger(), settings.calm()
        self.w, self.h, self.choice = w, h, choice
        self.u = u = min(w / 1920, h / 1080)
        self.area = kit.R(-(w / u - 1920) / 2, -(h / u - 1080) / 2, w / u, h / u)
        self.year, self.kit = year, kit
        self.pages = choice.of(year, u, self.area)
        self.run = Run([p.long for p in self.pages])
        self.old, self.ways = None, 0
        self.said, self.kind = "", None

    def stage(self, p):
        p.setRenderHints(p.Antialiasing | p.TextAntialiasing | p.SmoothPixmapTransform)
        p.scale(self.u, self.u)
        p.translate(-self.area.left(), -self.area.top())

    def picture(self, n, t):
        """a page as a picture"""
        from PyQt5 import QtGui

        im = QtGui.QPixmap(self.w, self.h)
        p = QtGui.QPainter(im)
        self.stage(p)
        self.page(p, self.pages[n], t)
        p.end()
        return im

    def page(self, p, page, t):
        """on its own ground: at the edge of the screen half a point can be left, and what was there before would be
        seen in it. With soft edges Qt fills even a larger area not quite, in the last column of some sizes"""
        p.setRenderHint(p.Antialiasing, False)
        p.fillRect(self.area.adjusted(-2, -2, 2, 2), self.kit.C(page.ground))
        p.setRenderHint(p.Antialiasing, True)
        p.save()
        page.draw(p, t)
        p.restore()

    def turn(self, what):
        """do what may lead to another page, and keep the one that goes"""
        run = self.run
        was = run.at, run.t
        if what() and not self.calm:
            self.old = self.picture(*was)
            self.ways += 1

    def draw(self, p):
        run, kit = self.run, self.kit
        self.stage(p)
        page = self.pages[run.at]
        self.page(p, page, page.still(run.t) if self.calm else run.t)
        if run.way is not None and self.old:
            p.save()
            self.choice.between(p, self.ways, self.old, run.way / CHANGE, self.area, page)
            p.restore()
        # how far it is: a little square for each page
        n, size = len(self.pages), 14
        x = 960 - (n * (size + 12) - 12) / 2
        y = self.area.top() + 22
        p.setPen(kit.Qt.NoPen)
        ink = page.ink
        for i in range(n):
            full = 1 if i < run.at or self.calm and i == run.at else kit.part(run.t / page.long) if i == run.at else 0
            p.setBrush(kit.tint(ink, 70))
            p.drawRect(kit.R(x, y, size, size))
            p.setBrush(kit.tint(ink, 235))
            p.drawRect(kit.R(x, y, size * full, size))
            x += size + 12
        if run.held:
            p.setBrush(kit.tint(kit.look.CREAM, 235))
            p.drawRoundedRect(kit.R(898, 478, 124, 124), 26, 26)
            p.setBrush(kit.C("#17132B"))
            [p.drawRect(kit.R(a, 508, 20, 64)) for a in (930, 970)]
        k = (
            float(run.last or run.at == 0 or run.held)
            if self.calm
            else kit.part((run.t - 1.5) / 0.3)
            if run.last
            else kit.part((run.t - 3.3) / 0.3)
            if run.at == 0
            else float(run.held)
        )
        if k:
            self.hints(
                p,
                k,
                (self.said and ("", self.said) or ("west", "Save a picture"), ("east", "Leave"))
                if run.last
                else (("south", "Go on" if run.held else "Hold"), ("east", "Leave")),
                ink,
            )

    def looks(self):
        """with less motion: changes when there is something new to draw"""
        run = self.run
        return run.at, self.pages[run.at].still(run.t), run.held, self.said

    def hints(self, p, k, all_, ink):
        """which button does what, with the letters of the controller that is there"""
        kit = self.kit
        self.kind = self.kind or pads.kind()
        g = kit.GROW
        x = self.area.right() - 60
        y = self.area.bottom() - 26
        for place, words in reversed(all_):
            wide = kit.small(p, words, x, y, 30, kit.tint(ink, 255 * k), 1)
            x -= wide + 12
            if place:
                sign = self.kind.printed.get(place, "")
                wide = max(40 * g, kit.wide_of(sign, 26) + 20)
                p.setPen(kit.Qt.NoPen)
                p.setBrush(kit.tint(ink, 235 * k))
                p.drawRoundedRect(kit.R(x - wide, y - 10.5 * g - 20 * g, wide, 40 * g), 20 * g, 20 * g)
                kit.small(
                    p, sign, x - wide / 2, y - 1.5 * g, 26, "#17132B" if ink == kit.look.CREAM else kit.look.CREAM, 0.5
                )
                x -= wide
            x -= 40

    def save(self, folder=PICTURES):
        """the last page as a picture, beside the menu's own screenshots. 1920 x 1080 on every screen"""
        folder = playlog.real(folder)
        name = "%s/year-in-games-%s.png" % (folder, "all" if self.year.whole else self.year.number)
        try:
            os.makedirs(folder, exist_ok=True)
            good = Show(self.year, 1920, 1080).picture(-1, 99).save(name + ".new", "PNG")
            os.replace(name + ".new", name) if good else None
        except OSError:
            good = False
        self.said = "Saved" if good else "Not saved"
        return name if good else None


def words(y):
    """what is known, for somebody who wants to check it"""
    out = [
        "%s: %d games, %s%s"
        % (
            "all" if y.whole else y.number,
            len(y.games),
            "at least " * y.open,
            "%d h %d min" % divmod(round(y.seconds / 60), 60),
        )
    ]
    out += [
        "  %3d h %02d min  %3d x%s  %-40s %s"
        % (*divmod(round(g.seconds / 60), 60), g.times, " or more" if g.open else "        ", g.name, g.console)
        for g in y.games
    ]
    if y.day:
        out.append("busiest day: %s: %s" % (time.strftime("%Y-%m-%d", y.day[0]), ", ".join(y.day[1])))
    if y.night:
        out.append("latest end: %s, %s" % (time.strftime("%Y-%m-%d %H:%M", y.night[0]), y.night[1]))
    out += [str(said) for name in y.extras if (said := facts.ask(name, "words", y))]
    return "\n".join(out)


def free(seconds=30):
    """wait until the entry that asked for the show has ended, and the menu is there"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            now = menu.running()
        except OSError:
            now = {}
        if now is None and not process.busy():
            return True
        time.sleep(0.1)
    return False


def main(argv):
    after = "--after" in argv
    text = "--text" in argv
    folder = argv[argv.index("--png") + 1] if "--png" in argv[:-1] else None
    rest = [a for a in argv if not a.startswith("--") and a != folder]
    if len(rest) > 1 or rest and rest[0] != "all" and not (rest[0].isdigit() and len(rest[0]) == 4):
        print(__doc__)
        return 2
    number = int(rest[0]) if rest and rest[0] != "all" else facts.year_of()
    whole = True if rest == ["all"] else False if rest else None
    if text:
        print(words(facts.work_out(number, facts.begin(number), whole=whole)))
        return 0
    if folder:
        qt.offscreen()
        from PyQt5 import QtWidgets

        app = QtWidgets.QApplication(sys.argv[:1])
        show = Show(facts.work_out(number, facts.begin(number), whole=whole), 1920, 1080)
        os.makedirs(folder, exist_ok=True)
        for i, page in enumerate(show.pages):
            show.picture(i, page.still(page.long)).save("%s/%02d-%s.png" % (folder, i + 1, type(page).__name__.lower()))
        del app
        return 0
    lock = process.only_copy(LOCK)
    if not lock or process.off("year-in-games") or process.busy() and not after:
        return 1
    begun = facts.begin(number)
    qt.screen()
    process.time_limit(60)
    from PyQt5 import QtCore, QtGui, QtWidgets
    from forest.x11 import Screen

    app = QtWidgets.QApplication(sys.argv[:1])
    year = facts.work_out(number, begun, whole=whole)
    if after and not free():
        return 1

    class Page(qt.window()):
        def __init__(self):
            super().__init__()
            g = app.primaryScreen().geometry()
            self.setGeometry(g)
            self.setCursor(QtCore.Qt.BlankCursor)
            self.show_ = Show(year, g.width(), g.height())
            self.buttons, self.keys = Buttons(), Keys(Screen())
            self.buttons.look()
            self.now = self.seen = self.slept = time.monotonic()
            self.leaving, self.saver, self.shown = None, False, None
            self.clock = QtCore.QTimer(self)
            self.clock.setTimerType(QtCore.Qt.PreciseTimer)
            self.clock.timeout.connect(self.tick)
            self.clock.start(FRAME)

        def tick(self):
            # a hiccup of the box makes the show wait, and not jump
            now = time.monotonic()
            run = self.show_.run
            passed = min(now - self.now, 0.1)
            self.now = now
            if now - self.seen > 1:
                self.seen = now
                self.buttons.look()
                process.time_limit(60)
                if process.busy() or not process.menu():
                    process.leave()
                self.raise_()
            if now - self.slept > 0.25:
                self.slept = now
                self.saver |= awake()
            for what in self.buttons.read() + self.keys.read():
                if self.leaving is not None:
                    continue
                if what == "picture" and run.last:
                    self.show_.save()
                self.show_.turn(lambda: run.press(what))
            if self.leaving is None and run.over:
                self.leaving = 0.0
            if self.leaving is not None:
                self.leaving += passed
                # the button that ends it is let go before the menu hears again
                if self.leaving > (0 if self.show_.calm else 0.45) and (self.buttons.still() or self.leaving > 1.5):
                    if self.saver:
                        self.buttons.wake() or self.keys.wake()
                    process.leave()
            else:
                self.show_.turn(lambda: run.step(passed))
            looks = self.show_.looks() if self.show_.calm else now
            if looks != self.shown:
                self.shown = looks
                self.update()

        def paintEvent(self, _):
            p = QtGui.QPainter(self)
            self.show_.draw(p)
            if self.leaving is not None and not self.show_.calm:
                p.resetTransform()
                p.setClipping(False)
                p.fillRect(self.rect(), QtGui.QColor(8, 8, 14, int(255 * min(1, self.leaving / 0.3))))
            p.end()

    page = Page()
    page.show()
    page.raise_()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
