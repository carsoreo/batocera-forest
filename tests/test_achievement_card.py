#!/usr/bin/env python3
"""The achievement card: what it reads in the logs, when it comes, how it looks. The logs are cut from real ones; nobody's name is in them."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.join(TOP, "achievement-card")
sys.path.insert(0, HERE)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import achievements as a  # noqa: E402

try:
    import PyQt5  # noqa: F401

    HAVE_QT = True
except ImportError:
    HAVE_QT = False

LAUNCH = """2026-01-02 10:00:00,428 INFO (emulatorlauncher.py:443):launch Batocera version: 42 2025/10/06 14:36
2026-01-02 10:00:00,461 DEBUG (emulatorlauncher.py:57):start_rom Running system: nes
2026-01-02 10:00:00,472 INFO (Emulator.py:125):__post_init__ game settings name: 1942 (JU).nes
2026-01-02 10:00:00,485 DEBUG (emulatorlauncher.py:65):start_rom emulator: libretro, core: fceumm
"""
RETRO = """[INFO] [RCHEEVOS]: Load started, hardcore not active
[INFO] [RCHEEVOS]: Identified game: 1515 (0b66fdf88964235c434daff62837af60)
[INFO] [RCHEEVOS]: Game 1515 loaded, hardcore disabled
[INFO] [RCHEEVOS]: You have 3 of 35 achievements unlocked
"""
GOT = (
    "[INFO] [RCHEEVOS]: Awarding achievement %d: Something\n[INFO] [RCHEEVOS]: Achievement %d awarded, new score: 10\n"
)
PS2 = """[    2.2821] Achievements: Load failed (-31): (null)
[    2.4327] Achievements: Identified game: 2697 (1c5b7b4a94f1c9c02e916f815f9201b2)
[    3.1161] Achievements: Game 2697 loaded, hardcore disabled
"""


class Logs(unittest.TestCase):
    def test_retroarch(self):
        self.assertEqual(a.retroarch(RETRO), (1515, 3, 35, []))
        self.assertEqual(a.retroarch(RETRO + GOT % (7, 7) + GOT % (9, 9) + GOT % (7, 7)), (1515, 5, 35, [7, 9]))
        self.assertEqual(a.retroarch(RETRO.replace("3 of 35", "35 of 35") + GOT % (7, 7)), (1515, 35, 35, [7]))

    def test_counted_again_in_the_same_run(self):
        self.assertEqual(
            a.retroarch(RETRO + GOT % (7, 7) + RETRO.replace("3 of", "4 of") + GOT % (8, 8)), (1515, 5, 35, [7, 8])
        )

    def test_no_achievements(self):
        for log in (
            "",
            "[INFO] [Core]: Unloading core..\n",
            RETRO.replace("3 of 35", "0 of 0"),
            RETRO.replace("game: 1515", "game: 0"),
            "[INFO] [RCHEEVOS]: Game not recognized, pausing hardcore\n",
            RETRO.split("[INFO] [RCHEEVOS]: You")[0],
            RETRO.replace("[RCHEEVOS]", "[Core]"),
        ):
            self.assertIsNone(a.retroarch(log), log)

    def test_its_own_notices_do_not_count(self):
        self.assertEqual(a.retroarch(RETRO + GOT % (101000001, 101000001)), (1515, 3, 35, []))

    def test_pcsx2(self):
        self.assertIsNone(a.pcsx2(PS2))  # nothing new: it does not say how many there are
        self.assertEqual(
            a.pcsx2(PS2 + "[   40.1000] Achievements: Awarding achievement 350066: Something\n"),
            (2697, None, None, [350066]),
        )

    def test_the_launcher(self):
        self.assertEqual(a.launched(LAUNCH), ("nes", "1942 (JU).nes", "libretro"))
        self.assertEqual(a.launched(""), ("", "", ""))

    def files(self, folder, **texts):
        for name, text in texts.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write(text)
        return os.path.join(folder, "launch"), (
            ("libretro", os.path.join(folder, "retro"), a.retroarch),
            ("pcsx2", os.path.join(folder, "ps2"), a.pcsx2),
        )

    def test_the_last_game(self):
        with tempfile.TemporaryDirectory() as d:
            launch, logs = self.files(
                d, launch=LAUNCH, retro=RETRO, ps2=PS2 + "Achievements: Awarding achievement 5: x\n"
            )
            self.assertEqual(a.last_game(launch=launch, logs=logs), ("nes", "1942 (JU).nes", (1515, 3, 35, [])))
            # old logs
            self.assertIsNone(a.last_game(time.time() + 600, launch, logs))
            for emulator in ("dolphin", "ppsspp", "kodi"):
                self.files(d, launch=LAUNCH.replace("libretro", emulator))
                self.assertIsNone(a.last_game(launch=launch, logs=logs))
            self.files(d, launch=LAUNCH.replace("libretro", "pcsx2"))
            self.assertEqual(a.last_game(launch=launch, logs=logs)[2][3], [5])
            os.remove(launch)
            self.assertIsNone(a.last_game(launch=launch, logs=logs))

    @unittest.skipIf(os.name == "nt", "shell")
    def test_the_last_game_on_batocera_44(self):
        """its launcher writes the messages of the emulator with a head of its own, and nothing of the game"""
        with tempfile.TemporaryDirectory() as d:
            head = "[2026-01-03 10:01:11] [ERROR  ] (emulator:_log_emulator_output:62): [stderr] "
            launch, logs = self.files(
                d,
                launch="[2026-01-03 10:01:09] [INFO   ] (batocera_launch.launch:launch:49): Batocera version: 44\n",
                retro="".join(head + line + "\n" for line in RETRO.splitlines()),
            )
            note = d + "/played"
            end = lambda *words: subprocess.run(
                ["sh", os.path.join(HERE, "played.sh"), *words],
                env={**os.environ, "FOREST_PLAYED": note},
                check=True,
                timeout=5,
            )
            self.assertIsNone(a.last_game(launch=launch, logs=logs, note=note))
            self.files(d, played="nes\nlibretro\n/userdata/roms/nes/Before.nes\n")
            end("gameStart", "nes", "libretro", "fceumm", "/userdata/roms/nes/1942 (JU).nes")
            self.assertFalse(os.path.exists(note))
            end("gameStop", "nes", "libretro", "fceumm", "/userdata/roms/nes/1942 (JU).nes")
            self.assertEqual(
                a.last_game(launch=launch, logs=logs, note=note), ("nes", "1942 (JU).nes", (1515, 3, 35, []))
            )
            self.assertIsNone(a.last_game(time.time() + 600, launch, logs, note))
            end("gameStop", "gamecube", "dolphin", "dolphin", "/userdata/roms/gamecube/A.rvz")
            self.assertIsNone(a.last_game(launch=launch, logs=logs, note=note))
            for broken in ("", "\n", "nes\nlibretro\n", "nes\nlibretro\n/x/\n"):
                self.files(d, played=broken)
                self.assertIsNone(a.last_game(launch=launch, logs=logs, note=note), broken)

    def test_a_packed_game(self):
        with tempfile.TemporaryDirectory() as d:
            self.files(
                d, game="<gameList><game><path>/userdata/roms/psx/A.squashfs</path><name>A</name></game></gameList>"
            )
            note = "psx\nlibretro\n/var/run/squashfs/A/A.cue\n"
            self.assertEqual(a.played(note, d + "/game"), ("psx", "A.squashfs", "libretro"))
            self.assertEqual(a.played(note, d + "/none"), ("psx", "A.cue", "libretro"))
            self.assertEqual(a.played("nes\nlibretro\n/userdata/roms/nes/B.nes\n", d + "/game")[1], "B.nes")

    def test_name(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "game.xml")
            with open(p, "w", encoding="utf-8") as f:
                f.write(
                    "<gameList><game><path>/userdata/roms/nes/1942 (JU).nes</path><name>1942 &amp; more</name></game></gameList>"
                )
            self.assertEqual(a.title("1942 (JU).nes", p), "1942 & more")
            # another game's file
            self.assertEqual(a.title("Sonic the Hedgehog (USA, Europe) [!].md", p), "Sonic the Hedgehog")
            with open(p, "w") as f:
                f.write("<gameList><ga")
            self.assertEqual(a.title("Mario.sfc", p), "Mario")
            self.assertEqual(a.title("(x).sfc", "/nowhere"), "(x).sfc")


class When(unittest.TestCase):
    def test_a_day(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            run = lambda day, game, *new: a.count((game, 1, 9, list(new)), day, p)
            self.assertEqual(run("mon", 1), (0, True))
            self.assertEqual(run("mon", 1), (0, False))
            self.assertEqual(run("mon", 1, 5), (1, False))
            self.assertEqual(run("mon", 1, 6, 5), (2, False))
            self.assertEqual(run("mon", 2, 5), (1, True))
            self.assertEqual(run("tue", 1), (0, True))
            with open(p) as f:
                self.assertEqual(json.load(f), {"day": "tue", "games": {"1": []}})

    def test_a_broken_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            for text in (
                "",
                "[]",
                '{"day": "mon"}',
                '{"day": "mon", "games": {"1": 4}}',
                '{"day": "mon", "games": []}',
                "null",
            ):
                with open(p, "w") as f:
                    f.write(text)
                self.assertEqual(a.count((1, 1, 9, [5]), "mon", p)[0], 1, text)
            self.assertEqual(a.count((1, 1, 9, [5]), "mon", d + "/none/s.json"), (1, True))

    def test_words(self):
        self.assertEqual(a.words((1, 3, 35, []), 1), ("3 of 35, 1 new today", 3 / 35))
        self.assertEqual(a.words((1, 0, 27, []), 0), ("0 of 27", 0))
        self.assertEqual(a.words((1, None, None, [5]), 2), ("2 new today", None))

    def test_main(self):
        """who gets a card, without a window"""
        shown, old = [], {n: getattr(a, n) for n in ("last_game", "count", "next_game", "show", "WAIT", "keep")}
        real = {n: getattr(a.process, n) for n in ("off", "only_copy", "time_limit", "leave")}
        screen = a.x11.Screen
        self.addCleanup(
            lambda: (
                [setattr(a, n, f) for n, f in old.items()],
                [setattr(a.process, n, f) for n, f in real.items()],
                setattr(a.x11, "Screen", screen),
            )
        )
        a.show, a.WAIT, a.x11.Screen, a.keep = lambda *w: shown.append(w), 0, lambda: None, lambda *w: None
        a.process.off, a.process.only_copy, a.process.time_limit, a.process.leave = (
            lambda f: False,
            lambda p: True,
            lambda s: None,
            lambda: None,
        )
        for new, first, busy, card in (
            ([], True, False, True),
            ([], False, False, False),
            ([5], False, False, True),
            ([5], True, True, False),
        ):
            shown.clear()
            a.last_game = lambda: ("megadrive", "Sonic (USA).md", (1, 3, 35, new))
            a.count = lambda found, day: (len(new), first)
            a.next_game = lambda: busy
            a.main([])
            self.assertEqual(bool(shown), card, (new, first, busy))
        a.last_game = lambda: None
        shown.clear()
        a.main([])
        self.assertEqual(shown, [])

    def test_keep(self):
        """for the screensaver"""
        with tempfile.TemporaryDirectory() as d:
            p = d + "/c.json"
            a.keep("snes", "A.sfc", (1, 3, 35, []), p)
            a.keep("snes", "B.sfc", (2, 0, 9, []), p)
            a.keep("snes", "A.sfc", (1, 4, 35, [5]), p)
            a.keep("ps2", "C.chd", (3, None, None, [7]), p)
            a.keep("", "D", (4, 1, 2, []), p)
            with open(p) as f:
                self.assertEqual(json.load(f), {"snes/A.sfc": [4, 35], "snes/B.sfc": [0, 9]})
            with open(p, "w") as f:
                f.write("[1")
            a.keep("gb", "E.gb", (5, 1, 2, []), p)
            with open(p) as f:
                self.assertEqual(json.load(f), {"gb/E.gb": [1, 2]})


class NoLogin(unittest.TestCase):
    def test_it_opens_only_these(self):
        """no file that holds the login, and nothing that could ask the web"""
        with open(os.path.join(HERE, "achievements.py"), encoding="utf-8") as f:
            source = f.read()
        code = source.split('"""', 2)[2]  # without what it says about itself
        for word in (
            "retroarchcustom",
            "PCSX2.ini",
            "batocera.conf",
            "RetroAchievements.ini",
            "ppsspp_retro",
            "urllib",
            "socket",
            "http",
        ):
            self.assertFalse(word in code, word)


@unittest.skipUnless(HAVE_QT, "no PyQt5 here")
class Look(unittest.TestCase):
    def test_pictures(self):
        code = (
            """if 1:
            import sys; sys.path.insert(0, %r)
            import achievements as a; a.qt.offscreen()
            from PyQt5 import QtCore, QtGui
            app = QtGui.QGuiApplication(["t"])
            for unit in (1, 2, .6):
                for name, line, full in (("Sonic", "3 of 35, 1 new today", 3 / 35), ("X " * 90, "35 of 35", 1.0), ("1942", "0 of 27", 0), ("Burnout", "2 new today", None)):
                    p, shape = a.draw(QtCore, QtGui, name, line, full, unit); img = p.toImage(); w, h = p.width(), p.height()
                    ring = sum(img.pixelColor(x, y).name() == a.RING.lower() for x in range(w) for y in range(h * 3 // 4, h))
                    assert p.size() == shape.size() and w <= round(a.WIDEST * unit) + 1, (name, w)
                    assert bool(ring) == bool(full), (name, ring)
            print("ok")
        """
            % HERE
        )
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual((done.stdout.strip(), done.returncode), ("ok", 0), done.stderr)

    def test_the_window(self):
        """offscreen: in, 3 seconds, out; gone at once when a game starts"""
        code = """if 1:
            import sys, time; sys.path.insert(0, %r)
            import achievements as a
            from PyQt5 import QtCore, QtWidgets
            a.qt.screen = a.qt.offscreen; start = time.monotonic(); a.next_game = lambda: %r and time.monotonic() - start > 1
            left = lambda: (print(round(time.monotonic() - start, 1), flush=True), a.os._exit(0)); a.process.leave = left
            looks = []; real = a.next_game; a.next_game = lambda: looks.append(1) or real(); seen = []
            QtWidgets.QWidget.move = lambda self, *to, move=QtWidgets.QWidget.move: (seen.append(to), move(self, *to))
            QtCore.QTimer.singleShot(700, lambda: check(seen, looks))
            def check(seen, looks):
                w = next(w for w in QtWidgets.QApplication.topLevelWidgets() if hasattr(w, "slide")); area = QtWidgets.QApplication.primaryScreen().geometry(); unit = area.height() / 1080
                xs, ys = [x for x, y in seen], {y for x, y in seen}
                ok = xs[0] == area.width() and xs == sorted(xs, reverse=True) and len(ys) == 1      # from the right edge, never up or down
                ok = ok and w.x() + w.width() == area.width() - round(48 * unit) and w.y() + w.height() <= area.height() - int((48 + 112) * unit)       # above the song card
                if not ok: print("wrong", seen[:3], w.geometry(), flush=True); a.os._exit(1)
            a.show("Sonic", "3 of 35", .1); left()
        """
        for next_game, low, high in ((False, 3.2, 5), (True, 0.9, 1.8)):
            done = subprocess.run(
                [sys.executable, "-c", code % (HERE, next_game)], capture_output=True, text=True, timeout=20
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertTrue(low < float(done.stdout) < high, done.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
