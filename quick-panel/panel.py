#!/usr/bin/env python3
"""The quick panel: home with minus on the pad, in a game, in the games menu and over Kodi. Over a game it comes by itself when the
controller of somebody who plays goes off.

panel.py                  wait for the pad; started by the service
panel.py --png <folder>   draw every state to pictures, no screen needed

While it is up the pads are ours alone and a game stands still. Off switch: /userdata/system/quick-panel.off"""

import os
import signal
import sys
import time
from typing import NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(HERE))
sys.path.append(HERE)
from forest import accent, families, look, motion, pads as known, process, qt, settings, touch, x11  # noqa: E402
import pads  # noqa: E402
import places  # noqa: E402
import seats  # noqa: E402

LOCK = "/var/run/quick-panel.lock"
REPEAT, AGAIN = 0.35, 0.09  # a held direction: the first repeat, the next ones
LOUDER = 20  # the most one press adds to the volume, however long it is held
# seconds without a press until it goes by itself; not over a held game: it would run on alone
LEFT_OPEN = 60
# seconds between two looks for a stream that was left mute; only while there is one
HEAL = 3
# seconds without a sign of life, with the pads taken, until the kernel ends this program
HANGS = 10
LET_GO = 3.0  # seconds to wait for the last button to come up
AWAKE = 0.1  # seconds until a game that goes on has surely drawn its picture again
GLIDE = 0.12  # the pill from row to row
MENU_UP = 1.0  # seconds the main menu of the games menu may take to come up
EDGE = 48  # px at 1080p, from the notice to the edges of the screen


def sleep_timer():
    """the module of the sleep-timer feature, or None when that is not installed or it or the panel is switched off"""
    folder = os.path.join(os.path.dirname(HERE), "sleep-timer")
    if process.off("sleep-timer") or process.off("quick-panel") or not os.path.exists(folder + "/timer.py"):
        return None
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        import timer
    except ImportError:
        return None
    timer.THEN = settings.get("sleep_then")
    return timer


def controls_button():
    """does home + RB show the controls? It is Batocera's key for the translation of a game, if somebody uses that"""
    said = settings.get("controls_button")
    return said == "on" or said == "auto" and places.menu.conf("global.ai_service_enabled") != "1"


def time_of_day(at=None):
    """3:07 PM or 15:07, as the games menu writes it or as you have chosen. Another time zone may have been set since
    this program began"""
    if hasattr(time, "tzset"):
        time.tzset()
    return settings.clock(time.localtime(at))


def controls(game):
    """(the module that draws it, this game's controls) or None. The feature controls-card knows them"""
    folder = os.path.join(os.path.dirname(HERE), "controls-card")
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        import card

        card.GREEN, card.RING = look.GREEN, look.RING  # another colour may have been chosen since
        if "guitar" in game.rom.lower():
            import guitar

            entry = {"guitar game": guitar.title(game.rom)} if guitar.connected() else None
        else:
            entry = card.load(card.key(game.system, game.rom), game.emulator or None, core=game.core)
    except Exception:
        return None
    return (card, entry) if entry else None


def main_menu(colour, high, wide=None, built=None):
    """is the main menu of the games menu up, with its first line lit? menu-theme gives that line the accent. The menu
    shows what its theme was built with before its last start, so each of those counts. colour(x, y): red, green and
    blue there. The menu is in the middle of a screen of any shape, and the words of the line end before x = 800 of
    1920. It is 258 to 307 px down, with larger text 265 to 320"""
    unit = high / 1080
    left = ((wide or high * 16 / 9) - 1920 * unit) / 2
    seen = [colour(int(left + x * unit), int(y * unit)) for y in (273, 285, 298) for x in range(800, 1480, 40)]
    return any(
        all(sum(abs(a - b) for a, b in zip(one, lit)) < 30 for one in seen)
        for lit in map(look.rgb, built or accent.built())
    )


# ---- what is in it. Knows nothing of windows, so it can be tested


class Row(NamedTuple):
    key: str
    label: str
    icon: str = ""
    group: int = 0
    value: object = ""
    live: bool = True
    low: bool = False  # a battery that will not last


class Page(NamedTuple):
    title: str
    sub: str
    rows: list
    hints: tuple = (("south", "Select"), ("east", "Back"))


class Facts:
    """what the rows depend on"""

    def __init__(
        self,
        place,
        name="",
        keys=(),
        card=False,
        held=False,
        volume=None,
        minutes=0,
        chosen=0,
        choices=(),
        kodi_sleep="",
        surprise=False,
        players=(),
        clock="",
        ends="",
        online=False,
        kodi=True,
        letters=None,
        seated=0,
        joins=0,
        keeps=False,
    ):
        self.place, self.name, self.keys, self.card, self.held, self.volume = place, name, keys, card, held, volume
        self.minutes, self.chosen, self.choices, self.kodi_sleep, self.surprise = (
            minutes,
            chosen,
            choices,
            kodi_sleep,
            surprise,
        )
        # players: (path of the pad, name, battery)
        self.players, self.clock, self.ends = list(players), clock, ends
        # can the menu open it? what is printed on the pad
        self.kodi, self.letters = kodi, letters or families.XBOX
        # a game of the list Online: nothing to resume, and it has its own saved states
        self.online = online
        # how many play, and the numbers of those whose controllers are off
        self.seated, self.lost = seated, ()
        # how many would play if the game was started again, 0 when nobody is late; is it saved then, and goes on?
        self.joins, self.keeps = joins, keeps


# what cannot be taken back
ASKS = {
    "load": ("Load?", "Load"),
    "quit": ("Quit?", "Quit Game"),
    "join": ("Restart Game?", "Restart"),
    "restart": ("Restart?", "Restart"),
    "off": ("Turn Off?", "Turn Off"),
}


class Panel:
    """press() gets up down left right ok back home and says what is to be done: None, "close", ("volume", 5), ("timer",
    30) or the key of a row"""

    def __init__(self, facts):
        self.facts, self.stack, self.last_pad = facts, [["main", 0]], None

    @property
    def where(self):
        return self.stack[-1][0]

    @property
    def focus(self):
        return self.stack[-1][1]

    def main(self):
        f = self.facts
        rows = []
        add = lambda *a, **k: rows.append(Row(*a, **k))
        if f.place == "game" and not f.online:
            add("resume", "Resume", "resume")
            if f.joins:
                add("join", "Restart with %d Players" % f.joins if f.joins > 1 else "Restart Game", "pads")
            if "save_state" in f.keys:
                add("save", "Save", "save")
            if f.card:
                add("controls", "Controls", "controls")
        if f.volume is not None:
            add("volume", "Volume", "volume", 1, f.volume)
        if f.place == "kodi" and f.kodi_sleep is not None:
            add("kodi-sleep", "Sleep Timer", "sleep", 1, f.kodi_sleep)
        elif f.place != "kodi" and f.choices:
            add("sleep", "Sleep Timer", "sleep", 1, "%d min" % f.minutes if f.minutes else "")
        if f.place != "game" or f.online:
            add("pads", "Controllers", "pads", 1)
        if f.place == "menu":
            if f.surprise:
                add("surprise", "Surprise Me", "surprise", 2)
            if f.kodi:
                add("kodi", "Kodi", "kodi", 2)
        if f.place == "kodi":
            add("games", "Games Menu", "games", 2)
        if f.place == "game":
            # far from Save
            if "restore_state" in f.keys and not f.online:
                add("load", "Load", "load", 3)
            if "exit" in f.keys:
                add("quit", "Quit Game", "quit", 3)
        else:
            add("restart", "Restart", "restart", 3)
            add("off", "Turn Off", "off", 3)
        title = {"game": seats.words(f.lost, f.seated) if f.lost else f.name, "menu": "Games", "kodi": "Kodi"}[f.place]
        return Page(
            title,
            " \u00b7 ".join(w for w in ("Paused" if f.held else "", f.clock) if w),
            rows,
            (("south", "Select"), ("east", "Close")),
        )

    def page(self):
        one = self.rows_and_all()
        if self.facts.lost and not self.facts.players:
            # nobody is there to press anything else
            one = one._replace(hints=(("home", "Turn on"),))
        return one._replace(hints=tuple((self.facts.letters[place], does) for place, does in one.hints))

    def rows_and_all(self):
        f = self.facts
        if self.where == "sleep":
            rows = [
                Row("minutes", "%d Minutes" % m, "sleep", 0, "check" if f.minutes and m == f.chosen else "")
                for m in f.choices
            ]
            if f.minutes:
                rows.append(Row("minutes", "Off", "cancel"))
            return Page("Sleep Timer", f.ends, rows)
        if self.where == "pads":
            rows = [
                Row("pad", name, str(n), 0, battery, low=pads.low(battery))
                for n, (_, name, battery) in enumerate(f.players, 1)
            ]
            rows += [Row("pad", "Off", str(n), live=False) for n in range(len(rows) + 1, 5)]
            return Page("Controllers", "", rows, (("east", "Back"),))
        if self.where in ASKS:
            title, label = ASKS[self.where]
            sub = ("Continues from here" if f.keeps else "Unsaved progress is lost") if self.where == "join" else ""
            return Page(
                title,
                sub,
                [Row("yes", label, "restart" if self.where == "join" else self.where), Row("no", "Cancel", "cancel")],
            )
        return self.main()

    def lies(self):
        """the key of the row that the pill is on, on the first page"""
        rows = self.main().rows
        return rows[min(self.stack[0][1], len(rows) - 1)].key if rows else ""

    def stay(self, key):
        """on that row, wherever it is now: rows come and go with the controllers"""
        self.stack[0][1] = next((i for i, r in enumerate(self.main().rows) if r.key == key), 0)
        if self.where == "join" and not self.facts.joins:
            self.stack.pop()

    def pill(self):
        """the row the pill is on; among the controllers it is the pad that was pressed last"""
        if self.where != "pads":
            return self.focus
        return next((i for i, p in enumerate(self.facts.players) if p[0] == self.last_pad), None)

    def press(self, name, repeat=False, pad=None):
        self.last_pad = pad or self.last_pad
        if name == "home":
            return None if repeat else "close"
        if name == "back":
            if len(self.stack) == 1:
                return "close"
            self.stack.pop()
            return None
        rows = self.page().rows
        if self.where == "pads" or not rows:
            return None
        at = self.stack[-1]
        at[1] = min(at[1], len(rows) - 1)
        row = rows[at[1]]
        if name in ("up", "down"):
            to = at[1] + (1 if name == "down" else -1)
            # held, it stops at the end
            at[1] = min(max(to, 0), len(rows) - 1) if repeat else to % len(rows)
            return None
        if name in ("left", "right"):
            return ("volume", 5 if name == "right" else -5) if row.key == "volume" else None
        if name != "ok" or row.key == "volume":
            return None
        if row.key == "minutes":
            self.stack.pop()
            return ("timer", self.facts.choices[at[1]] if at[1] < len(self.facts.choices) else 0)
        if row.key == "no":
            self.stack.pop()
            return None
        if row.key == "yes":
            return "yes-" + self.where
        if row.key in ("sleep", "pads", *ASKS):
            first = 1 if row.key in ASKS else 0  # a second press by mistake must not do it
            if row.key == "sleep" and self.facts.minutes and self.facts.chosen in self.facts.choices:
                first = self.facts.choices.index(self.facts.chosen)
            self.stack.append([row.key, first])
            return None
        return "close" if row.key == "resume" else row.key


# ---- the program


def main():
    lock = process.only_copy(LOCK)
    # one runs already: the service stops trying
    if not lock:
        return 3
    qt.screen()
    x11.wait()
    places.mend()
    from PyQt5 import QtWidgets

    app = QtWidgets.QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    # the kernel frees the pads and the guard lets the game go on
    signal.signal(signal.SIGTERM, signal.SIG_DFL)

    # never go on half alive over a held game
    def fail(kind, error, trace):
        sys.__excepthook__(kind, error, trace)
        os._exit(1)

    sys.excepthook = fail
    program = build(app)  # noqa: F841 (must stay alive)
    return app.exec_()


def build(app):
    """the program, for an application that is there already"""
    from PyQt5 import QtCore, QtGui
    import draw

    Qt = QtCore.Qt
    now = time.monotonic
    ms = lambda s: max(0, int(s * 1000))
    later = QtCore.QTimer.singleShot

    class Over(qt.window()):
        """a window that shows what `paint` draws, in px of 1080p"""

        def __init__(self, paint):
            super().__init__()
            self.paint, self.unit = paint, 1.0
            self.setCursor(Qt.BlankCursor)

        def paintEvent(self, _):
            q = QtGui.QPainter(self)
            q.scale(self.unit, self.unit)
            self.paint(q)
            q.end()

    class Program(QtCore.QObject):
        def __init__(self):
            super().__init__()
            self.pads, self.ears = pads.Pads(), {}
            # who plays; whose controller has just gone, and who of them was playing; for whom the panel is open
            self.hands, self.seats = seats.Hands(), seats.Seats()
            self.left, self.missing, self.played, self.off = [], set(), set(), set()
            self.quits, self.typed = -seats.QUITS, None
            self.panel = self.hold = self.volume = self.game = None
            self.phase, self.after, self.picture = "off", None, None
            self.ending, self.pill, self.glide = False, None, None
            # the panel, the controls picture, the notice
            self.slide, self.shown, self.note = (motion.Slide(1e9) for _ in range(3))
            # what is below the picture; is Kodi being opened?
            self.under, self.strength, self.leaving = None, 0.0, False
            # a held game's picture without the panel; does the sheet show it, under the panel?
            self.clean, self.still = None, False
            self.window, self.sheet = Over(self.paint), Over(self.paint_card)
            self.card = Over(lambda q: draw.notice(q, *self.words))
            self.words = ("", "", "sleep")  # the last one is the picture, and whose notice it is
            self.sleep = sleep_timer()
            self.timer = self.sleep.Timer() if self.sleep else None

            def clock(what, once=False, exact=False):
                t = QtCore.QTimer(self)
                t.setSingleShot(once)
                t.setTimerType(Qt.PreciseTimer if exact else Qt.CoarseTimer)
                t.timeout.connect(what)
                return t

            self.frames, self.second = clock(self.frame, exact=True), clock(self.look)
            self.again, self.alone = clock(self.repeat, True, True), clock(self.waited, True, True)
            self.nap, self.rest, self.scan = clock(self.slept, True), clock(self.idle, True), clock(self.found, True)
            self.touches, self.miss = clock(lambda: self.hands.look()), clock(self.missed, True)
            self.tells, self.told = clock(self.tell, True), clock(self.untell, True)
            self.held = None  # the direction that is held
            self.watch = QtCore.QFileSystemWatcher([pads.INPUT], self)
            self.watch.directoryChanged.connect(lambda _: self.scan.start(200))
            self.found()
            self.healer = clock(self.heal)
            self.heal()

        def heal(self):
            """a game that ended while it was mute would stay so the next time"""
            if self.phase != "off":
                return
            if places.heal():
                self.healer.start(HEAL * 1000)
            else:
                self.healer.stop()

        # ---- pads

        def found(self):
            """pads that woke up or went to sleep"""
            new, gone = self.pads.scan()
            for pad in gone:
                self.forget(pad)
            for pad in new:
                pad.calm = seats.Calm(now()) if self.phase == "open" else None
                ear = self.ears[pad] = QtCore.QSocketNotifier(pad.fd, QtCore.QSocketNotifier.Read, self)
                ear.activated.connect(lambda _, p=pad: self.heard(p))
                if self.phase == "open":
                    self.take(pad)
                elif self.warns():
                    pad.listen("keys")
            gone, self.left = self.left, []
            if new or gone:
                self.seat(*({p.path: p.name for p in some if "gamecube" not in p.name.lower()} for some in (gone, new)))
            if (new or gone) and self.panel:
                self.panel.facts.players = self.players()
                self.fresh()
                self.window.update()

        def seat(self, gone, new):
            """who has lost a controller in the middle of a game, and who has one again. An adapter for GameCube
            controllers is not one: a game takes it to itself"""
            if not len(self.pads):
                self.touches.stop()
            elif not self.touches.isActive():
                self.touches.start(seats.EVERY * 1000)
            place, game = places.look()
            if place == "game":
                self.seats.of((game.pid, game.players))
                its = self.seats.change(gone, new)
                self.missing |= set(its)
                self.played |= {n for n, path in its.items() if self.hands.plays(path)}
                if its:
                    self.miss.start(ms(seats.BLINK))
                if any(path not in self.seats.at for path in new):
                    self.tells.start(ms(max(seats.BLINK, seats.JOINS - process.age(game.pid))))
            self.hands.look() if len(self.pads) else self.hands.rest()

        def missed(self):
            """it is still away: does the game wait for it?"""
            if self.phase == "closing":
                self.miss.start(300)
                return
            numbers, played, self.missing, self.played = self.missing, self.played, set(), set()
            place, game = places.look()
            if (
                place != "game"
                or settings.get("controller_off") != "pause"
                or process.off("quick-panel")
                or self.ending
                or self.goes(game)
                or process.age(game.pid) < seats.STARTS
                or not places.can_wait(game)
            ):
                return
            self.off |= seats.waits(numbers, self.seats, played, self.hands.types(), self.padless(game))
            if self.off and self.phase == "open" and self.only_card:
                # the controls, straight from the game: nobody would see what has happened
                off = set(self.off)
                self.close(lambda: (self.off.update(off), self.open("lost")))
            elif self.off and self.phase == "open":
                self.fresh()
                self.window.update()
            elif self.off:
                self.open("lost")

        # ---- somebody who is late

        def goes(self, game):
            """is it on its way out? The keys that quit were meant for it, and not for the one before"""
            return now() - self.quits < min(seats.QUITS, process.age(game.pid))

        def late(self, game):
            """[controllers] that came on after the game was started: it does not know them. Empty when there is no way in:
            it cannot be started again as it was, or no more can play"""
            if game:
                self.seats.of((game.pid, game.players))
            if (
                not game
                or not game.plain
                or not game.players
                or self.padless(game)
                or not places.can_wait(game)
                or "exit" not in places.knows()[1]
                or len(self.seats.at) >= self.most(game)
            ):
                return []
            return [p for p in self.pads if p.path not in self.seats.at and "gamecube" not in p.name.lower()]

        def padless(self, game):
            return seats.padless(game.system, seats.most(places.picked(game)[1]))

        def most(self, game):
            return seats.most(places.picked(game)[1]) or seats.MOST

        def tell(self):
            place, game = places.look()
            late = self.late(game) if place == "game" and not self.goes(game) else []
            # nobody covers the sleep timer's notice; with the panel open its row says it
            if not late or self.phase != "off" or self.ending or self.warns() or process.off("quick-panel"):
                return
            keys = pads.opens(late[0].homes, known.kind(first=os.path.basename(late[0].path)))
            self.words = "Controller %d can join" % (len(self.seats.at) + 1), keys + ", then Restart", "pads"
            self.show_notice()
            self.told.start(ms(seats.TOLD))

        def untell(self):
            if self.words[2] == "pads" and self.card.isVisible() and self.note.phase != "out":
                self.note.go(now())
                self.move()

        def forget(self, pad):
            ear = self.ears.pop(pad, None)
            if ear:
                ear.setEnabled(False)
                ear.deleteLater()
                pad.close()
                self.left.append(pad)
            # not a newer one in the same place: when a controller is set up in the menu all are opened anew
            if self.pads.all.get(pad.path) is pad:
                del self.pads.all[pad.path]
            # its release never comes
            if self.held and self.held[1] is pad:
                self.held = None
                self.again.stop()

        def take(self, pad):
            try:
                pad.grab()
                pad.buttons = pads.Buttons(pad.down(), pad.codes, pad.homes)
                for code, value in pad.ways().items():
                    pad.buttons.feed(pads.ABS, code, value, *pad.ranges[code][:2])
            except OSError:
                self.forget(pad)

        def free(self, pad, presses):
            try:
                pad.give_back(presses, "keys")
                # it came up in this very moment
                if pad.combo.phase == "passed" and pad.combo.home not in pad.down():
                    pad.combo.reset()
                if pad.combo.phase != "passed" and not self.warns():
                    pad.listen("home")
            except OSError:
                self.forget(pad)

        def heard(self, pad):
            try:
                events = pad.read()
            except OSError:
                self.forget(pad)
                self.scan.start(200)
                return
            for kind, code, value in events:
                # the notice: whoever presses is awake
                if self.warns() and not self.ending and kind == pads.KEY and value == 1:
                    self.more()
                    if self.phase == "open":
                        pad.buttons.old.add(code)
                        continue
                if self.phase == "open":
                    b = pad.buttons
                    holds = pad.calm and bool(b.old or any(b.held.values()))
                    said = b.feed(kind, code, value, *pad.ranges.get(code, (-32768, 32767, 0))[:2])
                    acts = kind == pads.KEY and value == 1 or kind == pads.ABS and pad.moved(code, value)
                    if pad.calm and pad.calm.busy(now(), acts, holds):
                        continue
                    if acts:
                        pad.calm = None
                    if said:
                        self.pressed(*said, pad)
                elif self.phase == "off" and not self.ending:
                    self.combination(pad, kind, code, value)

        def combination(self, pad, kind, code, value):
            if kind == pads.ABS:
                if pad.combo.phase != "armed" or not pad.moved(code, value):
                    return
                code, value = 0, 1
            elif kind != pads.KEY or value == 2:
                return
            if code == pad.codes.start and value and pad.combo.home is not None:
                self.quits = now()
            if code in pad.homes and value and process.off("quick-panel"):
                pad.combo.reset(code)
                return
            wanted = (
                ("panel", "card") if code != pad.codes.r1 or controls_button() and self.controls_now() else ("panel",)
            )
            if (
                code == pad.codes.start
                and value
                and pad.combo.home is not None
                and places.look()[0] == "game"
                and places.deaf()
            ):
                wanted += ("quit",)
            was = pad.combo.phase
            self.obey(pad, pad.combo.feed(code, bool(value), now(), wanted))
            if was == "passed" and pad.combo.phase == "idle":
                self.free(pad, True)

        def obey(self, pad, what):
            if what in ("arm", "watch"):
                home = pad.combo.home
                try:
                    pad.grab() if what == "arm" else pad.listen("keys")
                    down = pad.down()
                except OSError:
                    self.forget(pad)
                    return
                if home not in down:  # a quick tap: it is up already
                    self.obey(pad, pad.combo.feed(home, False, now()))
                    if what == "watch":
                        self.free(pad, True)
                    return
                if what == "arm":
                    self.alone.start(ms(pads.ALONE) + 5)
                # pressed in the same moment. Where the game has the buttons too, one that is held since before is the
                # game's
                for code in down - {home} if what == "arm" else ():
                    if self.phase == "off":
                        self.combination(pad, pads.KEY, code, 1)
            elif what == "pass":
                self.free(pad, True)
            elif what == "quit":
                pad.combo.reset(pad.combo.home)
                self.free(pad, False)
                places.hotkey("exit")
            elif what:
                self.open(what, pad)

        def waited(self):
            # all pads are ours now; closed() starts them afresh
            if self.phase != "off":
                return
            for pad in list(self.pads):
                self.obey(pad, pad.combo.tick(now()))

        def controls_now(self):
            kind, game = places.look()
            return controls(game) if kind == "game" else None

        def players(self):
            return [(p.path, pads.short(p.name), p.battery()) for p in self.pads]

        # ---- open and close

        def open(self, what, pad=None):
            """what: "panel", "card" for the controls straight away, or "lost": a controller has gone off, and nobody has
            pressed anything"""
            place, self.game = places.look() if not self.leaving else (None, None)  # Kodi is on its way
            # over there Kodi's own counts
            if place == "kodi" and self.timer:
                self.timer.set(0, now())
                self.arrange()
            look.refresh()
            if place == "game":
                self.seats.of((self.game.pid, self.game.players))
            hold = places.Hold(self.game) if what == "lost" and place == "game" else None
            if not place or what == "lost" and not (hold and hold.held):
                self.game = None
                self.off.clear()
                if pad:
                    pad.combo.reset(pad.combo.home)
                    self.free(pad, False)
                return
            # should it hang from here on, in the menu or over Kodi, nobody else would free the pads
            self.guard(HANGS)
            for each in list(self.pads):
                self.take(each)
            self.untell()
            self.hold = hold or (places.Hold(self.game) if self.game else None)
            self.typed = None
            self.volume = places.Volume(place == "kodi")
            found = controls(self.game) if self.game else None
            # the one that has opened it
            surprise = os.access(places.SURPRISE, os.X_OK)
            self.held_one = known.kind(first=os.path.basename(pad.path) if pad else "")
            self.panel = Panel(
                Facts(
                    place,
                    self.game.name if self.game else "",
                    places.knows()[1] if self.game else (),
                    bool(found),
                    bool(self.hold and self.hold.held),
                    online=bool(self.game and self.game.online),
                    players=self.players(),
                    surprise=surprise,
                    kodi_sleep=self.kodi_sleep() if place == "kodi" else "",
                    kodi=place != "menu" or places.kodi_opens(),
                    letters=self.held_one.printed,
                    seated=self.seats.all,
                    keeps=bool(self.game) and places.saving() == "quit",
                )
            )
            self.opened = now()
            self.phase, self.after, self.only_card, self.found_card, self.on_page = (
                "open",
                None,
                what == "card",
                found,
                "main",
            )
            self.picture = None
            self.fresh()
            self.panel.stack[0][1] = 0  # only now are all rows there
            # who is late has only one thing to do here
            if self.panel.facts.joins and pad and pad.path not in self.seats.at:
                self.panel.stack[0][1] = next(i for i, r in enumerate(self.panel.main().rows) if r.key == "join")
            self.pill, self.glide = self.panel.pill(), None
            area = app.primaryScreen().geometry()
            self.area = area
            self.window.unit = unit = area.height() / 1080 * draw.larger(self.panel.page())
            self.window.resize(int(round(draw.WIDE * unit)), area.height())
            self.window.move(area.x() + area.width(), area.y())
            self.second.start(1000)
            self.rest.start(LEFT_OPEN * 1000)
            if place == "kodi" and pad:
                # its own panel comes at home, and would lie half behind this one. Once more a little later, for who presses both at once
                for ms in 0, 400:
                    later(ms, lambda: self.phase == "open" and places.home_menu_closes())
            stands = bool(self.hold and self.hold.held) and not self.only_card
            black = stands and x11.composited()
            self.clean = app.primaryScreen().grabWindow(0) if stands and (found or black) else None
            # as uncover() does it, from the start
            if black:
                self.still, self.under, self.strength = True, self.clean, 0.0
                self.sheet.unit = 1.0
                self.sheet.setGeometry(area)
                self.sheet.show()
            if self.only_card:
                self.show_card()
                return
            self.window.show()
            self.window.raise_()
            self.slide.start(now())
            self.move()
            # it is there from now on: what comes in first may still have been meant for the game
            for each in self.pads if what == "lost" else ():
                each.calm = seats.Calm(now())

        def kodi_sleep(self):
            text = places.kodi_timer()
            return text if text is None or len(text) < 8 else ""

        def fresh(self):
            """the facts that change while it is open"""
            f, row = self.panel.facts, self.panel.lies()
            f.lost = tuple(sorted(self.off & set(self.seats.free)))
            late = len(self.late(self.game))
            f.joins = late and min(late + len(self.seats.at), self.most(self.game))
            f.clock = time_of_day()
            f.volume = self.volume.level
            f.choices = ()
            on = sleep_timer()
            if on and not self.timer:
                self.sleep, self.timer = on, on.Timer()
            if on:
                f.choices, f.minutes, f.chosen = self.sleep.CHOICES, self.timer.left(now()), self.timer.chosen
                f.ends = self.sleep.ends(time_of_day(time.time() + self.timer.at - now())) if self.timer.at else ""
            self.panel.stay(row)
            self.fit()
            if self.panel.pill() != self.pill and not self.glide:
                self.pill = self.panel.pill()

        def fit(self):
            """a row that comes, or a longer title: all of it still has to end above the hints. It only gets smaller while it is open"""
            if not self.window.isVisible():
                return
            unit = self.area.height() / 1080 * draw.larger(self.panel.page())
            if unit < self.window.unit - 0.001:
                self.window.unit = unit
                wide = int(round(draw.WIDE * unit))
                # in one step, or a strip at the edge is free until the next frame
                right = self.area.x() + self.area.width()
                x = right - int(round(wide * self.slide.part(now())))
                self.window.setGeometry(x, self.area.y(), wide, self.area.height())
                self.move()

        def close(self, after=None):
            """the game goes on at once, the pads go back when the last button is up. A controls picture goes first,
            then the panel"""
            if self.phase != "open":
                return
            self.phase, self.after, self.until = "closing", after, now() + LET_GO
            self.held = None
            self.again.stop()
            self.rest.stop()
            if self.typed:
                self.typed.close()
                self.typed = None
            self.volume.keep()
            if self.hold:
                self.hold.go()
            self.shown.go(now())
            self.move()

        def closed(self):
            self.phase, after, self.after = "off", self.after, None
            self.second.stop()
            self.panel = self.hold = self.game = self.picture = self.clean = None
            self.off.clear()
            for pad in list(self.pads):
                try:
                    down = pad.down()
                    home = next((h for h in pad.homes if h in down), None)
                except OSError:
                    self.forget(pad)
                    continue
                pad.combo.reset(home)
                self.free(pad, False)
            self.guard(0)
            self.heal()
            if after:
                after()

        def frame(self):
            t = now()
            if self.sheet.isVisible() and not self.still:
                part = self.shown.part(t)
                if part != self.strength:
                    self.strength = part
                    self.sheet.update()
                if self.shown.phase == "off":
                    self.uncover(t)
            elif self.phase == "closing":
                self.slide.go(t)
            if self.window.isVisible():
                x = self.area.x() + self.area.width() - int(round(self.window.width() * self.slide.part(t)))
                if x != self.window.x():
                    self.window.move(x, self.area.y())
                if self.slide.phase == "off":
                    self.window.hide()
            if self.still and self.phase == "closing" and not self.window.isVisible():
                self.sheet.hide()
                self.still, self.under = False, None
            if self.card.isVisible():
                y = self.below - int(round(self.rise * self.note.part(t)))
                if y != self.card.y():
                    self.card.move(self.card.x(), y)
                if self.note.phase == "off":
                    self.card.hide()
            if self.glide:
                a, b, since = self.glide
                g = motion.ease((t - since) / GLIDE)
                self.pill = a + (b - a) * g
                self.window.update()
                if g >= 1:
                    self.glide, self.pill = None, b
            if self.phase == "closing":
                if (
                    not self.window.isVisible()
                    and not self.sheet.isVisible()
                    and (t > self.until or all(self.is_quiet(p) for p in list(self.pads)))
                ):
                    self.closed()
            if (
                self.phase != "closing"
                and not self.glide
                and not any(s.moves for s in (self.slide, self.shown, self.note))
            ):
                self.frames.stop()
                self.draw_ahead()

        def move(self):
            self.frames.start(motion.frame(app.primaryScreen().refreshRate()))

        def is_quiet(self, pad):
            try:
                return pad.quiet()
            except OSError:
                return True

        def look(self):
            """once a second while it is open"""
            if self.phase != "open":
                return
            self.guard(HANGS)
            alive = self.game.there() if self.game else places.look()[0] == self.panel.facts.place
            # a key of the keyboard lets the game go on, too, when it stands still because of a controller. Not one that
            # was meant for the game
            if (self.off or not len(self.pads)) and not self.typed:
                self.typed = touch.Keys()
            typed = self.typed and self.typed.pressed() and now() - self.opened > 2 * seats.CALMS
            if not alive or (self.hold and not self.hold.beat()) or typed:
                self.close()
                return
            was = self.panel.page()
            self.fresh()
            # the sleep timer's last minute: the next press is for it, so it has to be seen. Only it, or it would be covered for a moment
            if self.card.isVisible():
                self.card.raise_()
            else:
                (self.sheet if self.sheet.isVisible() and not self.still else self.window).raise_()
            if self.panel.page() != was:
                self.window.update()

        def idle(self):
            if not (self.hold and self.hold.held):
                self.close()

        # ---- presses

        def pressed(self, name, down, pad):
            if not down:
                if self.held and self.held[0] == name:
                    self.held = None
                    self.again.stop()
                return
            self.rest.start(LEFT_OPEN * 1000)
            if self.sheet.isVisible() and self.shown.phase in ("in", "stay"):
                if name in ("ok", "back", "home"):
                    self.close() if self.only_card or name == "home" else self.hide_card()
                return
            if name in ("up", "down", "left", "right"):
                self.held, self.from_ = (name, pad), self.volume.level
                self.again.start(ms(REPEAT))
            self.do(self.panel.press(name, False, pad.path))

        def repeat(self):
            if self.held and self.phase == "open":
                self.do(self.panel.press(self.held[0], True))
                self.again.start(ms(AGAIN))

        def do(self, what):
            to = self.panel.pill()
            if to != self.pill:
                if to is None or self.pill is None or self.panel.where != self.on_page or settings.calm():
                    self.pill, self.glide = to, None
                else:
                    self.glide = (self.pill, to, now())
                    self.move()
            self.on_page = self.panel.where
            if what:
                self.act(what)
            if self.panel:
                self.window.update()

        def act(self, what):
            if what == "close":
                self.close()
            elif what[0] == "volume":
                if what[1] > 0 and self.volume.level is not None and self.volume.level + 5 > self.from_ + LOUDER:
                    return
                self.volume.step(what[1])
                self.fresh()
                later(80, self.louder)
            elif what[0] == "timer":
                self.timer.set(what[1], now())
                self.arrange()
                self.fresh()
            elif what == "controls":
                self.show_card()
            elif what in ("save", "yes-load", "yes-quit"):
                # the game has to run again to hear it
                self.quits = now() if what == "yes-quit" else self.quits
                self.close()
                later(
                    300,
                    lambda: places.hotkey(
                        {"save": "save_state", "yes-load": "restore_state", "yes-quit": "exit"}[what]
                    ),
                )
            elif what == "yes-join":
                game, rom = self.game, places.picked(self.game)[0]
                self.quits = now()
                self.close()
                later(300, lambda: (places.hotkey("exit"), self.quitting(game, now(), lambda: self.anew(rom, now()))))
            elif what == "kodi-sleep":
                self.close(lambda: places.builtin("RunPlugin(plugin://plugin.video.fenlight/?mode=sleep_timer)"))
            elif what == "games":
                self.close(lambda: places.rpc(*places.to_games()))
            elif what == "surprise":
                self.close(lambda: places.run(places.SURPRISE))
            elif what == "kodi":
                self.close(self.open_kodi)
            elif what.startswith("yes-"):
                kodi = self.panel.facts.place == "kodi"
                self.close(lambda: places.power(what[4:], kodi))

        def louder(self):
            """the last step too, however long the sound server takes for the one before"""
            self.volume.send()
            if self.volume.next is not None and self.phase == "open":
                later(80, self.louder)

        def anew(self, rom, since):
            """the game has ended: once more, now with everybody. The menu needs a moment to see the controllers"""
            if places.menu_free():
                self.quits = -seats.QUITS
                later(700, lambda: places.menu_free() and places.launch(rom))
            elif now() - since < 10:
                later(300, lambda: self.anew(rom, since))

        def open_kodi(self):
            """as a person does it: back out of whatever is open, then the first line of the menu's main menu. Only the
            menu itself can start Kodi, it has to give the sound and the screen away. A page with Kodi's name lies over
            the way there. It goes before Kodi is asked for: a window over Kodi froze its start once, and the main menu
            has to be seen. If that does not come up, START is pressed once more, then B and START, and then no more:
            whatever is there can be seen, and nothing is chosen. In the list of consoles B itself opens a window ("Go
            to manufacturer"), which START only closes"""
            pad = next(iter(self.pads), None)
            if not pad:
                return
            ok, back, start = pad.codes.ok, pad.codes.back, pad.codes.start
            if places.menu.setting("InvertButtons") == "true":
                ok, back = back, ok

            def send(code, value):
                try:
                    pad.write([(pads.KEY, code, value)])
                except OSError:
                    pass

            def tap(code):
                # a game started meanwhile gets none of it
                if places.look()[0] == "menu":
                    send(code, 1)
                    later(60, lambda: send(code, 0))
                else:
                    self.leaving = False

            def choose(since, again):
                if not self.leaving:
                    return
                image = app.primaryScreen().grabWindow(0).toImage()
                if main_menu(lambda x, y: image.pixelColor(x, y).getRgb()[:3], self.area.height(), self.area.width()):
                    tap(ok)
                    self.leaving = False
                elif now() - since < MENU_UP:
                    later(50, lambda: choose(since, again))
                elif again:
                    for n, code in enumerate(again[0]):
                        later(n * 300, lambda code=code: tap(code))
                    later(len(again[0]) * 300, lambda: choose(now(), again[1:]))
                else:
                    self.leaving = False

            self.cover()
            for n in range(5):
                later(n * 210, lambda: tap(back))
            later(1050, lambda: tap(start))
            later(1610, lambda: (self.bare(), choose(now(), [[start], [back, start]])))

        def cover(self):
            """the page; the kernel ends this program if it hangs meanwhile, and the service starts it anew"""
            unit = self.area.height() / 1080
            wide = self.area.width() / unit
            self.picture = draw.picture(wide, 1080, lambda q: draw.kodi(q, wide, 1080), unit)
            self.leaving = True
            self.guard(4)
            self.lay()

        def bare(self):
            self.shown.drop()
            self.sheet.hide()
            self.under = None
            self.guard(0)

        def guard(self, seconds):
            # 0: no more
            if hasattr(signal, "alarm"):
                signal.alarm(seconds)

        # ---- the controls picture

        def draw_ahead(self):
            """once nothing moves: drawing it takes a moment"""
            if self.phase != "open" or self.picture or not self.found_card:
                return
            card, entry = self.found_card
            try:
                card.import_qt()
                self.picture = card.render(entry, self.area.width(), self.area.height(), its=self.held_one)
            except Exception:
                self.found_card = None  # no picture; the panel goes on

        def show_card(self):
            self.draw_ahead()
            if self.picture:
                self.lay()
            elif self.only_card:
                self.close()

        def lay(self):
            """the picture over the whole screen. Nothing can be see-through here, so it fades over a picture of what is
            below"""
            if self.still or not self.sheet.isVisible():
                self.under, self.strength = app.primaryScreen().grabWindow(0), 0.0
                # now, before it is on top: it shows no panel yet
                if self.still:
                    self.still = False
                    self.sheet.repaint()
                else:
                    self.sheet.unit = 1.0
                    self.sheet.setGeometry(self.area)
                    self.sheet.show()
            self.sheet.raise_()
            self.shown.start(now())
            self.move()

        def hide_card(self):
            self.shown.go(now())
            self.move()

        def uncover(self, t):
            """The picture has faded out. A game that stands still does not draw what was under it, and nobody else
            does: it would be black. So the sheet stays, under the panel, with the game's own picture, until the game
            has gone on"""
            if self.clean and (self.phase == "open" or t < self.until - LET_GO + AWAKE):
                self.still, self.under = True, self.clean
                self.window.raise_()
                self.sheet.update()
            else:
                self.sheet.hide()
                self.under = None

        def paint_card(self, q):
            if self.strength < 1:
                q.fillRect(self.sheet.rect(), QtGui.QColor(look.BG))
            if self.strength < 1 and self.under:
                q.drawPixmap(0, 0, self.under)
            if self.picture:
                q.setOpacity(self.strength)
                q.drawImage(0, 0, self.picture)

        def paint(self, q):
            if self.panel:
                self.last_page = (self.panel.page(), self.pill)
            draw.panel(q, *self.last_page, height=self.window.height() / self.window.unit)

        # ---- the sleep timer

        def arrange(self):
            """wake up when the timer has something to say, not before"""
            wait = self.timer.wait(now())
            if wait is None:
                self.nap.stop()
                self.hide_notice()
            else:
                self.nap.start(ms(wait) + 20)

        def slept(self):
            what = self.timer.look(now())
            place = places.look()[0] if what else None
            # switched off meanwhile; or Kodi has its own
            if what and (not sleep_timer() or place == "kodi"):
                self.timer.set(0, now())
                what = None
            # nothing to quit
            if what == "warn" and place != "game" and self.sleep.THEN != "off":
                self.timer.set(0, now())
                what = None
            if what == "warn":
                self.words = *self.sleep.words(place == "game" and bool(places.saving())), "sleep"
                self.show_notice()
            elif what == "end":
                self.hide_notice()
                self.end()
            self.arrange()

        def warns(self):
            """is the notice of the sleep timer up? Not on its way out: a press then is a press like any other"""
            return self.words[2] == "sleep" and self.card.isVisible() and self.note.phase != "out"

        def show_notice(self):
            look.refresh()
            area = app.primaryScreen().geometry()
            unit = self.card.unit = area.height() / 1080 * settings.larger()
            w, h = (int(round(v * unit)) for v in draw.NOTICE)
            edge = int(round(EDGE * unit))
            self.below, self.rise = area.y() + area.height(), h + edge
            if not self.card.isVisible():
                self.card.setGeometry(area.x() + area.width() - w - edge, self.below, w, h)
            self.card.setMask(draw.shape(w, h, 14 * unit))
            self.card.show()
            self.card.raise_()
            self.card.update()
            self.note.start(now())
            self.move()
            for pad in list(self.pads) if self.warns() else ():
                if not pad.grabbed:
                    self.listen(pad, "keys")

        def hide_notice(self):
            if not self.warns():
                return
            self.note.go(now())
            self.move()
            for pad in list(self.pads):
                if not pad.grabbed:
                    self.listen(pad, "home")

        def listen(self, pad, what):
            try:
                pad.listen(what)
            except OSError:
                self.forget(pad)

        def more(self):
            self.timer.more()
            self.hide_notice()
            self.arrange()

        def end(self):
            """save, quit, and turn off where that is asked for"""
            self.close()
            self.ending = True
            kind, game = places.look()
            if kind != "game":
                self.turn_off()
                return
            saves = places.saving() == "key"
            if saves:
                later(1000, lambda: places.hotkey("save_state"))
            later(
                4000 if saves else 1000,
                lambda: (places.hotkey("exit"), self.quitting(game, now(), lambda: later(2000, self.turn_off))),
            )

        def quitting(self, game, since, then):
            if game.there() and now() - since < 20:
                # it did not hear the key
                if 10 < now() - since < 11:
                    places.tell(places.family(game.pid), signal.SIGTERM)
                later(1000, lambda: self.quitting(game, since, then))
            else:
                then()

        def turn_off(self):
            self.ending = False
            if self.sleep.THEN == "off" and places.look()[0] == "menu":
                places.power("off", False)

    return Program()


# ---- pictures


def states():
    """(name, page, focus) of everything that can be seen"""

    def make(*presses, gone=(), **facts):
        p = Panel(Facts(**{"clock": "10:41 PM", "volume": 40, "choices": (15, 30, 60), **facts}))
        p.facts.lost = gone
        for name in presses:
            p.press(name, pad="b")
        return p.page(), p.pill()

    two = [("a", "8BitDo Ultimate 2C", ""), ("b", "8BitDo Ultimate 2C", "")]
    all_ = {"save_state", "restore_state", "exit"}
    game = dict(place="game", name="Super Metroid", keys=all_, card=True, held=True)
    menu = dict(place="menu", surprise=True)
    kodi = dict(place="kodi", volume=75)
    down = lambda n: ("down",) * n
    return [
        ("game", *make(**game)),
        ("game-volume", *make(*down(3), minutes=23, chosen=30, **game)),
        ("game-long-name", *make(**{**game, "name": places.title("Legend of Zelda, The - The Wind Waker (USA).gcz")})),
        ("game-controller-off", *make(gone=(2,), players=two[:1], seated=2, **game)),
        ("game-all-off", *make(gone=(1,), seated=1, **game)),
        ("game-late", *make("down", players=two, seated=1, joins=2, **game)),
        ("join", *make("down", "ok", players=two, seated=1, joins=2, **game)),
        ("join-goes-on", *make("down", "ok", players=two, seated=1, joins=2, keeps=True, **game)),
        ("game-no-states", *make(**{**game, "name": "Mario Kart DS", "keys": {"exit"}, "card": False})),
        ("online", *make(**{**game, "name": "Slippi", "card": False, "held": False, "online": True})),
        ("load", *make("up", "up", "ok", **game)),
        ("quit", *make("up", "ok", **game)),
        ("sleep", *make(*down(4), "ok", **game)),
        ("sleep-on", *make(*down(4), "ok", minutes=23, chosen=30, ends="Quits at 11:04 PM", **game)),
        ("menu", *make(**menu)),
        ("menu-no-surprise", *make(*down(3), **{**menu, "surprise": False})),
        ("controllers", *make(*down(2), "ok", "right", players=two, **menu)),
        (
            "controllers-battery",
            *make(
                *down(2),
                "ok",
                "right",
                players=[("a", "8BitDo Ultimate 2C", "80%"), ("b", "Xbox Wireless", "Low")],
                **menu,
            ),
        ),
        ("turn-off", *make("up", "ok", **menu)),
        ("restart", *make("up", "up", "ok", **menu)),
        ("kodi", *make(**kodi)),
        ("kodi-sleep", *make("down", kodi_sleep="11:15 PM", **kodi)),
    ]


def pictures(folder):
    qt.offscreen()
    from PyQt5.QtGui import QColor, QGuiApplication, QImage, QPainter

    app = QGuiApplication(["quick-panel"])  # noqa: F841 (must stay alive)
    import draw

    os.makedirs(folder, exist_ok=True)
    done = []
    for name, page, focus in states():
        img = draw.picture(draw.WIDE, draw.HIGH, lambda q: draw.panel(q, page, focus))
        img.save("%s/%s.png" % (folder, name))
        done.append(img)
    sys.path.append(os.path.join(os.path.dirname(HERE), "sleep-timer"))
    import timer  # noqa: E702

    says = [(*timer.words(saves), "sleep") for saves in (True, False)] + [
        ("Controller 2 can join", "Home + minus, then Restart", "pads")
    ]
    notes = [draw.picture(*draw.NOTICE, lambda q, words=words: draw.notice(q, *words)) for words in says]
    for img, name in zip(notes, ("notice-saves", "notice", "notice-late")):
        img.save("%s/%s.png" % (folder, name))
    across = 5
    gap = 24
    down = -(-(len(done) + len(notes)) // across)
    k = 0.6
    w, h = draw.WIDE * k, draw.HIGH * k
    sheet = QImage(int(across * (w + gap) + gap), int(down * (h + gap) + gap), QImage.Format_RGB32)
    sheet.fill(QColor(0, 0, 0))
    q = QPainter(sheet)
    q.setRenderHint(QPainter.SmoothPixmapTransform)
    for i, each in enumerate(done + notes):
        x, y = gap + (i % across) * (w + gap), gap + i // across * (h + gap)
        q.save()
        q.translate(x, y)
        q.scale(k, k)
        q.drawImage(0, 0, each)
        q.restore()
    q.end()
    sheet.save(folder + "/sheet.png")
    return 0


if __name__ == "__main__":
    sys.exit(pictures(sys.argv[2]) if sys.argv[1:2] == ["--png"] and len(sys.argv) > 2 else main())
