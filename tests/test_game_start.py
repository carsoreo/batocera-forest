"""The page while a game loads: what it finds out about the game, how long it stays, and that nothing waits for it"""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/game-start"]
import start as s
from forest import accent, letters, starting

LINUX = sys.platform.startswith("linux")
try:
    import PyQt5
except ImportError:
    PyQt5 = None

LIST = """<?xml version="1.0"?>
<gameList>
	<game><path>./Zelda &amp; Link (USA).sfc</path><name>Zelda, The (USA)</name><marquee>./images/Z&amp;L.png</marquee>
		<video>./videos/Z.mp4</video><titleshot>./images/forest-scenes/Z.jpg</titleshot></game>
	<game><path>./It's.sfc</path><name>It's &quot;one&quot;</name><marquee>./images/gone.png</marquee></game>
	<game><path>./Own.sfc</path><name></name><titleshot>./images/own.png</titleshot></game>
</gameList>
"""


class Box(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, accent, "ROOT", accent.ROOT)
        accent.ROOT = d.name
        self.put("/userdata/roms/snes/gamelist.xml", LIST)
        for name in ("images/Z&L.png", "videos/Z.mp4", "images/forest-scenes/Z.jpg", "images/own.png"):
            self.put("/userdata/roms/snes/" + name, "x")

    def put(self, path, text=""):
        os.makedirs(os.path.dirname(accent.ROOT + path), exist_ok=True)
        with open(accent.ROOT + path, "wb") as f:
            f.write(text.encode("utf-8", "surrogateescape"))


class Game(Box):
    def about(self, file, console="snes"):
        name, *files = s.of_menu("/userdata/roms/%s/%s" % (console, file))
        return [name] + [os.path.basename(f) for f in files]

    def test_from_the_menus_list(self):
        self.assertEqual(self.about("Zelda & Link (USA).sfc"), ["The Zelda", "Z&L.png", "Z.mp4", "Z.jpg"])
        self.assertEqual(self.about("It's.sfc"), ['It\'s "one"', "", "", ""])  # its logo is gone
        self.assertEqual(self.about("Own.sfc"), ["Own", "", "", ""])  # a title shot of the owner's is no scene

    def test_an_entry_of_ports_stands_over_its_tile(self):
        """not over any other picture: its name may be on that"""
        game = "<game><path>./%s.sh</path><name>%s</name><image>./images/%s</image></game>"
        rows = (
            ("Slippi", "slippi-tile.png"),
            ("Mine", "mine/tile.png"),
            ("Doom", "Reptile.png"),
            ("Gone", "gone-tile.png"),
        )
        for console in "ports", "snes":
            listed = "<gameList>%s</gameList>" % "".join(game % (name, name, image) for name, image in rows)
            self.put("/userdata/roms/%s/gamelist.xml" % console, listed)
            for _, image in rows[:3]:
                self.put("/userdata/roms/%s/images/%s" % (console, image), "x")
        self.assertEqual(self.about("Slippi.sh", "ports"), ["Slippi", "", "", "slippi-tile.png"])
        self.assertEqual(self.about("Mine.sh", "ports"), ["Mine", "", "", "tile.png"])
        for name in "Doom", "Gone":
            self.assertEqual(self.about(name + ".sh", "ports"), [name, "", "", ""])
        self.assertEqual(self.about("Slippi.sh"), ["Slippi", "", "", ""])

    def test_not_in_a_list(self):
        self.assertEqual(self.about("Last Story, The (Europe) (En,Fr).sfc"), ["The Last Story", "", "", ""])
        self.assertEqual(self.about("x/A.sfc"), ["A", "", "", ""])
        self.assertEqual(self.about("A.nes", "nes"), ["A", "", "", ""])
        self.assertEqual(s.of_menu("/media/usb/B [!].zip"), ("B", "", "", ""))
        self.assertEqual(self.about("Pok\udce9mon.sfc")[1:], ["", "", ""])
        for bad in ("", "<gameList><game><path>./A.sfc</path>", "\0"):
            self.put("/userdata/roms/snes/gamelist.xml", bad)
            self.assertEqual(self.about("A.sfc"), ["A", "", "", ""])

    def test_a_large_list(self):
        """thousands of games: there is no time to read them all"""
        rows = "".join(
            "<game><path>./G%d.sfc</path><name>Game %d</name><desc>%s</desc></game>" % (i, i, "x" * 900)
            for i in range(6000)
        )
        self.put("/userdata/roms/snes/gamelist.xml", "<gameList>%s</gameList>" % rows)
        begin = time.monotonic()
        self.assertEqual(self.about("G5999.sfc")[0], "Game 5999")
        self.assertLess(time.monotonic() - begin, 0.5)

    def test_the_scene(self):
        """the one of scenes.py, else a moment of the video, else none; and never an error"""
        asked = []

        def run(words, **_):
            asked.append(words[0])
            return subprocess.CompletedProcess(words, 0, b"20.0" if words[0] == "ffprobe" else b"picture")

        shot = accent.ROOT + "/userdata/roms/snes/images/forest-scenes/Z.jpg"
        self.assertEqual((s.scene("v.mp4", shot, run), asked), (b"x", []))
        self.assertEqual((s.scene("v.mp4", "", run), asked), (b"picture", ["ffprobe", "ffmpeg"]))
        self.assertIsNone(s.scene("", "", run))
        for wrong in (OSError(), subprocess.TimeoutExpired("x", 1)):
            self.assertIsNone(s.scene("v.mp4", "", mock.Mock(side_effect=wrong)))
        empty = lambda *a, **k: subprocess.CompletedProcess(a, 1, b"")
        self.assertIsNone(s.scene("v.mp4", "", empty))


class Way(unittest.TestCase):
    def go(self, *steps, least=2):
        """steps: (when, window, card, hidden)"""
        way = s.Way(0, least)
        return [way.look(*step) for step in steps]

    def test_a_quick_game(self):
        """it is there after a second: the page is seen for its time all the same, and then goes"""
        self.assertEqual(self.go((0.5, 0, 0, 0), (1, 1, 0, 0), (1.9, 1, 0, 0), (2.0, 1, 0, 0)), ["wait"] * 3 + ["out"])

    def test_a_slow_game(self):
        """the page stays until it has a window, and a moment more: there is nothing in it yet"""
        said = self.go((2.1, 0, 0, 0), (7, 0, 0, 0), (7.1, 1, 0, 0), (7.4, 1, 0, 0), (7.6, 1, 0, 0))
        self.assertEqual(said, ["over"] * 4 + ["out"])

    def test_a_window_that_goes_again(self):
        """a splash screen of the emulator"""
        said = self.go((3, 1, 0, 0), (3.2, 0, 0, 0), (4, 1, 0, 0), (4.3, 1, 0, 0), (4.5, 1, 0, 0))
        self.assertEqual(said, ["over"] * 4 + ["out"])

    def test_the_controls_picture(self):
        """takes over without a gap; one that does not come is not waited for"""
        self.assertEqual(self.go((1, 1, 1, 0), (2, 1, 1, 0), (2.1, 1, 1, 1)), ["wait", "over", "gone"])
        self.assertEqual(self.go((2, 1, 1, 0), (2.4, 1, 1, 0), (3.6, 1, 1, 0)), ["over", "over", "out"])

    def test_no_window_at_all(self):
        self.assertEqual(self.go((14, 0, 0, 0), (15.1, 0, 0, 0)), ["over", "out"])

    def test_longer(self):
        self.assertEqual(self.go((3, 1, 0, 0), (4.9, 1, 0, 0), (5, 1, 0, 0), least=5), ["wait", "wait", "out"])


class Lead(unittest.TestCase):
    """before "Surprise Me" and "Your Year in Games": the entry has ended after some seconds, and what it starts comes
    later"""

    def go(self, *steps, least=2):
        """steps: (when, hidden, launcher, mine)"""
        lead = s.Lead(0, least)
        return [lead.look(*step) for step in steps]

    def test_the_show(self):
        said = self.go((1, 0, 1, 0), (3, 0, 1, 1), (4, 0, 0, 1), (4.5, 0, 0, 1), (4.6, 1, 0, 1))
        self.assertEqual(said, ["wait"] * 4 + ["gone"])

    def test_a_game(self):
        """its page comes, or it has none"""
        way = (3, 0, 1, 1), (4, 0, 0, 1), (5, 0, 1, 1)
        self.assertEqual(self.go(*way, (5.3, 1, 1, 1)), ["wait"] * 3 + ["gone"])
        self.assertEqual(self.go(*way, (6.4, 0, 1, 1), (6.6, 0, 1, 0)), ["wait"] * 4 + ["out"])

    def test_nothing_comes(self):
        """no list to pick from: the menu is not hidden for long"""
        self.assertEqual(self.go((3, 0, 1, 0), (4, 0, 0, 0), (4.3, 0, 0, 0), (4.5, 0, 0, 0)), ["wait"] * 3 + ["out"])
        said = self.go((1, 0, 1, 0), (9, 0, 0, 1), (20.9, 0, 0, 1), (21.1, 0, 0, 1))
        self.assertEqual(said, ["wait"] * 3 + ["out"])

    def test_a_long_setting(self):
        """the entry has ended and its game has begun before the page has been seen for its time"""
        said = self.go(
            (0.2, 0, 0, 0), (1, 0, 1, 0), (3, 0, 0, 1), (4, 0, 1, 1), (4.9, 0, 1, 1), (5.6, 0, 1, 0), least=5
        )
        self.assertEqual(said, ["wait"] * 5 + ["out"])

    def test_covered_early(self):
        self.assertEqual(self.go((0.5, 1, 1, 0)), ["gone"])

    def test_which(self):
        for rom, want in (
            ("ports/Surprise Me.sh", b"surprise.py"),
            ("ports/x/Surprise Me.sh", None),
            ("snes/A.sfc", None),
        ):
            self.assertEqual(s.leads(s.ROMS + rom), want)
        for name, program in s.LEADS.items():
            found = [n for d in ("collections", "year-in-games") for n in os.listdir(TOP + "/" + d)]
            self.assertIn(program.decode(), found, name)


class Skips(Box):
    def test_who_has_a_page(self):
        for rom, want in (
            ("/userdata/roms/snes/A.sfc", False),
            ("/userdata/roms/steam/Hades.steam", True),
            ("/userdata/roms/ports/Surprise Me.sh", False),
            ("/userdata/roms/ports/Your Year in Games.sh", False),
            ("/userdata/roms/ports/Clone Hero.sh", False),
        ):
            self.assertEqual(s.skips(rom, True), want, rom)

    def test_the_question_for_a_controller_comes_first(self):
        rom = "/userdata/roms/snes/A.sfc"
        self.assertFalse(s.skips(rom, False))  # nobody asks: that feature is not there
        self.put(s.CHECK)
        self.assertTrue(s.skips(rom, False))
        self.assertFalse(s.skips(rom, True))
        sys.modules.pop("players", None)  # the empty one
        self.addCleanup(sys.modules.pop, "players", None)
        with open(TOP + "/controls-card/players.py", encoding="utf-8") as f:
            self.put(s.CHECK, f.read())
        self.put(os.path.dirname(s.CHECK) + "/mapping.json", '{"snes": {"buttons": {"a": "x"}}}')
        for system, want in (("snes", True), ("dos", False), ("windows", False), ("ports", False)):
            self.assertEqual(s.skips("/userdata/roms/%s/A.x" % system, False), want, system)
        self.put(s.OFF[0])
        self.assertFalse(s.skips(rom, False))

    def test_a_controller_has_just_woken(self):
        """its card is on the screen, and has the game started once more"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(s, "CARD_PID", d + "/pid"):
            for mark in (".held", ".again"):
                open(d + "/pid" + mark, "w").close()
                for up in (True, False):
                    with mock.patch.object(s, "card", lambda: up):
                        self.assertEqual(s.skips("/userdata/roms/snes/A.sfc", True), up)
                os.remove(d + "/pid" + mark)

    def test_is_one_awake(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(s, "PADS", d + "/c13:*"):
            self.assertTrue(s.controller())  # that cannot be known here
            for n, (what, want) in enumerate((("ID_INPUT_KEYBOARD=1", False), ("ID_INPUT_JOYSTICK=1", True))):
                with open(d + "/c13:%d" % n if os.name != "nt" else d + "/c13", "w") as f:
                    f.write(what)
                if os.name != "nt":
                    self.assertEqual(s.controller(), want)


class Together(unittest.TestCase):
    """the page and the controls picture"""

    def test_who_has_the_screen(self):
        with tempfile.TemporaryDirectory() as d:
            path, proc = d + "/pid", d + "/proc"
            self.assertFalse(starting.up(path, proc))
            os.makedirs(proc + "/77")
            for line, want in (
                (b"python3\0-I\0/userdata/system/game-start/start.py\0/x/A.sfc\0", True),
                (b"python3\0/x/other.py\0", False),
                (b"", False),
            ):
                with open(proc + "/77/cmdline", "wb") as f:
                    f.write(line)
                with open(path, "w") as f:
                    f.write("77\n")
                self.assertEqual(starting.up(path, proc), want)
            with mock.patch.object(starting.settings, "get", lambda name: 0):
                self.assertFalse(starting.up(path, proc), "no such page")
            for said in ("77 over\n", "78\n", "", "nonsense\n"):
                with open(path, "w") as f:
                    f.write(said)
                self.assertFalse(starting.up(path, proc), said)
            starting.over(path)
            with open(path) as f:
                self.assertEqual(f.read(), "%d over\n" % os.getpid())
            starting.over(path, "leads")
            self.assertFalse(starting.up(path, proc))
            starting.over(d + "/no/such/folder")

    def test_the_word_goes_on(self):
        """begun by the screensaver, it does not begin again"""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(letters, "NOTE", d + "/note"):
            self.assertEqual(letters.since("/a.zip", 5), 0)
            letters.begin("/a.zip", now=100)
            self.assertAlmostEqual(letters.since("/roms/a.zip", 101.5), 1.5)
            self.assertEqual(
                (letters.since("/b.zip", 101.5), letters.since("/a.zip", 99), letters.since("/a.zip", 200)), (0, 0, 0)
            )


@unittest.skipUnless(LINUX, "hooks of the box")
class Hooks(unittest.TestCase):
    def test_start_and_end(self):
        """nobody waits, and a page that is left behind goes with the game"""
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(d + "/game-start")
            with open(d + "/game-start/start.py", "w") as f:
                f.write("import sys, time; open(%r, 'w').write(sys.argv[1]); time.sleep(20)" % (d + "/rom"))
            scripts = {}
            for name in ("game-start", "game-end"):
                with open("%s/game-start/%s.sh" % (TOP, name)) as f:
                    text = f.read().replace("/userdata/system", d).replace("/var/run", d)
                scripts[name] = text
            rom, begin = '/x/It\'s\\ "one"\\ $HOME.zip', time.monotonic()
            subprocess.run(["sh", "-c", scripts["game-start"], "sh", rom], check=True, timeout=5)
            self.assertLess(time.monotonic() - begin, 1.5)
            for _ in range(100):
                if os.path.exists(d + "/rom"):
                    break
                time.sleep(0.03)
            with open(d + "/rom") as f:
                self.assertEqual(f.read(), rom)
            with open(d + "/forest-start.pid") as f:
                pid = f.read().strip()
            self.assertTrue(starting.up(d + "/forest-start.pid"))
            with open(d + "/forest-start.pid", "w") as f:
                f.write(pid + " leads\n")
            subprocess.run(["sh", "-c", scripts["game-end"]], check=True, timeout=5)
            time.sleep(0.3)
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                self.assertIn(b"start.py", f.read(), "it outlives its entry")
            with open(d + "/forest-start.pid", "w") as f:
                f.write(pid + "\n")
            subprocess.run(["sh", "-c", scripts["game-end"]], check=True, timeout=5)
            time.sleep(0.3)
            self.assertFalse(starting.up(d + "/forest-start.pid"))
            state = open("/proc/%s/stat" % pid).read().split()[2] if os.path.exists("/proc/" + pid) else "Z"
            self.assertEqual(state, "Z")
            subprocess.run(["sh", "-c", scripts["game-end"]], check=True, timeout=5)  # nothing there any more
            open(d + "/game-start.off", "w").close()
            os.remove(d + "/rom")
            subprocess.run(["sh", "-c", scripts["game-start"], "sh", rom], check=True, timeout=5)
            time.sleep(0.3)
            self.assertFalse(os.path.exists(d + "/rom"))


@unittest.skipUnless(
    PyQt5 and shutil.which("Xvfb") and os.access("/var/run", os.W_OK),
    "needs Xvfb, and to write in /var/run as root does",
)
class OneAfterTheOther(Box):
    """the page of "Surprise Me" and that of the game which it picks, as programs"""

    def setUp(self):
        super().setUp()
        name = ":%d" % (200 + os.getpid() % 700)
        x = subprocess.Popen(
            ["Xvfb", name, "-screen", "0", "800x600x24", "-noreset"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(lambda: (x.kill(), x.wait()))
        self.env = {**os.environ, "DISPLAY": name, "FOREST_ROOT": accent.ROOT}
        self.env.pop("QT_QPA_PLATFORM", None)
        for _ in range(100):
            if os.path.exists("/tmp/.X11-unix/X" + name[1:]):
                return
            time.sleep(0.1)
        self.fail("no screen")

    def run_it(self, *words):
        p = subprocess.Popen([sys.executable, *words], env=self.env, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.kill(), p.wait()))
        return p

    def page(self, rom):
        return self.run_it(TOP + "/game-start/start.py", "/userdata/roms/" + rom)

    def covered(self, want, seconds=10):
        """does a page of ours lie over the screen, and has this one the lock?"""
        code = (
            "import sys; sys.path.insert(0, %r); from forest import process, x11\n"
            "print(x11.Screen().hidden(), bool(process.only_copy('/var/run/forest-start.lock')))" % TOP
        )
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            said = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True).stdout
            if said.split() == want:
                return
            time.sleep(0.05)
        self.fail("%s, not %s" % (said, want))

    def test_the_first_waits_for_the_second(self):
        self.put("/surprise.py", "import time; time.sleep(30)")
        behind = self.run_it(accent.ROOT + "/surprise.py")
        first = self.page("ports/Surprise\\ Me.sh")
        self.covered(["True", "True"])  # it has let go of the lock
        with open(starting.PID) as f:
            self.assertEqual(f.read(), "%d leads\n" % first.pid)
        time.sleep(2.6)
        self.assertIsNone(first.poll(), "longer than any other page: what comes is on its way")
        second = self.page("snes/It's.sfc")
        first.wait(5)
        self.assertIsNone(second.poll())
        self.covered(["True", "False"], 1)
        behind.kill()

    def test_nothing_comes(self):
        first = self.page("ports/Surprise\\ Me.sh")
        self.covered(["True", "True"])
        self.assertEqual(first.wait(6), 0)
        self.covered(["False", "True"], 1)


@unittest.skipUnless(PyQt5 and LINUX, "needs PyQt5")
class Drawn(Box):
    def test_the_page(self):
        """with a scene and without; the word moves, and nothing is over it"""
        code = (
            "import sys; sys.path[:0] = [%r, %r]; import start; from forest import qt; qt.offscreen()\n"
            "from PyQt5 import QtCore, QtGui, QtWidgets; app = QtWidgets.QApplication(['x'])\n"
            "shot = QtGui.QImage(320, 240, QtGui.QImage.Format_RGB32); shot.fill(QtGui.QColor('#E0D0FF'))\n"
            "for w, h in ((1920, 1080), (1024, 768)):\n"
            "    page = start.Scene(w, h, 'A name that is so long that it does not fit on one line of any page at all', None, 'hop')\n"
            "    for pic in (None, shot):\n"
            "        page.under = page.make(pic); seen = []\n"
            "        for t in (1.5, 2.6, 2.7):\n"
            "            im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32); p = QtGui.QPainter(im); page.paint(p, t); p.end()\n"
            "            lit = sum(im.pixelColor(x, y).lightness() > 180 for x in range(w // 4, 3 * w // 4, 3) for y in range(int(h * .8), int(h * .95), 3)); seen.append(lit)\n"
            "        edge = im.pixelColor(3, h // 2).lightness(); print(min(seen) > 40, edge < 100, (edge > 25) == bool(pic))"
        ) % (TOP, TOP + "/game-start")
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(out.stdout.split(), ["True"] * 12, out.stderr)

    def test_as_a_file(self):
        target = accent.ROOT + "/a.png"
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "FOREST_ROOT": accent.ROOT}
        words = [
            sys.executable,
            TOP + "/game-start/start.py",
            "--png",
            target,
            "/userdata/roms/snes/It's.sfc",
            "neon",
            "3",
        ]
        subprocess.run(words, check=True, timeout=60, env=env)
        self.assertGreater(os.path.getsize(target), 5000)


if __name__ == "__main__":
    unittest.main()
