#!/usr/bin/env python3
"""The controller check: who plays, the held start, the second start. Nothing here starts a game: launcher, menu and devices are stand-ins."""

import http.server
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(TOP, "controls-card")
sys.path.insert(0, HERE)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import card  # noqa: E402
import players  # noqa: E402
from forest import touch  # noqa: E402
from players import Player  # noqa: E402

try:
    import PyQt5  # noqa: F401

    HAVE_QT = True
except ImportError:
    HAVE_QT = False
LINUX = bool(shutil.which("setsid")) and os.path.isdir("/proc/self")
PAD, GUITAR = "8BitDo Ultimate 2C Wireless Controller", "RedOctane Guitar Hero X-plorer"


def line(*names, more=()):
    """a launcher's command line, as the menu writes it"""
    words = ["/usr/bin/python", "/usr/bin/emulatorlauncher"]
    for n, name in enumerate(names, 1):
        words += [
            "-p%dindex" % n,
            str(n - 1),
            "-p%dguid" % n,
            "03",
            "-p%dname" % n,
            name,
            "-p%ddevicepath" % n,
            "/dev/input/event%d" % (n + 20),
        ]
    return words + ["-system", "nes", "-rom", "/userdata/roms/nes/a.nes", *more]


class Order(unittest.TestCase):
    def test_as_the_launcher_has_it(self):
        self.assertEqual(
            players.order(line(GUITAR, PAD, PAD), "/nowhere"),
            [
                Player(1, "Guitar", device="event21"),
                Player(2, "8BitDo Ultimate 2C", device="event22"),
                Player(3, "8BitDo Ultimate 2C", device="event23"),
            ],
        )
        self.assertEqual(players.order(line()), [])
        self.assertEqual(len(players.order(line(*[PAD] * 8), "/nowhere")), 4)

    def test_a_player_can_be_missing(self):
        words = [w.replace("-p1", "-p2") for w in line(PAD)]
        self.assertEqual(players.order(words, "/nowhere"), [Player(2, "8BitDo Ultimate 2C", device="event21")])
        self.assertFalse(
            players.wrong_guitar(players.order([w.replace("-p1", "-p2") for w in line(GUITAR)], "/nowhere"), "a")
        )

    def test_names(self):
        for name, want in (
            (PAD, "8BitDo Ultimate 2C"),
            ("Microsoft X-Box 360 pad", "Xbox 360"),
            ("CRKD Guitar 4748:1430", "Guitar"),
            ("USB Gamepad", "Controller"),
            ("Sony Interactive Entertainment DualSense Wireless Controller", "DualSense"),
            ("Nintendo Switch Pro Controller", "Nintendo Switch Pro"),
            ("", "Controller"),
            ("Wireless Controller", "PlayStation"),
            ("Sony Interactive Entertainment Wireless Controller", "PlayStation"),
        ):
            self.assertEqual(players.short(name), want)

    def test_only_a_guitar_that_is_in_the_way(self):
        guitar, pad = Player(1, "Guitar"), Player(1, "8BitDo")
        self.assertTrue(players.wrong_guitar([guitar], "/roms/snes/Mario.sfc"))
        self.assertFalse(players.wrong_guitar([guitar], "/roms/ps2/Guitar Hero II (USA).chd"))
        self.assertFalse(players.wrong_guitar([pad, Player(2, "Guitar")], "/roms/snes/Mario.sfc"))
        self.assertFalse(players.wrong_guitar([], "/roms/snes/Mario.sfc"))

    def test_rows(self):
        four = [Player(n, "8BitDo") for n in (1, 2, 3, 4)]
        self.assertEqual(players.rows(four), [([1, 2, 3, 4], "8BitDo", None)])
        self.assertEqual(
            players.rows([Player(1, "a"), Player(2, "b"), Player(3, "a")]),
            [([1], "a", None), ([2], "b", None), ([3], "a", None)],
        )
        self.assertEqual(
            players.rows([Player(1, "a", 80), Player(2, "a"), Player(3, "a", 5)]),
            [([1], "a", 80), ([2], "a", None), ([3], "a", 5)],
        )

    @unittest.skipUnless(LINUX, "links")
    def test_battery(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/hid/input/input7/event7")
            os.makedirs(d + "/hid/power_supply/pad")
            os.makedirs(d + "/class/event7")
            os.symlink(d + "/hid/input/input7", d + "/class/event7/device")
            self.assertIsNone(players.battery("/dev/input/event7", d + "/class"))
            for text, want in (("83\n", 83), ("250", 100), ("?", None)):
                with open(d + "/hid/power_supply/pad/capacity", "w") as f:
                    f.write(text)
                self.assertEqual(players.battery("/dev/input/event7", d + "/class"), want)

    def test_awake(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(players.awake(d + "/c13_*"))
            for name, text in (("c13_64", "E:ID_INPUT=1\nE:ID_INPUT_KEY=1\n"), ("c13_65", "E:ID_INPUT_MOUSE=1\n")):
                with open(os.path.join(d, name), "w") as f:
                    f.write(text)
            self.assertFalse(players.awake(d + "/c13_*"))
            with open(os.path.join(d, "c13_66"), "w") as f:
                f.write("E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n")
            self.assertTrue(players.awake(d + "/c13_*"))

    def test_who_is_asked(self):
        for system in ("nes", "ps2", "gamecube", "prboom", "fbneo", "saturn", "ps3"):
            self.assertTrue(players.needs_one(system, card.mapping()), system)
        for system in ("kodi", "flatpak", "ports", "steam", "moonlight", "scummvm", ""):
            self.assertFalse(players.needs_one(system, card.mapping()), system)
        for rom in (r"/userdata/roms/steam/Don\'t\ Starve.steam", "/userdata/roms/steam/Not known.steam"):
            self.assertTrue(players.needs_one("steam", card.mapping(), rom), rom)
        # Steam itself: with a mouse, or to sign in
        self.assertFalse(players.needs_one("steam", card.mapping(), "/userdata/roms/steam/Steam.steam"))
        # the online games are ports: no question, no picture
        self.assertFalse(players.needs_one("nes", {"nes": {"buttons": {}}}))
        self.assertIsNone(card.load("ports", "sh"))

    @unittest.skipUnless(LINUX, "pipes")
    def test_keys(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkfifo(d + "/event1")
            keys = players.Keys(d + "/event*")
            out = os.open(d + "/event1", os.O_WRONLY)
            send = lambda *e: os.write(out, b"".join(touch.EVENT.pack(0, 0, *x) for x in e))
            # let go, held, a scan code, louder, a finger on a controller's touch pad, the end of a report
            send((1, 30, 0), (1, 30, 2), (4, 4, 1), (1, 115, 1), (1, 330, 1), (1, 325, 1), (0, 0, 0))
            self.assertFalse(keys.pressed())
            send((1, 28, 1))
            self.assertTrue(keys.pressed())
            self.assertFalse(keys.pressed())
            os.close(out)
            keys.close()


class SecondStart(unittest.TestCase):
    def go(self, words, stop=lambda pid: True, free=lambda: True, launch=None):
        self.asked = []
        return players.start_again(
            "/x/a.nes",
            find=lambda: words and (7, words),
            stop=stop,
            free=free,
            launch=launch or self.asked.append,
            settle=0,
        )

    def test_again(self):
        self.assertEqual(self.go(line()), "again")
        self.assertEqual(self.asked, ["/x/a.nes"])

    def test_nothing_to_do(self):
        self.assertEqual(
            self.go(line(PAD), stop=lambda pid: self.fail("stopped a game that has its controllers")), "fine"
        )
        self.assertEqual(self.asked, [])

    STATE = "/userdata/saves/nes/1942 (JU).state"

    def test_what_the_player_chose_is_left_to_the_player(self):
        for more in (
            ("-autosave", "1", "-state_slot", "4", "-state_file", self.STATE + "1"),
            ("-autosave", "1", "-state_file", self.STATE),
            ("-state_filename", self.STATE + "1"),
            # "New game": a plain start would load what was saved
            ("-state_slot", "4", "-autosave", "0"),
            ("-autosave", "0"),
            ("-netplaymode", "client"),
        ):
            self.assertEqual(self.go(line(more=more)), "stopped", more)
            self.assertEqual(self.asked, [], more)

    def test_an_ordinary_start_with_autosave(self):
        for more in (
            ("-autosave", "1", "-state_slot", "3"),
            ("-autosave", "1", "-state_slot", "3", "-state_file", self.STATE + ".auto"),
            ("-state_slot", "3", "-state_file", self.STATE + ".auto"),
            ("-state_slot", "0"),
        ):
            self.assertEqual(self.go(line(more=more)), "again", more)
            self.assertEqual(self.asked, ["/x/a.nes"], more)

    def test_failures(self):
        def refused(rom):
            raise OSError("404")

        def broken(rom):
            raise UnicodeEncodeError("utf-8", "x", 0, 1, "a name that is not text")

        self.assertEqual(self.go(line(), launch=refused), "stopped")
        self.assertEqual(self.go(line(), launch=broken), "stopped")
        self.assertEqual(self.go(line(), stop=lambda pid: False), "failed")
        self.assertEqual(self.asked, [])
        # the player was quicker
        answers = iter((True, False))
        self.assertEqual(self.go(line(), free=lambda: next(answers)), "stopped")
        self.assertEqual(self.asked, [])

    @unittest.skipUnless(LINUX, "processes")
    def test_a_real_launcher(self):
        with tempfile.TemporaryDirectory() as d:
            path = d + "/emulatorlauncher"
            with open(path, "w") as f:
                f.write("import time; time.sleep(20)")
            p = subprocess.Popen([sys.executable, path, "-system", "nes", "-rom", "/x/a.nes"])
            try:
                # a game may run here too: look at this one only
                os.makedirs(d + "/proc")
                os.symlink("/proc/%d" % p.pid, d + "/proc/%d" % p.pid)
                self.assertTrue(players.until(lambda: players.launcher(d + "/proc"), 3))
                pid, words = players.launcher(d + "/proc")
                self.assertEqual((pid, players.after(words, "-rom"), players.order(words)), (p.pid, "/x/a.nes", []))
                threading.Thread(target=p.wait, daemon=True).start()  # as the shell above it does
                self.assertTrue(players.stop(p.pid))
                self.assertEqual(p.wait(), -signal.SIGTERM)
            finally:
                p.kill()


@unittest.skipUnless(HAVE_QT, "no PyQt5 here")
class Pictures(unittest.TestCase):
    SETS = (
        [Player(1, "8BitDo Ultimate 2C")],
        [Player(n, "8BitDo Ultimate 2C") for n in (1, 2, 3, 4)],
        [Player(1, "Guitar"), Player(2, "8BitDo Ultimate 2C")],
        [
            Player(1, "Guitar"),
            Player(2, "8BitDo Ultimate 2C", 80),
            Player(3, "DualSense", 100),
            Player(4, "Nintendo Switch Pro and more", 5),
        ],
        [
            Player(1, "8BitDo Ultimate 2C", 80),
            Player(2, "Xbox 360"),
            Player(3, "Some very long controller name", 100),
            Player(4, "DualSense", 5),
        ],
    )

    @classmethod
    def setUpClass(cls):
        card.import_qt()
        cls.app = card.QGuiApplication.instance() or card.QGuiApplication(["test"])

    def test_marks_clear_of_every_card(self):
        for name, entry in card.mapping().items():
            if not card.load(name):
                continue
            texts = card.Layout(entry).labels
            for who in self.SETS:
                marks = card.Marks(who, players.wrong_guitar(who, "x"))
                for m in marks.labels:
                    self.assertGreaterEqual(m.px, 26)
                    self.assertTrue(
                        96 <= m.rect.left() and m.rect.right() <= card.LEFT_X + 1 and m.rect.top() >= 54, m.text
                    )
                    for t in texts:
                        self.assertFalse(m.rect.adjusted(-4, -2, 4, 2).intersects(t.rect), (name, m.text, t.text))

    def test_marks_clear_of_the_guitar(self):
        import guitar

        texts, _, _ = guitar.sheet(card, "Guitar Hero II")
        for who in self.SETS:
            for m in card.Marks(who, most=2).labels:
                for t in texts:
                    self.assertFalse(m.rect.intersects(t.rect), (m.text, t.text))

    def test_they_are_drawn(self):
        entry = card.load("snes")
        bare, one, two = (card.render(entry, who=who, rom="x") for who in ([], self.SETS[0], self.SETS[2]))
        self.assertNotEqual(bare, one)
        self.assertNotEqual(one, two)
        self.assertEqual(one.pixelColor(100, 96).name(), card.GREEN.lower())

    def test_the_question(self):
        img = card.render("question", its=card.KINDS["8bitdo"])
        green = lambda x, y: img.pixelColor(round(card.sx(x)), round(card.sy(y))).name() == card.GREEN.lower()
        self.assertTrue(green(-30, 200))  # home
        for x, y in ((-190, 550), (398, 190), (-402, 290)):
            self.assertFalse(green(x, y))


HELD = """if 1:
    import os, sys, time, card
    from PyQt5 import QtCore, QtWidgets
    sys.excepthook = lambda *e: (sys.__excepthook__(*e), os._exit(3))
    p, how, start = card.players, %r, time.monotonic()
    said = lambda *w: print(round(time.monotonic() - start, 1), *w, file=sys.stderr, flush=True)
    p.awake = lambda: how == "awake" and time.monotonic() > start + 1
    p.launcher = lambda *a: (1, %r) if not card.os.path.exists(card.AGAIN) else None
    class Keys:
        def pressed(self): return how == "key" and time.monotonic() > start + 1
        def close(self): pass
    p.Keys = Keys
    def again(rom):
        assert os.path.exists(card.AGAIN) and rom == "/x/a b.nes", rom
        said("again"); time.sleep(.5); os.remove(card.AGAIN); return "again"
    p.start_again = again
    p.WAIT_S = 2
    card.LONGEST_MS = 1500
    card.import_qt()
    render = card.render
    from PyQt5 import QtCore, QtWidgets
    def cut():
        w = next(w for w in QtWidgets.QApplication.topLevelWidgets() if hasattr(w, "turned")); assert w.old is None, "two pages over each other"
    def drawn(entry, w, h, who=(), rom="", its=None):
        if entry != "question" and not who: QtCore.QTimer.singleShot(0, cut)
        said("picture", entry if entry == "question" else entry["name"], len(who)); return render(entry, w, h, who, rom, its)
    card.render = drawn
    card.show(card.load("nes"), lambda w, h: set(), set(), "/x/a b.nes", card.Hold(lambda: (said("go"), card.let_go())))
    said("end", os.path.exists(card.AGAIN))
"""


@unittest.skipUnless(HAVE_QT and LINUX, "needs PyQt5 and Linux")
class HeldWindow(unittest.TestCase):
    def held(self, how):
        with tempfile.TemporaryDirectory() as d:
            done = subprocess.run(
                [sys.executable, "-c", HELD % (how, line(PAD, PAD))],
                cwd=HERE,
                capture_output=True,
                text=True,
                timeout=25,
                env=dict(os.environ, CONTROLS_CARD_PID=d + "/pid", CONTROLLER_CHECK_OFF=d + "/off"),
            )
        said = [x for x in done.stderr.splitlines() if "raise()" not in x]
        self.assertEqual(done.returncode, 0, said)
        return [x.split(" ", 1)[1] for x in said], [float(x.split(" ", 1)[0]) for x in said]

    def test_a_controller_comes_on(self):
        said, at = self.held("awake")
        self.assertEqual(sorted(said[:4]), sorted(["picture question 0", "go", "again", "picture NES 0"]))
        self.assertEqual(said[4:], ["picture NES 2", "end False"])
        self.assertTrue(1 <= at[said.index("go")] < 1.6, at)
        self.assertLess(at[-1], 6)

    def test_a_key(self):
        said, at = self.held("key")
        self.assertEqual(said, ["picture question 0", "go", "picture NES 0", "picture NES 2", "end False"])
        self.assertTrue(1 <= at[1] < 1.6, at)

    def test_nobody(self):
        said, at = self.held("nothing")
        self.assertEqual(said[1], "go")
        self.assertTrue(2 <= at[1] < 3, at)


CARD = """import os, sys, time
open(os.environ["STUB_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
how = os.environ.get("HOW")
if "--check" in sys.argv: print("none" if os.path.exists(os.path.dirname(sys.argv[0]) + "/none") else "card"); sys.exit()
if "--hold" in sys.argv:
    if how == "crash": sys.exit(1)
    time.sleep(60 if how == "stuck" else .6)
    if how == "again": open(os.environ["CONTROLS_CARD_PID"] + ".again", "w").write("%d\\n" % os.getpid())
    n = os.open(os.devnull, os.O_WRONLY); os.dup2(n, 1)
time.sleep(30)
"""


@unittest.skipUnless(LINUX, "needs Linux")
class Hook(unittest.TestCase):
    """controls-card.sh with a stand-in for card.py and a folder for udev's"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.addCleanup(self.clean)
        at = lambda n: os.path.join(self.dir, n)
        self.log, self.pid, self.off = at("log"), at("pid"), at("check.off")
        for name, text in (("card.py", CARD), ("players.py", ""), ("c13:64", "E:ID_INPUT_KEY=1\n")):
            with open(at(name), "w") as f:
                f.write(text)
        self.env = dict(
            os.environ,
            CONTROLS_CARD_DIR=self.dir,
            CONTROLS_CARD_OFF=at("off"),
            CONTROLS_CARD_PID=self.pid,
            STUB_LOG=self.log,
            CONTROLLER_CHECK_OFF=self.off,
            CONTROLLER_CHECK_UDEV=self.dir,
        )

    def clean(self):
        for p in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open("/proc/%s/cmdline" % p) as f:
                    if self.dir + "/card.py" in f.read():
                        os.kill(int(p), signal.SIGKILL)
            except OSError:
                pass

    def hook(self, *args, how=""):
        start = time.monotonic()
        done = subprocess.run(
            ["sh", os.path.join(HERE, "controls-card.sh"), *args],
            env=dict(self.env, HOW=how),
            capture_output=True,
            timeout=30,
        )
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))
        return time.monotonic() - start

    def pick(self, how=""):
        return self.hook("pick", "/userdata/roms/nes/a.nes", how=how)

    def started(self):
        players.until(lambda: os.path.exists(self.log) and os.path.getsize(self.log), 3)
        with open(self.log) as f:
            return f.read().splitlines()

    def card_pid(self):
        with open(self.pid) as f:
            return int(f.read())

    def test_awake_is_not_held(self):
        with open(os.path.join(self.dir, "c13:80"), "w") as f:
            f.write("E:ID_INPUT_JOYSTICK=1\n")
        took = min(self.pick() for _ in range(5))
        print("\nhook with a controller awake: %.0f ms" % (took * 1000), file=sys.stderr)
        self.assertLess(took, 0.05 if not os.environ.get("SLOW") else 1)
        self.assertNotIn("nes --hold", self.started())

    def test_held_until_the_card_says_so(self):
        self.assertTrue(0.6 <= self.pick() < 2)
        self.assertEqual(self.started(), ["nes --hold"])
        # and the card is still up
        pid = self.card_pid()
        self.assertFalse(players.gone(pid))
        self.hook("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/a.nes")
        self.assertFalse(players.gone(self.card_pid()))
        self.assertEqual(self.started()[0], "nes --hold")
        self.hook("gameStop")
        self.assertTrue(players.until(lambda: players.gone(pid), 3))

    def test_the_launcher_waits_too(self):
        """the menu starts the launcher beside its game-start scripts, so the launcher's own hook has to wait"""
        asking = threading.Thread(target=self.pick)
        asking.start()
        self.assertTrue(players.until(lambda: os.path.exists(self.pid + ".held"), 2))
        start = time.monotonic()
        self.hook("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/a.nes")
        took = time.monotonic() - start
        asking.join()
        self.assertTrue(0.4 < took < 2, took)
        self.assertFalse(os.path.exists(self.pid + ".held"))
        self.hook("gameStop")
        # left by a box that was cut off
        with open(self.pid + ".held", "w"):
            pass
        start = time.monotonic()
        self.hook("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/a.nes")
        self.assertLess(time.monotonic() - start, 0.5)

    def test_a_start_that_is_done_again_keeps_its_card(self):
        """this console has no card (stub.check says so), but the card has yet to start the game once more"""
        with open(os.path.join(self.dir, "none"), "w"):
            pass
        asking = threading.Thread(target=self.pick, args=("again",))
        asking.start()
        self.assertTrue(players.until(lambda: os.path.exists(self.pid + ".held"), 2))
        self.hook("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/a.nes")
        asking.join()
        time.sleep(0.6)
        self.assertFalse(players.gone(self.card_pid()))
        os.remove(self.pid + ".again")
        self.hook("gameStop")

    def test_quit_while_it_asks(self):
        asking = threading.Thread(target=self.pick, args=("stuck",))
        asking.start()
        self.assertTrue(players.until(lambda: os.path.exists(self.pid + ".held"), 2))
        launcher = threading.Thread(
            target=self.hook, args=("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/a.nes")
        )
        launcher.start()
        time.sleep(0.5)
        self.hook("gameStop")
        launcher.join(3)
        self.assertFalse(launcher.is_alive())
        time.sleep(0.4)
        # no second card over the menu
        self.assertFalse(os.path.exists(self.pid))
        self.assertEqual(self.started(), ["nes --hold"])
        asking.join(25)

    def test_a_card_that_crashes_does_not_hold(self):
        self.assertLess(self.pick("crash"), 1)

    def test_a_card_that_hangs(self):
        took = self.pick("stuck")
        self.assertTrue(19.5 < took < 20.5, took)

    def test_not_asked(self):
        for name in ("check.off", "off"):
            with open(os.path.join(self.dir, name), "w"):
                pass
            self.assertLess(self.pick(), 0.5)
            os.remove(os.path.join(self.dir, name))
        os.remove(os.path.join(self.dir, "players.py"))
        self.assertLess(self.pick(), 0.5)
        with open(os.path.join(self.dir, "players.py"), "w"):
            pass
        # nobody knows: go on
        self.env["CONTROLLER_CHECK_UDEV"] = self.dir + "/none"
        self.assertLess(self.pick(), 0.5)

    def test_the_card_stays_through_a_second_start(self):
        self.pick("again")
        pid = self.card_pid()
        mark = self.pid + ".again"
        self.assertTrue(os.path.exists(mark))
        # the menu's game-end
        self.hook("gameStop")
        self.assertFalse(players.gone(pid))
        self.assertTrue(os.path.exists(mark))
        # the second start
        self.assertLess(self.pick("again"), 0.5)
        self.assertFalse(os.path.exists(mark))
        self.assertFalse(players.gone(pid))
        self.assertEqual(self.started(), ["nes --hold"])
        self.hook("gameStop")
        self.assertFalse(os.path.exists(self.pid))

    def test_an_old_mark_is_nothing(self):
        for text in ("999999999\n", "", "abc\n", "%d\n" % os.getpid()):
            with open(self.pid + ".again", "w") as f:
                f.write(text)
            self.assertGreater(self.pick(), 0.5)
            self.assertFalse(os.path.exists(self.pid + ".again"))


SHIM = """import os, sys, time
sys.path.insert(0, %r)
import card
from forest import menu, qt
log = open(os.environ["STUB_LOG"], "a", buffering=1)
sys.excepthook = lambda *e: (sys.__excepthook__(*e), print("error", e, file=log), os._exit(3))
card.qt.screen, card.windows, menu.URL = qt.offscreen, lambda: (lambda w, h: set()), os.environ["MENU"]
card.players.UDEV, card.LONGEST_MS = os.environ["CONTROLLER_CHECK_UDEV"] + "/c13:*", 2500
class Keys:             # the keyboards here belong to someone
    def pressed(self): return False
    def close(self): pass
card.players.Keys = Keys
def mine():             # and so may a game that runs here: only the stand-in may be stopped
    for pid in filter(str.isdigit, os.listdir("/proc")):
        words = [w.decode() for w in card.process.words(pid)]
        if words[1:2] == [os.environ["CONTROLS_CARD_DIR"] + "/emulatorlauncher"]: return int(pid), words
again, card.players.launcher = card.players.start_again, mine
card.players.start_again = lambda rom: (lambda how: (print("second start:", how, file=log), how)[1])(again(rom))
render = card.render
card.render = lambda entry, w, h, who=(), rom="", its=None: (print("picture", entry if entry == "question" else entry["name"], len(who), file=log), render(entry, w, h, who, rom, its))[1]
sys.exit(card.main(sys.argv[1:]))
"""


@unittest.skipUnless(HAVE_QT and LINUX, "needs PyQt5 and Linux")
class Whole(unittest.TestCase):
    """the real hook and the real card, offscreen, between a stand-in menu and a stand-in launcher"""

    @staticmethod
    def end(p):
        p.kill()
        p.wait()

    def test_from_asleep_to_two_players(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        said, asked, running = [], [], []
        for name, text in (
            ("card.py", SHIM % HERE),
            ("players.py", ""),
            ("c13:64", "E:ID_INPUT_KEY=1\n"),
            ("emulatorlauncher", "import time; time.sleep(30)"),
        ):
            with open(os.path.join(d, name), "w") as f:
                f.write(text)

        class Web(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self, text):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(text)

            def do_GET(self):
                self.answer(b'{"path": "x"}' if running else b'{"msg":"NO GAME RUNNING"}')

            def do_POST(self):
                asked.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
                self.answer(b"OK")

        web = http.server.HTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        env = dict(
            os.environ,
            CONTROLS_CARD_DIR=d,
            CONTROLS_CARD_OFF=d + "/off",
            CONTROLS_CARD_PID=d + "/pid",
            STUB_LOG=d + "/log",
            CONTROLLER_CHECK_OFF=d + "/check.off",
            CONTROLLER_CHECK_UDEV=d,
            MENU="http://127.0.0.1:%d" % web.server_port,
        )
        hook = lambda *a: subprocess.run(
            ["sh", os.path.join(HERE, "controls-card.sh"), *a], env=env, timeout=30, check=True
        )
        rom = r"/userdata/roms/nes/1942\ \(JU\).nes"

        def game(names):
            """as the menu does it: the command line is made first, then the scripts run, then the launcher, then the
            scripts again"""
            words = [sys.executable, d + "/emulatorlauncher"] + line(*names)[2:]
            start = time.monotonic()
            hook("pick", rom)
            said.append(time.monotonic() - start)
            running.append(1)
            return subprocess.Popen(words)

        def lines():
            with open(d + "/log") as f:
                return f.read().splitlines()

        def wake():
            with open(d + "/c13:80", "w") as f:
                f.write("E:ID_INPUT_JOYSTICK=1\n")

        threading.Timer(1.5, wake).start()
        first = game([])
        self.addCleanup(self.end, first)
        self.assertTrue(1.4 < said[0] < 3, said)
        self.assertTrue(players.until(lambda: first.poll() is not None, 5), lines())
        self.assertEqual(first.poll(), -signal.SIGTERM)
        # game-end, then the menu is back
        hook("gameStop")
        running.clear()
        self.assertTrue(players.until(lambda: asked, 5))
        self.assertEqual(asked, ["/userdata/roms/nes/1942 (JU).nes"])
        second = game([PAD, PAD])
        self.addCleanup(self.end, second)
        self.assertLess(said[1], 0.3)
        with open(d + "/pid") as f:
            pid = int(f.read())
        self.assertTrue(players.until(lambda: len(lines()) == 4, 4), lines())
        self.assertIsNone(second.poll())
        self.assertFalse(os.path.exists(d + "/pid.again"))
        self.assertTrue(players.until(lambda: players.gone(pid), 6))
        self.assertEqual(
            sorted(lines()), ["picture NES 0", "picture NES 2", "picture question 0", "second start: again"]
        )
        self.assertEqual(len(asked), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
