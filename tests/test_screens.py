"""Every page on screens of other sizes and shapes: nothing is cut off and nothing lies over something else. To look at them: tests/screens.py"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import screens  # noqa: E402
from forest import settings  # noqa: E402

try:
    import PyQt5
except ImportError:
    PyQt5 = None
# pages of one colour with something in the middle
WHOLE = ("controls", "close", "panel-kodi", "saver-start")


def with_(**said):
    """as if these settings had been made"""
    real = settings.get
    return mock.patch.object(settings, "get", lambda name: said[name] if name in said else real(name))


@unittest.skipUnless(PyQt5, "needs PyQt5")
class Screens(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = screens.start()

    def edges(self, im, part):
        """is there only one colour at the edges, `part` of the size wide?"""
        w, h = im.width(), im.height()
        x, y = int(w * part), int(h * part)
        colours = {im.pixel(a, b) for a in range(0, w, 3) for b in (0, y, h - 1 - y, h - 1)} | {
            im.pixel(a, b) for b in range(0, h, 3) for a in (0, x, w - 1 - x, w - 1)
        }
        return len(colours) == 1

    def test_with_larger_text(self):
        """the same for whoever has set it; the panel has room for its longest page"""
        import draw, panel

        with with_(text="large"):
            self.test_nothing_is_cut_off(((1280, 720), (1024, 768), (2560, 1080), (1920, 1080)))
            for name, page, _ in panel.states():
                k = draw.larger(page)
                self.assertTrue(1.1 < k <= 1.2, (name, k))
                self.assertLessEqual((draw.places(page)[-1] + draw.ROW / 2 + draw.EDGE + 40) * k, draw.HIGH, name)

    def test_nothing_is_cut_off(self, sizes=screens.SIZES):
        for size in sizes:
            with tempfile.TemporaryDirectory() as folder:
                names = []
                for name, im in screens.pages(*size, folder):
                    names.append(name)
                    self.assertEqual((im.width(), im.height()), size)
                    if name.startswith(WHOLE):
                        self.assertTrue(self.edges(im, 0.02), (size, name))
                self.assertEqual(len(names), len(set(names)))
                self.assertGreater(len(names), 15)

    def test_the_screensaver_has_a_place_for_larger_text(self):
        with with_(text="large"):
            self.test_the_screensaver_has_a_place_for_everything(1.2)

    def test_the_date_stays_beside_the_picture(self):
        """where the picture reaches down to it"""
        from PyQt5 import QtCore, QtGui
        import saver as s

        for k in ("normal", "large"):
            with with_(text=k):
                on = s.page(1920, 1080)
                x, y, w, h = s.card(640, 480, on=on)
                im = s.clock_image(QtCore, QtGui, ("12:44 PM", "Wednesday, September 30", "104\u00b0F"), on.u, 1)
                # and can be read
                self.assertGreater(
                    max(
                        im.pixelColor(a, b).lightness()
                        for a in range(0, im.width(), 2)
                        for b in range(im.height() - 40, im.height(), 2)
                    ),
                    150,
                )
                right = max(
                    a for a in range(im.width()) if any(im.pixelColor(a, b).alpha() for b in range(im.height()))
                )
                self.assertLess(s.where(on)[s.CLOCK][0] + right / on.u, x + 1, k)

    def test_the_screensaver_has_a_place_for_everything(self, larger=1.0):
        import saver as s

        for size in (*screens.SIZES, (640, 480), (800, 600), (3440, 1440), (1366, 768)):
            on = s.page(*size)
            self.assertGreaterEqual((on.wide, on.high), (int(1920 / larger), int(1080 / larger)))
            self.assertAlmostEqual(on.wide * on.u, size[0], delta=1)
            self.assertAlmostEqual(on.high * on.u, size[1], delta=1)
            for shape in ((640, 480), (854, 480), (256, 384), (480, 480), (480, 640)):
                for spot in s.SPOTS:
                    x, y, w, h = s.card(*shape, spot, on)
                    room, k = s.column(x - spot[0])
                    at = s.where(on, spot, k, 300 * k)
                    what = size, shape
                    # not stretched
                    self.assertAlmostEqual(w / h, shape[0] / shape[1], delta=0.02, msg=what)
                    # under the line at the top, over the one below
                    self.assertTrue(
                        40 <= x and x + w <= on.wide - 40 and at[s.ROW][1] + 48 <= y and y + h <= at[s.OWN_LINE][1] + 8,
                        what,
                    )
                    # the text beside it
                    self.assertLessEqual(s.EDGE + spot[0] + room, x, what)
                    self.assertGreater(room, 500 if larger == 1 else 400, what)
                    self.assertGreater(s.seen_of_it(on, 300 * k), (3 if larger == 1 else 1) * s.LINE, what)
                    self.assertLessEqual(at[s.ABOUT][1] + s.seen_of_it(on, 300 * k), at[s.CLOCK][1] + 29, what)
                    self.assertLessEqual(at[s.OWN_LINE][1] + 48, on.high, what)
            made = s.graph(s.card(4, 3, on=on), 30, False, "m", on)
            wide, high = map(int, re.search(r"scale=(\d+):(\d+):flags=bicubic:sws_dither", made).groups())
            self.assertAlmostEqual(wide / high, size[0] / size[1], delta=0.005)
            self.assertEqual((wide % 2, high % 2), (0, 0))
            self.assertNotIn("%", made)

    def test_the_artwork_of_a_steam_game_keeps_its_shape(self):
        import scene as steam
        from PyQt5 import QtCore, QtGui

        for size in ((1024, 768), (2560, 1080), (1920, 1080)):
            with tempfile.TemporaryDirectory() as folder:
                old = steam.IMAGES
                self.addCleanup(setattr, steam, "IMAGES", old)
                steam.IMAGES = folder + "/"
                screens.game(1920, 620).save(folder + "/Game-scene.jpg", quality=95)
                im = steam.Scene(QtCore, QtGui, *size, "/x/Game.steam").lit.toImage()
                w, h = size
                ring = [
                    (x, y)
                    for x in range(int(w * 0.35), int(w * 0.65))
                    for y in range(int(h * 0.33))
                    if (c := im.pixelColor(x, y)).red() > c.blue() + 25
                ]
                xs, ys = zip(*ring)
                self.assertAlmostEqual((max(xs) - min(xs)) / (max(ys) - min(ys)), 1, delta=0.06, msg=size)


RUN = """
import json, os, sys, threading
top, folder, w, h = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); sys.path[:0] = [top, top + "/game-saver"]
import saver as s
said, G = [], s.Game("snes", "./A.sfc", "v", "A game", "1994", "Words that go on. " * 60, 7900, "20260606")
class Screen:
    size = lambda self: (w, h); cover = lambda self, colour: 1; windows = lambda self, *a: set(); hidden = lambda self, window: False; blank = lambda self, window: None
class Player:
    class mpv: poll = kill = staticmethod(lambda: None); wait = staticmethod(lambda t: None)
    def __init__(self, window, heard): self.heard = heard
    def ask(self, *c, **n):
        said.append(list(c) or [n["name"], n["options"]["lavfi-complex"]])
        if n: self.heard("playback-restart", "")
def leave(): print(json.dumps(said)); sys.stdout.flush(); os._exit(0)
s.x11.wait, s.x11.Screen, s.Player, s.SHOWN, s.SHM = lambda: None, Screen, Player, folder + "/shown", folder + "/shm-%d"; s.own_line.__defaults__ = (folder + "/line",)
s.process.only_copy, s.process.menu, s.process.is_menu, s.process.busy, s.process.off, s.process.time_limit, s.process.leave = lambda p: True, lambda: "1", lambda p: True, lambda: False, lambda f: False, lambda t: None, leave
s.draw_lots, s.mine, s.measure, s.pads.awake = lambda **k: iter([G] * 99), lambda **k: [], lambda v: (640, 480, 30.0), lambda: [s.pads.Pad("event1", "8BitDo")]
for name, text in (("shown", ""), ("line", "A|B|C " + "long " * 200)): open(folder + "/" + name, "w").write(text)
threading.Timer(1.6, lambda: os.remove(s.SHOWN)).start(); s.main()
"""


@unittest.skipUnless(PyQt5 and sys.platform.startswith("linux"), "needs PyQt5 and Linux")
class TheProgramItself(unittest.TestCase):
    """main() of the screensaver with a stand-in for the screen and the player: what it asks of them"""

    def test_everything_is_on_the_screen(self):
        for w, h in ((1920, 1080), (1024, 768), (2560, 1080), (1280, 800)):
            with tempfile.TemporaryDirectory() as folder:
                done = subprocess.run(
                    [sys.executable, "-c", RUN, screens.TOP, folder, str(w), str(h)],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                self.assertEqual(done.returncode, 0, done.stderr[-2000:])
                said = json.loads(done.stdout)
            shown = {c[1]: c for c in said if c[0] == "overlay-add"}
            self.assertEqual(sorted(shown), [1, 2, 3, 4, 5, 6])
            u = min(w / 1920, h / 1080)
            edge = 80 * u
            for n, (_, _, x, y, _, _, _, wide, high, _) in shown.items():
                self.assertTrue(
                    0 <= x and 0 <= y and x + wide <= w + 1 and y + high <= h + 1, ((w, h), n, x, y, wide, high)
                )
            # both lines reach to the right margin
            for n in (5, 6):
                self.assertAlmostEqual(shown[n][2] + shown[n][7], w - edge, delta=2, msg=((w, h), n))
            self.assertGreater(shown[5][3], h - 110 * u)
            film = next(c[1] for c in said if c[0] == "loadfile")
            a, b = map(int, re.search(r"scale=(\d+):(\d+):flags=bicubic:sws_dither", film).groups())
            self.assertAlmostEqual(a / b, w / h, delta=0.005)
            fw, fh, fx, fy = map(
                int,
                re.search(r"format=gray\[mask\].*overlay=(\d+):(\d+)", film).groups()
                and re.search(r"scale=(\d+):(\d+),format=gray\[mask\].*overlay=(\d+):(\d+)", film).groups(),
            )
            # the video lies in its shadow
            k = w / a
            far = 72 * u
            self.assertAlmostEqual(fx * k, shown[1][2] + far, delta=3 * k)
            self.assertAlmostEqual((fx + fw) * k, shown[1][2] + shown[1][7] - far, delta=3 * k)
            self.assertAlmostEqual(fy * k, shown[1][3] + far - 16 * u, delta=3 * k)


if __name__ == "__main__":
    unittest.main()
