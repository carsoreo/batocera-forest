#!/usr/bin/env python3
"""The controls card. CardTests and ShowTests need PyQt5 (offscreen, no window). HookTests start and stop only their own stand-in for card.py, with every path faked."""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "controls-card")
sys.path.insert(0, HERE)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import card  # noqa: E402
from forest import families, qt  # noqa: E402

with open(os.path.join(HERE, "mapping.json"), encoding="utf-8") as f:
    SYSTEMS = json.load(f)
WITH_CARD = [s for s in SYSTEMS if card.load(s)]

try:
    import PyQt5  # noqa: F401

    HAVE_QT = True
except ImportError:
    HAVE_QT = False


class RuleTests(unittest.TestCase):
    def test_wii_games_with_a_layout_of_their_own(self):
        with tempfile.NamedTemporaryFile("w", suffix=".conf", delete=False, encoding="utf-8") as f:
            f.write(
                'wii.tv_mode=1\nwii["Kirby\'s [K].wbfs"].controller_mode=side\nwii["Galaxy .wbfs"].use_pad_profiles=1\nwii["Other.wbfs"].tv_mode=0\n'
            )
        self.addCleanup(os.remove, f.name)
        for rom, want in (
            (r"/userdata/roms/wii/Kirby\'s\ \[K\].wbfs", "wii:side"),
            ("/userdata/roms/wii/Kirby's [K].wbfs", "wii:side"),
            (r"/userdata/roms/wii/Galaxy\ .wbfs", "wii:nunchuk"),
            ("/userdata/roms/wii/Other.wbfs", "wii"),
            ("/userdata/roms/wii/New.wbfs", "wii"),
        ):
            self.assertEqual(card.variant(rom, f.name), want, rom)
        self.assertEqual(card.variant("/x/a.wbfs", "/nowhere"), "wii")

    def test_a_steam_game_has_its_own_entry(self):
        """by the name of its file, as the menu writes the path for a shell and as Batocera hands it over"""
        for rom, want in (
            (r"/userdata/roms/steam/Don\'t\ Starve.steam", "steam/Don't Starve"),
            ("/userdata/roms/steam/Don't Starve.steam", "steam/Don't Starve"),
            (r"/userdata/roms/steam/Hotline\ Miami\ 2\ Wrong\ Number.steam", "steam/Hotline Miami 2 Wrong Number"),
            ("Terraria.steam", "steam/Terraria"),
            (r"/userdata/roms/steam/A\ \(b\)\ \&\ c.\ d.steam", "steam/A (b) & c. d"),
            ("/userdata/roms/steam/Steam.steam", "steam/Steam"),
            ("", "steam"),
        ):
            self.assertEqual(card.key("steam", rom), want, rom)
        self.assertEqual(card.key("nes", "/userdata/roms/nes/a.nes"), "nes")
        self.assertEqual(card.key("wii", "/x/a.wbfs", "/nowhere"), "wii")
        self.assertEqual(
            card.load(card.key("steam", r"/userdata/roms/steam/Don\'t\ Starve\ Together.steam"), "steam")["name"],
            "Don't Starve Together",
        )
        for rom in ("", "/userdata/roms/steam/Steam.steam", "/userdata/roms/steam/No Such Game.steam"):
            self.assertIsNone(card.load(card.key("steam", rom), "steam"), rom)

    def test_steam_entries(self):
        games = {n: e for n, e in SYSTEMS.items() if n.startswith("steam/")}
        self.assertEqual(len(games), 15)
        for name, e in games.items():
            self.assertNotRegex(name[6:], r'[<>:"/\\|?*]', "no file can have this name")
            self.assertEqual((e["emulator"], e["hotkeys"]), ("steam", [["home + start", "Quit"]]), name)
            self.assertEqual(e["sure"], "open" not in e, name)

    def test_check_goes_by_the_game(self):
        for rom, says in (
            (r"/userdata/roms/steam/Slay\ the\ Spire\ 2.steam", "card"),
            ("/userdata/roms/steam/Slay the Spire 2.steam", "card"),
            ("/userdata/roms/steam/Steam.steam", "no card"),
            ("/userdata/roms/steam/X.steam", "no card"),
            ("", "no card"),
        ):
            done = subprocess.run(
                [sys.executable, os.path.join(HERE, "card.py"), "--check", "steam", "steam"],
                env=dict(os.environ, CONTROLS_CARD_ROM=rom),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual((done.stdout, done.stderr), (says + "\n", ""), rom)

    def test_who_gets_a_card(self):
        for name, e in SYSTEMS.items():
            self.assertEqual(bool(card.load(name)), e["sure"] is True and bool(e["buttons"]), name)
        self.assertIsNone(card.load("kodi"))
        self.assertIsNone(card.load("no-such-system"))

    def test_other_emulator_gets_none(self):
        self.assertIsNotNone(card.load("psx", "libretro"))
        self.assertIsNone(card.load("psx", "duckstation"))

    def test_the_emulator_that_batocera_takes(self):
        """is known before the launcher says it: from batocera.conf, else from what Batocera comes with"""
        with tempfile.TemporaryDirectory() as d:
            conf, arch, all_ = d + "/batocera.conf", d + "/arch.yml", d + "/all.yml"
            for p, text in (
                (
                    conf,
                    '#n64.emulator=x\nn64.emulator=libretro\nn64["Kart 64.z64"].emulator=mupen64plus\nsnes.emulator=auto\n',
                ),
                (arch, "nds:\n  core: a\nps2:\n  emulator: pcsx2\n"),
                (
                    all_,
                    "n64:\n  emulator: wrong\n  core: w\nnds:\n  emulator: libretro\n  core: desmume\nsnes:\n  emulator: libretro\n  core: snes9x\nps2:\n  emulator: other\n",
                ),
            ):
                with open(p, "w") as f:
                    f.write(text)
            for system, rom, want in (
                ("n64", "/userdata/roms/n64/Other.z64", ("libretro", "")),
                ("n64", r"/userdata/roms/n64/Kart\ 64.z64", ("mupen64plus", "")),
                ("nds", "", ("libretro", "a")),
                ("ps2", "", ("pcsx2", "")),
                ("snes", "", ("libretro", "snes9x")),
                ("3do", "", ("", "")),
            ):
                self.assertEqual(card.emulator_of(system, rom, conf, (arch, all_)), want, system)
            self.assertEqual(card.emulator_of("n64", conf=d + "/none", defaults=()), ("", ""))

    def test_fits_the_controller(self):
        """a console's own controller, one without the second pair of shoulder buttons, and one with few buttons"""
        kinds = card.KINDS
        cube = kinds["gamecube"]._replace(
            has=frozenset("south east west north l1 r1 select start dpad lstick rstick".split())
        )
        few = kinds["plain"]._replace(has=frozenset("south east start lstick l1 r1".split()))
        does = lambda system, its, *a: card.fit(card.load(system, *a), its)["buttons"]
        self.assertEqual(does("gamecube", cube)["r1"], "R")
        self.assertEqual(does("gamecube", kinds["xbox"]), SYSTEMS["gamecube"]["buttons"])
        self.assertEqual(
            does("gamecube", few),
            {"south": "B", "east": "A", "l1": "L", "r1": "R", "start": "Start", "lstick": "Stick"},
        )
        [
            self.assertEqual(
                (does("n64", kinds["n64"], emulator)["north"], does("n64", kinds["n64"], emulator)["select"]),
                ("C up", "Z"),
            )
            for emulator in ("mupen64plus", "libretro")
        ]
        self.assertNotIn("l3", does("ps2", kinds["n64"]))
        self.assertEqual(does("n64", few, "libretro")["l1"], "Z")
        self.assertEqual(does("snes", cube)["select"], "Select")
        for name, e in SYSTEMS.items():
            for one in (e, *e.get("also", {}).values()):
                self.assertLessEqual(
                    {k for more in (one.get("with", {}), one.get("without", {})) for b in more.values() for k in b},
                    set(families.PLACES),
                )
                self.assertLessEqual(set(one.get("with", {})), set(kinds), name)

    def test_the_same_console_with_another_emulator(self):
        for system, emulator, core, button in (
            ("n64", "libretro", "x", "Hold: C buttons"),
            ("n64", "mupen64plus", "x", None),
            ("nds", "melonds", "melonds", None),
            ("nds", "libretro", "desmume", "Tap"),
            ("nds", "libretro", "melonds", "Screens"),
        ):
            self.assertEqual(card.load(system, emulator, core=core)["buttons"].get("r2"), button, (emulator, core))
        self.assertIsNone(card.load("nds", "libretro", core="melondsds"))
        self.assertIsNone(card.load("nds", "libretro"))
        with unittest.mock.patch("os.path.exists", lambda p: p.endswith("nds.keys")):
            self.assertEqual(card.load("nds", "melonds")["buttons"]["r3"], "Tap")
        self.assertNotIn("rstick", card.load("nds", "melonds")["buttons"])
        self.assertIsNone(card.load("n64", "ares"))
        self.assertEqual(card.load("n64", "mupen64plus")["name"], "Nintendo 64")

    def test_broken_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.json")
            self.assertIsNone(card.load("nes", path=p))
            for text in ("{", '{"nes": 3}', '{"nes": {"sure": "false", "buttons": {"A": "B"}}}'):
                with open(p, "w") as f:
                    f.write(text)
                self.assertIsNone(card.load("nes", path=p), text)

    def test_every_button_name_is_known(self):
        known = set(families.PLACES)
        for name, e in SYSTEMS.items():
            for one in (e, *e.get("also", {}).values()):
                self.assertLessEqual(set(one["buttons"]), known, name)


@unittest.skipUnless(HAVE_QT, "no PyQt5 here")
class CardTests(unittest.TestCase):
    """Every system with buttons, also the ones that are not shown yet."""

    @classmethod
    def setUpClass(cls):
        card.import_qt()
        cls.app = card.QGuiApplication(["test"])
        cls.names = [n for n, e in SYSTEMS.items() if e["buttons"]]
        cls.layouts = {
            "%s %d on %s" % (n, i, kind): card.Layout({**e, **more}, its)
            for n, e in SYSTEMS.items()
            for i, more in enumerate(({}, *e.get("also", {}).values()))
            if e["buttons"]
            for kind, its in card.KINDS.items()
        }

    def test_fonts_found(self):
        card.make_font(30, True)
        card.make_font(30, False)
        self.assertEqual(set(qt._families), {"Regular", "Bold"})
        for name in qt._families.values():
            self.assertIn("Inter", name)

    def test_renders(self):
        for name, its in [(n, card.KINDS["8bitdo"]) for n in self.names] + [
            ("ps2", its) for its in card.KINDS.values()
        ]:
            img = card.render(SYSTEMS[name], its=its)
            self.assertEqual((img.width(), img.height()), (1920, 1080), name)
            colours = {img.pixelColor(x, y).name() for x in range(560, 1360, 8) for y in range(200, 900, 8)}
            self.assertIn(card.GREEN.lower(), colours, name)

    def test_used_buttons_are_lit(self):
        """A point inside each control is green when the system uses it, and not when it does not."""
        for name, its in (
            [(n, card.KINDS["8bitdo"]) for n in self.names]
            + [("ps2", its) for its in card.KINDS.values()]
            + [("snes", its) for its in card.KINDS.values()]
            + [("gamecube", card.KINDS["gamecube"])]
        ):
            shape = card.shapes.ALL[its.shape]
            layout = card.Layout(SYSTEMS[name], its)
            beside = {
                "gamecube": {"north": (-8, -42), "west": (-44, 9), "south": (-31, 0)},
                "n64": {"south": (-31, 0), "east": (-31, 0)},
            }.get(its.shape, {})
            usual = (-24, 0) if its.shape == "n64" else (-34, 0)
            at = {k: (x + beside.get(k, usual)[0], y + beside.get(k, usual)[1]) for k, (x, y) in shape.FACE.items()}
            at["dpad"] = shape.DPAD[:2]
            at.update(
                {
                    k: (x, y + 19 if shape.SMALL_R > 20 else y)
                    for k, (x, y) in {"select": shape.SELECT or (0, 0), "start": shape.START}.items()
                    if x or y
                }
            )
            at.update({place: (x + (44 if x > 0 else -40), y) for place, _, (x, y) in shape.shoulders()})
            img = card.render(SYSTEMS[name], its=its)
            for key, (x, y) in at.items():
                c = img.pixelColor(round(card.sx(x)), round(card.sy(y))).name()
                self.assertEqual(c == card.GREEN.lower(), key in layout.used, (name, its.shape, key))

    def test_other_screen_sizes(self):
        for w, h in ((3840, 2160), (1280, 720), (640, 480)):
            img = card.render(SYSTEMS["ps2"], w, h)
            self.assertEqual((img.width(), img.height()), (w, h))

    def test_inside_the_screen(self):
        safe = card.QRectF(96, 54, 1920 - 192, 1080 - 108)
        for name, lay in self.layouts.items():
            for r, what in [(t.rect, t.text) for t in lay.labels + lay.keys.texts] + [
                (k[2], k[1]) for k in lay.keys.keys
            ]:
                self.assertTrue(safe.contains(r), "%s: %s" % (name, what))

    def test_the_row_of_keys(self):
        """a button by its sign or letter, one beside the other, and as many as there are"""
        for name, lay in self.layouts.items():
            boxes = [k[2] for k in lay.keys.keys]
            for a, b in zip(boxes, boxes[1:]):
                self.assertGreater(b.left() - a.right(), 20, name)
            words = [t for t in lay.keys.texts if not any(b.contains(t.rect.center()) for b in boxes)]
            for t in words:
                self.assertFalse(any(b.adjusted(-4, 0, 4, 0).intersects(t.rect) for b in boxes), (name, t.text))
            self.assertLessEqual(sum(t.text != "+" for t in words), 4)
        said = lambda kind: [
            (what, place) for what, place, _ in card.Keys([("home + start", "Quit")], card.KINDS[kind]).keys
        ]
        self.assertEqual(said("8bitdo"), [("sign", "home"), ("sign", "start")])
        self.assertEqual(said("playstation"), [("cap", "home"), ("cap", "start")])  # nothing on its Options button
        self.assertEqual(said("gamecube"), [("ring", "select"), ("cap", "start")])  # Z, and a button without a sign
        self.assertEqual(said("xbox"), [("cap", "home"), ("sign", "start")])

    def test_the_hotkey_is_select(self):
        """the row says what has to be pressed, not what most controllers have"""
        for name, want in (("8bitdo", ("sign", "select")), ("xbox", ("sign", "select")), ("plain", ("cap", "select"))):
            its = card.KINDS[name]._replace(hot="select")
            row = card.Keys([("home + start", "Quit")], its)
            self.assertEqual(row.keys[0][:2], want, name)
            self.assertEqual(its.say("home + start"), "%s + %s" % (its.printed["select"], its.printed["start"]))

    def test_no_overlap(self):
        for name, lay in self.layouts.items():
            for i, a in enumerate(lay.labels):
                for b in lay.labels[i + 1 :]:
                    self.assertFalse(
                        a.rect.adjusted(-6, -3, 6, 3).intersects(b.rect), "%s: %s / %s" % (name, a.text, b.text)
                    )

    def test_labels_clear_of_the_pad(self):
        pads = {shape: s.outline() for shape, s in card.shapes.ALL.items()}
        for name, lay in self.layouts.items():
            pad = pads[lay.its.shape]
            for t in lay.labels:
                self.assertFalse(pad.intersects(t.rect), "%s: %s" % (name, t.text))

    def test_text_size(self):
        for name, lay in self.layouts.items():
            for t in lay.labels + lay.keys.texts:
                self.assertGreaterEqual(t.font.pixelSize(), 26, name)
        self.assertGreaterEqual(card.NOTE_PX, 26)  # the letters on the bumpers

    def test_leaders(self):
        def segments(line):
            return [(min(a, c), min(b, d), max(a, c), max(b, d)) for (a, b), (c, d) in zip(line, line[1:])]

        for name, lay in self.layouts.items():
            segs = [(i, s) for i, line in enumerate(lay.leaders) for s in segments(line)]
            for i, a in segs:
                self.assertTrue(a[0] == a[2] or a[1] == a[3], "%s: slanted line" % name)
                for t in lay.labels:
                    hit = card.QRectF(a[0], a[1] - 1, a[2] - a[0] + 1, a[3] - a[1] + 2)
                    self.assertFalse(hit.intersects(t.rect), "%s: line through %s" % (name, t.text))
                for j, b in segs:
                    if i < j:
                        meet = a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
                        self.assertFalse(meet, "%s: lines cross" % name)

    def test_every_button_is_labelled(self):
        for name, lay in self.layouts.items():
            shown = " | ".join(t.text for t in lay.labels)
            system, _, which = name.partition(" on ")[0].rpartition(" ")
            # these two have fewer
            for label in (
                SYSTEMS[system]["buttons"].values() if which == "0" and lay.its.shape not in ("gamecube", "n64") else ()
            ):
                self.assertIn(card.LONGER.get(label, label), shown, name)


@unittest.skipUnless(HAVE_QT, "no PyQt5 here")
class ShowTests(unittest.TestCase):
    def test_steam_stays_longer(self):
        self.test_window_life(6000)

    def test_window_life(self, stay=card.SHOW_MS):
        """The window code on the offscreen platform: about 4 s, fades, then a clean end."""
        code = """if 1:
            import sys, time, card
            from PyQt5 import QtCore, QtWidgets
            sys.excepthook = lambda *e: (sys.__excepthook__(*e), card.os._exit(3))
            card.import_qt()
            shots = []
            def shoot():
                w = QtWidgets.QApplication.topLevelWidgets()[0]
                f, a = w.windowFlags(), QtCore.Qt
                assert f & a.WindowDoesNotAcceptFocus
                assert f & a.BypassWindowManagerHint and f & a.WindowStaysOnTopHint
                assert w.testAttribute(a.WA_ShowWithoutActivating)
                # isActiveWindow() proves nothing here: offscreen activates every window
                img = w.grab().toImage()
                shots.append(max(img.pixelColor(x, y).lightness() for x in range(0, img.width(), 3)
                                 for y in range(0, img.height(), 3)))
            class App(QtWidgets.QApplication):
                def __init__(self, a):
                    super().__init__(a)
                    self.t = QtCore.QTimer(interval=20, timeout=shoot)
                    self.t.start()
            QtWidgets.QApplication = App
            t = time.time()
            card.show(card.load("ps2"), None, set(), stay=STAY)
            print(time.time() - t, shots[0], max(shots), shots[-1])
        """
        done = subprocess.run(
            [sys.executable, "-c", code.replace("STAY", str(stay))],
            cwd=HERE,
            capture_output=True,
            text=True,
            timeout=20,
        )
        said = done.stderr.splitlines()
        no_raise = "This plugin does not support raise()"  # offscreen says so on every attempt
        self.assertEqual((done.returncode, [x for x in said if x != no_raise]), (0, []))
        self.assertGreater(said.count(no_raise), 20)  # the card keeps putting itself on top
        took, first, most, last = map(float, done.stdout.split())
        self.assertTrue(stay / 1000 - 0.1 < took < stay / 1000 + 2, took)
        self.assertGreater(most, 200)
        self.assertLess(first, most)
        self.assertLess(last, most)


@unittest.skipUnless(hasattr(signal, "alarm"), "needs Linux")
class LimitTests(unittest.TestCase):
    """A card that hangs is ended by the timer, or by the kernel if Python itself is stuck."""

    def hang(self, how):
        code = (
            "import card, ctypes, time; card.import_qt = lambda: None; card.show = lambda *e: %s; "
            "card.main(['nes'])" % how
        )
        start = time.time()
        done = subprocess.run([sys.executable, "-c", code], cwd=HERE, capture_output=True, timeout=30)
        return time.time() - start, done.returncode

    def test_waiting(self):
        took, code = self.hang("time.sleep(60)")
        self.assertTrue(19.5 < took < 22, took)
        self.assertEqual(code, 0)

    def test_stuck_in_c(self):
        took, code = self.hang("ctypes.PyDLL(None).sleep(60)")
        self.assertTrue(20.5 < took < 24, took)
        self.assertEqual(code, -signal.SIGALRM)


STUB = """import os, sys, time
open(os.environ["STUB_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
time.sleep(20)
"""


class GuitarTests(unittest.TestCase):
    def test_the_name(self):
        import guitar

        for rom, name in (
            (r"/userdata/roms/ps2/Guitar\ Hero\ II\ \(USA\).chd", "Guitar Hero II"),
            ("/x/Guitar Hero 3 - Legends of Rock.wbfs", "Guitar Hero 3"),
            ("/x/Guitar Hero - Aerosmith (USA).iso", "Guitar Hero"),
            ("/x/Air Guitar.iso", "Guitar"),
        ):
            self.assertEqual(guitar.title(rom), name)

    def test_only_with_a_guitar(self):
        import guitar

        for text, there in (
            ('N: Name="RedOctane Guitar Hero X-plorer"\n', True),
            ('N: Name="8BitDo Ultimate 2C Wireless Controller"\nS: Sysfs=/guitar\n', False),
            ("", False),
        ):
            with tempfile.NamedTemporaryFile("w", delete=False) as f:
                f.write(text)
            self.addCleanup(os.remove, f.name)
            self.assertIs(guitar.connected(f.name), there)
        self.assertFalse(guitar.connected("/nowhere"))

    @unittest.skipUnless(HAVE_QT, "no PyQt5 here")
    def test_nothing_overlaps_and_all_is_on_the_screen(self):
        card.import_qt()
        import guitar

        app = card.QGuiApplication.instance() or card.QGuiApplication(["t"])
        texts, _, keys = guitar.sheet(card, "Guitar Hero II")
        texts += keys.texts
        self.assertTrue(app)
        for i, a in enumerate(texts):
            self.assertGreaterEqual(a.px, 26)
            self.assertTrue(
                0 < a.rect.left() and a.rect.right() < 1920 and 0 < a.rect.top() and a.rect.bottom() < 1080, a.text
            )
            for b in texts[i + 1 :]:
                self.assertFalse(a.rect.intersects(b.rect), (a.text, b.text))


@unittest.skipUnless(shutil.which("setsid") and os.path.isdir("/proc/self"), "needs Linux")
class HookTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log, self.pid, self.off = (os.path.join(self.dir, n) for n in ("log", "pid", "off"))
        with open(os.path.join(self.dir, "card.py"), "w") as f:
            f.write(STUB)
        self.env = dict(
            os.environ,
            CONTROLS_CARD_DIR=self.dir,
            CONTROLS_CARD_OFF=self.off,
            CONTROLS_CARD_PID=self.pid,
            STUB_LOG=self.log,
        )
        self.mine = []

    def tearDown(self):
        for pid in self.mine:
            if self.alive(pid):
                os.kill(pid, signal.SIGKILL)
        shutil.rmtree(self.dir)

    def hook(self, *args, env=None):
        start = time.time()
        # Pipes on purpose: a card that kept them open would block this call.
        done = subprocess.run(
            ["sh", os.path.join(HERE, "controls-card.sh"), *args], env=env or self.env, capture_output=True, timeout=10
        )
        self.took = time.time() - start
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""))

    def started(self):
        for _ in range(100):
            if os.path.exists(self.log) and os.path.getsize(self.log):
                with open(self.pid) as f:
                    self.mine.append(int(f.read()))
                return self.mine[-1]
            time.sleep(0.02)
        self.fail("card.py was not started")

    @staticmethod
    def alive(pid):
        try:
            with open("/proc/%d/stat" % pid) as f:
                return f.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False

    def gone(self, pid):
        for _ in range(100):
            if not self.alive(pid):
                return True
            time.sleep(0.02)
        return False

    def test_start_and_stop(self):
        self.hook("gameStart", "snes", "libretro", "snes9x", "/roms/A b (USA) $x.sfc")
        self.assertLess(self.took, 0.05 if not os.environ.get("SLOW") else 1)
        pid = self.started()
        with open(self.log) as f:
            self.assertEqual(f.read(), "snes libretro snes9x\n")
        self.assertEqual(os.getsid(pid), pid)
        self.assertEqual({os.readlink("/proc/%d/fd/%d" % (pid, n)) for n in (0, 1, 2)}, {"/dev/null"})
        self.hook("gameStop", "snes", "libretro", "snes9x", "/roms/x")
        self.assertTrue(self.gone(pid))
        self.assertFalse(os.path.exists(self.pid))

    def test_second_start_replaces_the_first(self):
        self.hook("gameStart", "snes", "libretro", "snes9x", "x")
        first = self.started()
        os.remove(self.log)
        self.hook("gameStart", "nes", "libretro", "nestopia", "x")
        second = self.started()
        self.assertTrue(self.gone(first))
        self.assertTrue(self.alive(second))

    def test_picked_in_the_menu(self):
        """EmulationStation comes first, with the path as a shell would need it; Batocera's own call then changes
        nothing"""
        self.hook("pick", r"/userdata/roms/nes/1942\ \(JU\).nes")
        first = self.started()
        self.hook("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/1942 (JU).nes")
        time.sleep(1)
        with open(self.log) as f:
            self.assertEqual(f.read().split()[0], "nes")
        self.hook("gameStop")
        self.assertTrue(self.gone(first))

    def test_the_check_knows_the_game(self):
        """without the path a Steam game would have no card, and the one that is up would go"""
        with open(os.path.join(self.dir, "card.py"), "w") as f:
            f.write(
                'import os, sys\nif "--check" in sys.argv: print("card" if os.environ.get("CONTROLS_CARD_ROM", "").endswith("/Don\'t Starve.steam") else "no card"); sys.exit()\n'
                + STUB
            )
        self.hook("pick", r"/userdata/roms/steam/Don\'t\ Starve.steam")
        pid = self.started()
        self.hook("gameStart", "steam", "steam", "steam", "/userdata/roms/steam/Don't Starve.steam")
        time.sleep(1)
        self.assertTrue(self.alive(pid))
        self.hook("gameStart", "steam", "steam", "steam", "/userdata/roms/steam/Other.steam")
        self.assertTrue(self.gone(pid))

    def test_a_rom_from_elsewhere_waits_for_batocera(self):
        self.hook("pick", "/media/usb/roms/nes/a.nes")
        time.sleep(0.5)
        self.assertFalse(os.path.exists(self.log))

    def test_skips(self):
        self.hook("gameStart", "kodi", "kodi", "kodi", "x")
        self.hook("gameStart")
        self.hook()
        self.hook("somethingElse", "snes")
        self.hook("gameStop", "snes")
        with open(self.off, "w"):
            pass
        self.hook("gameStart", "snes", "libretro", "snes9x", "x")
        time.sleep(0.3)
        self.assertFalse(os.path.exists(self.log))
        self.assertFalse(os.path.exists(self.pid))

    def test_stop_spares_other_programs(self):
        other = subprocess.Popen(["sleep", "20"])
        try:
            for text in ("%d\n" % other.pid, "", "-1\n", "999999999\n", "abc\n"):
                with open(self.pid, "w") as f:
                    f.write(text)
                self.hook("gameStop", "snes", "libretro", "snes9x", "x")
            self.assertIsNone(other.poll())
        finally:
            other.kill()
            other.wait()

    def test_missing_files(self):
        self.hook("gameStart", "snes", "libretro", "x", "x", env=dict(self.env, CONTROLS_CARD_DIR=self.dir + "/none"))
        self.hook(
            "gameStart", "snes", "libretro", "x", "x", env=dict(self.env, CONTROLS_CARD_PID=self.dir + "/none/pid")
        )
        for _ in range(100):  # started without a pid file: find it by its own path
            for p in filter(str.isdigit, os.listdir("/proc")):
                try:
                    with open("/proc/%s/cmdline" % p) as f:
                        if self.dir + "/card.py" in f.read():
                            self.mine.append(int(p))
                except OSError:
                    pass
            if self.mine:
                break
            time.sleep(0.02)

    def test_real_card_leaves_quietly(self):
        """The real card.py ends by itself, before loading Qt, for systems without a card."""
        for args in (["ports", "sh"], ["nothing"], ["psx", "duckstation"], ["kodi"], ["steam"], ["steam", "steam"], []):
            done = subprocess.run(
                [sys.executable, os.path.join(HERE, "card.py"), *args], capture_output=True, timeout=5
            )
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, b"", b""), args)


if __name__ == "__main__":
    unittest.main(verbosity=1)
