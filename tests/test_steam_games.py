"""steam-games: which games come into the menu and go, what the menu is told, and what is on the screen when"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "steam-games")]
import config  # noqa: E402
import cover  # noqa: E402
import entries  # noqa: E402
import hand  # noqa: E402
import scene  # noqa: E402
import steam  # noqa: E402
import way  # noqa: E402
import windows  # noqa: E402

QT = importlib.util.find_spec("PyQt5")
MANIFEST = '"AppState"\n{\n\t"appid"\t\t"%d"\n\t"name"\t\t"%s"\n\t"StateFlags"\t\t"%d"\n\t"UserConfig"\n\t{\n\t\t"name"\t\t"not this"\n\t}\n}\n'


class Entries(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        d = self.d = self.t.name.replace("\\", "/")
        self.steam, self.roms, self.book = d + "/Steam", d + "/roms", d + "/ours/entries.json"
        os.makedirs(self.steam + "/steamapps")
        os.makedirs(self.roms)
        self.told, self.known = [], []
        with open(self.roms + "/Steam.steam", "w") as f:
            f.write("com.valvesoftware.Steam\n")

    def game(self, app, name, state=4, steam=None):
        with open("%s/steamapps/appmanifest_%d.acf" % (steam or self.steam, app), "w", encoding="utf-8") as f:
            f.write(MANIFEST % (app, name, state))

    def menu(self, path, data=None, timeout=10):
        if data is None:
            return json.dumps(self.known)
        self.told.append((path, data))

    def go(self, get=lambda url: None, ask=None, args=()):
        with (
            mock.patch.object(entries, "draw", lambda folder, name, *p: {"image": "./images/%s-image.jpg" % name}),
            mock.patch("builtins.print"),
        ):
            return entries.main(list(args), self.steam, self.roms, self.book, get, ask or self.menu)

    @staticmethod
    def store(url):
        return (
            json.dumps({url.split("appids=")[1].split("&")[0]: {"data": {"short_description": "Words"}}}).encode()
            if "appdetails" in url
            else None
        )

    def files(self):
        return sorted(os.listdir(self.roms))

    def test_comes_and_goes(self):
        self.game(413150, "Stardew Valley")
        self.game(1, "Half: Way", 1026)
        self.game(2, "Proton 11.0")
        self.game(3, "Steam Linux Runtime 3.0 (sniper)")
        self.go(self.store)
        self.assertEqual(self.files(), ["Stardew Valley.steam", "Steam.steam"])
        self.assertEqual(entries.app_of(self.roms + "/Stardew Valley.steam"), 413150)
        self.assertEqual([p for p, _ in self.told], ["/addgames/steam"])
        self.assertIn("<path>./Stardew Valley.steam</path>", self.told[0][1])
        self.assertIn("<desc>Words</desc>", self.told[0][1])
        self.told.clear()
        self.go(self.store)
        self.assertEqual(self.told, [])
        self.game(1, "Half: Way")
        self.go(self.store)
        self.assertIn("Half Way.steam", self.files())
        self.assertIn("<name>Half: Way</name>", self.told[0][1])
        os.remove(self.steam + "/steamapps/appmanifest_413150.acf")
        self.told.clear()
        self.go(self.store)
        self.assertEqual(self.files(), ["Half Way.steam", "Steam.steam"])
        self.assertEqual(self.told[0][0], "/removegames/steam")

    def test_leaves_what_is_not_ours(self):
        with open(self.roms + "/My Own.steam", "w") as f:
            f.write("steam://rungameid/77\n")
        self.game(5, "Five")
        self.go()
        self.assertIn("My Own.steam", self.files())
        # it has an entry already
        self.game(77, "Seventy Seven")
        self.go()
        self.assertNotIn("Seventy Seven.steam", self.files())
        self.go(args=["remove"])
        self.assertEqual(self.files(), ["My Own.steam", "Steam.steam"])

    def test_a_disk_that_is_not_there_takes_nothing_out(self):
        other = self.d + "/disk"
        os.makedirs(other + "/steamapps")
        self.game(8, "Eight", steam=other)
        self.game(9, "Nine")
        self.game(10, "Ten")
        with open(self.steam + "/steamapps/libraryfolders.vdf", "w") as f:
            f.write('"libraryfolders"\n{\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % other)
        self.go(self.store)
        self.assertIn("Eight.steam", self.files())
        os.rename(other, other + "-away")
        os.remove(self.steam + "/steamapps/appmanifest_9.acf")
        self.go(self.store)
        self.assertEqual(self.files(), ["Eight.steam", "Steam.steam", "Ten.steam"])

    def test_a_manifest_that_is_being_written(self):
        """half of it, or a list of the disks that is not whole: nobody has uninstalled anything"""
        other = self.d + "/disk"
        os.makedirs(other + "/steamapps")
        self.game(8, "Eight", steam=other)
        self.game(9, "Nine")
        disks = self.steam + "/steamapps/libraryfolders.vdf"
        with open(disks, "w") as f:
            f.write('\t\t"path"\t\t"%s"\n' % other)
        self.go(self.store)
        before = self.files()
        open(disks, "w").close()
        with open(self.steam + "/steamapps/appmanifest_9.acf", "w") as f:
            f.write('"AppState"\n{\n\t"appid"\t\t"9"\n')
        self.go(self.store)
        self.assertEqual(self.files(), before)
        self.assertIn("Eight.steam", before)

    def test_moved_to_a_disk_that_is_then_unplugged(self):
        other = self.d + "/disk"
        os.makedirs(other + "/steamapps")
        self.game(8, "Eight")
        self.go(self.store)
        os.remove(self.steam + "/steamapps/appmanifest_8.acf")
        self.game(8, "Eight", steam=other)
        with open(self.steam + "/steamapps/libraryfolders.vdf", "w") as f:
            f.write('\t\t"path"\t\t"%s"\n' % other)
        self.go(self.store)
        os.rename(other, other + "-away")
        self.go(self.store)
        self.assertIn("Eight.steam", self.files())

    def test_offline_it_comes_and_is_completed_later(self):
        self.game(5, "Five")
        self.go()
        self.assertIn("Five.steam", self.files())
        self.assertFalse(os.path.exists(self.book + ".time"))
        self.told.clear()
        self.known = [{"path": self.roms + "/Five.steam", "playcount": "3", "favorite": "true", "desc": "old"}]
        self.go(self.store)
        self.assertTrue(os.path.exists(self.book + ".time"))
        self.assertEqual(len(self.told), 1)
        self.assertTrue(
            all(
                t in self.told[0][1]
                for t in ("<desc>Words</desc>", "<playcount>3</playcount>", "<favorite>true</favorite>")
            )
        )
        self.told.clear()
        self.go(self.store)
        self.assertEqual(self.told, [])

    def test_renamed_in_the_menu(self):
        """the owner's name stays when the words come later; the file's name is not one"""
        for known, name in (("My Five", "My Five"), ("Five One", "Five: One")):
            with self.subTest(known):
                self.setUp()
                self.game(5, "Five: One")
                self.go()
                self.told.clear()
                self.known = [{"path": self.roms + "/Five One.steam", "name": known, "hidden": "true"}]
                self.go(self.store)
                self.assertIn("<name>%s</name>" % name, self.told[0][1])
                self.assertIn("<hidden>true</hidden>", self.told[0][1])

    def test_a_menu_that_does_not_say_what_it_knows(self):
        """then it is told nothing either, or play time and favourite would be gone"""

        def busy(path, data=None, timeout=10):
            if data is None:
                raise OSError
            self.told.append((path, data))

        self.game(5, "Five")
        self.go()
        self.told.clear()
        self.go(self.store, ask=busy)
        self.assertEqual(self.told, [])
        self.known = [{"path": "./Five.steam", "playcount": "3"}]
        self.go(self.store)
        self.assertIn("<playcount>3</playcount>", self.told[0][1])

    def test_a_game_that_the_store_does_not_know(self):
        self.game(5, "Five")
        for _ in range(9):
            self.go()
        self.assertEqual(len(self.told), entries.TRIES)

    def test_quiet_for_a_new_game_when_steam_still_runs(self):
        """then it is not done yet, and game-end.sh has to come again"""
        self.game(5, "Five")
        os.makedirs(os.path.dirname(self.book))
        open(os.path.dirname(self.book) + "/quiet", "w").close()
        done = []
        for runs in (True, False):
            with mock.patch.object(config, "running", lambda: runs), mock.patch.object(config, "quieten", done.append):
                self.go(self.store)
            self.assertEqual((os.path.exists(self.book + ".time"), done), (not runs, [] if runs else [[5]]))

    def test_menu_that_does_not_answer(self):
        def no(*_, **__):
            raise OSError

        self.game(5, "Five")
        self.go(self.store, ask=no)
        self.assertIn("Five.steam", self.files())
        self.go(self.store)
        self.assertIn("<desc>Words</desc>", self.told[0][1])

    def test_switched_off_in_the_middle(self):
        def stop(url):
            raise KeyboardInterrupt

        self.game(5, "Five")
        with self.assertRaises(KeyboardInterrupt):
            self.go(stop)
        self.go(self.store)
        self.assertTrue(entries.read(self.book)["5"]["done"])
        os.remove(self.steam + "/steamapps/appmanifest_5.acf")
        self.go()
        self.assertEqual(self.files(), ["Steam.steam"])

    def test_two_of_one_name(self):
        self.game(5, "Same")
        self.game(6, "Same")
        self.go(self.store)
        self.assertEqual(self.files(), ["Same (6).steam", "Same.steam", "Steam.steam"])
        self.assertEqual(sorted(entries.there(self.roms)), [5, 6])

    def test_odd_names(self):
        """quotation marks in the game's name, brackets in the disk's"""
        other = self.d + "/Games [SSD]"
        os.makedirs(other + "/steamapps")
        self.game(8, 'The \\"Big\\" One', steam=other)
        with open(self.steam + "/steamapps/libraryfolders.vdf", "w") as f:
            f.write('\t\t"path"\t\t"%s"\n' % other)
        self.go(self.store)
        self.assertEqual(self.files(), ["Steam.steam", "The Big One.steam"])
        self.assertIn('<name>The "Big" One</name>', self.told[0][1])

    def test_words(self):
        w = entries.about(
            {
                "short_description": "Cats &amp;  dogs",
                "developers": ["A", "B", "C"],
                "categories": [{"id": 24}],
                "metacritic": {"score": 89},
                "release_date": {"date": "26 Feb, 2016"},
                "genres": [{"description": "Indie"}],
            }
        )
        self.assertEqual(
            (w["desc"], w["developer"], w["players"], w["rating"], w["releasedate"]),
            ("Cats & dogs", "A, B", "1-4", "0.89", "20160226T000000"),
        )
        self.assertEqual(
            [entries.released(t) for t in ("Nov 4, 2014", "2025", "Coming soon", None, "Q1 2027")],
            ["20141104T000000", "20250101T000000", "", "", "20270101T000000"],
        )
        self.assertEqual(entries.about({})["players"], "1")
        self.assertEqual(
            [entries.file_name(n) for n in ("Hotline Miami 2: Wrong Number", "What?", "???", "a/b\\c", "Dots...")],
            ["Hotline Miami 2 Wrong Number", "What", "Game", "abc", "Dots"],
        )
        self.assertIn("<desc>a &lt; b</desc>", entries.element("/x/G.steam", "G", {"desc": "a < b"}))


class LongNames(unittest.TestCase):
    def test_no_name_is_too_long_for_a_file(self):
        for name in "\u3042" * 300, "x" * 400, "\U0001f3ae" * 90:
            file = entries.file_name(name)
            self.assertTrue(name.startswith(file) and 190 <= len(file.encode()) <= 200, len(file.encode()))


@unittest.skipUnless(os.name == "posix", "needs a POSIX shell")
class GameEnd(unittest.TestCase):
    """game-end.sh looks only when something has changed, on any of the disks"""

    def test_when_it_looks(self):
        with tempfile.TemporaryDirectory() as d:
            apps, disk, book = d + "/Steam/steamapps", d + "/disk one/steamapps", d + "/system/steam-games"
            os.makedirs(apps)
            os.makedirs(disk)
            os.makedirs(book)
            with open(os.path.join(os.path.dirname(HERE), "steam-games", "game-end.sh")) as f:
                s = f.read()
            for a, b in (
                ("/userdata/saves/flatpak/data/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps", apps),
                ("/userdata/system", d + "/system"),
                ("setsid nice -n 10 python3", "echo looks #"),
            ):
                self.assertIn(a, s)
                s = s.replace(a, b)
            with open(apps + "/libraryfolders.vdf", "w") as f:
                f.write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % disk[:-10])

            def looks(when, now=None):
                if when:
                    os.utime(when, (now, now))
                return "looks" in subprocess.run(["sh", "-c", s], capture_output=True, text=True).stdout

            self.assertTrue(looks(None))
            open(book + "/entries.json.time", "w").close()
            os.utime(apps, (50, 50))
            os.utime(disk, (50, 50))
            self.assertFalse(looks(book + "/entries.json.time", 100))
            self.assertTrue(looks(disk, 200))
            os.utime(disk, (50, 50))
            self.assertTrue(looks(apps, 200))
            os.utime(apps, (50, 50))
            self.assertFalse(looks(None))
            open(d + "/system/steam-games.off", "w").close()
            self.assertFalse(looks(apps, 200))


class Way(unittest.TestCase):
    def go(self, w, now, **s):
        return w.look(
            now,
            s.get("runs", False),
            s.get("window", False),
            s.get("started", True),
            s.get("menu", False),
            s.get("asks", False),
        )

    def test_the_usual_way(self):
        w = way.Way(0)
        seen = [
            self.go(w, 1),
            self.go(w, 20, runs=True),
            self.go(w, 25, runs=True, window=True),
            self.go(w, 26.3, runs=True, window=True),
            self.go(w, 900, runs=True, window=True),
            self.go(w, 901),
            self.go(w, 907, started=False),
            self.go(w, 908, started=False, menu=True),
            self.go(w, 908.4, started=False, menu=True),
            self.go(w, 909, started=False, menu=True),
        ]
        self.assertEqual(seen, ["loading"] * 3 + ["playing"] * 2 + ["closing"] * 3 + ["off", "gone"])

    def test_an_update_that_is_complete(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/steamapps")
            e = d + "/G.steam"
            with open(e, "w") as f:
                f.write("steam://rungameid/5\n")
            self.assertFalse(steam.complete(e, d))
            for state in (1026, 4, 6):
                with open(d + "/steamapps/appmanifest_5.acf", "w") as f:
                    f.write(MANIFEST % (5, "G", state))
                self.assertEqual(steam.complete(e, d), state == 4)
            self.assertFalse(steam.complete(d + "/none", d))
            os.rename(d + "/steamapps/appmanifest_5.acf", d + "/gone")
            os.makedirs(d + "/disk/steamapps")
            with open(d + "/steamapps/libraryfolders.vdf", "w") as f:
                f.write('"libraryfolders"\n{\n\t"1"\n\t{\n\t\t"path"\t\t"%s/disk"\n\t}\n}\n' % d.replace("\\", "/"))
            with open(d + "/disk/steamapps/appmanifest_5.acf", "w") as f:
                f.write(MANIFEST % (5, "G", 4))
            self.assertTrue(steam.complete(e, d))  # on another disk

    def test_a_window_that_blinks_does_not_count(self):
        w = way.Way(0)
        self.go(w, 5, runs=True, window=True)
        self.go(w, 5.5, runs=True)
        self.assertEqual(self.go(w, 6.4, runs=True, window=True), "loading")

    def test_steam_asks_something(self):
        self.assertEqual(self.go(way.Way(0), 5, asks=True), "playing")
        self.assertEqual(self.go(way.Way(0), way.PATIENCE + 1), "playing")

    def test_it_never_started(self):
        w = way.Way(0)
        self.assertEqual([self.go(w, t, started=False, menu=True) for t in (5, 6, 7)], ["closing", "off", "gone"])

    def test_it_was_only_the_launcher(self):
        w = way.Way(0)
        self.go(w, 1, runs=True, window=True)
        self.go(w, 3, runs=True, window=True)
        self.assertEqual(
            [
                self.go(w, 10),
                self.go(w, 20, runs=True),
                self.go(w, 20.5),
                self.go(w, 21, runs=True),
                self.go(w, 22.3, runs=True),
                self.go(w, 90, runs=True),
                self.go(w, 91),
            ],
            ["closing"] * 4 + ["playing"] * 2 + ["closing"],
        )

    def test_the_next_game_starts_at_once(self):
        w = way.Way(0)
        self.go(w, 1, runs=True, window=True)
        self.go(w, 3, runs=True, window=True)
        self.go(w, 50)
        self.assertEqual(
            [
                self.go(w, 54, started=False, menu=True),
                self.go(w, 55, runs=True),
                self.go(w, 58, runs=True, menu=True),
                self.go(w, 59, runs=True, menu=True),
                self.go(w, 60, runs=True),
            ],
            ["closing", "off", "gone", "gone", "gone"],
        )

    def test_an_install_step_is_not_the_game(self):
        w = way.Way(0)
        seen = [
            self.go(w, 76),
            self.go(w, 80, runs=True),
            self.go(w, 85),
            self.go(w, 90, runs=True, window=True),
            self.go(w, 200, runs=True, window=True),
            self.go(w, 201),
        ]
        self.assertEqual(seen, ["playing"] * 5 + ["closing"])

    def test_a_window_before_the_game_runs(self):
        w = way.Way(0)
        self.assertEqual([self.go(w, t, window=True) for t in (5, 7, 9)], ["loading"] * 3)
        self.assertEqual([self.go(w, t, window=True, runs=True) for t in (10, 11.3)], ["loading", "playing"])

    def test_a_game_that_takes_its_time(self):
        """patience begins again, once, when the game's program does, and with the second start"""
        w = way.Way(0)
        self.assertEqual([self.go(w, t, runs=t > 30) for t in (30, 31, 100, 105, 107)], ["loading"] * 4 + ["playing"])
        w = way.Way(0)
        w.restart(30)
        self.go(w, 31, started=False)
        self.go(w, 36)
        self.assertEqual([self.go(w, 110), self.go(w, 112)], ["loading", "playing"])

    def test_after_an_answer_it_loads_on(self):
        w = way.Way(0)
        self.assertEqual(
            [
                self.go(w, 5, asks=True),
                self.go(w, 30, asks=True),
                self.go(w, 31),
                self.go(w, 40, runs=True, window=True),
                self.go(w, 42, runs=True, window=True),
            ],
            ["playing", "playing", "loading", "loading", "playing"],
        )

    def test_the_game_comes_right_after_its_own_question(self):
        w = way.Way(0)
        self.assertEqual(
            [
                (self.go(w, 5, runs=True, asks=True), w.asked),
                (self.go(w, 9, runs=True, window=True), w.asked),
                (self.go(w, 99, runs=True, window=True), w.asked),
            ],
            [("playing", True), ("playing", False), ("playing", False)],
        )

    def test_the_second_start(self):
        w = way.Way(0)
        w.redo = 10
        self.assertEqual(
            [
                self.go(w, 13),
                self.go(w, 14, started=False, menu=True),
                self.go(w, 20, started=False, menu=True),
                self.go(w, 22),
                self.go(w, 50),
                self.go(w, 60, runs=True, window=True),
                self.go(w, 62, runs=True, window=True),
            ],
            ["loading"] * 6 + ["playing"],
        )
        # it did not start again
        w = way.Way(0)
        w.redo = 10
        self.go(w, 14, started=False, menu=True)
        self.assertEqual(
            [self.go(w, 51, started=False, menu=True), self.go(w, 52, started=False, menu=True)][-1], "off"
        )

    def test_the_first_start_comes_after_all(self):
        w = way.Way(0)
        w.restart(10)
        self.assertEqual([self.go(w, t, runs=True, window=True) for t in (12, 13.3)], ["loading", "playing"])
        self.assertIsNone(w.redo)

    def test_less_motion(self):
        """the light goes on in a few steps"""
        with mock.patch.object(way.settings, "calm", lambda: True):
            w = way.Way(0)
            x = [w.light(t / 10) for t in range(700)]
            self.assertEqual(x, sorted(x))
            self.assertLessEqual(len(set(x)), way.STEPS)
            self.assertGreater(len(set(x)), 5)
            w.there = 80
            self.assertEqual(w.light(80), 1)

    def test_the_light(self):
        w = way.Way(0)
        x = [w.light(t) for t in (0, 1, 10, 30, 70)]
        self.assertEqual(x, sorted(x))
        self.assertEqual(x[0], 0)
        self.assertLess(x[-1], 0.95)
        w.there = 30
        self.assertEqual((w.light(30), w.light(30.5)), (x[3], 1))

    def test_questions(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/log"

            def add(t):
                with open(p, "a") as f:
                    f.write(t + "\n")

            add("LaunchApp waiting for user response to Old")
            q = steam.Questions(p)
            self.assertFalse(q.look(0))
            add('LaunchApp waiting for user response to CreatingProcess ""')
            q.look(1)
            add('LaunchApp continues with user response "CreatingProcess"')
            self.assertFalse(q.look(9))
            add('LaunchApp waiting for user response to ShowLaunchOption ""')
            self.assertEqual([q.look(t) for t in (10, 11, 12.5)], [False, False, True])
            self.assertFalse(q.sync)
            add('LaunchApp waiting for user response to SynchronizingCloud "syncfailed"')
            self.assertEqual((q.look(20), q.look(23), q.sync), (False, True, True))
            add('LaunchApp waiting for user response to ProcessingShaderCache ""')
            self.assertEqual((q.look(30), q.look(40), q.works), (False, False, True))
            add('LaunchApp changed task to DownloadingDepots with ""')
            self.assertEqual((q.look(50), q.updates, q.works), (False, True, True))
            add('LaunchApp changed task to CreatingProcess with ""')
            self.assertEqual((q.look(60), q.updates, q.works), (False, False, False))

    def test_a_line_in_two_pieces(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/log"
            open(p, "w").close()
            q = steam.Questions(p)
            seen = []
            for t, piece in (
                (0, "LaunchApp waiting for user resp"),
                (1, 'onse to ShowLaunchOption ""\nLaunch'),
                (4, 'App continues with user response "0"\n'),
            ):
                with open(p, "a") as f:
                    f.write(piece)
                seen += [q.look(t), q.look(t + 2.5)]
            self.assertEqual(seen, [False, False, False, True, False, False])


class World:
    """A box to try the cover on: a clock, windows, programs, Steam's log and a menu, all of paper. at() says what
    happens when; `said` is what was seen, (seconds, what)"""

    GAME = [(7, "steam_app_1")]

    def __init__(self, test):
        d = tempfile.TemporaryDirectory()
        test.addCleanup(d.cleanup)
        self.log = d.name + "/log"
        open(self.log, "w").close()
        (
            self.now,
            self.plan,
            self.said,
            self.ms,
            self.windows,
            self.small,
            self.runs,
            self.started,
            self.whole,
            self.tail,
            self.other,
            self.kept,
            self.card,
            self.serves,
            self.steams,
            self.rest,
        ) = 100.0, [], [], 60, [], None, False, True, False, None, False, False, False, None, False, {}
        self.page = types.SimpleNamespace(
            area=(1920, 1080),
            shown=True,
            isVisible=lambda: self.page.shown,
            winId=lambda: 1,
            end=self.end,
            limit=self.limit,
            away=lambda: setattr(self.page, "shown", False),
            put=lambda ms: setattr(self.page, "shown", True),
            every=lambda ms: setattr(self, "ms", ms),
            raise_=lambda: self.note("up"),
            **{n: lambda *_: None for n in ("fit", "update", "repaint", "frames", "moves")},
        )
        self.screen = types.SimpleNamespace(
            s=None,
            look=lambda: [],
            all=lambda *_: self.windows,
            small=lambda *_: self.small,
            front=lambda x: self.note("front"),
            away=lambda w, h: None,
            lower=lambda: False,
            another_cover=lambda *_: False,
            cancel=lambda: False,
            hold=lambda on: setattr(self, "deaf", on),
        )
        self.mouse = types.SimpleNamespace(shown=None, moved=lambda: False, show=self.pointer)
        self.keys = hand.Quit()
        self.pressed = False
        self.keys.read = self.press
        self.left = 0
        self.over = False
        for p in (
            mock.patch.object(cover, "time", types.SimpleNamespace(monotonic=lambda: self.now)),
            mock.patch.object(cover, "run", lambda *w: self.note(w[-1])),
            mock.patch.object(cover, "later", lambda f: f()),
            mock.patch.object(cover.menu, "ask", lambda *w: self.note(w[0])),
            mock.patch.object(cover.os, "kill", lambda pid, how: self.note("kill %d" % how)),
            mock.patch.object(steam, "programs", lambda: [9]),
            mock.patch.object(steam, "remains", lambda: dict(self.rest)),
            mock.patch.object(steam, "stat", lambda p: (1, self.rest[p]) if p in self.rest else None),
            mock.patch.object(steam, "complete", lambda e: self.whole),
        ):
            p.start()
            test.addCleanup(p.stop)
        self.cover = cover.Cover(
            "/userdata/roms/steam/G.steam",
            self.page,
            types.SimpleNamespace(
                look=lambda now: steam.Running(
                    self.runs,
                    self.started,
                    self.other,
                    self.tail,
                    self.started and not self.tail if self.serves is None else self.serves,
                    self.steams,
                )
            ),
            self.screen,
            steam.Questions(self.log),
            self.mouse,
            self.keys,
            types.SimpleNamespace(up=lambda: self.card),
            types.SimpleNamespace(
                hold=lambda: setattr(self, "kept", True), let_go=lambda: setattr(self, "kept", False)
            ),
            self.new_hand,
        )

    def note(self, what):
        self.said.append((round(self.now - 100, 1), what))

    def end(self):
        self.note("end")
        self.over = True

    def limit(self, seconds):
        self.left = seconds and self.now + seconds

    def new_hand(self, *_):
        self.note("hand")
        return types.SimpleNamespace(close=lambda: self.note("no hand"))

    def pointer(self, on):
        self.mouse.shown = on
        self.note("pointer" if on else "no pointer")

    def at(self, t, **new):
        self.plan.append((100 + t, lambda: self.__dict__.update(new)))

    def do(self, t, f, *a):
        self.plan.append((100 + t, lambda: f(*a)))

    def comes(self, t):
        self.at(t, runs=True, small=None, windows=self.GAME)

    def says(self, t, line):
        self.do(t, lambda: self.write("LaunchApp " + line + "\n"))

    def off(self, t):
        self.at(t, runs=False, started=False, windows=[(1, "emulationstation")])

    def press(self, now):
        was, self.pressed = self.pressed, False
        return was

    def write(self, text):
        with open(self.log, "a") as f:
            f.write(text)

    def go(self, until):
        """what was seen until then, with the page's comings and goings"""
        was = None
        while self.now < 100 + until and not self.over:
            self.now += self.ms / 1000
            for x in sorted((x for x in self.plan if x[0] <= self.now), key=lambda x: x[0]):
                self.plan.remove(x)
                x[1]()
            self.cover.tick()
            now = self.cover.way.phase
            if now != was:
                self.note(now)
                was = now
            assert not (self.page.shown and self.left and self.now > self.left), "the page has outlived its time limit"
        return [x for x in self.said if x[1] != "up"]

    def words(self, until):
        return [w for _, w in self.go(until)]


class Cover(unittest.TestCase):
    """everything together"""

    def setUp(self):
        self.w = World(self)

    def test_the_usual_way(self):
        w = self.w
        w.comes(30)
        w.at(900, runs=False, windows=[])
        w.off(907)
        self.assertEqual(w.words(1000), ["loading", "no pointer", "front", "playing", "closing", "off", "end", "gone"])

    def test_nobody_comes(self):
        w = self.w
        self.assertEqual(w.words(120), ["loading", "playing"])
        self.assertFalse(w.page.shown)
        self.assertFalse(w.left)

    def test_a_question_and_its_answer(self):
        w = self.w
        w.says(20, 'waiting for user response to ShowLaunchOption ""')
        w.says(40, 'continues with user response "0"')
        w.comes(50)
        self.assertEqual(
            w.words(80),
            ["loading", "pointer", "hand", "playing", "no hand", "loading", "no pointer", "front", "playing"],
        )

    def test_a_small_window_and_then_the_game(self):
        """the controller moves the pointer in the small window, and not in the game after it"""
        w = self.w
        w.at(20, runs=True, small=((500, 400), "launcher.exe", 5))
        w.comes(30)
        self.assertEqual(
            w.words(60), ["loading", "pointer", "front", "hand", "playing", "no hand", "no pointer", "front"]
        )
        self.assertIsNone(w.cover.hand)

    def test_which_of_two_saves(self):
        """a question for the owner: Steam is not ended over it"""
        w = self.w
        w.says(20, 'waiting for user response to SynchronizingCloud "conflict"')
        self.assertEqual(w.words(60), ["loading", "pointer", "hand", "playing"])

    def fails(self, t):
        self.w.says(t, 'waiting for user response to SynchronizingCloud "syncfailed"')

    def test_the_second_start(self):
        """no controller is heard from the end of the first until the second is there"""
        w = self.w
        self.fails(20)
        w.off(28)
        kept = []
        for t in (27, 28.5, 31, 33):
            w.do(t, lambda: kept.append(w.kept))
        w.at(32, started=True, windows=[])
        w.comes(60)
        self.assertEqual(w.words(90), ["loading", "-shutdown", "/launch", "no pointer", "front", "playing"])
        self.assertEqual(kept, [False, True, True, False])

    def test_the_card_of_the_second_start(self):
        """the controls stay on top of the page: it does not come up through them once a second"""
        w = self.w
        self.fails(20)
        w.off(28)
        w.at(31, card=True)
        w.at(32, started=True, windows=[])
        w.at(41, card=False)
        w.go(50)
        up = [t for t, x in w.said if x == "up"]
        self.assertFalse([t for t in up if 31.1 < t < 41])
        self.assertTrue([t for t in up if t > 41])

    def test_no_second_start_while_the_first_is_there(self):
        w = self.w
        self.fails(20)
        self.assertNotIn("/launch", w.words(90))

    def test_an_update_that_steam_forgets_every_time(self):
        """once more is enough: then Steam is ended, and the menu is there"""
        w = self.w
        w.whole = True
        downloads = 'changed task to DownloadingDepots with ""'
        for t in (20, 60):
            w.says(t, downloads)
            w.off(t + 15)
        w.at(40, started=True, windows=[])
        self.assertEqual(
            w.words(300), ["loading", "-shutdown", "/launch", "-shutdown", "closing", "off", "end", "gone"]
        )
        self.assertEqual(w.cover.word(), "Closing")

    def test_no_second_start_over_something_else(self):
        """Kodi was started from the phone in between: the page goes at once, and the menu is not asked for a game that
        it would start after Kodi"""
        w = self.w
        self.fails(20)
        w.off(26)
        w.at(27, other=True, windows=[(3, "kodi")])
        self.assertEqual(w.words(90), ["loading", "-shutdown", "end"])
        self.assertLess(w.go(0)[-1][0], 27.5)

    # the cover went before: the keys and the pad are the game's all the same
    def test_the_game_comes_late(self):
        w = self.w
        w.comes(90)
        self.assertEqual(w.words(120), ["loading", "playing", "no pointer", "front"])

    def test_a_late_question(self):
        """after the page has gone too the controller can answer"""
        w = self.w
        w.says(90, 'waiting for user response to ShowLaunchOption ""')
        self.assertEqual(w.words(120), ["loading", "playing", "pointer", "hand"])

    def test_a_late_failure(self):
        w = self.w
        self.fails(90)
        w.off(96)
        w.at(100, started=True, windows=[])
        self.assertEqual(w.words(120), ["loading", "playing", "-shutdown", "loading", "/launch"])
        self.assertTrue(w.page.shown)

    def test_quit_before_there_is_a_game(self):
        """the start is called off: Steam ends, and there is no second one"""
        w = self.w
        w.at(20, pressed=True)
        w.off(28)
        self.assertEqual(w.words(90), ["loading", "-shutdown", "closing", "off", "end", "gone"])

    def test_called_off_before_steam_can_hear_it(self):
        """it is told again, and a game that comes all the same is ended; the page stays"""
        w = self.w
        w.at(3, pressed=True)
        w.at(20, runs=True)
        w.at(27, runs=False)
        w.off(30)
        seen = w.go(60)
        self.assertEqual(
            [x for _, x in seen],
            ["loading", "-shutdown", "closing", "-shutdown", "kill 15", "-shutdown", "off", "end", "gone"],
        )
        # so late that the page has gone
        self.setUp()
        w = self.w
        w.at(3, pressed=True)
        w.at(66, runs=True)
        self.assertIn("kill 15", w.words(80))

    def test_called_off_after_the_menu_was_asked(self):
        w = self.w
        self.fails(20)
        w.off(28)
        w.at(30.2, pressed=True)
        w.at(33, started=True, windows=[])
        w.off(40)
        self.assertEqual(w.words(60)[:5], ["loading", "-shutdown", "/launch", "-shutdown", "closing"])
        self.assertGreater([t for t, x in w.go(0) if x == "-shutdown"][1], 33)

    def test_called_off_as_an_update_ends(self):
        for t in (25.9, 26, 26.05, 26.1, 26.15, 26.2):
            with self.subTest(t):
                self.setUp()
                w = self.w
                w.whole = True
                w.says(20, 'changed task to DownloadingDepots with ""')
                w.at(t, pressed=True)
                w.off(29)
                self.assertEqual(w.words(80).count("/launch"), 0)

    def test_steams_work_after_a_long_update(self):
        """the second start has its own time for it"""
        w = self.w
        w.says(20, 'changed task to DownloadingDepots with ""')
        w.at(380, whole=True)
        w.off(390)
        w.at(394, started=True, windows=[])
        w.says(400, 'changed task to ProcessingShaderCache with ""')
        w.says(400, 'waiting for user response to ProcessingShaderCache ""')
        self.assertEqual(w.words(580), ["loading", "-shutdown", "/launch"])
        self.assertTrue(w.page.shown)

    def orphans(self, stays=False, serves=False, runs=False):
        """the owner calls it off; Steam goes and leaves the game that it was just starting. serves: batocera-steam
        waits for it; runs: it had begun already"""
        w = self.w
        w.at(15, steams=True)
        w.at(18.5, runs=runs)
        w.at(19, pressed=True)
        w.at(21, runs=False)
        w.at(22, serves=serves)
        w.at(25, steams=False)
        w.rest = {50: 7, 51: 8}
        killed = []

        def kill(pid, how):
            killed.append((round(w.now - 100), pid, int(how)))
            if how == cover.FORCE or not stays:
                del w.rest[pid]
            if not w.rest:
                w.off(w.now - 100 + 0.5)
                w.at(w.now - 100 + 0.5, serves=False)

        with mock.patch.object(cover.os, "kill", kill):
            words = w.words(90)
        return words, killed

    def test_who_gets_the_keys(self):
        """nobody while the page is there, the game as soon as it has a window, and Steam when it asks"""
        w = self.w
        w.comes(30)
        w.at(60, pressed=True)
        w.at(62, windows=[])
        w.at(70, runs=False)
        w.off(75)
        seen = {}
        for t in (1, 29, 30.5, 40, 61, 63, 71):
            w.do(t, lambda t=t: seen.__setitem__(t, w.deaf))
        w.go(90)
        self.assertEqual(seen, {1: True, 29: True, 30.5: False, 40: False, 61: False, 63: True, 71: True})
        self.assertFalse(w.deaf)
        # nothing came: Steam's own window may want a name
        self.setUp()
        w = self.w
        w.says(20, 'waiting for user response to ShowLaunchOption ""')
        w.go(40)
        self.assertFalse(w.deaf)
        self.setUp()
        w = self.w
        w.go(90)
        self.assertFalse(w.deaf)

    def test_what_steam_leaves_behind(self):
        """Steam still sends its saves until 25"""
        words, killed = self.orphans()
        self.assertEqual(killed, [(28, 50, 15), (28, 51, 15)])
        self.assertEqual(words, ["loading", "-shutdown", "closing", "off", "end", "gone"])
        self.assertLess(self.w.go(0)[-1][0], 31)

    def test_batocera_waits_for_what_steam_leaves_behind(self):
        """Terraria, quit 32 seconds after the start, just as its program began"""
        for runs in (False, True):
            with self.subTest(runs):
                self.setUp()
                words, killed = self.orphans(serves=True, runs=runs)
                self.assertEqual(killed, [(31, 50, 15), (31, 51, 15)])
                self.assertEqual(words[-3:], ["off", "end", "gone"])
                self.assertLessEqual(words.count("-shutdown"), 1)

    def test_batocera_waits_and_nobody_has_quit(self):
        # Steam renews itself
        w = self.w
        w.at(15, steams=True)
        w.at(25, steams=False)
        w.rest = {50: 7}
        self.assertNotIn("kill 15", w.words(70))

    def test_what_does_not_go_when_told(self):
        self.assertEqual(
            self.orphans(True)[1], [(28, 50, 15), (28, 51, 15), (30, 50, hand.FORCE), (30, 51, hand.FORCE)]
        )

    def test_nothing_is_ended_while_steam_is_there(self):
        """nor before batocera-steam has begun, nor a game that is played on although Steam has gone, nor another
        program that has got the number"""
        for new in ({"steams": True}, {"serves": True}, {"runs": True, "windows": World.GAME}):
            with self.subTest(new):
                self.setUp()
                w = self.w
                w.serves = True
                w.rest = {50: 7}
                w.at(20, **{"serves": False, **new})
                self.assertFalse([x for x in w.words(70) if "kill" in x])
        self.setUp()
        w = self.w
        w.serves = False
        w.rest = {50: 7}
        self.assertFalse([x for x in w.words(30) if "kill" in x])
        self.setUp()
        w = self.w
        w.serves = True
        w.rest = {50: 7}
        w.at(20, serves=False)
        w.do(23.5, w.rest.__setitem__, 50, 99)
        self.assertNotIn("kill 9", [x for t, x in w.go(26)])

    def test_quit_between_two_starts(self):
        w = self.w
        self.fails(20)
        w.off(28)
        w.at(28.5, pressed=True)
        self.assertNotIn("/launch", w.words(90))

    def test_quit_while_the_game_comes(self):
        w = self.w
        w.at(20, runs=True)
        w.at(25, pressed=True)
        w.comes(27)
        self.assertEqual([(int(t), x) for t, x in w.go(40) if "kill" in x], [(31, "kill 15"), (37, "kill 9")])

    def test_quit_twice(self):
        """the second press, while the game closes, is not for one that comes after it"""
        w = self.w
        w.comes(20)
        w.at(60, pressed=True)
        w.at(62, runs=False, windows=[])
        w.at(63, pressed=True)
        w.comes(64)
        self.assertEqual(w.words(100)[-4:], ["closing", "no pointer", "front", "playing"])
        self.assertNotIn("kill 15", w.words(110))

    def test_a_tail_that_was_left_behind(self):
        w = self.w
        w.at(20, tail=77)
        w.do(23.2, w.off, 23.3)
        self.assertEqual(w.words(60)[:3], ["loading", "kill 15", "closing"])
        self.assertTrue(w.over)


@unittest.skipUnless(QT and os.name == "posix", "needs PyQt5")
class Page(unittest.TestCase):
    """the window itself, with Qt and without a screen: it comes, draws, goes for the game, comes back and ends"""

    def test_it_lives(self):
        code = """
import os, sys, time, types
sys.path[:0] = [%r, %r]
import cover, hand, steam, way
from forest import process, qt
from PyQt5 import QtCore, QtWidgets
begun = time.monotonic(); t = lambda: time.monotonic() - begun; seen = []; way.STAYS = .3
class Windows:
    s = None
    look = lambda self: []
    all = lambda self, seen, w, h: [(7, "game")] if 1.5 < t() < 3 else [(1, "emulationstation")] if t() > 3.5 else []
    small = lambda *_: None
    front = away = lambda *_: None
    lower = another_cover = cancel = hold = lambda *_: False
cover.Windows, cover.run, qt.screen, process.only_copy, cover.Card.wait, cover.Card.up = Windows, lambda *_: None, qt.offscreen, lambda *_: 1, lambda *_: True, lambda *_: False
hand.Mouse.show = lambda *_: None; steam.Programs.look = lambda *_: steam.Running(1.2 < t() < 3, t() < 3.5)
real = cover.Cover.tick
def tick(self):
    real(self); now = self.way.phase, self.page.isVisible(), self.page.drawing.isActive()
    if now not in seen[-1:]: seen.append(now); print(*now, flush=True)
cover.Cover.tick = tick; cover.main("/none/Some Game.steam")
""" % (os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "steam-games"))
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=40)
        self.assertEqual(
            done.stdout.splitlines(),
            ["loading True True", "playing False False", "closing True True", "off True True"],
            done.stderr,
        )


class Quit(unittest.TestCase):
    def setUp(self):
        self.q = hand.Quit()
        self.q.fd = None

    def test_a_game_that_does_not_hear(self):
        # and once more
        q = self.q
        q.begin(10, True)
        self.assertEqual(
            [q.due(t, True, True) for t in (11, 15.9, 16.1, 17, 22.2, 30, 99)],
            [None, None, hand.signal.SIGTERM, None, hand.FORCE, None, None],
        )
        q.begin(100, True)
        self.assertIsNotNone(q.due(107, True, True))

    def test_a_game_that_does(self):
        q = self.q
        q.begin(10, True)
        self.assertIsNone(q.due(12, False, False))
        self.assertIsNone(q.due(20, True, True))

    # its window has gone
    def test_a_game_that_saves(self):
        q = self.q
        q.begin(10, True)
        self.assertEqual(
            [q.due(t, True, False) for t in (11, 20, 29, 31, 38)], [None] * 3 + [hand.signal.SIGTERM, hand.FORCE]
        )

    def test_really_quit(self):
        """no, says the controller: the game stays. What the hand did while it pressed the keys does not count, nor does
        the way home"""
        q = self.q
        used = []
        touch = types.SimpleNamespace(used=lambda: bool(used) and used.pop(), close=lambda: None)
        with mock.patch.object(hand, "Touch", lambda: touch):
            q.begin(10, True)
            used.append(True)
            q.due(10.5, True, True)
            self.assertIsNotNone(q.at)
            used.append(True)
            self.assertIsNone(q.due(13, True, True))
            self.assertIsNone(q.due(17, True, True))
            self.assertIsNone(q.at)
        t = hand.Touch()
        t.files = [(1, {314, 315, 316})]
        for said, yes in (
            ([(1, 316, 1), (1, 315, 1), (1, 304, 0), (3, 0, 900), (3, 16, 0)], False),
            ([(1, 305, 1)], True),
            ([(3, 17, -1)], True),
        ):
            with mock.patch.object(hand, "events", lambda fd: said):
                self.assertEqual(t.used(), yes)

    def test_buttons_before_there_is_a_window(self):
        """there is nothing to answer yet"""
        q = self.q
        with mock.patch.object(hand, "Touch", lambda: types.SimpleNamespace(used=lambda: True, close=lambda: None)):
            q.begin(10, False)
            self.assertEqual([q.due(t, True, False) for t in (13, 16.1)], [None, hand.signal.SIGTERM])

    def test_the_keys(self):
        q = self.q
        self.assertEqual(
            [q.press(*k) for k in ((62, 1), (56, 1), (62, 0), (62, 1), (56, 0), (62, 0), (56, 1), (30, 1), (62, 1))],
            [False, True, False, True] + [False] * 5,
        )

    @unittest.skipUnless(os.name == "posix", "needs pipes that do not wait")
    def test_a_keyboard_that_goes(self):
        r, w = os.pipe()
        os.set_blocking(r, False)
        q = self.q
        q.fd = r
        for c, v in ((56, 1), (62, 1), (62, 0), (56, 0)):
            os.write(w, hand.EVENT.pack(0, 0, 1, c, v))
        self.assertTrue(q.read(1))
        self.assertFalse(q.read(2))
        q.sought = 0
        with mock.patch.object(hand, "events", side_effect=OSError):
            q.read(3)
        with mock.patch.object(q, "find") as f:
            q.read(4)
            f.assert_not_called()
            q.read(6)
            f.assert_called_once()
        os.close(w)

    def test_whose_programs(self):
        with tempfile.TemporaryDirectory() as d:
            for pid, parent, words in (
                (5, 1, "steam"),
                (6, 5, "/x/reaper\0SteamLaunch\0AppId=1"),
                (7, 6, "wrap"),
                (8, 7, "./game"),
                (9, 5, "steamwebhelper"),
            ):
                os.makedirs("%s/%d" % (d, pid))
                with open("%s/%d/stat" % (d, pid), "w") as f:
                    f.write("%d (a) b) S %d 1 1" % (pid, parent))
                with open("%s/%d/cmdline" % (d, pid), "w") as f:
                    f.write(words + "\0")
            self.assertEqual(sorted(steam.programs(d)), [7, 8])


class Windows(unittest.TestCase):
    def test_small_and_large(self):
        """frames of the window manager with the programs' windows in them, the topmost first"""
        a = lambda w, h, over=0: types.SimpleNamespace(x=100, y=50, width=w, height=h, override=over, state=2)
        inside, cls = {1: [11], 2: [12], 3: [13], 4: [14]}, {11: "steam", 12: "launcher.exe", 14: "steam_app_1"}
        w = windows.Windows.__new__(windows.Windows)
        w.s = types.SimpleNamespace(_tree=lambda f: inside.get(f, []))
        w.cls = lambda f: cls.get(f, "")
        seen = [(9, a(1920, 1080, 1)), (1, a(600, 286)), (2, a(400, 300)), (4, a(1920, 1080)), (3, a(1920, 1080))]
        self.assertEqual(w.small(seen, 1920, 1080), ((400, 193), "steam", 11))
        self.assertEqual(w.small(seen, 1920, 1080, windows.STEAMS), ((300, 200), "launcher.exe", 12))
        self.assertIsNone(w.small(seen[3:], 1920, 1080))
        # without a frame round it
        inside.clear()
        cls.update({1: "steam", 2: "launcher.exe"})
        self.assertEqual(w.small(seen, 1920, 1080, windows.STEAMS)[1:], ("launcher.exe", 2))
        inside.update({3: [13], 4: [14]})
        self.assertEqual(w.all(seen, 1920, 1080), [(14, "steam_app_1"), (3, windows.NAMELESS)])


@unittest.skipUnless(shutil.which("Xvfb"), "needs Xvfb")
class Keys(unittest.TestCase):
    """on a screen of its own, with a window in the menu's place and somebody who waits for Alt+F4 as the window manager
    does"""

    def setUp(self):
        name = ":%d" % (200 + os.getpid() % 700)
        self.x = subprocess.Popen(
            ["Xvfb", name, "-screen", "0", "800x600x24", "-noreset"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(lambda: (self.x.kill(), self.x.wait()))
        p = mock.patch.dict(os.environ, DISPLAY=name)
        p.start()
        self.addCleanup(p.stop)
        for _ in range(100):
            try:
                windows.Windows()
                return
            except OSError:
                time.sleep(0.1)
        self.fail("no screen")

    def test_the_menu_hears_nothing(self):
        import ctypes as c

        w, other = windows.Windows(), windows.Windows()
        x, d, root = other.s.x, other.s.display, other.s.root
        t = c.CDLL("libXtst.so.6")
        ptr, win = c.c_void_p, c.c_ulong
        x.XCreateSimpleWindow.restype = win
        x.XCreateSimpleWindow.argtypes = [ptr, win] + [c.c_int] * 2 + [c.c_uint] * 3 + [win] * 2
        x.XSelectInput.argtypes = [ptr, win, c.c_long]
        x.XMapWindow.argtypes = [ptr, win]
        x.XSetInputFocus.argtypes = [ptr, win, c.c_int, win]
        x.XGrabKey.argtypes = [ptr, c.c_int, c.c_uint, win] + [c.c_int] * 3
        x.XPending.argtypes = [ptr]
        x.XNextEvent.argtypes = [ptr, ptr]
        t.XTestFakeKeyEvent.argtypes = [ptr, c.c_uint, c.c_int, win]
        # F4 with Alt
        menu = x.XCreateSimpleWindow(d, root, 0, 0, 800, 600, 0, 0, 0)
        x.XSelectInput(d, menu, 1)
        x.XMapWindow(d, menu)
        x.XSync(d, 0)
        x.XSetInputFocus(d, menu, 1, 0)
        x.XGrabKey(d, 70, 8, root, 0, 1, 1)
        x.XSync(d, 0)

        def heard():
            for code, down in ((64, 1), (70, 1), (70, 0), (64, 0)):
                t.XTestFakeKeyEvent(d, code, down, 0)
            x.XSync(d, 0)
            e = (c.c_long * 24)()
            n = 0
            while x.XPending(d):
                x.XNextEvent(d, e)
                n += c.cast(e, c.POINTER(c.c_int))[0] == 2
            return n

        self.assertEqual(heard(), 2)
        w.hold(True)
        self.assertTrue(w.held)
        self.assertEqual(heard(), 0)
        w.look()
        other.hold(True)
        self.assertFalse(other.held)
        w.hold(False)
        self.assertEqual(heard(), 2)
        # somebody else had it
        other.hold(True)
        w.hold(True)
        self.assertFalse(w.held)
        other.hold(False)
        w.hold(True)
        self.assertTrue(w.held)

    def test_the_question_of_the_window_manager(self):
        """only its own window is closed, not the menu's"""
        import ctypes as c

        w, wm, menu = windows.Windows(), windows.Windows(), windows.Windows()
        ptr, win = c.c_void_p, c.c_ulong

        def window(of):
            x = of.s.x
            x.XCreateSimpleWindow.restype = win
            x.XCreateSimpleWindow.argtypes = [ptr, win] + [c.c_int] * 2 + [c.c_uint] * 3 + [win] * 2
            i = x.XCreateSimpleWindow(of.s.display, of.s.root, 0, 0, 9, 9, 0, 0, 0)
            x.XSync(of.s.display, 0)
            return i

        def tell(name, *ids):
            x, d = wm.s.x, wm.s.display
            x.XChangeProperty.argtypes = [ptr, win, win, win, c.c_int, c.c_int, ptr, c.c_int]
            x.XChangeProperty(d, wm.s.root, x.XInternAtom(d, name, 0), 33, 32, 0, (win * len(ids))(*ids), len(ids))
            x.XSync(d, 0)

        self.assertFalse(w.cancel())
        check, box, theirs, asked = window(wm), window(wm), window(menu), []
        tell(b"_NET_SUPPORTING_WM_CHECK", check)
        tell(b"_NET_CLIENT_LIST", theirs)
        w.ask = lambda *a: asked.append(a)
        self.assertFalse(w.cancel())
        tell(b"_NET_CLIENT_LIST", theirs, box)
        self.assertTrue(w.cancel())
        self.assertEqual(asked, [(box, b"_NET_CLOSE_WINDOW", 0, 2)])


class Programs(unittest.TestCase):
    """a /proc of files"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.read = []
        real = steam.process.words
        p = mock.patch.object(steam.process, "words", lambda pid, proc: (self.read.append(pid), real(pid, proc))[1])
        p.start()
        self.addCleanup(p.stop)
        self.look = steam.Programs(self.d).look

    def runs(self, pid, *words):
        os.makedirs("%s/%d" % (self.d, pid), exist_ok=True)
        with open("%s/%d/cmdline" % (self.d, pid), "w") as f:
            f.write("\0".join(words) + "\0")

    def ends(self, pid):
        os.remove("%s/%d/cmdline" % (self.d, pid))
        os.rmdir("%s/%d" % (self.d, pid))

    def test_what_runs(self):
        log = "/x/Steam/logs/console_log.txt"
        self.runs(1, "init")
        self.assertEqual(self.look(0), (False, False, False, None, False, False))
        self.runs(5, "python3", "/usr/bin/emulatorlauncher", "-system", "steam")
        self.runs(6, "bash", "/usr/bin/batocera-steam", "steam://rungameid/1")
        self.runs(7, "tail", "-f", log)
        self.assertEqual(self.look(1), (False, True, False, None, True, False))
        self.runs(8, "/x/reaper", "SteamLaunch", "AppId=1")
        self.assertEqual(self.look(2), (True, True, False, None, True, False))
        self.ends(8)
        self.assertEqual(self.look(3), (False, True, False, None, True, False))
        self.ends(6)
        self.assertEqual(self.look(4), (False, True, False, 7, False, False))
        self.ends(5)
        self.ends(7)
        self.runs(9, "tail", "-f", "/var/log/messages")
        self.assertEqual(self.look(5), (False, False, False, None, False, False))
        for words in (
            ("kodi.bin",),
            ("bash", "/usr/bin/batocera-kodi"),
            ("python3", "/usr/bin/emulatorlauncher", "-system", "snes"),
        ):
            self.runs(20, *words)
            self.assertEqual(self.look(10), (False, False, True, None, False, False))
            self.ends(20)
            self.look(10)

    def test_one_that_ends_meanwhile(self):
        """it was in the list, and is gone before its command line is read: that ended the page, and with it the way to
        quit"""
        self.runs(5, "python3", "/usr/bin/emulatorlauncher", "-system", "steam")
        os.makedirs(self.d + "/6")
        self.assertEqual(self.look(0), (False, True, False, None, False, False))

    def test_what_is_left_of_steam(self):
        """the command lines of Terraria on the box, started when Steam was just ending"""
        apps, runtime = (
            "/userdata/saves/flatpak/data/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common/",
            "/x/Steam/ubuntu12_32/pv-runtime/steam-runtime-steamrt/",
        )
        there = {
            20: (
                1,
                "flatpak-bwrap",
                "--args",
                "38",
                "--",
                "/usr/lib/pressure-vessel/from-host/bin/pv-adverb",
                "--exit-with-parent",
                "--",
                apps + "Terraria/Terraria",
            ),
            21: (20, "/usr/lib/pressure-vessel/from-host/bin/pv-adverb", "--exit-with-parent"),
            22: (21, "/bin/bash", apps + "Terraria/Terraria"),
            23: (22, "./Terraria.bin.x86_64"),
            30: (1, "flatpak-bwrap", "--args", "44", "--", "steam", "-silent", "steam://rungameid/105600"),
            31: (30, runtime + "pressure-vessel/bin/steam-runtime-launcher-service"),
            40: (1, "Z:\\x\\steamapps\\common\\Game\\Game.exe"),
            41: (1, "python3", apps + "Proton 9.0/proton", "waitforexitandrun"),
        }
        others = {
            1: (0, "init"),
            2: (
                1,
                "python3",
                "/usr/bin/emulatorlauncher",
                "-system",
                "steam",
                "-rom",
                "/userdata/roms/steam/Terraria.steam",
            ),
            3: (1, "emulationstation"),
            4: (1, "python3", "/userdata/system/steam-games/cover.py", "/userdata/roms/steam/Terraria.steam"),
            5: (1, "cp", apps + "Terraria/x", "/media"),
            6: (1, "rsync", "-a", apps, "/media"),
            7: (1, "flatpak-bwrap", "--args", "9", "--", "moonlight"),
            8: (1, "flatpak-bwrap", "--args", "9", "--", "steam", "-shutdown"),
            9: (1, "sshd"),
            10: (2, ""),
        }
        for pid, (up, *said) in {**there, **others}.items():
            self.runs(pid, *said)
            with open("%s/%d/stat" % (self.d, pid), "w") as f:
                f.write(
                    "%d (a) b) %s %d %s\n"
                    % (pid, "Z" if pid == 10 else "S", up, " ".join(["0"] * 17 + [str(pid * 100), "0"]))
                )
        self.assertEqual(steam.remains(self.d), {p: p * 100 for p in there})

    def test_steam_itself(self):
        self.runs(5, "/x/Steam/ubuntu12_32/steam", "-silent")
        self.assertTrue(self.look(1).steam)
        self.ends(5)
        self.runs(6, "/bin/sh", "/x/Steam/steam.sh")
        self.assertFalse(self.look(2).steam)

    def test_it_reads_little(self):
        """what is no concern of ours is not read at each look; what has only begun is soon read again, for it may
        become something else"""
        for pid in range(1, 201):
            self.runs(pid, "daemon")
        for n in range(150):
            self.look(n * 0.2)
        self.assertLess(len(self.read), 200 * 14)
        self.runs(300, "steam")
        self.look(30)
        self.runs(300, "/x/reaper", "SteamLaunch", "AppId=1")
        self.assertTrue(self.look(30.6).game)


class Stick(unittest.TestCase):
    def test_reach(self):
        r = lambda v: hand.reach(v, -32768, 32767)
        self.assertEqual((r(0), r(5000), round(r(32767), 2), round(r(-32768), 2)), (0, 0, 1, -1))
        self.assertLess(r(16000), 0.2)
        self.assertLess(r(-16000), 0)
        self.assertEqual([hand.reach(v, -1, 1) for v in (-1, 0, 1)], [-1, 0, 1])
        self.assertEqual(hand.reach(128, 0, 255), 0)

    def test_a_controller_that_goes_to_sleep(self):
        """it holds nothing any more, neither the stick nor A; one that wakes up counts"""
        said = {1: [(3, 0, 32767), (1, 304, 1)]}
        awake = [types.SimpleNamespace(device="event1")]
        clock = [0.0]
        did = []

        def events(fd):
            if said.get(fd) == "gone":
                raise OSError
            return said.pop(fd, [])

        tst = mock.Mock()
        tst.XTestFakeButtonEvent = lambda d, b, down, t: did.append(("A", down))
        tst.XTestFakeRelativeMotionEvent = lambda d, x, y, t: did.append("moves")
        with (
            mock.patch.object(hand.ctypes, "CDLL", lambda _: tst),
            mock.patch.object(hand.pads, "awake", lambda: awake),
            mock.patch.object(hand, "listen", lambda d: int(d[5:])),
            mock.patch.object(hand, "ranges", lambda fd: {0: (-32768, 32767)}),
            mock.patch.object(hand, "events", events),
            mock.patch.object(hand.os, "close", lambda fd: did.append("close %d" % fd)),
            mock.patch.object(hand.time, "monotonic", lambda: clock[0]),
        ):
            h = hand.Hand(mock.Mock(), (5, 5))

            def step(t):
                did.clear()
                clock[0] = t
                h.step(1)
                return list(did)

            self.assertEqual(step(0.05), [("A", 1), "moves"])
            self.assertEqual(step(0.1), ["moves"])
            said[1] = "gone"
            awake.clear()
            self.assertEqual(step(0.15), ["close 1", ("A", 0)])
            self.assertEqual(step(0.2), [])
            awake.append(types.SimpleNamespace(device="event2"))
            said[2] = [(1, 304, 1)]
            self.assertEqual(step(3), [("A", 1)])
            did.clear()
            h.close()
            self.assertEqual(did, ["close 2", ("A", 0)])


class Config(unittest.TestCase):
    LOCAL = '"UserLocalConfigStore"\n{\n\t"friends"\n\t{\n\t\t"Notifications_ShowIngame"\t\t"1"\n\t\t"x"\n\t\t{\n\t\t\t"Sounds_PlayOnline"\t\t"1"\n\t\t}\n\t}\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"apps"\n\t\t\t\t{\n\t\t\t\t\t"5"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LastPlayed"\t\t"1"\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n'
    CONFIG = '"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"x"\t\t"1"\n\t\t\t}\n\t\t}\n\t}\n}\n'

    def test_put_and_get(self):
        s = self.LOCAL
        self.assertEqual(config.get(s, ("friends",), "notifications_showingame"), "1")
        self.assertIsNone(config.get(s, ("friends",), "Sounds_PlayOnline"))
        self.assertIsNone(config.get(s, ("none", "at all"), "x"))
        self.assertEqual(config.put(s, ("friends",), "none", None), s)
        n = config.put(s, ("apps", "7"), "a", "b")
        self.assertEqual(config.get(n, ("apps", "7"), "a"), "b")
        self.assertIsNone(config.get(n, config.APPS + ("7",), "a"))
        self.assertEqual(n.count("{"), n.count("}"))
        n = config.put(n, ("apps", "7"), "a", "c")
        self.assertEqual((config.get(n, ("apps", "7"), "a"), n.count('"a"')), ("c", 1))
        self.assertIsNone(config.get(config.put(n, ("apps", "7"), "a", None), ("apps", "7"), "a"))

    def test_silent(self):
        old = config.put(self.LOCAL, config.APPS + ("5",), "OverlayAppEnable", "0")
        s = config.silent(old, [5, 9])
        self.assertEqual(config.silent(s, [5, 9]), s)
        self.assertIsNone(config.get(s, config.APPS + ("5",), "OverlayAppEnable"))
        self.assertEqual(config.get(s, ("system",), "EnableGameOverlay"), "0")
        self.assertEqual(config.get(s, config.APPS + ("5",), "LastPlayed"), "1")
        self.assertIn('\t\t\t"Sounds_PlayOnline"\t\t"1"', s)
        self.assertEqual(config.get(s, ("friends",), "Notifications_ShowIngame"), "0")

    def test_the_overlay_at_a_start(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(config, "QUIET", d + "/quiet"),
            mock.patch.object(config, "STEAM", d),
            mock.patch.object(config, "BACKUPS", d + "/b"),
            mock.patch.object(config, "running", lambda: False),
        ):
            os.makedirs(d + "/userdata/1/config")
            f = d + "/userdata/1/config/localconfig.vdf"
            with open(f, "w", newline="\n") as h:
                h.write(config.hears(self.LOCAL, 9, "on"))

            def now():
                with open(f) as h:
                    return config.get(h.read(), ("system",), "EnableGameOverlay")

            # nobody asked for quiet
            config.overlay_for(9)
            self.assertIsNone(now())
            with open(d + "/quiet", "w"):
                pass
            for app, want in ((5, "0"), (9, "1"), (5, "0"), (None, "0")):
                config.overlay_for(app)
                self.assertEqual(now(), want)
            self.assertFalse(os.path.exists(d + "/b"))

    def test_version(self):
        w = config.VALVE + ("CompatToolMapping", "5")
        one = config.version(self.CONFIG, 5, True)
        self.assertEqual((config.get(one, w, "name"), config.get(one, w, "priority")), ("proton-stable", "250"))
        self.assertEqual(config.version(one, 5, True), one)
        self.assertEqual(config.get(config.version(one, 5, False), w, "name"), "")
        self.assertEqual(config.version(self.CONFIG, 5, False), self.CONFIG)

    def test_a_file_that_looks_different(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(config, "BACKUPS", d + "/b"),
            mock.patch("builtins.print"),
        ):
            for text in ("", "nonsense", '"a"\n{\n\t"b"\n\t{\n'):
                with open(d + "/f", "w") as f:
                    f.write(text)
                self.assertFalse(config.change(d + "/f", lambda s: config.put(s, ("x",), "y", "z"), "f"))
                with open(d + "/f") as f:
                    self.assertEqual(f.read(), text)
            with open(d + "/f", "w") as f:
                f.write(self.LOCAL)
            self.assertTrue(config.change(d + "/f", lambda s: config.put(s, ("x",), "y", "z"), "f"))
            self.assertEqual(len(os.listdir(d + "/b")), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "links")
    def test_a_link_in_steams_folder(self):
        """a game may have put it there; what it leads to stays as it is, and the copy is for nobody else"""
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(config, "BACKUPS", d + "/b"),
            mock.patch("builtins.print"),
        ):
            for name, text in (("f", self.LOCAL), ("custom.sh", "mine")):
                with open(d + "/" + name, "w") as f:
                    f.write(text)
            os.symlink(d + "/custom.sh", d + "/f.new")
            self.assertTrue(config.change(d + "/f", lambda s: config.put(s, ("x",), "y", "z"), "f"))
            with open(d + "/custom.sh") as f:
                self.assertEqual(f.read(), "mine")
            self.assertFalse(os.path.islink(d + "/f"))
            self.assertEqual(os.stat(d + "/b/" + os.listdir(d + "/b")[0]).st_mode & 0o777, 0o600)


class Card(unittest.TestCase):
    """the controls card has the screen first"""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.pid = self.t.name + "/pid"
        self.words = {"7": [b"python3", b"/userdata/system/controls-card/card.py", b"steam"]}
        self.now, self.later = 0.0, []
        for p in (mock.patch.object(cover.process, "words", lambda p, proc="": self.words.get(p, [])),):
            p.start()
            self.addCleanup(p.stop)

    def touch(self, path, text=""):
        with open(path, "w") as f:
            f.write(text)

    def sleep(self, s):
        self.now += s
        for at, f in self.later[:]:
            if self.now >= at:
                self.later.remove((at, f))
                f()

    def wait(self, started=True):
        self.now = 0.0
        return cover.Card("", self.pid, self.t.name + "/c13*", ()).wait(lambda: started, lambda: self.now, self.sleep)

    def test_nobody_asks(self):
        self.assertTrue(self.wait())
        self.assertLess(self.now, 1.2)
        self.touch(self.t.name + "/c13_70", "ID_INPUT_JOYSTICK=1")
        self.assertTrue(self.wait())
        self.assertEqual(self.now, 0)

    def test_asked_and_started_again(self):
        held, again = self.pid + ".held", self.pid + ".again"
        self.touch(self.pid, "7")
        self.later = [
            (0.3, lambda: self.touch(held)),
            (9, lambda: (self.touch(again), os.remove(held))),
            (12, lambda: os.remove(again)),
        ]
        self.assertTrue(self.wait())
        self.assertAlmostEqual(self.now, 12, delta=0.2)

    def test_called_off(self):
        self.touch(self.pid, "7")
        self.touch(self.pid + ".held")
        self.later = [(5, lambda: os.remove(self.pid + ".held"))]
        self.assertFalse(self.wait(False))

    def test_a_mark_that_was_left_behind(self):
        self.touch(self.pid + ".held")
        self.assertTrue(self.wait())
        self.assertLess(self.now, 1)


if __name__ == "__main__":
    unittest.main()
