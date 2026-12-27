"""The recolouring on lines written for the test. The theme itself is not in this repository, so a run on the whole theme
is a run on the box: forest_es.py stops at the first thing it does not find."""

import contextlib, glob, hashlib, io, itertools, json, os, re, shutil, sys, tempfile, unittest
import xml.etree.ElementTree as ET
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
sys.path.insert(0, TOP + "/menu-theme")
from forest import look

try:
    import PIL
except ImportError:
    PIL = None
if PIL:
    import forest_es, motion_es, polish_es
    from PIL import Image
    from forest import families


@unittest.skipUnless(PIL, "no Pillow here")
class Theme(unittest.TestCase):
    def test_white_text_is_cream_and_an_image_stays(self):
        self.assertEqual(
            forest_es.cream(
                '<text name="a"><color>FFFFFF80</color></text><image name="b"><color>FFFFFF</color></image>'
            ),
            '<text name="a"><color>F3F1EA80</color></text><image name="b"><color>FFFFFF</color></image>',
        )

    def test_a_system_gets_the_one_green(self):
        self.assertEqual(
            forest_es.system(
                "<selectorColor>AB12CD</selectorColor><x>ab12cd80</x><selectedColor>ffffff</selectedColor>"
            ),
            "<selectorColor>187542</selectorColor><x>18754280</x><selectedColor>F3F1EA</selectedColor>",
        )

    def test_the_video_behind_a_system_heeds_the_setting(self):
        """its own fixed delay goes, so that of theme.xml counts; one for a chosen setting stays, and so does that of the
        lists"""
        own = '<video name="backgroundvideo" extra="true">\n<size>1 2</size>\n  <delay>2</delay>\n<effect>none</effect></video>'
        rest = (
            '<video name="backgroundvideo">\n<delay ifSubset="mainVideoDelay:5 Seconds">5</delay>\n</video>'
            '<video name="md_video">\n<delay>0.5</delay>\n</video>'
        )
        self.assertEqual(
            polish_es.system(own + rest),
            '<video name="backgroundvideo" extra="true">\n<size>1 2</size>\n<effect>none</effect></video>' + rest,
        )

    def test_the_name_of_a_list_without_a_logo_stands_on_the_shade(self):
        page = (
            '<text name="systemName" extra="true">\n<text>${system.fullName}</text>\n<zIndex>31</zIndex>\n</text>'
            '<image name="scanlines"><zIndex>31</zIndex></image>'
            '<image name="background2" extra="static">\n<zIndex>30</zIndex>\n</image>'
        )
        new = ET.fromstring("<theme>%s</theme>" % polish_es.system_page(page))
        self.assertEqual(
            {e.get("name"): int(e.findtext("zIndex")) for e in new},
            {"systemName": 32, "scanlines": 31, "background2": 30, "forest-shade": 31},
        )

    def test_panels_keep_colours_and_alpha(self):
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGBA", (3, 1))
            im.putdata([(60, 60, 60, 128), (200, 30, 30, 255), (240, 240, 240, 255)])
            im.save(d + "/a.png")
            forest_es.panel(d + "/a.png", d + "/b.png")
            self.assertEqual(
                [Image.open(d + "/b.png").getpixel((x, 0)) for x in range(3)],
                [(45, 49, 47, 128), (200, 30, 30, 255), (240, 240, 240, 255)],
            )

    def test_a_change_that_does_not_fit_stops(self):
        with self.assertRaises(AssertionError):
            polish_es.swap("abc", "x", "y")
        with self.assertRaises(AssertionError):
            motion_es.one("aa", "a", "b")

    def test_a_broken_theme_is_not_written(self):
        """the menu would show its bare own look. It does not mind lines of dashes in a comment"""
        good = '<theme><!-- ----- the lists ----- --><view name="system"/></theme>'
        self.assertEqual(forest_es.whole(good), good)
        for bad in (
            good.replace('"system"', '\\"system\\"'),
            good.replace("</theme>", ""),
            good.replace("system", "a & b"),
        ):
            with self.assertRaises(AssertionError):
                forest_es.whole(bad, good)
            self.assertEqual(forest_es.whole(bad, "<theme>&</theme>"), bad, "the menu takes the theme's own")

    def test_moves(self):
        text = "<carousel>\n\t\t<systemInfoDelay>700</systemInfoDelay>\n\t\t<defaultTransition>fade</defaultTransition>\n\t</carousel>"
        new = motion_es.theme(text)
        self.assertIn("<systemInfoDelay>200</systemInfoDelay>\n\t\t<transitionSpeed>250</transitionSpeed>\n", new)
        self.assertEqual(new.count("transitionSpeed"), 2)

    def test_hint_shows_the_letter_on_the_pad(self):
        text = polish_es.button("<image>\n" + "\t<path>./old.png</path>\n" * 32 + "</image>", "a")
        self.assertEqual(text.count("forest-east.png"), 2)
        self.assertNotIn("old", text)

    def test_pictures(self):
        with tempfile.TemporaryDirectory() as d:
            seen = set()
            for its in families.KINDS.values():
                polish_es.pictures(d, look.FONTS, its)
                self.assertEqual(
                    sorted(os.listdir(d)),
                    [
                        "forest-%s.png" % n
                        for n in (
                            "back",
                            "divider",
                            "east",
                            "field-on",
                            "field",
                            "menu",
                            "north",
                            "options",
                            "select",
                            "shade",
                            "south",
                            "tile",
                            "west",
                        )
                    ],
                )
                im = Image.open(d + "/forest-south.png")
                self.assertEqual(im.size, (72, 72))
                self.assertIn(look.rgb(look.CREAM, 255), im.getdata())
                seen.add(im.tobytes())
            self.assertEqual(len(seen), 4, "A, B, a cross, or four dots")
            for file in "field", "field-on":  # what is typed is cream: it can be read on it
                im = Image.open(d + "/forest-%s.png" % file)
                self.assertEqual((im.size, im.getpixel((24, 24))), ((48, 48), look.rgb(look.BG, 255)))
            im = Image.open(d + "/forest-shade.png")
            dark = lambda x, y: im.getpixel((int(im.width * x), int(im.height * y)))[3]
            self.assertGreater(dark(0.3, 0.8), 170)
            self.assertGreater(dark(0.92, 0.06), 120)
            self.assertEqual(
                [dark(0.6, 0.3), dark(0.75, 0.5), dark(0.02, 0.1)], [0, 0, 0], "the artwork stays as it is"
            )

    def test_a_video_keeps_its_shape(self):
        """behind the list of consoles it is cut off, not squeezed. The DS has two screens, and a place of its own"""
        place = '<video name="backgroundvideo" extra="true">\n<pos>0.229166666666667 0</pos><size>%s</size></video>'
        wide, ds = place % "0.770833333333333 1", place % "0.770833333333333 2"
        self.assertIn("<minSize>0.770833333333333 1</minSize></video>", polish_es.system(wide))
        self.assertNotIn("<size>", polish_es.system(wide))
        self.assertEqual(polish_es.system(ds), ds)
        other = '<image name="x"><size>0.770833333333333 1</size></image>'
        self.assertEqual(polish_es.video(other + ds), other + ds)

    def test_a_ring_that_can_be_seen(self):
        """the chosen tile's edge is thin: the lighter green. Areas keep the darker one"""
        text = polish_es.system(
            "<selectorColor>%s</selectorColor><backgroundEdgeColor>%s</backgroundEdgeColor><backgroundEdgeColor>00000000</backgroundEdgeColor><pos>0.3239583333333333 0.933</pos> <origin>0 1</origin>"
            % ((polish_es.GREEN,) * 2)
        )
        self.assertIn("<selectorColor>%s<" % polish_es.GREEN, text)
        self.assertIn("<backgroundEdgeColor>%s<" % look.RING[1:], text)
        self.assertIn("<backgroundEdgeColor>00000000<", text)


class Font(unittest.TestCase):
    """Batocera's notices take their font from the theme, which has none: ours is put there, and goes again. One that
    was there is the owner's"""

    NAME = "resources/ubuntu_condensed.ttf"

    def setUp(self):
        import setup_es

        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.setup = setup_es
        for name, path in {
            "THEME": "/theme",
            "COPY": "/copy",
            "OLD": "/copy.old",
            "ASIDE": "/copy.edited",
            "WORKING": "/copy.working",
            "MADE": "/files.json",
            "YOURS": "/yours",
        }.items():
            p = mock.patch.object(setup_es, name, self.d + path)
            p.start()
            self.addCleanup(p.stop)
        os.mkdir(self.d + "/theme")

    def put(self, path, data):
        os.makedirs(os.path.dirname(self.d + path), exist_ok=True)
        with open(self.d + path, "wb") as f:
            f.write(data)

    def left(self):
        self.setup.ours_only()
        return os.path.exists(self.d + "/theme/resources")

    def test_ours_goes(self):
        with open(look.font_file(), "rb") as f:
            self.put("/theme/" + self.NAME, f.read())
        self.assertFalse(self.left())

    def test_ours_of_an_earlier_version_goes(self):
        self.put("/theme/" + self.NAME, b"old")
        self.put("/files.json", json.dumps({self.NAME: self.setup.sha(self.d + "/theme/" + self.NAME)}).encode())
        self.assertFalse(self.left())

    def test_the_owners_stays(self):
        # so it is in the copy, and comes back
        self.put("/theme/" + self.NAME, b"mine")
        self.assertTrue(self.left())
        self.assertIn(self.NAME, self.setup.files(self.d + "/theme"))
        self.put("/copy/" + self.NAME, b"mine")
        self.assertTrue(self.left())

    def ours(self):
        """setup_es.py with collections and the installer's backup in the folder of the test"""
        self.enterContext(mock.patch.object(self.setup, "ART", self.d + "/art"))
        self.enterContext(mock.patch.object(self.setup, "SYS", self.d))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def get(self, path):
        with open(self.d + path, "rb") as f:
            return f.read()

    def test_a_list_of_ours_is_no_part_of_the_theme(self):
        """Continue Playing: its theme.xml is that of collections while that is there, else the theme's or the owner's.
        What else is in the folder never is ours"""
        for name in ("Guitar", "auto-lastplayed", "auto-favorites"):
            self.put("/theme/%s/theme.xml" % name, b"")
            self.put("/theme/%s/_inc/marker.png" % name, b"")
        self.put("/art/auto-favorites/_inc/mainlogo.svg", b"")  # a logo alone changes nothing
        self.ours()
        its = lambda: self.setup.files(self.d + "/theme")
        all_ = ["auto-%s/%s" % (n, f) for n in ("favorites", "lastplayed") for f in ("_inc/marker.png", "theme.xml")]
        self.assertEqual(its(), all_)
        self.assertEqual(forest_es.systems(self.d + "/theme"), ["Guitar", "auto-favorites", "auto-lastplayed"])
        self.put("/art/auto-lastplayed/theme.xml", b"")
        self.assertEqual(its(), all_[:-1])
        self.assertEqual(forest_es.systems(self.d + "/theme"), ["Guitar", "auto-favorites"])

    def test_an_update_of_the_theme_leaves_the_owners_folders(self):
        """it brings nothing for them, so they are still in our colours then: those are not taken for the untouched ones"""
        self.ours()
        look_ = look.PANEL[1:].encode()
        names = (
            "theme.xml",
            "snes/theme.xml",
            "Mine/theme.xml",
            "_inc/assets/forest-tile.png",
            self.NAME,
            "_inc/assets/forest-field-on.png",
        )
        for then in ("on", "off"):
            with self.subTest(then=then):
                for name, data in zip(names, (b"the theme", b"red", b"mine")):
                    self.put("/copy/" + name, data)
                for name, data in zip(names, (look_, b"green", b"mine in green", b"tile", b"font", b"field")):
                    self.put("/theme/" + name, data)
                made = {n: self.setup.sha(self.d + "/theme/" + n) for n in names}
                self.put("/files.json", json.dumps(made).encode())
                self.put("/theme/theme.xml", b"a newer theme")
                self.put("/theme/snes/theme.xml", b"newer red")
                with (
                    mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0)),
                    mock.patch.object(self.setup.choices, "seen"),
                ):
                    getattr(self.setup, then)()
                where = "/copy/" if then == "on" else "/theme/"
                self.assertEqual([self.get(where + n) for n in names[:3]], [b"a newer theme", b"newer red", b"mine"])
                for name in names[3:]:  # ours alone
                    self.assertFalse(os.path.exists(self.d + where + name), name)

    def test_the_owners_file_comes_back_after_all_are_gone(self):
        """it was in our colours when collections came and kept it. Until our look goes, or the theme is updated, it is
        known which one that is"""
        name, look_ = "auto-allgames/theme.xml", look.PANEL[1:].encode()
        kept = "/forest-backup/collections/userdata/themes/es-theme-retrofix/" + name
        self.ours()
        for was, comes in ((b"ours", b"red"), (b"edited since", b"edited since")):
            for then in ("off", "updated"):
                with self.subTest(was=was, then=then):
                    self.put("/copy/theme.xml", b"the theme")
                    self.put("/copy/" + name, b"red")
                    self.put("/theme/theme.xml", look_)
                    self.put("/theme/" + name, b"collections")
                    self.put("/art/" + name, b"collections")
                    self.put(kept, was)
                    self.put("/files.json", json.dumps({name: hashlib.sha256(b"ours").hexdigest()}).encode())
                    with (
                        mock.patch.object(self.setup.subprocess, "run", return_value=mock.Mock(returncode=0)),
                        mock.patch.object(self.setup.choices, "seen"),
                    ):
                        self.setup.on()
                        self.assertEqual(self.get(kept), was, "still in our colours, as all the theme")
                        if then == "off":
                            self.setup.off()
                        else:
                            self.put("/theme/theme.xml", b"a newer theme")
                            self.setup.on()
                    self.assertEqual(self.get(kept), comes)
                    self.assertEqual(self.get("/theme/" + name), b"collections")
                    self.setup.shutil.rmtree(self.d + "/copy", ignore_errors=True)


class AnyOrder(unittest.TestCase):
    """setup_es.py on and off, collections there and gone, the theme updated or installed again, the owner at work in it,
    and the power gone in the middle: whatever comes first, at the end all is as the owner had it. The painter is a
    stand-in that writes before what is there"""

    OWN = {"Mine/theme.xml": "mine", "auto-allgames/theme.xml": "red", "auto-allgames/_inc/marker.png": "a marker"}
    LIST = "auto-allgames/theme.xml"
    KEPT = "/forest-backup/collections/userdata/themes/es-theme-retrofix/" + LIST
    DOES = "on", "off", "come", "go", "update", "again", "edit", "cut"

    def setUp(self):
        import setup_es

        self.setup = setup_es
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(mock.patch.object(setup_es.choices, "seen"))
        self.enterContext(mock.patch.object(setup_es.subprocess, "run", self.paint))

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.d + path), exist_ok=True)
        with open(self.d + path, "w") as f:
            f.write(text)

    def get(self, path):
        try:
            with open(self.d + path) as f:
                return f.read()
        except OSError:
            return None

    def paint(self, *_, **__):
        names = [n for n in self.setup.files(self.d + "/copy") if n != "theme.xml"]
        for name in names[: len(names) // 2] if self.dark else names:
            self.put("/theme/" + name, "painted " + self.get("/copy/" + name))
        if self.dark:
            raise KeyboardInterrupt
        self.put("/theme/_inc/assets/forest-tile.png", "painted")
        self.put("/theme/theme.xml", look.PANEL[1:] + self.get("/copy/theme.xml"))
        return mock.Mock(returncode=0)

    def do(self, what):
        self.dark = what == "cut"
        if what in ("on", "off"):
            self.setup.main([what])
        elif what == "cut":
            with contextlib.suppress(KeyboardInterrupt):
                self.setup.main(["on"])
        elif what == "come" and self.get("/art/" + self.LIST) is None:
            self.put(self.KEPT, self.get("/theme/" + self.LIST))
            self.put("/art/" + self.LIST, "ours")
            self.put("/theme/" + self.LIST, "ours")
        elif what == "go" and self.get("/art/" + self.LIST):
            os.remove(self.d + "/art/" + self.LIST)
            os.replace(self.d + self.KEPT, self.d + "/theme/" + self.LIST)
        elif what in ("update", "again"):
            self.version += what == "update"
            for name in ("theme.xml", "snes/theme.xml"):
                self.put("/theme/" + name, "%s %d" % (name, self.version))
        elif what == "edit":
            self.put("/theme/Mine/theme.xml", "edited")

    def try_(self, order):
        with tempfile.TemporaryDirectory() as self.d:
            its = {"THEME": "/theme", "COPY": "/copy", "OLD": "/copy.old", "ASIDE": "/copy.edited", "SYS": "/"}
            its |= {"WORKING": "/copy.working", "MADE": "/files.json", "YOURS": "/yours", "ART": "/art"}
            with mock.patch.multiple(self.setup, **{k: (self.d + v).rstrip("/") for k, v in its.items()}):
                self.version = 0
                for name, text in self.OWN.items():
                    self.put("/theme/" + name, text)
                self.do("again")
                for what in order:
                    self.do(what)
                end = {n: self.get("/theme/" + n) for n in ("theme.xml", "snes/theme.xml", *self.OWN)}
                want = {n: "%s %d" % (n, self.version) for n in ("theme.xml", "snes/theme.xml")} | self.OWN
                if "edit" in order and end["Mine/theme.xml"] == "edited":
                    want["Mine/theme.xml"] = "edited"
                elif "edit" in order:
                    kept = [self.get("/yours/themes/es-theme-retrofix/Mine/theme.xml" + n) for n in ("", ".2", ".3")]
                    self.assertIn("edited", kept, order)
                self.assertEqual(end, want, order)
                left = {os.path.relpath(p, self.d) for p in glob.glob(self.d + "/*")}
                self.assertLessEqual(left, {"theme", "art", "yours", "forest-backup"}, order)
                self.assertFalse(os.path.exists(self.d + "/theme/_inc/assets/forest-tile.png"), order)

    def test_all_of_them(self):
        """what is cut off is done again or taken back before anything else: the command `forest` does so by itself"""
        after_a_cut = re.compile("cut (cut |again )*(come|go|update|edit)")
        orders = [
            (*order, *end)
            for long in range(1, 5 if os.environ.get("SLOW") else 3)
            for order in itertools.product(self.DOES, repeat=long)
            for end in (("off", "go"), ("go", "off"))
        ]
        orders = [o for o in orders if not after_a_cut.search(" ".join(o))]
        self.assertGreater(len(orders), 100)
        for order in orders:
            self.try_(order)


if __name__ == "__main__":
    unittest.main()
