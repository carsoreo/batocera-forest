import os, struct, subprocess, sys, tempfile, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP + "/song-card")
import songcard as s
from forest import motion, process

try:
    import PyQt5
except ImportError:
    PyQt5 = None


def put(path, data):
    with open(path, "wb") as f:
        f.write(data)


def id3(**t):
    body = b"".join(
        k.encode() + struct.pack(">I", len(v.encode("utf-16")) + 1) + b"\0\0\1" + v.encode("utf-16")
        for k, v in t.items()
    )
    n = len(body)
    return b"ID3\3\0\0" + bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127]) + body


class Names(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(
            s.names("/userdata/music/x.mp3", {"TIT2": "Blue Song", "TPE1": "F-Zero OC ReMix by Somebody"}),
            ("Blue Song", "F-Zero", "OC ReMix by Somebody"),
        )
        self.assertEqual(
            s.names("x.mp3", {"TIT2": "C-R-O-W-N-E-D", "TPE1": "Kirby's Return to Dream Land"}),
            ("C-R-O-W-N-E-D", "Kirby's Return to Dream Land", ""),
        )
        self.assertEqual(
            s.names("x.mp3", {"TIT2": "Title Theme", "TPE1": "The Legend of Zelda - The Wind Waker"})[1],
            "The Legend of Zelda: The Wind Waker",
        )
        self.assertEqual(
            s.names("x.mp3", {"TIT2": "G", "TPE1": "Super Mario Galaxy OC ReMix by One feat. TWO\u00b7THREE"})[2],
            "OC ReMix by One feat. TWO\u00b7THREE",
        )

    def test_file_names(self):
        f = lambda n: s.names("/userdata/music/" + n, {})
        self.assertEqual(f("Candy Mountain - Kirby Super Star.mp3"), ("Candy Mountain", "Kirby Super Star", ""))
        self.assertEqual(
            f("Hot Sand, Cold Water - Metroid Prime OC ReMix.mp3"),
            ("Hot Sand, Cold Water", "Metroid Prime", "OC ReMix"),
        )
        self.assertEqual(
            f("Overworld Theme - New Super Mario Bros..mp3"), ("Overworld Theme", "New Super Mario Bros.", "")
        )
        self.assertEqual(
            f("Title Theme - The Legend of Zelda - The Wind Waker.mp3")[1], "The Legend of Zelda: The Wind Waker"
        )
        self.assertEqual(f("song.ogg"), ("song", "", ""))

    def test_reads_a_tag(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "a.mp3")
            put(p, id3(TIT2="Dark Pit", TPE1="Kid Icarus Uprising") + b"\0" * 50)
            self.assertEqual(s.names(p), ("Dark Pit", "Kid Icarus Uprising", ""))
            # would take a minute to look through
            put(p, id3(TIT2="a" + " " * 9999 + "b", TPE1="c"))
            self.assertEqual(s.tags(p)["TIT2"], "a" + " " * 199)
            put(p, b"ID3\3\0\0\0\0")
            self.assertEqual(s.tags(p), {})
            self.assertEqual(s.tags(os.path.join(d, "none.mp3")), {})


class Play(unittest.TestCase):
    """steps of 50 ms; gives [(second, act or phase)] at each change"""

    def run_it(self, song, blocked=lambda t: False, end=12):
        c, out, was = s.Card(), [], "off"
        for i in range(int(end * 20)):
            t = i / 20
            act = c.look(t, song(t), lambda: blocked(t))
            part = c.part(t)
            self.assertTrue(0 <= part <= 1)
            if act:
                out.append((t, act))
            if c.phase != was:
                out.append((t, c.phase))
                was = c.phase
        return out

    def test_one_card_per_song(self):
        out = self.run_it(lambda t: "a")
        self.assertEqual([w for _, w in out], ["show", "in", "stay", "out", "off"])
        self.assertAlmostEqual(out[0][0], s.SETTLE, delta=0.06)
        self.assertAlmostEqual(out[-1][0] - out[0][0], motion.IN + s.STAY + motion.OUT, delta=0.2)

    def test_next_song(self):
        self.assertEqual([w for _, w in self.run_it(lambda t: "a" if t < 7 else "b", end=14)].count("show"), 2)

    def test_song_changes_under_the_card(self):
        out = self.run_it(lambda t: "a" if t < 2 else "b")
        self.assertEqual([w for _, w in out], ["show", "in", "stay", "out", "off", "show", "in", "stay", "out", "off"])

    def test_game_starts(self):
        out = self.run_it(lambda t: "a" if t < 2 else None)
        self.assertEqual(out[-2:], [(2.0, "gone"), (2.0, "off")])
        out = self.run_it(lambda t: "a", lambda t: t >= 2)
        self.assertEqual(out[-2:], [(2.0, "gone"), (2.0, "off")])

    def test_not_over_a_game(self):
        self.assertEqual(self.run_it(lambda t: "a", lambda t: True), [])

    def test_quick_changes(self):
        self.assertEqual(self.run_it(lambda t: str(int(t * 2)), end=5), [])

    def test_same_song_after_a_game(self):
        self.assertEqual([w for _, w in self.run_it(lambda t: None if 6 < t < 8 else "a", end=14)].count("show"), 1)

    def test_change_on_the_way_in_does_not_jump(self):
        c = s.Card()
        c.look(0, "a", lambda: False)
        c.look(1, "a", lambda: False)
        p = c.part(1.06)
        c.look(1.06, "b", lambda: False)
        self.assertEqual(c.phase, "out")
        self.assertAlmostEqual(c.part(1.06), p, places=5)

    def test_a_look_takes_no_time_while_it_moves(self):
        c = s.Card()
        self.assertTrue(c.due(0))
        c.look(0, "a", lambda: False)
        c.look(1, "a", lambda: False)
        self.assertFalse(c.due(9))
        c.part(1.3)
        self.assertEqual((c.phase, c.due(0.1), c.due(0.2)), ("stay", False, True))
        c.go(2)
        self.assertFalse(c.due(9))
        c.part(9)
        self.assertTrue(c.due(0))


class Proc(unittest.TestCase):
    def test_not_over_the_show(self):
        """Your Year in Games lies over the menu while its music plays"""
        for runs in (None, "12"):
            with (
                mock.patch.object(process, "busy", lambda: False),
                mock.patch.object(process, "off", lambda name: False),
                mock.patch.object(process, "find", lambda names, first: runs if b"year.py" in names else None),
            ):
                self.assertEqual(s.blocked(), bool(runs))

    def test_processes(self):
        with tempfile.TemporaryDirectory() as d:
            for pid, comm, cmd in (
                ("11", "emulationstatio\n", b"/bin/bash\0/usr/bin/emulationstation-standalone\0"),
                ("12", "emulationstatio\n", b"emulationstation\0--windowed\0"),
                ("40", "python\n", b"/usr/bin/python\0/usr/bin/emulatorlauncher\0-system\0kodi\0"),
            ):
                os.mkdir(d + "/" + pid)
                put(d + "/" + pid + "/comm", comm.encode())
                put(d + "/" + pid + "/cmdline", cmd)
            self.assertEqual(process.menu(d), "12")
            self.assertTrue(process.busy(d))
            os.remove(d + "/40/cmdline")
            self.assertFalse(process.busy(d))
            self.assertIsNone(s.song("12", d))

    def test_song(self):
        old = s.links
        s.links = lambda *a: ["/dev/dri/card0", "/userdata/themes/x/_inc/sound/cursor.wav", "/userdata/music/A - B.mp3"]
        try:
            self.assertEqual(s.song("1"), "/userdata/music/A - B.mp3")
        finally:
            s.links = old


class Start(unittest.TestCase):
    def test_finds_the_shared_module_as_custom_sh_starts_it(self):
        """python3 -I leaves the program's own folder off the path"""
        done = subprocess.run(
            [sys.executable, "-I", "-c", "import runpy; runpy.run_path(%r)" % (TOP + "/song-card/songcard.py")],
            capture_output=True,
            text=True,
        )
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    @unittest.skipUnless(PyQt5, "no PyQt5 here")
    def test_picture(self):
        code = (
            "import sys; sys.path.insert(0, %r); import songcard as s; s.qt.offscreen()\n"
            "from PyQt5 import QtCore, QtGui, QtWidgets; app = QtWidgets.QApplication([])\n"
            "for words in (('A', '', ''), ('A' * 200, 'Game', 'OC ReMix')):\n"
            "    p, shape = s.draw(QtCore, QtGui, words, 1); print(p.width(), p.height(), shape.size() == p.size(), p.toImage().pixelColor(54, 34).name())"
        ) % (TOP + "/song-card")
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        rows = [line.split() for line in done.stdout.splitlines()]
        self.assertEqual(len(rows), 2, done.stderr)
        for wide, high, same, green in rows:
            self.assertEqual((high, same, green), ("112", "True", "#187542"))
            self.assertLessEqual(int(wide), s.WIDEST)

    @unittest.skipUnless(PyQt5, "no PyQt5 here")
    def test_another_colour_while_it_runs(self):
        code = (
            "import sys; sys.path.insert(0, %r); import songcard as s; s.qt.offscreen()\n"
            "from PyQt5 import QtCore, QtGui, QtWidgets; from forest import accent; app = QtWidgets.QApplication([])\n"
            "for name in ('blue', 'red', 'forest'): accent.save(name); print(s.draw(QtCore, QtGui, ('A', '', ''), 1)[0].toImage().pixelColor(54, 34).name())"
        ) % (TOP + "/song-card")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/userdata/system")
            done = subprocess.run(
                [sys.executable, "-c", code], env=dict(os.environ, FOREST_ROOT=d), capture_output=True, text=True
            )
            self.assertEqual(done.stdout.split(), ["#2c66b8", "#b43f39", "#187542"], done.stderr)


if __name__ == "__main__":
    unittest.main()
