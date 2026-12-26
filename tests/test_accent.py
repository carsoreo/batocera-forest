"""The colour that the owner chooses: what is made of it, a wrong setting, the command, and the pictures of the lists."""

import colorsys, json, math, os, random, shutil, subprocess, sys, tempfile, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
sys.path.append(TOP + "/collections")
from forest import accent as a, look

try:
    from PIL import Image
except ImportError:
    Image = None
try:
    from PyQt5 import QtGui
except ImportError:
    QtGui = None
if Image:
    import paint

SYS = "/userdata/system"
# the phone remote's tests have the same file
with open(TOP + "/tests/accents.json", encoding="utf-8") as f:
    TABLE = json.load(f)


class Folder(unittest.TestCase):
    """a box in a folder"""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(self.root + SYS + "/menu-theme")
        p = mock.patch.object(a, "ROOT", self.root)
        p.start()
        self.addCleanup(look.refresh)
        self.addCleanup(p.stop)

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.root + path), exist_ok=True)
        with open(self.root + path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())

    def get(self, path):
        with open(self.root + path, "rb") as f:
            return f.read()


class Setting(Folder):
    def said(self, text):
        self.put(a.FILE, text)
        return a.read()

    def test_good(self):
        for v in ("#2456A8", "2456a8", " #2456a8 "):
            self.assertEqual(self.said(json.dumps({"accent": v})), ("#2456A8", ""))
        self.assertEqual(self.said('{"accent": "#25a"}'), ("#2255AA", ""))
        self.assertEqual(self.said('{"accent": "Blue", "more": 1}'), (a.PRESETS["blue"], ""))

    def test_nothing_set(self):
        self.assertEqual(a.read(), (a.DEFAULT, ""))
        self.assertEqual(self.said("{}"), (a.DEFAULT, ""))

    def test_wrong(self):
        for v in (
            "",
            "{",
            "[]",
            "3",
            '"blue"',
            b"\xff\xfe",
            '{"accent": null}',
            '{"accent": 7}',
            '{"accent": ["#fff"]}',
            '{"accent": "grene"}',
            '{"accent": "##fff"}',
            '{"accent": "#12345"}',
            '{"accent": "#12345g"}',
            '{"accent": "\\ud800"}',
            '{"accent": "red;}body{"}',
            '{"accent": "%s"}' % ("a" * 99999),
            "[" * 5000,
        ):
            found, why = self.said(v)
            self.assertEqual(found, a.DEFAULT, v[:20])
            self.assertTrue(why and why.isprintable(), v[:20])
        os.remove(self.root + a.FILE)
        os.mkdir(self.root + a.FILE)
        self.assertEqual(a.read()[0], a.DEFAULT)
        look.refresh()
        self.assertEqual(look.GREEN, a.DEFAULT)

    def test_a_full_disk(self):
        self.said('{"accent": "teal"}')
        with (
            mock.patch.object(a.os, "fsync", side_effect=OSError(28, "No space left on device")),
            self.assertRaises(OSError),
        ):
            a.save("blue")
        self.assertEqual([n for n in os.listdir(self.root + SYS) if n.endswith(".new")], [])
        self.assertEqual(a.read()[0], a.PRESETS["teal"])

    def test_save_keeps_the_rest(self):
        self.put(a.FILE, '{"more": 1, "accent": "red"}')
        a.save("blue")
        self.assertEqual(json.loads(self.get(a.FILE)), {"more": 1, "accent": "blue"})
        self.put(a.FILE, "{")
        a.save("teal")
        self.assertEqual(a.read(), (a.PRESETS["teal"], ""))
        self.assertEqual(
            [n for n in sorted(os.listdir(self.root + SYS)) if n != "forest.json.lock"],
            ["forest.json", "forest.json.broken", "menu-theme"],
        )

    def test_a_program_that_goes_on_sees_it(self):
        look.refresh()
        self.assertEqual((look.GREEN, look.RING, look.GLOW, look.LIGHT), ("#187542", "#2FA866", "#78E6AA", "#D6FFE8"))
        self.assertFalse(look.refresh())
        a.save("blue")
        self.assertTrue(look.refresh())
        self.assertEqual(look.GREEN, a.PRESETS["blue"])
        self.assertFalse(look.refresh())
        os.remove(self.root + a.FILE)
        self.assertTrue(look.refresh())
        self.assertEqual(look.GREEN, a.DEFAULT)

    def test_what_the_menu_may_show(self):
        """after a choice it shows the old colour until its next start"""
        self.assertEqual(a.built(), [a.DEFAULT])
        a.build("#2C66B8")
        self.assertEqual(a.built(), ["#2C66B8", a.DEFAULT])
        a.build(a.DEFAULT)
        self.assertEqual(a.built(), [a.DEFAULT, "#2C66B8"])
        for text in ("", "{}", "[]", "[7, null]"):
            self.put(a.BUILT, text)
            self.assertEqual(a.built(), [a.DEFAULT])
        for i in range(40):
            a.build("#0000%02X" % i)
        self.assertEqual((len(a.built()), a.built()[0]), (12, "#000027"))


class Palette(unittest.TestCase):
    def good(self, accent):
        p = a.palette(accent)
        self.assertEqual(set(p), set(a.ROLES))
        for v in p.values():
            self.assertRegex(v, r"^#[0-9A-F]{6}$")
        for what, one, two, least in (
            ("text on the area", a.CREAM, p["area"], 4.5),
            ("text on a pressed button", a.CREAM, p["pressed"], 4.5),
            ("area on the page", p["area"], a.PAGE, 3),
            ("area on a card", p["area"], a.CARD, 3),
            ("ring on the page", p["ring"], a.PAGE, 4.5),
            ("ring on a card", p["ring"], a.CARD, 4.5),
            ("saver's words", p["saver"], "#282828", 4.5),
            ("logo", p["logo"], a.PAGE, 4.5),
        ):
            self.assertGreaterEqual(a.contrast(one, two), least, "%s: %s of %s" % (what, p, accent))
        light = [a.luminance(p[r]) for r in ("pressed", "area", "ring", "logo", "saver", "glow", "light", "flash")]
        self.assertEqual(light, sorted(light))
        return p

    def test_the_table(self):
        self.assertEqual({n: a.palette(n) for n in a.PRESETS}, TABLE)

    def test_the_default_is_the_green_there_always_was(self):
        self.assertEqual(a.palette(), a.ROLES)
        self.assertEqual(a.ROLES["ring"], "#2FA866")
        self.good(a.DEFAULT)

    def test_no_jump_beside_the_default(self):
        for role, v in a.palette("#187543").items():
            for x, y in zip(a.channels(v), a.channels(a.ROLES[role])):
                self.assertLessEqual(abs(x - y) * 255, 14, role)

    def test_presets_stay_as_they_are(self):
        for name, v in a.PRESETS.items():
            self.assertEqual(self.good(name)["area"], v, name)

    def test_any_colour(self):
        r = random.Random(4)
        every = (
            ["#%06X" % r.randrange(1 << 24) for _ in range(150)]
            + [a.hexa(colorsys.hsv_to_rgb(h / 24, 1, 1)) for h in range(24)]
            + ["#000000", "#FFFFFF", "#808080", "#0F1110", "#171918", "#F3F1EA", "#010000"]
        )
        for v in every:
            self.good(v)

    def test_hue_stays(self):
        for v in ("#FF7A00", "#00C2FF", "#FFE600", "#5B2BFF", "#FF2D78"):
            want = a.oklch(a.channels(v))[2]
            for role in ("area", "ring"):
                got = a.oklch(a.channels(a.palette(v)[role]))[2]
                self.assertLess(abs((got - want + math.pi) % (2 * math.pi) - math.pi), 0.06, (v, role))

    def test_grey_stays_grey(self):
        for v in a.palette("#777777").values():
            c = a.channels(v)
            self.assertLess(max(c) - min(c), 0.01)

    def test_wrong_value_is_the_default(self):
        self.assertEqual(a.palette("nonsense"), a.ROLES)

    def test_nothing_slow_on_import(self):
        """hooks start these programs in 50 ms"""
        code = (
            "import sys; sys.path.insert(0, %r); from forest import look; print(*[m for m in ('PyQt5', 'PIL', 'subprocess', 'json') if m in sys.modules])"
            % TOP
        )
        self.assertEqual(
            subprocess.run(
                [sys.executable, "-I", "-c", code],
                capture_output=True,
                text=True,
                env={**os.environ, "FOREST_ROOT": "/no such folder"},
            ).stdout.strip(),
            "",
        )


class Command(Folder):
    """accent.py beside the features, as on the box"""

    def setUp(self):
        super().setUp()
        self.there = self.root + SYS
        shutil.copytree(TOP + "/forest", self.there + "/forest", ignore=shutil.ignore_patterns("__pycache__", "fonts"))

    def run_it(self, *words):
        done = subprocess.run(
            [sys.executable, self.there + "/forest/accent.py", *words],
            env=dict(os.environ, FOREST_ROOT=self.root),
            capture_output=True,
            text=True,
        )
        return done.returncode, done.stdout, done.stderr

    def test_set_and_show(self):
        self.assertEqual(self.run_it("blue"), (0, "saved #2C66B8\ncards and panels show it from now on\n", ""))
        self.assertEqual(json.loads(self.get(a.FILE)), {"accent": "blue"})
        self.assertIn("#4894FF", self.run_it("show")[1])
        self.assertIn("blue     #2C66B8  *", self.run_it("list")[1])
        self.assertEqual(self.run_it("#2a5fb0")[0], 0)
        self.assertEqual(json.loads(self.get(a.FILE)), {"accent": "#2A5FB0"})
        self.assertIn("your own", self.run_it()[1])

    def test_no_colour(self):
        for word in ("grene", "", "#12", "x" * 5000):
            code, out, wrong = self.run_it(word)
            self.assertEqual((code, out), (1, ""))
            self.assertIn("There are: forest", wrong)
            self.assertLess(len(wrong), 300)
        self.assertEqual(
            (self.run_it("--help")[0], self.run_it("blue", "red")[0], os.path.exists(self.root + a.FILE)), (2, 2, False)
        )

    def test_a_wrong_file_is_told(self):
        self.put(a.FILE, "{")
        self.assertIn("cannot be read; everything is green", self.run_it("show")[1])

    def test_it_cannot_be_saved(self):
        os.mkdir(self.root + a.FILE)
        code, out, wrong = self.run_it("blue")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("not saved", wrong)
        self.assertEqual([n for n in os.listdir(self.there) if n.endswith(".new")], [])

    def test_many_at_once(self):
        """two phones and a PC: each is saved, and the last one stays whole"""
        words = list(a.PRESETS)[1:] * 2
        env = dict(os.environ, FOREST_ROOT=self.root)
        all_ = [
            subprocess.Popen(
                [sys.executable, self.there + "/forest/accent.py", w],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            for w in words
        ]
        self.assertEqual([p.communicate()[1] for p in all_], [b""] * len(words)) if os.name == "posix" else [
            p.communicate() for p in all_
        ]
        self.assertIn(json.loads(self.get(a.FILE))["accent"], words)

    def test_the_menu_is_redone(self):
        """the theme and the pictures by their own programs; one that fails does not keep the other"""
        self.put(SYS + "/menu-theme/forest_es.py", "import sys; sys.exit('no untouched copy')")
        self.put(SYS + "/collections/paint.py", "import os; open(os.environ['FOREST_ROOT'] + '/ran', 'w').close()")
        code, out, wrong = self.run_it("teal")
        self.assertEqual((code, wrong), (2, "the menu's theme: no untouched copy\n"))
        self.assertEqual(a.built(), [a.PRESETS["teal"], a.DEFAULT])
        self.assertIn("after its next start", out)
        self.assertTrue(os.path.exists(self.root + "/ran"))
        os.remove(self.root + "/ran")
        self.assertEqual(self.run_it("again")[0], 2)
        self.assertTrue(os.path.exists(self.root + "/ran"))
        self.assertEqual(json.loads(self.get(a.FILE)), {"accent": "teal"})


@unittest.skipUnless(Image, "no Pillow here")
class Pictures(Folder):
    def setUp(self):
        super().setUp()
        self.addCleanup(look.refresh)
        for kind, place in paint.PLACES.items():
            for folder, _, names in os.walk(TOP + "/collections/" + kind):
                for n in names:
                    if n.endswith((".jpg", ".png", ".svg", ".xml")) and (QtGui or not n.endswith(".jpg")):
                        path = os.path.join(folder, n)
                        to = self.root + place + path[len(TOP + "/collections/" + kind) :]
                        os.makedirs(os.path.dirname(to), exist_ok=True)
                        shutil.copy(path, to)

    def look(self, value):
        a.save(value)
        look.refresh()
        return paint.paint(TOP + "/collections")

    def everything(self):
        return {
            os.path.join(d, f): self.get(os.path.join(d, f)[len(self.root) :])
            for d, _, fs in os.walk(self.root)
            for f in fs
            if f not in ("forest.json", "forest.json.lock")
        }

    def test_there_and_back(self):
        """each choice is made from the green ones: green again is the same to the byte, and a second blue the same as
        the first"""
        start = self.everything()
        self.look("blue")
        blue = self.everything()
        self.look("red")
        self.look("blue")
        self.assertEqual(self.everything(), blue)
        self.look("forest")
        self.assertEqual(self.everything(), start)
        same = {
            os.path.basename(os.path.dirname(os.path.dirname(p))) + "/" + os.path.basename(p)
            for p in start
            if start[p] == blue[p]
        }
        self.assertEqual({s for s in same if not s.endswith("syslogo.svg")}, {"Party Games/mainlogo.svg"})

    def test_players_and_frets_keep_theirs(self):
        self.look("blue")
        logo = lambda n: self.get(paint.PLACES["theme"] + "/%s/_inc/mainlogo.svg" % n).decode()
        self.assertEqual((logo("Guitar").count("#34B86C"), logo("Guitar").count(look.LOGO)), (1, 1))
        self.assertEqual((logo("Party Games").count("#34B86C"), logo("Online").count("#34B86C")), (1, 0))
        self.assertNotIn("187542", self.get(paint.PLACES["theme"] + "/Guitar/theme.xml").decode())
        self.assertNotIn("2FA866", self.get(paint.PLACES["theme"] + "/Guitar/theme.xml").decode())

    def test_what_is_not_there_stays_away(self):
        shutil.rmtree(self.root + paint.PLACES["theme"])
        self.assertEqual(self.look("blue"), 12)
        self.assertFalse(os.path.exists(self.root + paint.PLACES["theme"]))

    def test_shades(self):
        """each green goes to its own new shade, the rest stays"""
        for name in a.PRESETS:
            p, move = a.palette(name), a.mover(name)
            for role in ("area", "ring", "logo"):
                self.assertLess(
                    max(abs(x - y) for x, y in zip(move(*a.channels(a.ROLES[role])), a.channels(p[role]))),
                    0.025,
                    (name, role),
                )
            for c in (
                "#0F1110",
                "#171918",
                "#2A2D2B",
                "#F3F1EA",
                "#B9B7AF",
                "#E5484D",
                "#3D8FE0",
                "#F0BC3E",
                "#EE8434",
                "#FFFFFF",
                "#000000",
            ):
                self.assertLess(max(abs(x - y) for x, y in zip(move(*a.channels(c)), a.channels(c))), 0.02, (name, c))

    @unittest.skipUnless(QtGui, "no PyQt5 here")
    def test_backgrounds(self):
        self.look("blue")
        im = QtGui.QImage(self.root + paint.PLACES["theme"] + "/Party Games/_inc/bg.jpg")
        self.assertEqual((im.width(), im.height()), (1480, 1080))
        c = im.pixelColor(1000, 200)
        self.assertLess(max(abs(x - y) for x, y in zip(c.getRgb(), look.rgb(look.GREEN))), 60)
        self.assertGreater(c.blue(), c.green() + 40)


if __name__ == "__main__":
    unittest.main()
