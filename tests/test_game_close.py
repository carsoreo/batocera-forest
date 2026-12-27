"""The way out of a game: what it waits for, how it moves, and the hook that starts it."""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, os.path.join(TOP, "game-close")]
import close  # noqa: E402

LINUX = sys.platform.startswith("linux")
CODES = {"KEY_LEFTALT": 56, "KEY_F4": 62, "KEY_ESC": 1}
try:
    import PyQt5
except ImportError:
    PyQt5 = None


class Press(unittest.TestCase):
    def keys(self, text):
        with tempfile.TemporaryDirectory() as d:
            with open(d + "/keys", "w") as f:
                f.write(text)
            return close.exit_keys(close.process.hotkeys((d + "/none", d + "/keys"))["keys"], CODES)

    def test_the_keys_that_quit(self):
        self.assertEqual(
            self.keys('{"name": "x", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"], "menu": "KEY_ESC"}}'), (56, 62)
        )
        self.assertEqual(self.keys('{"keys": {"exit": "KEY_ESC"}}'), (1,))
        # from Batocera 44 on
        self.assertEqual(
            self.keys(
                '{"context": {"name": "x", "keys": {"exit": ["KEY_LEFTALT", "KEY_F4"]}}, "include_common": true}'
            ),
            (56, 62),
        )

    def test_no_keys(self):
        for text in (
            '{"keys": {"exit": "killall -9 eduke32"}}',
            '{"keys": {"exit": ["/usr/bin/batocera-wine mugen stop"]}}',
            '{"keys": {}}',
            '{"keys": {"exit": []}}',
            "",
            "[]",
            '{"ke',
        ):
            self.assertEqual(self.keys(text), ())

    def test_only_all_of_them_together(self):
        h, both = close.Held(), (56, 62)
        self.assertFalse(h.press(56, 1, both))
        self.assertTrue(h.press(62, 1, both))
        self.assertFalse(h.press(62, 2, both))
        self.assertFalse(h.press(62, 0, both))
        self.assertFalse(h.press(56, 0, both))
        self.assertFalse(h.press(62, 1, both))
        self.assertFalse(h.press(1, 1, both))
        self.assertFalse(h.press(56, 1, both))
        h = close.Held()
        h.press(42, 1, {1})
        self.assertFalse(h.press(1, 1, {1}))
        self.assertFalse(h.press(30, 1, frozenset()))

    def test_once_more(self):
        """only for RetroArch, while it runs, and not when it wants two presses"""
        does = {"exit": ["KEY_LEFTSHIFT", "KEY_ESC"]}
        codes = {**CODES, "KEY_LEFTSHIFT": 42}
        with tempfile.TemporaryDirectory() as d:

            def keys(name="retroarch", there=True, config=None, does=does):
                if config is not None:
                    with open(d + "/cfg", "w") as f:
                        f.write(config)
                said = {"name": name, "keys": does}
                return close.once_more(said, codes, d + ("/cfg" if config is not None else "/none"), lambda: there)

            self.assertEqual(keys(), (42, 1))
            self.assertEqual(keys(config='a = "b"\nquit_press_twice = false\n'), (42, 1))
            self.assertEqual(keys(config='a = "b"\nquit_press_twice = "true"\n'), ())
            for yes in ("true", '"1"', "1"):
                self.assertEqual(keys(config="quit_press_twice = " + yes), (), yes)
            self.assertEqual(keys("dolphin"), ())
            self.assertEqual(keys(there=False), ())
            self.assertEqual(keys(does={"exit": "killall x"}), ())

    def test_the_second_press(self):
        """once, when the game still runs a moment after the page came and the player's hands are off the keys; and what
        goes down comes up again"""
        asked = []

        def keys():
            asked.append(1)
            return 42, 1

        down, up = close.events((42, 1), True), close.events((42, 1), False)
        a, b = close.AGAIN, close.AGAIN + close.FIRM
        s = close.Second()
        self.assertEqual(s.look(9, 0, True, False, keys), b"", "nobody pressed anything: a file was written")
        s.armed = True
        for now, runs, held, want in (
            (a - 0.01, True, False, b""),
            (a, False, False, b""),
            (a, True, True, b""),
            (a, True, False, down),
            (b - 0.01, True, True, b""),  # its own keys are held now
            (b + 0.01, False, True, up),
            (b + 1, True, False, b""),
        ):
            self.assertEqual(s.look(now, 0, runs, held, keys), want, now)
        self.assertEqual((asked, s.let_go()), ([1], b""))
        s.armed = True
        s.look(a, 0, True, False, keys)
        self.assertEqual((s.let_go(), s.look(9, 0, True, False, keys)), (up, b""), "the page goes before its time")
        s.armed = True
        self.assertEqual((s.look(a, 0, True, False, tuple), s.look(9, 0, True, False, keys)), (b"", b""))

    def test_what_is_pressed(self):
        """down in their order and up again in the other: the one that is held goes last"""
        said = lambda down: [e[2:] for e in close.EVENT.iter_unpack(close.events((42, 1), down)) if e[2]]
        self.assertEqual((said(True), said(False)), ([(1, 42, 1), (1, 1, 1)], [(1, 1, 0), (1, 42, 0)]))

    def test_the_keyboard(self):
        text = 'I: Bus=0003\nN: Name="Other"\nH: Handlers=sysrq kbd event1 \n\nI: Bus=0003\nN: Name="batocera hotkeys"\nH: Handlers=sysrq kbd event7 leds \n\n'
        self.assertEqual(close.keyboard(text), "/dev/input/event7")
        self.assertIsNone(close.keyboard(""))
        self.assertEqual(close.keyboard('N: Name="batocera hotkeys"\nH: Handlers=event3 \n'), "/dev/input/event3")


class Name(unittest.TestCase):
    def test_plain(self):
        for a, b in (
            ("Daxter (USA) (En,Fr,De,Es,It)", "Daxter"),
            ("Wii Sports Resort [RZTE01]", "Wii Sports Resort"),
            ("Pac-Man (Namco) World", "Pac-Man World"),
            ("Smile :)", "Smile :)"),
            ("(USA)", "(USA)"),
            ("", ""),
            ("Last Story, The (USA)", "The Last Story"),
            ("Legend of Zelda, The - Twilight Princess", "The Legend of Zelda - Twilight Princess"),
            ("Me, Myself and I", "Me, Myself and I"),
        ):
            self.assertEqual(close.plain(a), b)


class Way(unittest.TestCase):
    def go(self, *steps):
        """steps: (time, does the launcher run, is the menu's window there)"""
        w = close.Way(100)
        return w, [w.look(100 + t, r, m) for t, r, m in steps]

    def test_a_game_that_closes(self):
        w, seen = self.go(
            (0.1, True, False),
            (0.3, True, False),
            (2, True, False),
            (2.1, False, False),
            (2.4, False, True),
            (2.6, False, True),
            (2.7, False, True),
            (3, False, True),
            (3.16, False, True),
        )
        self.assertEqual(seen, ["in", "wait", "wait", "wait", "wait", "wait", "out", "out", "gone"])
        self.assertEqual(w.off(200), 1)

    def test_long_enough_to_read(self):
        """an emulator that is gone at once: the page stays for READ after the picture is a card"""
        self.assertEqual(
            self.go((0.3, False, True), (0.9, False, True), (1.05, False, True), (1.2, False, True))[1],
            ["wait", "wait", "wait", "out"],
        )
        self.assertEqual(self.go((0.3, False, True), (0.4, False, True), (1, False, True))[1][-1], "wait")

    def test_a_game_that_stays(self):
        w, seen = self.go((0.3, True, False), (10.2, True, False), (10.4, True, False))
        self.assertEqual(seen, ["wait", "wait", "back"])
        self.assertGreater(w.dark(110.4), 0.9)
        self.assertLess(w.dark(110.6), 0.3)
        self.assertEqual([w.look(100 + t, True, False) for t in (10.5, 10.8)], ["back", "off"])
        self.assertEqual((w.small(200), w.dark(200)), (0, 0))

    def test_no_window_of_the_menu(self):
        self.assertEqual(
            self.go((0.3, True, False), (1, False, False), (3.9, False, False), (4.1, False, False))[1][-2:],
            ["wait", "out"],
        )

    def test_it_moves_without_a_jump(self):
        w = close.Way(0)
        sizes = [w.small(i / 100) for i in range(29)]
        self.assertEqual(sizes[0], 0)
        self.assertAlmostEqual(sizes[-1], 1)
        self.assertEqual(sizes, sorted(sizes))
        self.assertLess(max(b - a for a, b in zip(sizes, sizes[1:])), 0.11)
        self.assertEqual(w.dark(0.1), 0)
        w.look(0.3, True, False)
        dark = [w.dark(0.3 + i / 10) for i in range(60)]
        self.assertEqual((dark[0], dark[-1]), (0, 1))
        self.assertEqual(dark, sorted(dark))
        for last in (1.3, 3.5, 4.1):  # nothing jumps when the page goes out
            w = close.Way(0)
            w.look(0.3, True, False)
            w.look(last - 0.3, False, True)
            before = w.dark(last - 0.01)
            w.look(last, False, True)
            self.assertEqual(w.phase, "out")
            for at in (last, last + 0.2, last + 0.4):
                self.assertAlmostEqual(w.dark(at), before, delta=0.02)

    def test_less_motion(self):
        """the picture is the card at once, and the game is there at once when it stays"""
        with mock.patch.object(close.settings, "calm", lambda: True):
            w = close.Way(0)
            self.assertEqual((w.small(0), w.small(0.2)), (1, 1))
            w.look(0.3, True, False)
            w.look(10.4, True, False)
            self.assertEqual((w.phase, w.small(10.41)), ("back", 0))

    def test_the_word(self):
        """begins when the picture has become the card, and goes on evenly through all that follows"""
        w = close.Way(100)
        self.assertEqual(w.word(100), 0)
        self.assertAlmostEqual(w.word(100 + close.GO), 0)
        w.look(100.3, True, False)
        w.look(103, False, True)
        w.look(103.3, False, True)
        self.assertEqual(w.phase, "out")
        self.assertAlmostEqual(w.word(103.4), 3.4 - close.GO)

    def test_the_card(self):
        self.assertEqual(close.card(1920, 1080, 0), (0, 0, 1920, 1080, 0))
        x, y, w, h, r = close.card(1920, 1080, 1)
        self.assertAlmostEqual(x * 2 + w, 1920)
        self.assertAlmostEqual(w / h, 16 / 9)
        self.assertEqual(r, close.ROUND)
        for W, H in ((1920, 1080), (3840, 2160), (1280, 800), (640, 480)):
            x, y, w, h, _ = close.card(W, H, 1)
            self.assertGreater(y, 0)
            self.assertLess(y + h + 120 * H / 1080, H)


class Caption(unittest.TestCase):
    """how long it was played, and what time it is"""

    def test_words(self):
        from unittest import mock

        for age, stood, want in (
            (30, 0, ""),
            (75, 0, "1 min"),
            (3 * 3600, 3600 + 59, "1 h 59 min"),
            (90, 60, ""),
            (7 * 3600, 0, ""),  # it was left on
            (9 * 3600, 8 * 3600, "1 h"),
            (0, 0, ""),
        ):
            with (
                mock.patch.object(close.process, "age", lambda pid: age),
                mock.patch.object(close.process, "stood", lambda pid: stood),
            ):
                self.assertEqual(close.caption(7)[0], want, (age, stood))
                self.assertRegex(close.caption(7)[1], r"^\d?\d:\d\d( [AP]M)?$")

    def test_what_it_stood_still(self):
        from forest import process

        with tempfile.TemporaryDirectory() as d:
            path = d + "/stood"
            self.assertEqual(process.stood(7, path=path), 0)
            process.stood(7, 30, path)
            process.stood(7, 12.5, path)
            self.assertEqual(process.stood(7, path=path), 42.5)
            self.assertEqual(process.stood(8, path=path), 0, "another game")
            process.stood(8, 5, path)
            self.assertEqual((process.stood(8, path=path), process.stood(7, path=path)), (5, 0))
            with open(path, "w") as f:
                f.write("half")
            self.assertEqual(process.stood(8, path=path), 0)


class Announced(unittest.TestCase):
    def test_a_file_that_is_written(self):
        with tempfile.TemporaryDirectory() as d:
            old, later = d + "/old", d + "/later"
            open(old, "w").write("quit")
            f = close.Files([old, later])
            self.assertFalse(f.new())

            def write(path, text, at):
                open(path, "w").write(text)
                os.utime(path, (at, at))

            write(old, "", 2e9)
            self.assertFalse(f.new())
            write(old, "quit", 2e9 + 1)
            self.assertTrue(f.new())
            self.assertFalse(f.new())
            write(later, "", 2e9)
            self.assertFalse(f.new())
            write(later, "quit", 2e9)
            self.assertTrue(f.new())
            os.remove(later)
            self.assertFalse(f.new())
            write(later, "quit", 2e9 + 5)
            self.assertTrue(f.new())


@unittest.skipUnless(LINUX, "a hook of the box")
class Hook(unittest.TestCase):
    """game-close.sh with a stand-in for close.py that writes down what happens to it"""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = self.dir + "/log"
        with open(self.dir + "/close.py", "w") as f:
            f.write(
                "import os,signal,sys,time\nlog=open(%r,'a',1); signal.signal(signal.SIGUSR1,lambda *_:(log.write('usr1\\n'),os._exit(0)))\nopen(%r,'w').write(ascii(sys.argv[2])); log.write('up '+sys.argv[1]+'\\n'); time.sleep(8)\n"
                % (self.log, self.dir + "/rom")
            )

    def hook(self, *words, wait="0"):
        t = time.time()
        r = subprocess.run(
            ["sh", TOP + "/game-close/game-close.sh", *words],
            env={
                **os.environ,
                "GAME_CLOSE_DIR": self.dir,
                "GAME_CLOSE_OFF": self.dir + "/off",
                "GAME_CLOSE_PID": self.dir + "/pid",
                "GAME_CLOSE_WAIT": wait,
            },
            capture_output=True,
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
        self.assertLess(time.time() - t, 1.5 if os.environ.get("SLOW") else 0.3)

    def said(self, want):
        for _ in range(60):
            text = open(self.log).read() if os.path.exists(self.log) else ""
            if text == want:
                break
            time.sleep(0.05)
        return text

    def test_start_and_end(self):
        self.hook("gameStart", "snes", "libretro", "snes9x", "/x")
        up = "up %d\n" % os.getpid()
        self.assertEqual(self.said(up), up)
        self.hook("gameStop", "snes", "libretro", "snes9x", "/x")
        self.assertEqual(self.said(up + "usr1\n"), up + "usr1\n")

    def test_the_name_of_the_game(self):
        """gets there whole, whatever is in it"""
        for rom in ('/roms/snes/It\'s "one" $HOME `ls` \\ & more (USA) [!].zip', "/roms/\u5927\u4e71\u95d8 x.iso", ""):
            up = self.said(None) + "up %d\n" % os.getpid()
            self.hook("gameStart", "snes", "libretro", "snes9x", rom)
            self.assertTrue(self.said(up).endswith(up))
            self.hook("gameStop")
            time.sleep(0.2)
            with open(self.dir + "/rom") as f:
                self.assertEqual(f.read(), ascii(rom))

    def test_a_game_that_ends_at_once(self):
        self.hook("gameStart", "snes", "libretro", "snes9x", "/x", wait="1")
        time.sleep(0.2)
        self.hook("gameStop", "snes", "libretro", "snes9x", "/x")
        time.sleep(1.2)
        self.assertEqual(self.said(""), "")

    def test_started_again(self):
        """controls-card stops a launcher and starts the game anew, without a gameStop: the first one must not stay"""
        words = ("gameStart", "snes", "libretro", "snes9x", "/x")
        up = "up %d\n" % os.getpid()
        self.hook(*words)
        self.said(up)
        self.hook(*words)
        text = self.said(up + "usr1\n" + up)
        self.assertEqual(sorted(text.split("\n")), sorted((up + "usr1\n" + up).split("\n")))
        self.hook("gameStop")

    def test_a_launcher_that_is_gone(self):
        p = subprocess.Popen(["sleep", "0"])
        p.wait()
        r = subprocess.run([sys.executable, TOP + "/game-close/close.py", str(p.pid)], timeout=20, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_not_for_kodi_nor_when_it_is_off(self):
        self.hook("gameStart", "kodi", "kodi", "kodi", "/x")
        open(self.dir + "/off", "w").close()
        self.hook("gameStart", "snes", "libretro", "snes9x", "/x")
        time.sleep(0.3)
        self.assertEqual(self.said(""), "")
        self.hook("gameStop")
        self.hook("other")
        self.hook()

    def test_a_number_that_is_another_program_now(self):
        p = subprocess.Popen(["sleep", "5"])
        open(self.dir + "/pid", "w").write(str(p.pid))
        self.hook("gameStop", "snes")
        self.assertIsNone(p.poll())
        p.kill()
        p.wait()


@unittest.skipUnless(PyQt5 and LINUX, "needs PyQt5")
class Picture(unittest.TestCase):
    def page(self, *words):
        """(colour at x and y, the picture) of the page with a blue game"""
        from PyQt5 import QtGui

        with tempfile.TemporaryDirectory() as d:
            subprocess.run(
                [sys.executable, TOP + "/game-close/close.py", "--png", d + "/a.png", "", *words],
                check=True,
                timeout=60,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
            )
            i = QtGui.QImage(d + "/a.png")
            return lambda x, y: i.pixelColor(int(x), int(y)).name()

    def drawn(self, at, top, bottom):
        """(left, top, right, bottom) of what is not the page"""
        spots = [(x, y) for y in range(int(top), int(bottom), 2) for x in range(0, 1920, 2) if at(x, y) != "#0f1110"]
        self.assertTrue(spots)
        xs, ys = zip(*spots)
        return min(xs), min(ys), max(xs), max(ys)

    def test_a_long_name(self):
        """goes on two lines before it is cut off"""
        code = (
            "import sys; sys.path[:0] = [%r, %r]; import close; from forest import qt; qt.offscreen(); from PyQt5 import QtCore, QtGui, QtWidgets; app = QtWidgets.QApplication(['x']); p = QtGui.QPixmap(64, 36)\n"
            "for name in ('Tetris', 'The Legend of Zelda: The Wind Waker', 'The Legend of the Very Long Name: A Subtitle That Goes On for More Than One Line', 'Name ' * 60, '', 'Donaudampfschifffahrtsgesellschaftskapitän', 'x' * 90): s = close.Scene(QtCore, QtGui, 1920, 1080, p, name, None); print(s.lines.count('\\n') + 1, '\u2026' in s.lines, s.font.pixelSize())"
        ) % (TOP, TOP + "/game-close")
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(
            out.stdout.split("\n")[:-1],
            ["1 False 52", "1 False 52", "2 False 44", "2 True 44", "1 False 52", "1 False 44", "1 True 44"],
            out.stderr,
        )

    def test_only_the_word_moves(self):
        """all that differs between two moments lies where the page is painted anew: nothing stays behind over the
        logo"""
        code = (
            "import sys; sys.path[:0] = [%r, %r]; import close; from forest import letters, letters_in, letters_out, qt; qt.offscreen(); from PyQt5 import QtCore, QtGui, QtWidgets; app = QtWidgets.QApplication(['x']); pic = QtGui.QPixmap(64, 36); pic.fill()\n"
            "for w, h in ((1920, 1080), (1024, 768)):\n"
            "    s = close.Scene(QtCore, QtGui, w, h, pic, 'Name', None)\n"
            "    for style in letters.STYLES:\n"
            "        s.write(style); seen = set()\n"
            "        for n in range(30):\n"
            "            im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32); p = QtGui.QPainter(im); s.paint(p, 1, .5, n / 6); p.fillRect(s.said, QtGui.QColor(0, 0, 0)); p.end(); bits = im.constBits(); bits.setsize(im.sizeInBytes()); seen.add(bytes(bits))\n"
            "        print(style, len(seen))"
        ) % (TOP, TOP + "/game-close")
        out = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual({line.split()[1] for line in out.stdout.splitlines()}, {"1"}, out.stdout + out.stderr)

    def test_the_page(self):
        x, y, w, h, _ = close.card(1920, 1080, 1)
        below = y + h
        for name in (
            "Mario",
            "A name that is so long that it cannot stand below the picture in one line " * 2,
            "\u5927\u4e71\u95d8",
        ):
            at = self.page(name)
            self.assertEqual((at(5, 5), at(960, y + h / 2), at(x + 1, y + 1)), ("#0f1110", "#5c94fc", "#0f1110"))
            # the name, and "Closing" under it
            for top, bottom in ((below + 10, below + 196), (below + 200, 1080)):
                l, t, r, b = self.drawn(at, top, bottom)
                self.assertAlmostEqual(l + r, 1920, delta=14)
                self.assertGreater(l, x - 4)
                self.assertLess(b, 1060)
        at = self.page("")
        self.assertRaises(AssertionError, self.drawn, at, below + 10, below + 196)
        self.drawn(at, below + 200, 1080)

    def test_with_a_logo(self):
        from PyQt5 import QtGui

        x, y, w, h, _ = close.card(1920, 1080, 1)
        with tempfile.TemporaryDirectory() as d:
            i = QtGui.QImage(500, 300, QtGui.QImage.Format_ARGB32)
            i.fill(0)
            p = QtGui.QPainter(i)
            p.fillRect(100, 100, 300, 60, QtGui.QColor("#ffcc00"))
            p.end()
            i.save(d + "/l.png")
            at = self.page("Mario", d + "/l.png")
        self.assertEqual(at(960, y + h + 36 + 75), "#ffcc00")
        l, t, r, b = self.drawn(at, y + h + 10, y + h + 196)
        self.assertAlmostEqual(l + r, 1920, delta=6)
        self.assertGreater(r - l, 500)

    def test_the_caption(self):
        """at both edges of the picture, but not where a long name is"""
        x, y, w, h, _ = close.card(1920, 1080, 1)
        below, edges = y + h, ((x, x + 200), (x + w - 200, x + w))
        lit = lambda at: [
            any(
                at(a, b) != "#0f1110"
                for a in range(int(l), int(r), 2)
                for b in range(int(below + 28), int(below + 68), 2)
            )
            for l, r in edges
        ]
        self.assertEqual(lit(self.page("Tetris")), [True, True])
        # half way out they are gone with the name
        self.assertEqual(lit(self.page("Tetris", "", "1", ".7")), [False, False])
        self.assertEqual(lit(self.page("The Legend of the Very Long Name That Fills It")), [False, False])

    def test_dark_and_out(self):
        x, y, w, h, _ = close.card(1920, 1080, 1)
        middle = 960, y + h / 2
        light = lambda at: int(at(*middle)[1:3], 16)
        full, less = self.page("Mario", "", "0"), self.page("Mario", "", "1")
        self.assertLess(light(less), light(full) / 2)
        line = self.page("Mario", "", "1", ".7")
        self.assertGreater(light(line), 200)
        self.assertEqual({line(960, y + 20), line(960, y + h - 20), line(960, y + h + 220)}, {"#0f1110"})


if __name__ == "__main__":
    unittest.main()
