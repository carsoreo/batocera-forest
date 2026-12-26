"""The scenes behind the logos: which picture belongs to which game, what is written into a list, and what is never touched"""

import contextlib, io, os, sys, tempfile, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/menu-theme"]
from forest import accent
import scenes as s

LIST = """<?xml version="1.0"?>
<gameList>
\t<game id="12">
\t\t<path>./Zelda.sfc</path>
\t\t<name>Zelda &amp; more</name>
\t\t<video>./videos/Zelda &amp; more-video.mp4</video>
\t\t<odd thing="x">kept</odd>
\t</game>
\t<game><path>./Own.sfc</path><video>./videos/Own-video.mp4</video><titleshot>./images/Own-titleshot.png</titleshot></game>
\t<game><path>./None.sfc</path><image>./images/None.png</image></game>
\t<game><path>./Not made.sfc</path><video>./videos/Not made-video.mp4</video></game>
\t<folder><path>./x</path><video>./videos/Zelda-video.mp4</video></folder>
</gameList>
"""


class Lists(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, accent, "ROOT", accent.ROOT)
        accent.ROOT = d.name
        self.path = "/userdata/roms/snes/gamelist.xml"
        self.put(self.path, LIST)
        self.put("/userdata/roms/snes/images/forest-scenes/Zelda & more.jpg", "x")
        self.put("/userdata/roms/steam/images/Isaac-scene.jpg", "Steam's")
        self.put("/userdata/roms/steam/gamelist.xml", "<gameList></gameList>")

    def put(self, path, text):
        os.makedirs(os.path.dirname(accent.ROOT + path), exist_ok=True)
        with open(accent.ROOT + path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def test_there_and_back(self):
        """only the game that has a picture gets a line, and without it the list is as it was, to the letter"""
        s.job("on").work()
        text = s.read(self.path)
        line = "\t\t<titleshot>./images/forest-scenes/Zelda &amp; more.jpg</titleshot>\n"
        self.assertEqual(text, LIST.replace("-video.mp4</video>\n\t\t<odd", "-video.mp4</video>\n" + line + "\t\t<odd"))
        self.assertIsNone(s.job("on").work)
        s.job("off").work()
        self.assertEqual(s.read(self.path), LIST)
        self.assertIsNone(s.job("off").work)

    def test_on_one_line(self):
        self.put(
            self.path,
            "<gameList><game><path>./a</path><video>./videos/Zelda &amp; more-video.mp4</video><name>a</name></game></gameList>",
        )
        before = s.read(self.path)
        s.job("on").work()
        self.assertIn(
            "</video><titleshot>./images/forest-scenes/Zelda &amp; more.jpg</titleshot><name>", s.read(self.path)
        )
        s.job("off").work()
        self.assertEqual(s.read(self.path), before)

    def test_a_picture_that_is_gone(self):
        s.job("on").work()
        os.remove(accent.ROOT + "/userdata/roms/snes/images/forest-scenes/Zelda & more.jpg")
        s.job("on").work()
        self.assertEqual(s.read(self.path), LIST)

    def test_what_is_made(self):
        made = []
        with (
            mock.patch.object(s, "make", lambda video, scene: made.append((video, scene)) or True),
            mock.patch.object(s.process, "only_copy", lambda p: True),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            for name in ("Zelda & more", "Not made", "Own"):
                self.put("/userdata/roms/snes/videos/%s-video.mp4" % name, "v")
            with mock.patch.object(s.os, "nice", lambda n: None, create=True):
                s.make_all([])
        self.assertEqual(
            made,
            [
                ("/userdata/roms/snes/videos/%s-video.mp4" % n, "/userdata/roms/snes/images/forest-scenes/%s.jpg" % n)
                for n in ("Own", "Not made")
            ],
        )

    def test_only_its_own_pictures_go(self):
        """and the lists are as they were; the menu is closed only when it shows something else then"""
        self.put("/userdata/roms/snes/images/Own-ingame.jpg", "the owner's")
        s.job("on").work()
        j = s.job("remove")
        self.assertTrue(j.closes)
        j.work()
        self.assertEqual(s.read(self.path), LIST)
        self.assertEqual(os.listdir(accent.ROOT + "/userdata/roms/snes/images"), ["Own-ingame.jpg"])
        self.assertEqual(os.listdir(accent.ROOT + "/userdata/roms/steam/images"), ["Isaac-scene.jpg"])
        self.assertIsNone(s.job("remove").work)
        self.put("/userdata/roms/snes/images/forest-scenes/x.jpg", "x")
        j = s.job("remove")
        self.assertFalse(j.closes)
        j.work()
        self.assertEqual(s.folders(), [])

    def test_an_owners_title_shot(self):
        """stays, whatever it is called and wherever it stands"""
        for own in ("./images/Zelda-ingame.jpg", "./images/Zelda-titleshot.png"):
            for order in ((0, 1), (1, 0)):
                shots = "./images/forest-scenes/Zelda &amp; more.jpg", own
                both = "".join("<titleshot>%s</titleshot>" % shots[i] for i in order)
                self.put(
                    self.path,
                    "<gameList><game><video>./videos/Zelda &amp; more-video.mp4</video>%s</game></gameList>" % both,
                )
                for show in (True, False):
                    self.assertEqual(
                        s.marked(s.read(self.path), "snes", show),
                        s.read(self.path).replace("<titleshot>%s</titleshot>" % shots[0], ""),
                    )

    def test_odd_lines(self):
        """a value on lines of its own, and the entities that other scrapers write"""
        for video in (
            "\n\t./videos/Zelda &amp; more-video.mp4\n",
            "./videos/Zelda &#38; more-video.mp4",
            "././videos/Zelda &amp; more-video.mp4",
        ):
            self.put(self.path, "<gameList><game><video>%s</video></game></gameList>" % video)
            before = s.read(self.path)
            self.assertEqual(len(s.games("snes")), 1)
            on = s.marked(before, "snes", True)
            self.assertIn("forest-scenes/Zelda &amp; more.jpg", on)
            self.assertEqual(s.marked(on, "snes", False), before)
        self.assertEqual(s.value("<video>./videos/Kirby&apos;s.mp4</video>", "video"), "./videos/Kirby's.mp4")

    def test_where_a_scene_goes(self):
        """always the one folder of its console; two videos of the same name do not share a picture"""
        self.assertEqual(s.scene_of("./videos/.hack-video.mp4"), "./images/forest-scenes/.hack.jpg")
        found = {
            s.scene_of(v)
            for v in ("./videos/A.mp4", "./sub/videos/A.mp4", "../../videos/A.mp4", "/userdata/videos/A.mp4", "~/A.mp4")
        }
        self.assertEqual(len(found), 5)
        self.assertEqual({os.path.dirname(f) for f in found}, {"./images/forest-scenes"})
        self.assertEqual(
            [s.whole("/userdata/roms/snes", v) for v in ("./videos/A.mp4", "~/A.mp4", "/x/A.mp4")],
            ["/userdata/roms/snes/videos/A.mp4", "/userdata/system/A.mp4", "/x/A.mp4"],
        )

    def test_what_a_power_cut_leaves(self):
        """an empty picture is not shown, and is made again"""
        self.put("/userdata/roms/snes/images/forest-scenes/Zelda & more.jpg", "")
        self.assertEqual(s.marked(LIST, "snes", True), LIST)
        self.assertFalse(s.there("/userdata/roms/snes/images/forest-scenes/Zelda & more.jpg"))

    def test_two_screens(self):
        """only of the consoles that have them: an arcade game may stand upright too"""
        with mock.patch.object(s, "run", lambda *w: b"400,480\n"):
            self.assertEqual(
                [len(s.parts(accent.ROOT + "/userdata/roms/%s/videos/a.mp4" % c)) for c in ("nds", "3ds", "mame")],
                [2, 2, 1],
            )

    def test_what_is_said(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            s.main(["check"])
            s.job("on").work()
            s.main(["check"])
        self.assertEqual([line for line in out.getvalue().split("\n") if "shown" in line], ["not shown", "shown"])

    def test_the_best_moment(self):
        """many colours are worth more than a black page with a word on it; what is no picture counts for nothing"""
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("no Pillow")

        def data(im):
            b = io.BytesIO()
            im.save(b, "PNG")
            return b.getvalue()

        page = Image.new("RGB", (640, 480))
        ImageDraw.Draw(page).rectangle((250, 220, 390, 260), fill="white")
        scene = Image.new("RGB", (640, 480))
        scene.putdata([(x % 256, y % 256, (x * y) % 256) for y in range(480) for x in range(640)])
        self.assertGreater(s.worth(data(scene)), s.worth(data(page)))
        self.assertIsNone(s.worth(b"rubbish"))
        self.assertIsNone(s.worth(b""))

    def test_a_video_that_cannot_be_read(self):
        self.put("/userdata/roms/snes/videos/bad-video.mp4", "no video")
        with mock.patch.object(s.process, "find", lambda *a: None), mock.patch.object(s, "run", lambda *w: b""):
            self.assertFalse(
                s.make("/userdata/roms/snes/videos/bad-video.mp4", "/userdata/roms/snes/images/forest-scenes/bad.jpg")
            )
        self.assertFalse(os.path.exists(accent.ROOT + "/userdata/roms/snes/images/forest-scenes/bad.jpg"))


if __name__ == "__main__":
    unittest.main()
