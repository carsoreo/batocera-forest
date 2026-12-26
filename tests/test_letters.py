"""How Starting and Closing are written: which style when, and that every one of them stays where it may draw, on any screen"""

import json, os, subprocess, sys, tempfile, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest import accent, letters as s

try:
    import PyQt5
except ImportError:
    PyQt5 = None


class Which(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.said, self.day, self.seasons = "random", "2026-06-15", True
        for what, name, value in (
            (s, "NOTE", self.d + "/note"),
            (
                s.settings,
                "get",
                lambda name: {"season_letters": self.seasons, "letters": self.said, "motion": "full"}[name],
            ),
            (s.time, "strftime", lambda how: self.day),
        ):
            p = mock.patch.object(what, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_never_the_same_twice(self):
        seen = [s.begin("/roms/%d.zip" % n, now=n) for n in range(300)]
        self.assertEqual(set(seen), set(s.STYLES))
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))

    def test_one_that_is_set(self):
        self.said = "hop"
        self.assertEqual([s.begin("/a", now=0), s.begin("/a", now=900), s.begin("/b", now=901)], ["hop"] * 3)

    def test_one_start_on_all_its_pages(self):
        """the screensaver, then the screen in front of Steam, then the page that waits for the end; the controls card
        may hold the start for a while"""
        for n in range(20):
            t = 1000 * n
            first = s.begin("/userdata/roms/steam/Hades.steam", now=t)
            self.assertEqual([s.begin("/roms/steam/Hades.steam", now=t + more) for more in (41, 45)], [first] * 2)
            self.assertNotEqual(s.begin("/roms/steam/Hades.steam", now=t + s.ONE_START), first)

    def test_a_packed_game(self):
        for n in range(20):
            first = s.begin("/userdata/roms/psx/A.B (USA).squashfs", now=99 * n)
            self.assertEqual(s.begin("/var/run/squashfs/A.B (USA)/game.cue", now=99 * n + 5), first)
        self.assertEqual(
            [
                s.key(r)
                for r in (
                    "/userdata/roms/psx/A.B (USA).squashfs",
                    "/var/run/squashfs/A.B (USA)/game.cue",
                    '/x/It\'s "one"\n.zip',
                    "",
                    None,
                )
            ],
            ["A.B (USA)", "A.B (USA)", 'It\'s "one"\n', "", ""],
        )

    def test_after_the_end_it_is_a_new_start(self):
        """also after one that was called off: the same game may start again within the minute"""
        for n in range(20):
            style = s.begin("/a", now=n)
            s.over("/a")
            self.assertNotEqual(s.begin("/a", now=n + 2), style)

    def test_the_end_of_another_game(self):
        """does not touch the start that is under way"""
        for n in range(20):
            style = s.begin("/a", now=n)
            s.over("/b")
            self.assertEqual(s.begin("/a", now=n + 2), style)
            s.over("/a")

    def test_a_note_that_makes_no_sense(self):
        for text in (
            "",
            "[]",
            "{",
            '{"style": "x", "game": "a", "at": 0}',
            '{"style": "hop"}',
            '{"style": "hop", "game": "a", "at": "never"}',
            "\0",
            '{"style": "hop", "game": "a", "at": 1%s}' % ("0" * 400),
            "[" * 100000,
        ):
            with open(s.NOTE, "w") as f:
                f.write(text)
            self.assertIn(s.begin("/a", now=1), s.STYLES)
            s.over("/a")

    def test_no_place_for_the_note(self):
        with mock.patch.object(s, "NOTE", self.d + "/no/such/folder"):
            self.assertIn(s.begin("/a"), s.STYLES)
            s.over("/a")

    def test_a_time_of_the_year(self):
        days = {
            "12-17": "",
            "12-18": "snow",
            "12-25": "snow",
            "12-30": "snow",
            "12-31": "fireworks",
            "01-01": "fireworks",
            "01-02": "",
            "10-14": "",
            "10-15": "pumpkin",
            "10-31": "pumpkin",
            "11-01": "",
            "07-04": "",
        }
        seen = {}
        for day in days:
            self.day = "2026-" + day
            seen[day] = s.season()
        # the clock is not set yet
        self.assertEqual(seen, days)
        self.day = "1970-01-01"
        self.assertEqual(s.season(), "")

    def test_the_letters_of_the_season(self):
        """among the others, never twice in a row; not when one style is set, or when they are switched off"""
        self.day = "2026-12-25"
        seen = []
        for n in range(300):
            seen.append(s.begin("/%d" % n, now=n))
            self.assertEqual(s.begin("/%d" % n, now=n + 0.5), seen[-1])
        self.assertEqual(set(seen), {*s.STYLES, "snow"})
        self.assertGreater(seen.count("snow"), 60)
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))
        self.said = "reels"
        self.assertEqual({s.begin("/%d" % n, now=n) for n in range(40)}, {"reels"})
        self.said = "random"
        self.seasons = False
        self.assertNotIn("snow", {s.begin("/%d" % n, now=n) for n in range(99)})

    def test_less_motion(self):
        """the letters stand still, whatever else is set"""
        with mock.patch.object(s.settings, "calm", lambda: True):
            for self.said in ("random", "hop"):
                self.assertEqual({s.begin("/%d" % n, now=n) for n in range(20)}, {"plain"})

    def test_the_setting(self):
        one = s.settings.ALL["letters"]
        self.assertEqual((one.default, one.of[1:]), ("random", s.STYLES))
        self.assertFalse(one.shared)


DRAW = """
import sys; sys.path.insert(0, %r)
from forest import qt; qt.offscreen()
from PyQt5 import QtGui, QtWidgets
app = QtWidgets.QApplication(["x"])
from forest import letters, letters_in, letters_out, look
import hashlib, json
W, H = int(sys.argv[1]), int(sys.argv[2]); out = {}

def ink(word, t, light, without=False):
    im = QtGui.QImage(W, H, QtGui.QImage.Format_ARGB32_Premultiplied); im.fill(0); p = QtGui.QPainter(im); word.draw(p, t, light)
    assert p.opacity() == 1 and not p.hasClipping() and p.transform().isIdentity()          # the page goes on drawing with it
    if without: p.setCompositionMode(p.CompositionMode_Clear); p.fillRect(word.area, QtGui.QColor(0, 0, 0))
    p.end(); bits = im.constBits(); bits.setsize(im.sizeInBytes()); data = bytes(bits); all_.update(data); return len(data) - data.count(0)

for style in (*letters.STYLES, *(s[0] for s in letters.SEASONS), "plain"):
    small = (H * .895, .74)
    for name, word in (("in", letters_in.make(style, "Starting", W, H)), ("update", letters_in.make(style, "Updating", W, H)), ("out", letters_out.make(style, W, H)), ("out-small", letters_out.make(style, W, H, *small))):
        a = word.area; assert 0 <= a.left() and a.right() < W and 0 <= a.top() and a.bottom() < H, (style, name, a)
        all_ = hashlib.md5(); times = [n * .29 for n in range(40 if H < 700 else 20 if H < 1100 else 9)]; outside = max(ink(word, t, min(1, t / 9), True) for t in times)
        all_ = hashlib.md5(); out[style + " " + name] = [outside, ink(word, .3, 0), ink(word, 2.25, .5), ink(word, 40, 1), None]; out[style + " " + name][4] = all_.hexdigest()
print(json.dumps(out))
"""


@unittest.skipUnless(PyQt5, "needs PyQt5")
class Drawn(unittest.TestCase):
    def draw(self, w, h, colour="forest"):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/userdata/system")
            with open(d + "/userdata/system/forest.json", "w") as f:
                json.dump({"accent": colour}, f)
            r = subprocess.run(
                [sys.executable, "-c", DRAW % TOP, str(w), str(h)],
                capture_output=True,
                text=True,
                timeout=300,
                env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "FOREST_ROOT": d},
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

    def test_all(self):
        """nothing outside of the area that is painted anew; Closing is there at once, Starting after two seconds, and
        both for as long as it takes"""
        for w, h in ((320, 240), (640, 480), (1280, 720), (1024, 768), (1920, 1080), (3840, 2160)):
            for name, (outside, first, later, last, _) in self.draw(w, h).items():
                with self.subTest(name, w=w, h=h):
                    self.assertEqual(outside, 0)
                    self.assertGreater(later, h)
                    self.assertGreater(last, h)
                    if " out" in name:
                        self.assertGreater(first, h)

    def test_the_owners_colour(self):
        """is in every style that has a colour at all"""
        green, blue = self.draw(640, 480), self.draw(640, 480, "blue")
        differ = {name.split()[0] for name in green if green[name][4] != blue[name][4]}
        self.assertEqual(differ, {name.split()[0] for name in green} - {"plain", "pumpkin"})

    def test_one_word_after_another(self):
        """in front of a Steam game: what is painted anew holds the word that goes as well as the one that comes"""
        code = (
            "import sys; sys.path[:0] = [%r, %r]; from forest import qt; qt.offscreen(); from PyQt5 import QtCore, QtGui, QtWidgets; app = QtWidgets.QApplication(['x']); import scene\n"
            "for style in ('neon', 'snake', 'fill'):\n"
            "    s = scene.Scene(QtCore, QtGui, 1280, 720, '/x/G.steam', style); first = QtCore.QRect(s.sign('Starting')); two = s.sign('Updating'); all_ = s.sign(scene.OFFLINE)\n"
            "    assert first == s.words['Starting'].area and two.contains(first) and two.contains(s.words['Updating'].area) and all_.contains(two) and all_.contains(s.offline), style\n"
            "    im = QtGui.QImage(1280, 720, QtGui.QImage.Format_RGB32); im.fill(0); p = QtGui.QPainter(im); s.word(p, scene.OFFLINE, 1); s.word(p, 'Closing', 1); p.end()"
        ) % (TOP, TOP + "/steam-games")
        r = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_the_letters_there_are(self):
        from forest import letters_in

        self.assertEqual(set("STARTINGUPDATINGCLOSING"), set(letters_in.BLOCKS))
        self.assertEqual({len(rows.split()) for rows in letters_in.BLOCKS.values()}, {letters_in.Blocks.ROWS})
        self.assertTrue(all(len({len(row) for row in rows.split()}) == 1 for rows in letters_in.BLOCKS.values()))

    def test_a_sign_that_comes_on(self):
        from forest.letters_in import tube_light as light

        self.assertTrue(all(0 <= light(t / 50, i, 8) <= 1 for t in range(600) for i in range(8)))
        self.assertTrue(all(light(t / 50, i, 8) > 0.5 for t in range(120, 600) for i in range(8)))

    def test_all_styles_have_an_ending(self):
        from forest import letters_in, letters_out
        from forest import letters_season

        self.assertEqual(tuple(letters_in.STYLES), s.STYLES)
        self.assertEqual(tuple(letters_out.STYLES), s.STYLES)
        self.assertEqual({one[0] for one in s.SEASONS}, set(letters_season.IN))
        self.assertEqual(set(letters_season.OUT), set(letters_season.IN))


if __name__ == "__main__":
    unittest.main()
