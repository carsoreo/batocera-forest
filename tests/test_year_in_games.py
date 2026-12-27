"""The play log, what is said of a year, and the pages. All games and numbers in here are made up."""

import contextlib, ctypes, io, json, os, random, re, signal, struct, subprocess, sys, tempfile, time, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/year-in-games", TOP + "/tests"]
import entry, facts, favourite, genres, playlog, screens, year as show
from forest import accent, pads
from test_screens import with_

try:
    import PyQt5
except ImportError:
    PyQt5 = None
LINUX = sys.platform.startswith("linux")
HERO, SLIPPI, SITE = (facts.extras()[n] for n in ("clone_hero", "slippi", "retroachievements"))


def game(path, name, times=0, seconds=0, last="", **more):
    rows = {
        "path": "./" + path,
        "name": name,
        **({"playcount": times, "gametime": seconds, "lastplayed": last} if times else {}),
        **more,
    }
    return "<game>%s</game>" % "".join("<%s>%s</%s>" % (k, str(v).replace("&", "&amp;"), k) for k, v in rows.items())


class Box(unittest.TestCase):
    """a folder that stands for the box"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name.replace("\\", "/")
        self.swap(accent, "ROOT", self.d)
        os.environ["TZ"] = "UTC"
        if hasattr(time, "tzset"):
            time.tzset()

    def swap(self, where, what, value):
        was = getattr(where, what)
        setattr(where, what, value)
        self.addCleanup(setattr, where, what, was)

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.d + path), exist_ok=True)
        with open(self.d + path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode("utf-8"))

    def list(self, console, *games, to="gamelist.xml"):
        self.put(
            "/userdata/roms/%s/%s" % (console, to),
            '<?xml version="1.0"?>\n<gameList>\n%s</gameList>\n' % "\n".join(games),
        )

    def log(self, *lines):
        self.put(playlog.PLAYS, "".join(json.dumps(x) + "\n" for x in lines))

    def play(self, game, start, minutes, pads=1, name=None):
        a = time.mktime(time.strptime(start, playlog.FORM))
        return {
            "game": game,
            "name": name or facts.title(playlog.stem(game)),
            "start": start,
            "end": time.strftime(playlog.FORM, time.localtime(a + 60 * (minutes or 40))),
            "minutes": minutes,
            "pads": pads,
        }

    def year(self, number=2031, births=None, **more):
        """births: when a file or a folder came to the box, by the end of its path; the last that fits counts"""
        return facts.work_out(
            number,
            born=lambda paths: {
                p: b for p in paths for end, b in (births or {}).items() if p.replace("\\", "/").endswith(end)
            },
            **more,
        )


class Hands:
    """what is touched: at these seconds"""

    def __init__(self, clock, *at, pads=1, blind=False):
        self.clock, self.at, self.used, self.blind, self.before = clock, at, set(range(pads)), blind, 0

    def look(self):
        now = self.clock[0]
        hit = any(self.before < a <= now for a in self.at)
        self.before = now
        return hit


class Log(Box):
    def watch(self, long, *touches, system="snes", rom="/userdata/roms/snes/Kart (USA).sfc", **more):
        clock = [1000.0]
        hands = Hands(clock, *(1000 + t for t in touches), **more)

        def sleep(s):
            clock[0] += s

        old = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, old)
        playlog.watch(
            "1",
            system,
            rom,
            hands,
            sleep,
            lambda: clock[0],
            lambda: 1893500000 + clock[0],
            lambda pid: clock[0] < 1000 + long,
        )
        return playlog.plays()

    def test_a_game_that_is_played(self):
        (one,) = self.watch(2400, *range(5, 2400, 60))
        self.assertEqual(
            (one["game"], one["name"], one["minutes"], one["pads"]), ("snes/Kart (USA).sfc", "Kart (USA)", 40, 1)
        )
        self.assertLess(one["start"], one["end"])
        if LINUX:
            self.assertEqual(os.stat(self.d + playlog.PLAYS).st_mode & 0o77, 0, "nobody else reads it")

    def test_the_disk_is_full_for_a_while(self):
        """one of the saves in between does not work: the evening is there all the same"""
        real, tried = playlog.write, []

        def write(path, text):
            if path.endswith(playlog.NOW) and len(tried) < 2:
                tried.append(path)
                raise OSError(28, "No space left on device")
            return real(path, text)

        with mock.patch.object(playlog, "write", write):
            (one,) = self.watch(3000, *range(5, 3000, 60))
        self.assertEqual((one["minutes"], len(tried)), (50, 2))

    def test_a_game_that_is_left_on(self):
        """an hour is played, and then it stands there for a night"""
        (one,) = self.watch(12 * 3600, *range(5, 3600, 60))
        self.assertAlmostEqual(one["minutes"], 60, delta=1)
        a, b = (time.mktime(time.strptime(one[k], playlog.FORM)) for k in ("start", "end"))
        self.assertAlmostEqual(b - a, 3600, delta=60)

    def test_a_long_pause_does_not_count_and_a_short_one_does(self):
        (one,) = self.watch(3 * 3600, *range(5, 1200, 60), *range(9000, 10800, 60))
        self.assertAlmostEqual(one["minutes"], 50, delta=2)
        os.remove(self.d + playlog.PLAYS)
        (one,) = self.watch(3600, *range(5, 1200, 60), *range(1900, 3600, 60))
        self.assertAlmostEqual(one["minutes"], 60, delta=1)

    def test_a_start_by_a_program_is_no_play(self):
        (one,) = self.watch(1800, pads=0)
        self.assertEqual((one["minutes"], one["pads"]), (0, 0))
        self.assertIsNone(facts.from_log(one, None))
        self.assertEqual(len(self.watch(40, 5, 25)), 1, "shorter than a minute: not written")

    def test_nobody_can_tell(self):
        """it was on, so it counts as played; for how long is not said, and nobody stayed up for it"""
        (one,) = self.watch(1800, pads=0, blind=True)
        self.assertIsNone(one["minutes"])
        play = facts.from_log(one, None)
        self.assertIsNone(play.seconds)
        self.assertTrue(play.left)
        self.assertIsNone(facts.night_of([play._replace(end=time.localtime(3 * 3600))]))
        (_, two) = self.watch(200, blind=True)
        self.assertIsNone(facts.from_log(two, None))
        # another controller ends it: that is no play of a second
        three = self.watch(3 * 3600, 3 * 3600 - 5, blind=True)[2]
        self.assertIsNone(three["minutes"])
        four = self.watch(3600, *range(5, 3600, 60), blind=True)[3]
        self.assertEqual(four["minutes"], 60, "with that one it was played all the time")

    def test_a_power_cut(self):
        self.put(playlog.NOW, json.dumps(self.play("snes/A.sfc", "2031-02-01T20:00:00", 30)))
        self.put(playlog.PLAYS, '{"game": "snes/half')
        found = self.watch(600, 100, 300, 500)
        self.assertEqual([p["game"] for p in found], ["snes/A.sfc", "snes/Kart (USA).sfc"])
        self.assertFalse(os.path.exists(self.d + playlog.NOW))
        self.assertEqual(self.watch(600, system="kodi"), found, "Kodi is no game")

    def test_a_packed_game(self):
        self.put(
            "/tmp/game.xml",
            "<gameList>%s</gameList>"
            % game("x", "x").replace("./x", "/userdata/roms/ps2/Big.iso.zip").replace("<name>x", "<name>Big  Game"),
        )
        self.assertEqual(playlog.which("ps2", "/var/run/squash/Big/a.iso"), ("ps2/Big.iso.zip", "Big Game"))
        self.assertEqual(playlog.which("ps2", "/userdata/roms/ps2/Other.chd"), ("ps2/Other.chd", "Other"))

    def test_what_was_there_before(self):
        self.list("n64", game("Old.z64", "Old", 8, 7000, "20290118T221038"), game("Never.z64", "Never"))
        self.list(
            "n64",
            game("Old.z64", "Old", 8, 7000, "20290118T221038"),
            game("New.v64", "New", 1, 900, "20310301T200000"),
            to="gamelist.xml.bak",
        )
        self.list("kodi", game("Kodi.kodi", "Kodi", 5, 5000, "20310101T000000"))
        os.makedirs(self.d + "/copies")
        self.put(
            "/copies/gamelist-n64.xml", "<gameList>%s</gameList>" % game("Old.v64", "Old", 3, 3000, "20280118T221038")
        )
        found = playlog.learn([self.d + "/copies"])
        self.assertEqual(sorted(found), ["n64/New", "n64/Old"])
        self.assertEqual([s[0] for s in found["n64/Old"]["said"]], [3, 8, 8][: len(found["n64/Old"]["said"])])
        self.assertEqual(playlog.learn(), found, "again: nothing is lost")

    def test_what_was_put_back_is_no_play(self):
        self.assertEqual(
            playlog.settle([(5, 500, "c", "4"), (2, 100, "a", "1"), (13, 900, "b", "3"), (3, 200, "b", "2")]),
            [(2, 100, "a", "1"), (3, 200, "b", "2"), (5, 500, "c", "4")],
        )

    def test_names_of_copies(self):
        for path, want in (
            ("/roms/n64/gamelist.xml.bak-1", "n64"),
            ("/b/n64.xml", "n64"),
            ("/b/gamelist-n64.xml", "n64"),
            ("/b/n64-gamelist.before-x.xml", "n64"),
            ("/b/other.xml", None),
        ):
            self.assertEqual(playlog.console_of(path, {"n64", "snes"}), want)

    def test_a_stick_that_trembles_does_not_play(self):
        pad = playlog.Pad.__new__(playlog.Pad)
        pad.span, pad.at, pad.moved = {0: 65535, 16: 2}, {}, lambda: False
        for events, want in (
            ([(3, 0, 100), (3, 0, 900), (3, 0, -700)], False),
            ([(3, 0, 200), (3, 0, 30000)], True),
            ([(3, 0, 29000)], False),
            ([(3, 0, 0)], True),
            ([(1, 304, 1)], True),
            ([(3, 16, 0)], False),
            ([(3, 16, 1)], True),
            ([(0, 0, 0)], False),
        ):
            pad.events = lambda: events
            self.assertEqual(pad.touched(), want, events)

    def test_controllers_that_come_and_go(self):
        class One:
            def __init__(self, path, pad):
                self.pad, self.say = pad, []

            def touched(self):
                said = self.say.pop() if self.say else False
                if said is None:
                    raise OSError
                return said

            def close(self):
                pass

        there = [("a", True), ("k", False)]
        hands = playlog.Hands(lambda: there, One)
        hands.look()
        self.assertFalse(hands.blind)
        hands.all["k"].say = [True]
        self.assertTrue(hands.look())
        self.assertEqual(hands.used, set(), "a keyboard is no controller")
        hands.all["a"].say = [True]
        hands.look()
        self.assertEqual(hands.used, {"a"})
        hands.all["a"].say = [None]
        there.pop(0)
        self.assertFalse(hands.look())
        self.assertTrue(hands.blind, "gone right after the start: the game took it to itself")
        late = playlog.Hands(lambda: [("a", True)] if late.looks < 45 else [], One)
        [late.look() for _ in range(44)]
        late.all["a"].say = [None]
        late.look()
        self.assertFalse(late.blind, "gone after a quarter of an hour: it fell asleep")
        self.assertEqual(playlog.Session(0).over(5 * 3600, late.blind), (5 * 3600, 0))
        self.put("/udev/c13:70", "")
        early = playlog.Hands(lambda: [], One, (self.d + "/udev/c13:70", self.d + "/udev/c13:71"))
        early.look()
        self.assertTrue(early.blind, "it went before the first look")
        same = playlog.Hands(lambda: [], One, (self.d + "/udev/c13:70",))
        same.look()
        self.assertFalse(same.blind)

    def test_a_controller_that_another_program_has(self):
        """no event reaches us then, and no error; but the kernel still says how it is held"""
        pad = playlog.Pad.__new__(playlog.Pad)
        pad.span, pad.at, pad.was, pad.events = {0: 65535, 1: 65535}, {}, None, lambda: []
        for state, want in (
            ((b"\0", {0: 0, 1: 0}), False),
            ((b"\0", {0: 700, 1: 0}), False),
            ((b"\1", {0: 700, 1: 0}), True),
            ((b"\1", {0: 700, 1: 0}), False),
            ((b"\1", {0: 700, 1: -30000}), True),
        ):
            pad.state = lambda: state
            self.assertEqual(pad.touched(), want, state)

    def test_a_name_that_is_not_utf_8(self):
        rom = b"/userdata/roms/snes/Pok\xe9mon.sfc".decode("utf-8", "surrogateescape")
        (one,) = self.watch(700, 100, 300, 500, rom=rom)
        self.assertEqual((one["game"], one["name"]), ("snes/" + os.path.basename(rom), "Pok\ufffdmon"))
        one["name"].encode("utf-8")
        self.put(
            "/userdata/roms/snes/gamelist.xml",
            b"<gameList><game><path>./Pok\xe9mon.sfc</path><name>Pok\xe9mon</name><playcount>1</playcount><gametime>900</gametime><lastplayed>20310301T200000</lastplayed></game></gameList>",
        )
        os.remove(self.d + playlog.PLAYS)
        os.remove(self.d + playlog.BEFORE)
        (name,) = (g.name for g in self.year(whole=False).games)
        name.encode("utf-8")

    def test_a_clock_that_was_not_set_yet(self):
        """one play in 1970 does not hide what the lists said before the log"""
        self.log(self.play("snes/C.sfc", "1970-01-01T00:05:00", 20), self.play("snes/A.sfc", "2031-04-01T20:00:00", 60))
        self.assertEqual(playlog.began(), "20310401T200000")
        self.list("snes", game("A.sfc", "A", 2, 18000, "20310301T200000"))
        self.assertEqual([list(s[:2]) for s in playlog.learn()["snes/A"]["said"]], [[2, 18000]])

    def test_learning_after_the_log_began(self):
        """a copy that was made since holds plays that the log has too"""
        self.list(
            "snes", game("A.sfc", "A", 2, 18000, "20310301T200000"), game("B.sfc", "B", 1, 3600, "20310105T200000")
        )
        playlog.learn()
        before = playlog.load(playlog.BEFORE)
        self.log(self.play("snes/A.sfc", "2031-04-01T20:00:00", 60))
        for to in ("gamelist.xml", "gamelist.xml.old"):
            self.list(
                "snes",
                game("A.sfc", "A", 3, 21600, "20310401T210000"),
                game("B.sfc", "B", 1, 3600, "20310105T200000"),
                to=to,
            )
        os.makedirs(self.d + "/copies")
        self.put("/copies/snes.xml", "<gameList>%s</gameList>" % game("A.sfc", "A", 3, 21600, "20310401T210000"))
        found = playlog.learn([self.d + "/copies"])
        self.assertEqual([list(s[:2]) for s in found["snes/A"]["said"]], [[2, 18000]])
        self.assertEqual(set(before), set(found))
        self.assertEqual({g.name: g.seconds for g in self.year(whole=True).games}, {"A": 21600, "B": 3600})
        os.remove(self.d + playlog.BEFORE)
        self.assertEqual(
            self.year(whole=True).seconds,
            3600 + 3600,
            "without what was written down: A's old plays cannot be told from the new one",
        )


@unittest.skipUnless(LINUX, "needs Linux")
class Hook(unittest.TestCase):
    def test_it_starts_and_ends_the_log(self):
        with tempfile.TemporaryDirectory() as d:
            with open(d + "/playlog.py", "w") as f:
                f.write(
                    "import os, signal, sys, time\ndef end(*_): open(%r, 'a').write(' '.join(sys.argv[1:]) + ' ' + os.environ['PLAY_LOG_HAD'] + '\\n'); sys.exit()\nsignal.signal(signal.SIGTERM, end); open(%r, 'w').close(); time.sleep(30)\n"
                    % (d + "/said", d + "/up")
                )
            env = {
                **os.environ,
                "PLAY_LOG": d + "/playlog.py",
                "PLAY_LOG_OFF": d + "/off",
                "PLAY_LOG_PID": d + "/pid",
                "PLAY_LOG_WAIT": "0",
            }
            os.mkdir(d + "/udev")
            env["PLAY_LOG_UDEV"] = d + "/udev"
            for n, what in ((70, "JOYSTICK"), (71, "KEYBOARD")):
                with open(d + "/udev/c13:%d" % n, "w") as f:
                    f.write("E:ID_INPUT_%s=1\n" % what)
            hook = lambda *a: subprocess.run(["bash", TOP + "/year-in-games/play-log.sh", *a], env=env, timeout=10)

            def until(path):
                for _ in range(100):
                    if os.path.exists(path):
                        return True
                    time.sleep(0.05)

            begin = time.monotonic()
            hook("gameStart", "snes", "libretro", "x", "/r/A 'b'.sfc")
            self.assertLess(time.monotonic() - begin, 2)
            self.assertTrue(until(d + "/up"))
            hook("gameStop", "snes", "libretro", "x", "/r/A 'b'.sfc")
            self.assertTrue(until(d + "/said"))
            with open(d + "/said") as f:
                self.assertEqual(f.read(), "watch %d snes /r/A 'b'.sfc %s/udev/c13:70 \n" % (os.getpid(), d))
            hook("gameStart", "kodi", "kodi", "kodi", "/r/K.kodi")
            self.assertFalse(os.path.exists(d + "/pid"))
            open(d + "/off", "w").close()
            hook("gameStart", "snes", "a", "b", "c")
            self.assertFalse(os.path.exists(d + "/pid"))


class Facts(Box):
    def of(self, said, year=2031, born=""):
        return [(p.seconds, n, more) for p, n, more in facts.from_totals("a/b", said, year, born)]

    def test_from_totals(self):
        for what, said, born, want in (
            ("one play is that play", [(1, 3000, "20310401T162210", "9")], "", [(3000, 1, False)]),
            ("one of another year", [(1, 3000, "20290401T162210", "9")], "", []),
            ("nobody knows how much of it was this year", [(20, 40000, "20310711T234236", "9")], "", [(None, 1, True)]),
            ("the game came this year", [(20, 40000, "20310711T234236", "9")], "20310108T000000", [(40000, 20, False)]),
            (
                "an older copy of the list",
                [(8, 7000, "20290118T221038", "20291126T000000"), (9, 8000, "20311220T132344", "9")],
                "",
                [(1000, 1, False)],
            ),
            (
                "two plays since, at an unknown time",
                [(8, 7000, "20290118T221038", "20291126T000000"), (10, 9000, "20311220T132344", "9")],
                "",
                [(None, 1, True)],
            ),
            (
                "the copy is of this year too",
                [(13, 7889, "20311109T182423", "20311109T000000"), (17, 9889, "20311118T145438", "9")],
                "20311108T000000",
                [(7889, 13, False), (2000, 4, False)],
            ),
            (
                "left on for a week: the starts count, the time does not",
                [(13, 7889, "20311109T182423", "20311109T000000"), (17, 769028, "20311118T145438", "9")],
                "20311108T000000",
                [(7889, 13, False), (None, 4, True)],
            ),
            ("tests by a program", [(3, 180, "20310401T162210", "9")], "20310101T000000", []),
            ("no date", [(3, 9000, "", "9")], "", []),
        ):
            with self.subTest(what):
                self.assertEqual(self.of(said, born=born), want)
        self.assertEqual(
            self.of([(1, 3600, "20320101T011000", "9")]),
            [(3600, 1, False)],
            "the night of New Year's Eve belongs to the evening",
        )
        self.assertEqual(self.of([(1, 3600, "20320101T011000", "9")], 2032), [])
        self.assertEqual(self.of([(5, 9000, "20310401T162210", "9")], born="20310101T020000"), [(None, 1, True)])
        self.assertEqual(
            self.of([(8, 70000, "20290118T221038", "9")], None), [(70000, 8, False)], "all of it: no question of a year"
        )

    def small(self):
        self.list(
            "snes",
            game(
                "Kart (USA).sfc",
                "Kart, The (USA)",
                1,
                3000,
                "20310401T162210",
                image="./images/a.png",
                releasedate="19920101T000000",
            ),
            game("Hid.sfc", "Hid", 1, 3000, "20310401T162210", hidden="true"),
            game("Test.sfc", "Test", 1, 28, "20310401T162210"),
            game("Never.sfc", "Never"),
        )
        self.list(
            "gba",
            game("Two &amp; a half.gba".replace("&amp;", "&"), "Two", 1, 900, "20310711T200724"),
            game("Old.gba", "Old", 9, 90000, "20310711T234236"),
            game("Gone.gba", "Gone", 5, 9000, "20290711T234236"),
        )
        self.list("kodi", game("Kodi.kodi", "Kodi", 14, 26419, "20311224T215654"))
        self.list(
            "ports",
            game("Surprise Me.sh", "Surprise Me", 2, 2000, "20311224T215654"),
            game("Clone.sh", "Clone Thing", 3, 6000, "20311201T215654", image="./images/c.png"),
        )

    def test_a_first_year(self):
        self.small()
        y = self.year(births={"/ports": "20290101T000000", "Clone.sh": "20311108T000000", "c.png": "20311109T000000"})
        self.assertEqual(
            [(g.name, g.seconds, g.open) for g in y.games],
            [("Clone Thing", 6000, False), ("The Kart", 3000, False), ("Two", 900, False), ("Old", 0, True)],
        )
        self.assertEqual((y.seconds, y.open, y.tried, y.whole), (9900, True, 2, False))
        self.assertEqual(y.consoles, (), "nobody knows which of the two was played more")
        self.assertEqual((y.day[0].tm_mon, y.day[0].tm_mday, y.day[1]), (7, 11, ["Two", "Old"]))
        self.assertEqual(y.night[1], "Old")
        self.assertEqual(y.games[1].born, 1992)
        self.assertEqual(y.games[0].times, 3)

    def test_a_drive_that_was_copied(self):
        """in January, with all games and what the list said of them; and all were played again later. Nobody knows how
        much of it was this year"""
        self.list(
            "gba",
            *(
                game(
                    "G%d.gba" % i, "G%d" % i, 40, 40 * 3600, "2031%02d01T120000" % (i + 2), image="./images/G%d.png" % i
                )
                for i in range(10)
            ),
        )
        born = {"/gba": "20310103T100000", ".gba": "20310103T110000", ".png": "20310103T120000"}
        y = self.year(births=born, whole=False)
        self.assertEqual((y.seconds, y.open, len(y.games)), (0, True, 10))
        y = self.year(births=born)
        self.assertTrue(y.whole)

    def test_when_a_game_came(self):
        card = {"path": "/r/gba/A.gba", "image": "/r/gba/images/A.png", "marquee": ""}
        sure = {
            "/r/gba": "20290101T000000",
            "/r/gba/A.gba": "20310301T100000",
            "/r/gba/images/A.png": "20310301T200000",
        }
        self.assertEqual(facts.came(card, sure), "20310301T100000")
        for what, other in (
            ("the folder came with it", {"/r/gba": "20310228T000000"}),
            ("the box is new, and the games were copied later", {"/r/gba": "20310201T000000"}),
            ("a better file of an old game", {"/r/gba/images/A.png": "20290301T200000"}),
        ):
            self.assertEqual(facts.came(card, {**sure, **other}), "", what)
        self.assertEqual(facts.came({**card, "image": ""}, sure), "", "nothing else says so")
        self.assertEqual(
            facts.came({**card, "path": "/r/gba/A.chd"}, {**sure, "/r/gba/A.chd": "20310301T100000"}), "", "packed anew"
        )
        self.assertEqual(facts.came(card, {}), "")

    def test_a_year_that_has_only_begun(self):
        self.log(*(self.play("snes/G%d.sfc" % i, "2031-05-%02dT20:00:00" % (i + 1), 60) for i in range(20)))
        y = self.year(2032)
        self.assertEqual((y.whole, len(y.games)), (True, 20))
        self.assertFalse(self.year(2031).whole)
        self.assertEqual(self.year(2032, whole=False).games, ())

    def test_new_years_eve(self):
        self.log(
            *(self.play("snes/G%d.sfc" % i, "2032-01-01T00:1%d:00" % i, 60) for i in range(4)),
            *(self.play("snes/N%d.sfc" % i, "2032-03-0%dT20:00:00" % (i + 1), 20) for i in range(3)),
        )
        y = self.year(2032)
        self.assertEqual((len(y.games), [d for d, _ in y.days]), (3, [61, 62, 63]))
        y = self.year(2031)
        self.assertEqual((len(y.games), y.day[0].tm_mon, y.day[0].tm_mday, y.days[0][0]), (4, 12, 31, 365))

    def test_what_is_no_game(self):
        for console, name in (
            ("library", "Album"),
            ("vgmplay", "Songs"),
            ("imageviewer", "Shots"),
            ("mame", "ZZZ(notgame):Bios"),
            ("snes", "Kart"),
        ):
            self.list(console, game("A.x", name, 1, 3000, "20310401T162210"))
        y = self.year(whole=False)
        self.assertEqual(([g.name for g in y.games], y.tried), (["Kart"], 1))
        self.log(self.play("library/Album.pdf", "2031-05-01T20:00:00", 60))
        self.assertEqual(self.year(whole=False).tried, 1)

    def test_not_enough_for_a_year(self):
        self.list("gba", *(game("G%d.gba" % i, "G%d" % i, 4, 4000, "2031%02d01T120000" % (i + 1)) for i in range(5)))
        y = self.year()
        self.assertTrue(y.whole)
        self.assertEqual((len(y.games), y.seconds, y.open), (5, 20000, False))
        self.assertFalse(self.year(whole=False).whole)
        self.list("gba")
        y = self.year()
        self.assertEqual((y.games, y.day, y.night, y.kind), ((), None, None, None))
        self.assertFalse(y.whole)

    def test_the_log(self):
        """what the log says counts, and of the lists only what they said before it"""
        self.list("gba", game("Two.gba", "Two", 30, 99999, "20310711T200724"))
        self.put(
            playlog.BEFORE,
            json.dumps(
                {
                    "gba/Two": {"name": "Two", "said": [[1, 1200, "20310105T200000", "20310106T000000"]]},
                    "gba/Lost": {"name": "Lost One", "said": [[1, 1500, "20310105T200000", "20310106T000000"]]},
                }
            ),
        )
        self.log(
            self.play("gba/Two.gba", "2031-03-04T23:30:00", 100, 3),
            self.play("snes/New.sfc", "2031-03-05T01:30:00", 10),
            self.play("snes/New.sfc", "2030-12-31T21:30:00", 90),
            self.play("snes/Look.sfc", "2031-03-05T01:30:00", 1),
            {"game": 7},
            {"nonsense": 1},
            self.play("snes/Odd.sfc", "2031-03-05T12:30:00", -4),
        )
        y = self.year()
        self.assertEqual(
            [(g.name, g.seconds, g.times) for g in y.games], [("Two", 7200, 2), ("Lost One", 1500, 1), ("New", 600, 1)]
        )
        self.assertEqual(
            (y.day[0].tm_mday, y.day[1], y.day[2]),
            (4, ["Two", "New"], 6600),
            "what begins at half past one in the night belongs to the evening",
        )
        self.assertEqual((y.night[0].tm_hour, y.night[1], y.pads), (1, "New", 3))
        self.assertEqual(y.longest.seconds, 6000)

    def test_the_mobile_device(self):
        self.put(
            playlog.DEVICES + "/deck.json",
            json.dumps(
                {
                    "device": "mobile device",
                    "plays": [self.play("steam/Hill.steam", "2031-05-01T10:00:00", 50)],
                    "totals": [
                        {"game": "steam/Dale", "name": "Dale", "year": 2031, "minutes": 340, "last": "2031-03-02"},
                        {"game": "steam/Dale", "name": "Dale", "year": 2030, "minutes": 9, "last": ""},
                        {"game": 3},
                        "x",
                    ],
                }
            ),
        )
        self.assertEqual([(g.name, g.seconds) for g in self.year().games], [("Dale", 340 * 60), ("Hill", 3000)])

    def test_a_game_that_only_the_mobile_device_has(self):
        """it stands in no list here, so its name comes with it; one that has none goes by its file"""
        plays = [
            self.play("steam/HMMSIM2.steam", "2031-05-01T10:00:00", 50, name="Hmmsim Metro"),
            {**self.play("steam/Dale.steam", "2031-05-02T10:00:00", 20), "name": None},
            self.play("steam/Half.steam", "2031-05-03T10:00:00", 15, name="Half \ud83d"),
        ]
        total = {"game": "steam/Glen", "name": None, "year": 2031, "minutes": 10}
        self.put(playlog.DEVICES + "/deck.json", json.dumps({"plays": plays, "totals": [total]}))
        self.assertEqual([g.name for g in self.year().games], ["Hmmsim Metro", "Dale", "Half \ufffd", "Glen"])
        self.assertEqual(self.year(whole=True).games[0].name, "Hmmsim Metro")

    def test_what_syncthing_leaves_beside_it(self):
        said = json.dumps({"plays": [self.play("steam/Hill.steam", "2031-05-01T10:00:00", 50)]})
        for name in (
            "mobile-device.json",
            "mobile-device.sync-conflict-20310501-120000-ABCDEFG.json",
            ".syncthing.mobile-device.json.tmp",
            "~syncthing~mobile-device.json.tmp",
            ".stversions/mobile-device~20310501-120000.json",
        ):
            self.put(playlog.DEVICES + "/" + name, said)
        (one,) = self.year().games
        self.assertEqual((one.seconds, one.times), (3000, 1))

    def test_a_broken_file_of_a_device(self):
        """nothing of it counts that cannot be read, and the others do"""
        good = self.play("steam/Hill.steam", "2031-05-01T10:00:00", 50)
        whole = json.dumps({"plays": [good, good]})
        number = '{"totals": [{"game": "steam/Dale", "name": "Dale", "year": %s, "minutes": %s}]}'
        self.put(playlog.DEVICES + "/good.json", json.dumps({"plays": [good]}))
        for i, bad in enumerate(
            (
                "",
                whole[: len(whole) // 2],
                "[]",
                "null",
                '{"plays": 3, "totals": true}',
                '{"plays": {"a": 1}, "totals": "x"}',
                '{"plays": [null, 3, [], {}, {"game": 3, "start": 5, "end": null}]}',
                json.dumps({"plays": [{**good, "minutes": "x"}, {**good, "start": "yesterday"}]}),
                number % ("Infinity", 90),
                number % (2031, "1e999"),
                number % (2031, "NaN"),
            )
        ):
            self.put(playlog.DEVICES + "/bad%d.json" % i, bad)
        with open(self.d + playlog.DEVICES + "/bytes.json", "wb") as f:
            f.write(b'{"plays": "\xff\xfe')
        os.mkdir(self.d + playlog.DEVICES + "/folder.json")
        self.assertEqual([(g.name, g.seconds, g.times) for g in self.year(whole=False).games], [("Hill", 3000, 1)])
        self.assertIn("Hill", [g.name for g in self.year(whole=True).games])

    def test_the_year_that_is_shown(self):
        at = lambda *d: time.mktime((*d, 12, 0, 0, 0, 0, -1))
        self.assertEqual(
            [facts.year_of(at(*d)) for d in ((2031, 12, 24), (2032, 1, 1), (2032, 1, 31), (2032, 2, 2))],
            [2031, 2031, 2031, 2032],
        )

    def test_songs(self):
        song = lambda stars: (
            b"h" * 16
            + struct.pack("<B", 2)
            + b"\1\0\0"
            + struct.pack("<HBHHBII", 0, 3, 81, 100, 2, 1, 5000)
            + struct.pack("<HBHHBII", 1, 3, 90, 100, stars, 1, 9000)
        )
        self.put("/s.bin", b"xxxx" + struct.pack("<i", 3) + song(5) + song(3) + song(6))
        self.assertEqual(HERO.songs("/s.bin"), (3, 2))
        self.put("/s.bin", b"xxxx" + struct.pack("<i", 9) + song(5))
        self.assertIsNone(HERO.songs("/s.bin"))
        self.assertIsNone(HERO.songs("/none"))

    def test_songs_of_another_year(self):
        """the game does not say when a song was played"""
        song = b"h" * 16 + b"\1\1\0\0" + struct.pack("<HBHHBII", 0, 3, 81, 100, 5, 1, 5000)
        self.put(HERO.SCORES, b"xxxx" + struct.pack("<i", 4) + song * 4)
        hero = lambda *plays: self.log(*(self.play("ports/Hero.sh", p, 60, name="Clone Hero") for p in plays))
        hero("2031-05-01T20:00:00")
        self.assertEqual(self.year(whole=False).extras.get("clone_hero"), (4, 4))
        hero("2030-05-01T20:00:00", "2031-05-01T20:00:00")
        self.assertIsNone(self.year(whole=False).extras.get("clone_hero"))
        self.assertEqual(self.year(whole=True).extras.get("clone_hero"), (4, 4))
        hero("2031-05-01T20:00:00", "2032-05-01T20:00:00")
        self.assertIsNone(self.year(whole=False).extras.get("clone_hero"))
        os.remove(self.d + playlog.PLAYS)
        self.list("ports", game("Hero.sh", "Clone Hero", 9, 9000, "20310401T162210"))
        self.assertIsNone(self.year(whole=False).extras.get("clone_hero"), "nine plays, and nobody knows of when")

    def slp(self, me, them, won):
        text = lambda s: b"U" + bytes([len(s)]) + s.encode()
        player = lambda code, fighter: (
            b"{"
            + text("names")
            + b"{"
            + text("code")
            + b"S"
            + text(code)
            + b"}"
            + text("characters")
            + b"{"
            + text(str(fighter))
            + b"l"
            + struct.pack(">i", 900)
            + b"}}"
        )
        raw = (
            b"\x35\x07\x36\x00\x10\x39\x00\x06"
            + b"\x36"
            + b"\0" * 16
            + b"\x39"
            + struct.pack("6b", 2, -1, *((0, 1) if won else (1, 0)), -1, -1)
        )
        return (
            b"{U\x03raw[$U#l"
            + struct.pack(">i", len(raw))
            + raw
            + b"U\x08metadata{"
            + text("startAt")
            + b"S"
            + text("2031-01-01")
            + text("lastFrame")
            + b"l"
            + struct.pack(">i", 9000)
            + text("players")
            + b"{"
            + text("0")
            + player(me, 22)
            + text("1")
            + player(them, 17)
            + b"}"
            + text("playedOn")
            + b"S"
            + text("dolphin")
            + b"}}"
        )

    def test_matches(self):
        at = SLIPPI.FOLDER
        home = at + "/home"
        self.put(at + "/user.json", '{"connectCode": "ME#1", "playKey": "secret"}')
        for i, won in enumerate((True, False, True)):
            self.put(home + "/Slippi/Game_2031010%dT120000.slp" % (i + 1), self.slp("ME#1", "YOU#2", won))
        self.put(home + "/Slippi/Game_20300101T120000.slp", self.slp("ME#1", "YOU#2", True))
        self.put(home + "/Slippi/Game_20310109T120000.slp", b"broken")
        self.assertEqual(SLIPPI.matches(2031), SLIPPI.Matches(3, 2, "Falco", "Luigi"))
        self.assertIsNone(SLIPPI.matches(2029))
        self.swap(SLIPPI, "MOST", 2)
        self.assertEqual(
            SLIPPI.matches(2031),
            SLIPPI.Matches(1, None, "Falco", "Luigi", True),
            "more than can be read: at least, and no result",
        )

    def test_achievements(self):
        rows = [
            {"Title": "Warning!", "GameTitle": "A", "Points": 0, "Date": "2031-12-22 23:11:38"},
            {"Title": "First", "GameTitle": "Game, The", "Points": 5, "Date": "2031-12-22 23:11:38"},
            {"Title": "Old", "GameTitle": "A", "Points": 5, "Date": "2030-12-22 23:11:38"},
            3,
        ]
        self.assertEqual(SITE.won(rows, 2031), (("First", "The Game", 5, "2031-12-22 23:11:38"),))
        self.assertEqual(SITE.won({"error": 1}, 2031), ())
        begun = {"retroachievements": type("W", (), {"get": staticmethod(lambda: rows)})}
        self.list("snes", game("A.sfc", "A", 1, 4000, "20310401T162210"))
        self.assertEqual(self.year(whole=False, begun=begun).extras, {"retroachievements": SITE.won(rows, 2031)})
        self.assertEqual(self.year(whole=True, begun=begun).extras, {}, "a year of them among the games of all years")

        class Sync:
            asked = []

            def ask(self, what, key, u, f, t):
                self.asked.append((f, t))
                rows = [{"Title": str(d), "Date": d} for d in range(0, 86400 * 300, 86400 // 4) if f <= d <= t]
                return rows[:500]

        won = SITE.Won.__new__(SITE.Won)
        self.assertEqual(
            len(won.between(Sync(), ("me", "key"), 0, 86400 * 300)), 1200, "more than the site gives at once"
        )

    def test_in_one_go(self):
        """two hours, a pause of three, and two more are not four hours"""
        line = {**self.play("snes/A.sfc", "2031-05-01T14:00:00", 240), "end": "2031-05-01T21:00:00"}
        self.log(line)
        self.assertIsNone(self.year(whole=False).longest)
        self.log({**line, "end": "2031-05-01T18:00:00"})
        y = self.year(whole=False)
        self.assertEqual(y.longest.seconds, 4 * 3600)

    def test_every_kind_can_be(self):
        day = lambda *d: time.localtime(time.mktime((2031, *d, 0, 0, 0, 0, -1)))
        noon, late, early = day(3, 4, 12), day(3, 4, 1), day(3, 4, 6)  # a Tuesday
        g = lambda name, sec=3000, born=2005, family="", console="snes": facts.Game(
            console + "/" + name, name, sec, 1, born=born, family=family
        )

        def y(games, plays=(), **k):
            by = {}
            for x in games:
                if x.family:
                    by.setdefault(x.family, [0, 0])
                    by[x.family][0] += x.seconds
                    by[x.family][1] += 1
            return facts.kind_of(
                facts.Year(
                    2031,
                    games=tuple(games),
                    plays=tuple(plays),
                    seconds=sum(x.seconds for x in games),
                    night=(late, "x"),
                    families=tuple(sorted(((f, s, n) for f, (s, n) in by.items()), key=lambda f: -f[1])),
                    **k,
                )
            )

        p = lambda sec=1000, end=noon, pads=1: facts.Play("snes/a", sec, end, end, pads)
        some = [g("A", 5000), g("B"), g("C"), g("D")]
        mixed = [g("A", 5000, family="role"), g("B", family="racing"), g("C", family="sports"), g("D")]
        saturday = day(3, 8, 15)
        found = [
            y([g("Guitar Hero 9", 9000), g("B")]),
            y(some, [p(pads=4)] * 5),
            y(some, extras={"retroachievements": ((),) * 60}),
            y(some, [p(end=late)] * 5),
            y(some, [p(end=early)] * 5),
            y(some, longest=p(5 * 3600)),
            y([g("A", 90000), g("B"), g("C")]),
            *(y([g("A", 5000, family=f), g("B", 4000, family=f), g("C", 4000)]) for f in facts.BY_FAMILY),
            y([g("A", 5000, console="gba"), g("B", 4000, console="psp"), g("C", 4000)]),
            y([g(str(i), 600) for i in range(9)]),
            y([g("A", 5000, 1991), g("B", 4000, 1990), g("C", 4000, 1995)]),
            y(some, [p(end=saturday)] * 8),
            y(some, streak=(noon, noon, 9)),
            y([g(str(i), 3000) for i in range(40)]),
            y(mixed),
            y(some),
        ]
        self.assertEqual({k.name for k in found}, set(facts.KINDS), "and the reel of the page knows them all")
        self.assertEqual(len(facts.KINDS), len(set(facts.KINDS)))
        self.assertEqual(found[-1].name, "Player One", "of four games that nobody knows more of")
        for k in found:
            self.assertLess(len(k.line), 44, k.line)
            self.assertTrue(all(1 <= b <= 10 for _, b in k.bars))
            self.assertNotIn("1 days", k.line)
            self.assertNotIn("%s", k.line)
        self.assertEqual(set(facts.BY_FAMILY), set(genres.LABELS))

    def test_a_share_is_never_rounded_to_all(self):
        self.assertEqual(
            [facts.percent(*x) for x in ((1, 1), (999, 1000), (1, 2), (1, 300))], ["100%", "99%", "50%", "under 1%"]
        )

    def test_the_kind_of_game(self):
        """what the lists of a real box say, and a few words of other languages"""
        for want, said in {
            "racing": "Racing, Driving|Race, Driving / Motorcycle Race, 3rd Pers.|Course, Conduite|Rennspiel, Fahren|Corse, Guida",
            "sports": "Sports / Football (Soccer)|Sports / Fighting|Hunting and Fishing / Fishing|Deportes|Sport",
            "fighting": "Beat'em Up|Fight / 2D|Fighting / Versus|Combat|Lucha",
            "platform": "Platform / Shooter Scrolling|Platform / Run & Jump|Plateforme|Jump'n'Run|Piattaforma",
            "shooter": "Shoot'em Up / Vertical|Shooter / Plane, FPV|Lightgun Shooter|FPS|1st person|Tir|Sparatutto",
            "role": "Role Playing Game / Japanese RPG|Action / Tactical RPG|Action, Indie, RPG|Jeu de r\u00f4le|Gioco di ruolo|Rollenspiel",
            "quest": "Action / Adventure|Adventure / Survival Horror|Aventure|Abenteuer",
            "music": "Music and Dancing / Rhythm|Musique et Danse|M\u00fasica y baile",
            "puzzle": "Puzzle-Game|Casino / Cards|Asiatic board game / Mahjong|R\u00e9flexion|Quebra-cabe\u00e7a",
            "party": "Board game|Casual Game|Quiz / English|Jeu de soci\u00e9t\u00e9",
            "arcade": "Action / Labyrinth|Pinball|Action / Breakout games",
            "strategy": "Strategy|Indie, Strategy|Strat\u00e9gie",
            "sim": "Simulation / Life",
            "action": "Action|Action, Indie|Action, Casual",
            "": "|Compilation|Various / Utilities|Educational|Indie|N|Demo",
        }.items():
            for genre in said.split("|"):
                self.assertEqual(genres.family(genre), want, genre)

    def test_a_series(self):
        """found in the names; one word alone needs the same makers"""
        g = lambda name, sec=600, *makers: facts.Game("x/" + name, name, sec, makers=makers)
        said = lambda *games: (s := facts.series(games)) and (s.name, len(s.games))
        mario = [g(n, 600, "nintendo ead", "nintendo") for n in ("Super Mario World", "Dr. Mario", "Paper Mario")]
        self.assertEqual(said(*mario, g("Tetris")), ("Mario", 3))
        self.assertIsNone(said(*mario[:2], g("Tetris")), "two are none")
        self.assertIsNone(
            said(*(g(n, 600, m) for n, m in (("Double Dragon", "a"), ("Dragon Quest", "b"), ("Dragon Ball", "c"))))
        )
        self.assertIsNone(said(*(g(n) for n in ("Super Tennis", "Super Soccer", "Super Metroid", "Super R-Type"))))
        self.assertIsNone(said(*(g(n, 600, "a") for n in ("World Tennis", "World Soccer", "Tennis World"))))
        karts = [g(n, 600, "nintendo") for n in ("Mario Kart 7", "Mario Kart Wii", "Mario Kart: Double Dash!!")]
        self.assertEqual(said(*karts), ("Mario Kart", 3), "the longer one of two that say the same")
        self.assertEqual(said(*karts, *mario), ("Mario", 6))
        self.assertEqual(
            said(
                *(g("Pok\u00e9mon: %s Version" % c, 600, "nintendo") for c in ("Red", "Blue", "Gold")),
                g("Pokemon Snap", 1, "nintendo"),
            ),
            ("Pok\u00e9mon", 4),
        )
        self.assertEqual(said(*(g("Tony Hawk's Pro Skater %d" % i) for i in (2, 3, 4))), ("Tony Hawk's Pro Skater", 3))
        self.assertEqual(said(*(g("Mega Man %d" % i, 600, "capcom") for i in (2, 3, 4))), ("Mega Man", 3))
        self.assertIsNone(
            said(*(g("Mega Man %d" % i) for i in (2, 3, 4))), "two words that many games have, and no makers"
        )
        discs = [g("Final Fantasy VII", 600, "square") for _ in range(3)]
        discs = [d._replace(key="psx/%d" % i) for i, d in enumerate(discs)]
        self.assertIsNone(said(*discs), "three discs are one game")
        others = [g("Final Fantasy %s" % n, 120, "square") for n in ("VIII", "IX")]
        self.assertEqual(
            facts.series((discs[0]._replace(seconds=9000), *discs[1:], *others)).seconds, 9000 + 1200 + 240
        )
        metal = [
            g("Metal %s" % n, 600, m + " co., ltd.") for n, m in (("Gear", "konami"), ("Slug", "snk"), ("Max", "gsc"))
        ]
        self.assertIsNone(said(*metal), "all of them are a Ltd.")
        prix = [
            g("Grand Prix %s" % n, 600, m)
            for n, m in (("Legends", "sega"), ("Circuit", "codemasters"), ("Heroes", "ubisoft"))
        ]
        self.assertIsNone(said(*prix), "three houses, and the same two words")
        self.assertIsNone(facts.series(()))

    def test_days_in_a_row(self):
        day = lambda *d: time.localtime(time.mktime((2031, *d, 9, 30, 0, 0, 0, -1)))
        said = lambda *days: (r := facts.in_a_row([day(*d) for d in days])) and (r[0].tm_mday, r[1].tm_mday, r[2])
        self.assertIsNone(said((1, 1), (1, 3)))
        self.assertEqual(said((3, 1), (2, 28), (2, 27), (5, 5), (5, 6)), (27, 1, 3))
        self.assertEqual(said((3, 8), (3, 9), (3, 10), (3, 11)), (8, 11, 4), "over the night with an hour less")

    def test_what_is_there_from_before(self):
        """new finds, old loves and one that was away: from the menu's totals, the log and the mobile device"""
        self.list(
            "snes",
            game("Old.sfc", "Old", 5, 9000, "20300801T120000", genre="Action, Indie"),
            game("New.sfc", "New", genre="Puzzle"),
            game("Both.sfc", "Both"),
        )
        self.put(
            playlog.BEFORE,
            json.dumps({"snes/Old": {"name": "Old", "said": [[5, 9000, "20300801T120000", "20310101T120000"]]}}),
        )
        self.log(
            self.play("snes/Both.sfc", "2030-12-01T12:00:00", 40),
            self.play("snes/Old.sfc", "2031-03-01T12:00:00", 40),
            self.play("snes/New.sfc", "2031-03-02T12:00:00", 40, pads=2),
            self.play("snes/New.sfc", "2031-03-03T12:00:00", 40, pads=2),
            self.play("snes/Both.sfc", "2031-03-04T12:00:00", 40),
        )
        self.put(
            playlog.DEVICES + "/d.json",
            json.dumps({"plays": [self.play("steam/Away.steam", "2031-06-01T12:00:00", 90, pads=0)]}),
        )
        y = self.year(whole=False)
        self.assertEqual(y.new, {"snes/New"})
        self.assertEqual((y.only, y.old), ({"snes/New"}, {"snes/Old", "snes/Both"}), "of the device's nobody knows")
        self.assertEqual((y.comeback[0], y.comeback[1]), ("snes/Old", 212))
        self.assertEqual(y.streak[2], 4)
        self.assertEqual(y.away, (5400, 1, 0))
        self.assertEqual((y.company.rounds, y.company.known, y.company.key), (2, 0, "snes/New"))
        self.assertEqual([round(m / 60) for m in y.months], [0, 0, 160, 0, 0, 90, *[0] * 6])
        self.assertEqual({f: n for f, _, n in y.families}, {"puzzle": 1, "action": 1})
        whole = self.year(whole=True)
        self.assertEqual((whole.only, whole.old, whole.months), (frozenset(), frozenset(), ()))

    def test_a_clock_that_was_wrong_makes_no_long_way_back(self):
        """a play of 2001 is one of a box that did not know the time"""
        self.list("snes", game("A.sfc", "A", 1, 2400, "20010101T000500"), game("B.sfc", "B"))
        self.put(playlog.BEFORE, json.dumps({"snes/A": {"said": [[1, 2400, "20010101T000500", "20310101T120000"]]}}))
        self.log(
            self.play("snes/B.sfc", "2001-01-01T00:10:00", 40),
            *(self.play("snes/%s.sfc" % g, "2031-03-0%dT12:00:00" % d, 40) for g in "AB" for d in (1, 2)),
        )
        y = self.year(whole=False)
        self.assertEqual((y.comeback, y.old), (None, frozenset()))
        self.list("snes", game("A.sfc", "A"))
        self.put(playlog.BEFORE, "{}")
        self.log(*(self.play("snes/A.sfc", "%sT12:00:00" % d, 40) for d in ("2031-01-05", "2001-01-01", "2031-08-05")))
        y = self.year(whole=False)
        self.assertEqual((y.comeback, y.new, y.more), (None, frozenset(), 2400), "it was in between, nobody knows when")
        self.assertIsNone(self.year(whole=True).comeback)

    def test_plays_that_nobody_saw(self):
        """the log was off for a while, and the menu counted on: then nobody knows how long a game was away. A start
        that was over at once does no harm"""
        b = game("B.sfc", "B", 1, 2400, "20300601T120000")
        self.put(playlog.BEFORE, json.dumps({"snes/B": {"said": [[1, 2400, "20300601T120000", "20300602T120000"]]}}))
        self.log(*(self.play("snes/A.sfc", "2031-%sT12:00:00" % d, 40) for d in ("02-01", "07-02")))
        for times, seconds, away in ((62, 200000, None), (3, 4860, 150)):
            self.list("snes", game("A.sfc", "A", times, seconds, "20310702T124000"), b)
            y = self.year(whole=False)
            self.assertEqual(y.comeback and y.comeback[1], away)

    def test_how_much_longer_it_can_have_been(self):
        """by the dates alone: from the year's first morning, or an older copy of the list, to the last play"""
        h, s = 3600, "2031"
        for what, said, year, want in (
            ("all is known", [(1, 3 * h, s + "0401T160000", "9")], 2031, 0),
            ("ten hours of the year had gone by", [(99, 300 * h, s + "0101T160000", "9")], 2031, 10 * h),
            ("no more than the menu has counted", [(99, 300 * h, s + "0901T160000", "9")], 2031, 300 * h),
            (
                "a copy shows how little it was",
                [(98, 300 * h, "20300901T160000", "20310101T120000"), (99, 302 * h, s + "0901T160000", "9")],
                2031,
                0,
            ),
            (
                "two of them, in two years",
                [(97, 300 * h, "20300901T160000", "20301101T120000"), (99, 302 * h, s + "0901T160000", "9")],
                2031,
                2 * h,
            ),
            ("the last was a day after it", [(99, 300 * h, "20320102T160000", "9")], 2031, 300 * h),
            ("one play, a day after it", [(1, 3 * h, "20320102T160000", "9")], 2031, 0),
            ("the last was a year before it", [(99, 300 * h, "20300102T160000", "9")], 2031, 0),
            ("left on", [(3, 300 * h, s + "0901T160000", "9")], 2031, 18 * h),
            ("all years, left on", [(3, 300 * h, s + "0901T160000", "9")], None, 18 * h),
            ("tests, all of them", [(9, 800, s + "0901T160000", "9")], 2031, 0),
            ("all years", [(99, 300 * h, s + "0901T160000", "9")], None, 0),
        ):
            with self.subTest(what):
                self.assertEqual(facts.most_in(said, year), want)

    def test_a_game_of_after_new_year(self):
        """the add-on came in January, and the menu knows only the last play: it can have been the game of last year"""
        self.list(
            "snes",
            *(game("R%d.sfc" % i, "R%d" % i, 1, 7200, "20310%d01T120000" % i, genre="Racing") for i in range(1, 6)),
            game("Q.sfc", "Q", 80, 360000, "20320102T200000", genre="Role-playing"),
        )
        y = self.year(whole=False)
        self.assertEqual((len(y.games), y.missing, y.more, y.open), (5, 1, 360000, True))
        self.assertNotEqual(y.kind.name, "The Racer")
        self.list(
            "snes",
            *(game("R%d.sfc" % i, "R%d" % i, 1, 7200, "20310%d01T120000" % i) for i in range(1, 6)),
            game("Q.sfc", "Q", 80, 360000, "20320102T200000", hidden="true"),
        )
        y = self.year(whole=False)
        self.assertEqual((y.missing, y.more), (0, 0), "a hidden one is not spoken of")

    def test_a_game_that_only_the_menu_has_seen(self):
        self.list(
            "snes", game("A.sfc", "A", 1, 2400, "20310301T124000"), game("B.sfc", "B", 5, 20000, "20310601T124000")
        )
        self.put(playlog.BEFORE, "{}")
        self.log(self.play("snes/A.sfc", "2031-03-01T12:00:00", 40))
        y = self.year(whole=False)
        self.assertEqual((len(y.games), y.missing, y.more), (1, 1, 20000))
        self.assertEqual(self.year(2030, whole=False).missing, 0, "the log began after it")
        # one play that was not seen, beside two hundred old ones
        self.list("snes", game("A.sfc", "A", 202, 400000 + 2400 + 10800, "20310301T124000"))
        self.put(
            playlog.BEFORE, json.dumps({"snes/A": {"said": [[200, 400000, "20300301T124000", "20310101T124000"]]}})
        )
        self.assertEqual(self.year(whole=False).more, 10800)

    def test_an_evening_that_nobody_could_see_is_not_shorter(self):
        self.list("snes", game("A.sfc", "A"))
        hour, blind = (
            self.play("snes/A.sfc", "2031-03-01T12:00:00", 60),
            self.play("snes/A.sfc", "2031-03-05T12:00:00", 300),
        )
        self.log(hour, blind)
        self.assertEqual(self.year(whole=False).day[2], 18000)
        self.log(hour, {**blind, "minutes": None})
        self.assertIsNone(self.year(whole=False).day)

    def test_the_log_was_off_for_a_while(self):
        """what the menu has counted since then can be of any day and more than all the rest"""
        self.list(
            "snes",
            game("A.sfc", "A", 12, 30000, "20310702T124000", genre="Racing"),
            game("B.sfc", "B", 12, 30000, "20310702T124000", genre="Racing"),
            game("C.sfc", "C", 90, 360000, "20311002T124000", genre="Role-playing"),
        )
        self.put(playlog.BEFORE, "{}")
        self.log(
            *(
                self.play("snes/%s.sfc" % g, "2031-%02d-0%dT12:00:00" % (m, d), 40)
                for g, d in ("A1", "B2")
                for m in range(1, 13)
                for d in [int(d)]
            ),
            self.play("snes/C.sfc", "2031-05-05T12:00:00", 40),
        )
        y = self.year(whole=False)
        self.assertEqual(
            [(g.name, g.open, g.more) for g in y.games], [("A", False, 0), ("B", False, 0), ("C", True, 357600)]
        )
        self.assertTrue(y.open)
        self.assertEqual((y.months, y.consoles), ((), (("snes", 60000, 3),)))
        self.assertNotIn("your time", y.kind.line)

    def test_the_menu_counts_a_little_more_than_the_log(self):
        """a game needs a while to come and go, and a start that was over at once stands in no log"""
        days = ["2031-%02d-%02dT12:00:00" % (m, d) for m in (1, 7) for d in range(1, 17)]
        self.list("snes", game("A.sfc", "A", 34, 32 * 2415 + 15, "20310716T124000"))
        self.log(*(self.play("snes/A.sfc", d, 40) for d in days))
        y = self.year(whole=False)
        self.assertEqual((y.open, y.comeback[1]), (False, 165))

    def test_a_play_that_nobody_could_see_is_not_endless(self):
        """a game that takes the controllers to itself: it was no longer than it was on"""
        self.list("snes", game("A.sfc", "A"))
        lines = [self.play("snes/A.sfc", "2031-%02d-01T12:00:00" % m, 60 * h) for m, h in ((3, 9), (6, 6), (9, 5))]
        blind = self.play("snes/A.sfc", "2031-10-01T12:00:00", 10)
        self.log(*lines, {**blind, "minutes": None})
        y = self.year(whole=False)
        self.assertEqual((y.more, bool(y.months)), (600, True))

    def test_a_find_only_when_the_log_was_there_before(self):
        """a game that the menu had counted before the log's first line of this year may be an old one"""
        self.list("snes", game("A.sfc", "A", 60, 200000, "20310702T124000"), game("B.sfc", "B"))
        first = self.play("snes/B.sfc", "2030-02-01T12:00:00", 40)
        rest = [self.play("snes/A.sfc", "2031-07-02T12:00:00", 40)]
        self.log(first, *rest)
        self.assertEqual(self.year(whole=False).new, frozenset())
        self.list("snes", game("A.sfc", "A", 1, 2400, "20310702T124000"), game("B.sfc", "B"))
        self.assertEqual(self.year(whole=False).new, {"snes/A"})

    def test_a_device_that_says_only_how_long(self):
        """nothing of when: no way back, no new find, and nobody knows how often it was started"""
        self.list("snes", game("A.sfc", "A"))
        self.log(*(self.play("snes/A.sfc", "2031-%sT12:00:00" % d, 40) for d in ("02-01", "07-02")))
        for year, old in ((2030, {"snes/A"}), (2031, set())):
            total = {"game": "snes/A.sfc", "name": "A", "minutes": 600, "year": year}
            self.put(playlog.DEVICES + "/d.json", json.dumps({"totals": [total]}))
            y = self.year(whole=False)
            self.assertEqual((y.comeback, y.new, y.old), (None, frozenset(), old))
            self.assertEqual((y.games[0].times, y.games[0].open, y.open), (2, year == 2031, False), "at least twice")
        total = {"game": "snes/A.sfc", "name": "A", "minutes": 1, "year": 2030}
        self.put(playlog.DEVICES + "/d.json", json.dumps({"totals": [total]}))
        y = self.year(whole=False)
        self.assertEqual((y.old, y.new), (frozenset(), {"snes/A"}), "a minute is no play")
        self.put(playlog.DEVICES + "/d.json", json.dumps({"totals": [{**total, "minutes": 600, "year": 2031}]}))
        os.remove(self.d + playlog.PLAYS)
        self.assertEqual([(g.seconds, g.times) for g in self.year(whole=False).games], [(36000, 0)])

    def test_a_game_of_the_next_year_too_is_still_a_find(self):
        self.list("snes", *(game("G%d.sfc" % i, "G%d" % i) for i in range(6)))
        self.log(
            *(self.play("snes/G%d.sfc" % i, "2031-03-01T%02d:00:00" % (10 + i), 40) for i in range(6)),
            *(self.play("snes/G%d.sfc" % i, "2032-01-02T%02d:00:00" % (10 + i), 40) for i in range(3)),
        )
        y = self.year(whole=False)
        self.assertEqual((len(y.new), len(y.only), len(y.old)), (6, 3, 0))
        # and one that was played first before the log began
        self.list("snes", game("G0.sfc", "G0", 1, 2400, "20310201T120000"))
        self.put(playlog.BEFORE, json.dumps({"snes/G0": {"said": [[1, 2400, "20310201T120000", "20310301T100000"]]}}))
        self.assertIn("snes/G0", self.year(whole=False).new)

    def test_a_start_that_was_no_play_is_no_old_love(self):
        self.list("snes", game("A.sfc", "A", 1, 12, "20300801T120000"))
        self.put(playlog.BEFORE, json.dumps({"snes/A": {"said": [[1, 12, "20300801T120000", "20310101T120000"]]}}))
        self.log(self.play("snes/A.sfc", "2031-03-01T12:00:00", 40))
        y = self.year(whole=False)
        self.assertEqual((y.old, y.new, y.comeback), (frozenset(), {"snes/A"}, None))
        self.put(playlog.BEFORE, json.dumps({"snes/A": {"said": [[2, 550, "20300801T120000", "20310101T120000"]]}}))
        y = self.year(whole=False)
        self.assertEqual((y.old, y.new), (frozenset(), frozenset()), "nine minutes and a start that was over at once")
        never = [0, 0, "", "20301101T120000"], [1, 2400, "20310201T120000", "20310215T120000"]
        self.put(playlog.BEFORE, json.dumps({"snes/A": {"said": never}}))
        self.assertEqual(self.year(whole=False).new, {"snes/A"}, "an old copy of the list knows it, unplayed")

    def test_a_game_left_on_is_no_day_of_the_row(self):
        self.list("snes", game("A.sfc", "A"))
        lines = [self.play("snes/A.sfc", "2031-03-0%dT12:00:00" % d, 40) for d in range(1, 6)]
        lines[4]["minutes"] = None
        self.log(*lines)
        self.assertEqual(self.year(whole=False).streak[2], 4)

    def made_up(self, *games, **more):
        """a year of these games: (name, minutes, family, how many minutes more it can be, console)"""
        some = []
        for i, (minutes, family, open_, *console) in enumerate(games):
            key = "%s/%d" % ((*console, "snes")[0], i)
            some.append(facts.Game(key, "G%d" % i, 60 * minutes, 1, bool(open_), family=family, more=60 * open_))
        by = {}
        for g in some:
            if g.family:
                a, b = by.get(g.family, (0, 0))
                by[g.family] = a + g.seconds, b + 1
        return facts.Year(
            2031,
            games=tuple(sorted(some, key=lambda g: -g.seconds)),
            seconds=sum(g.seconds for g in some),
            more=sum(g.more for g in some),
            families=tuple(sorted(((f, s, n) for f, (s, n) in by.items()), key=lambda f: -f[1])),
            **more,
        )

    def test_what_is_said_of_most_is_true_with_the_unknown_too(self):
        kind = lambda *games, **k: facts.kind_of(self.made_up(*games, **k))[:2]
        racing = (60, "racing", 0), (60, "racing", 0)
        self.assertEqual(kind(*racing, (10, "role", 0)), ("The Racer", "92% of your time on the road"))
        self.assertEqual(kind(*racing, (10, "role", 60)), ("The Racer", "Most of your time on the road"))
        self.assertEqual(kind(*racing, (10, "role", 120))[1], "G0 and friends", "the most played one that is known")
        self.assertEqual(kind((60, "racing", 900), racing[0], (10, "role", 0))[0], "The Racer", "its own makes it more")
        self.assertEqual(kind((150, "racing", 0), (1, "", 0), (0, "", 90))[0], "One True Love")
        self.assertNotEqual(kind((150, "racing", 0), (1, "", 0), (0, "", 110))[0], "One True Love")
        self.assertEqual(kind(*[(20, "", 9)] * 8)[0], "The Taster")
        self.assertNotEqual(kind(*[(20, "", 11)] * 8)[0], "The Taster")
        # a game of a console for the hand that was played on the device counts once
        three = (180, "", 0, "gba"), (180, "", 0), (180, "", 0)
        self.assertEqual(kind(*three, away=(10800, 1, 0))[0], "Pocket Player")
        self.assertNotEqual(kind(*three, away=(10800, 1, 10800))[0], "Pocket Player")
        self.assertEqual(
            [facts.part_of(*a) for a in ((9, 10, 0), (900, 1000, 1), (900, 1000, 99))], ["90%", "90%", None]
        )

    def test_places_only_as_far_as_they_are_sure(self):
        said = lambda *rows, unknown=(0, 0): (lambda at, them: (at, "".join(r[0] for r in them)))(
            *facts.ranked(rows, unknown)
        )
        self.assertEqual(said(("a", 9, 1, 0), ("b", 5, 2, 0), ("c", 1, 9, 0)), (1, "abc"))
        self.assertEqual(said(("a", 9, 1, 0), ("b", 5, 2, 0), ("c", 1, 9, 5)), (1, "a"))
        self.assertEqual(
            said(("a", 9, 1, 0), ("b", 5, 2, 0), ("c", 1, 3, 9)), (0, ""), "the most games, the least time"
        )
        self.assertEqual(said(("a", 9, 5, 0), ("b", 5, 2, 9), ("c", 1, 3, 9)), (2, "a"))
        self.assertEqual(said(("a", 9, 5, 0), ("b", 5, 2, 0), unknown=(3, 1)), (1, "ab"))
        self.assertEqual(said(("a", 9, 5, 0), ("b", 5, 2, 0), unknown=(4, 9)), (0, ""))
        self.assertEqual(said(("a", 0, 5, 0)), (2, "a"))
        self.assertEqual(said(), (0, ""))

    def test_how_many_played_along_of_how_many(self):
        """who sat at a mobile device nobody knows"""
        self.list("snes", game("A.sfc", "A"))
        self.log(*(self.play("snes/A.sfc", "2031-03-%02dT12:00:00" % d, 40, pads=1 + (d < 4)) for d in range(1, 11)))
        self.assertEqual(self.year(whole=False).company[:2], (3, 10))
        was = {"said": [[5, 12000, "20310201T120000", "20310301T100000"]]}
        self.put(playlog.BEFORE, json.dumps({"snes/A": was}))
        self.assertEqual(self.year(whole=False).company[:2], (3, 0), "five that were before the log")
        os.remove(self.d + playlog.BEFORE)
        away = self.play("steam/B.steam", "2031-06-01T12:00:00", 90, pads=0)
        self.put(playlog.DEVICES + "/d.json", json.dumps({"plays": [away]}))
        self.assertEqual(self.year(whole=False).company[:2], (3, 0))

    def test_a_month_is_only_first_when_it_is_for_sure(self):
        self.list("snes", game("A.sfc", "A"))
        self.log(*(self.play("snes/A.sfc", "2031-%02d-01T12:00:00" % m, 60 * h) for m, h in ((3, 9), (6, 6), (9, 5))))
        self.assertTrue(self.year(whole=False).months)
        for hours, known in (2, True), (4, False):  # 4: all of it could have been in June
            total = {"game": "gba/C.gba", "name": "C", "minutes": 60 * hours, "year": 2031}
            self.put(playlog.DEVICES + "/d.json", json.dumps({"totals": [total]}))
            self.assertEqual(bool(self.year(whole=False).months), known)

    def test_months_only_when_they_are_known(self):
        self.list("snes", *(game("G%d.sfc" % i, "G%d" % i, 4, 40000, "2031%02d01T120000" % (i + 1)) for i in range(5)))
        self.put(
            playlog.BEFORE,
            json.dumps(
                {
                    "snes/G%d" % i: {
                        "said": [
                            [1, 100, "20310101T120000", "20310101T130000"],
                            [4, 40000, "2031%02d01T120000" % (i + 1), "20310801T120000"],
                        ]
                    }
                    for i in range(5)
                }
            ),
        )
        self.assertEqual(self.year(whole=False).months, ())

    def test_five_frets_without_a_genre(self):
        self.list("ports", game("Hero.sh", "Clone Hero"), game("B.sh", "B"))
        self.log(
            self.play("ports/Hero.sh", "2031-03-01T12:00:00", 40), self.play("ports/B.sh", "2031-03-01T14:00:00", 40)
        )
        self.assertEqual([g.family for g in self.year(whole=False).games], ["", "music"])

    def test_a_file_in_extras(self):
        """what it says is in the year; one that is broken is left out, and nothing else with it"""
        self.put(
            "/x/good.py",
            "NAME = 'good'\ndef begin(year): return year + 1\ndef facts(y, begun): return begun\ndef words(y): return 'good %d' % y.extras[NAME]\ndef kind(y): return 'Good One', 'It says so'\n",
        )
        self.put("/x/bad.py", "NAME = 'bad'\ndef begin(year): raise ValueError\ndef facts(y, begun): return {}['x']\n")
        self.put("/x/worse.py", "this is no Python")
        self.put("/x/quiet.py", "NAME = 'quiet'\ndef facts(y, begun): return None\n")
        self.list("snes", game("A.sfc", "A", 1, 4000, "20310401T162210"))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.swap(facts, "_extras", facts.load(self.d + "/x"))
            begun = facts.begin(2031)
            y = self.year(whole=False, begun=begun)
        self.assertEqual(
            (sorted(facts.extras()), begun["good"], y.extras), (["bad", "good", "quiet"], 2032, {"good": 2032})
        )
        self.assertEqual(
            (y.kind.name, facts.ask("good", "words", y), facts.ask("good", "tile", y)), ("Good One", "good 2032", None)
        )
        self.assertIn("worse.py", err.getvalue())
        self.assertIn("bad", err.getvalue())

    def test_a_large_box(self):
        """2,000 games in 40 lists: fast enough to do it when the show is opened"""
        r = random.Random(1)
        for c in range(40):
            self.list(
                "c%d" % c,
                *(
                    game(
                        "G%d.bin" % i,
                        "Game %d" % i,
                        1,
                        r.randrange(400, 9000),
                        "2031%02d%02dT%02d3000" % (r.randrange(1, 13), r.randrange(1, 28), r.randrange(24)),
                        desc="Words. " * 90,
                    )
                    if i % 5 == 0
                    else game("G%d.bin" % i, "Game %d" % i, desc="Words. " * 90)
                    for i in range(250)
                ),
            )
        begin = time.perf_counter()
        y = self.year()
        self.assertGreater(len(y.games), 1980, "all but those of the first night")
        self.assertLess(time.perf_counter() - begin, 6)


class Favourite(Box):
    """what is said of one game, whichever it is"""

    def said(self, y=None, told=()):
        y = y or self.year(whole=False)
        return {r.small: r.big for r in favourite.rows(y, y.games[0], told)}

    def test_a_game_with_habits(self):
        """on Fridays, about nine in the evening, now and then with a friend"""
        self.list(
            "snes",
            game("A.sfc", "A", developer="Nintendo Co., Ltd.", releasedate="19951020T000000", genre="Racing"),
            game("B.sfc", "B", genre="Racing"),
        )
        days = ["2031-03-07", "2031-03-14", "2031-03-21", "2031-04-04", "2031-04-06", "2031-05-09", "2031-05-20"]
        lines = [
            self.play("snes/A.sfc", d + "T20:5%d:00" % i, 60 + 30 * (i == 3), pads=1 + (i < 3))
            for i, d in enumerate(days)
        ]
        self.log(*lines, self.play("snes/B.sfc", "2031-06-01T12:00:00", 60))
        said = self.said()
        for small, big in (
            ("5 of 7 days", "FRIDAYS"),
            ("the usual time", favourite.hour(21)),
            ("Mar 7 to May 20", "7 DAYS"),
            ("the longest sitting", "1 h 30 min"),
            ("each time, on average", "1 h 4 min"),
            ("with a friend", "3 TIMES"),
            ("of all your time", "88%"),
            ("ahead of B", "6 h 30 min"),
            ("as long as B", "7.5 TIMES"),
            ("one of 2 this year", "RACING"),
            ("old, from 1995", "36 YEARS"),
            ("made it", "NINTENDO"),
        ):
            self.assertEqual(said.get(small), big, said)
        self.assertNotIn("the longest sitting", self.said(told=("sitting", "together")))
        y = self.year(whole=False)
        rows = favourite.choose(favourite.rows(y, y.games[0]))
        self.assertEqual([r.sort for r in rows], ["dates", "when", "long", "who"])
        # five starts on one Saturday are one Saturday, and one with a break in it was longer all in all
        starts = ["2031-03-08T%02d:00:00" % h for h in (10, 12, 14, 16, 18)] + [
            "2031-04-0%dT20:00:00" % d for d in (1, 2)
        ]
        lines = [self.play("snes/A.sfc", d, 60) for d in starts]
        lines[0].update(end="2031-03-08T11:40:00", minutes=80)
        self.log(*lines, self.play("snes/B.sfc", "2031-06-01T12:00:00", 60))
        said = self.said()
        self.assertFalse({"5 of 7 days", "5 of 7 times", "the usual time", "the longest sitting"} & set(said), said)
        self.assertEqual((said["in one go"], said["Mar 8 to Apr 2"]), ("1 h", "3 DAYS"))

    def test_a_game_of_before_the_log(self):
        """the menu's totals only: nothing is said of days and hours, and there is still enough for a page"""
        self.list(
            "snes",
            game("A.sfc", "The Long Name of a Game: Its Second Half", 1, 9000, "20310401T162210", genre="Puzzle"),
            game("B.sfc", "The Long Name of a Game: Its First Half", 1, 4000, "20310402T162210", genre="Puzzle"),
            game("C.sfc", "C", 30, 40000, "20310402T162210", genre="Racing"),
        )
        said = self.said()
        self.assertEqual(
            said,
            {
                "the only time in 2031": "APRIL 1",
                "as long as Its First Half": "TWICE",
                "one of 2 this year": "PUZZLES",
                "one of 3 games on it": "SNES",
            },
        )
        for g in self.year(whole=False).games[2:]:
            self.assertEqual(favourite.rows(self.year(whole=False), g)[0][2:4], ("APRIL 2", "the last time in 2031"))

    def test_a_game_that_was_left_on(self):
        """nobody knows for how long it was played on the last day, but that it was on"""
        self.list("snes", game("A.sfc", "A"))
        lines = [self.play("snes/A.sfc", "2031-0%d-08T12:00:00" % m, 60) for m in (3, 6)]
        self.log(*lines)
        self.assertEqual(self.said().get("the last time in 2031"), "JUNE 8")
        self.log(lines[0], {**lines[1], "minutes": None})
        said = self.said()
        self.assertEqual((said.get("the last day it was on"), said.get("the last time in 2031")), ("JUNE 8", None))

    def test_every_time_with_friends(self):
        self.list("snes", game("A.sfc", "A"))
        self.log(*(self.play("snes/A.sfc", "2031-03-%02dT12:00:00" % d, 40, pads=3) for d in (1, 2, 3)))
        said = self.said()
        self.assertEqual((said["with friends"], said["in a row"]), ("EVERY TIME", "3 DAYS"))

    def test_a_game_of_which_little_is_known(self):
        """one game, never scraped: the first game has its page all the same"""
        self.list("snes", game("A.sfc", "A", 35, 200000, "20310401T162210"))
        for whole in (False, True):
            y = self.year(whole=whole)
            self.assertGreaterEqual(
                len(favourite.choose(favourite.rows(y, y.games[0]))), 2 if y.games[0].seconds else 0
            )
        y = self.year(whole=True)
        self.assertEqual(
            {r.small for r in favourite.rows(y, y.games[0])}, {"each time, on average", "where you played it"}
        )

    def test_the_same_game_twice(self):
        """two discs, or one game on two consoles: it is not compared with itself, and has one page"""
        g = lambda key, name, h: facts.Game(key, name, h * 3600, 1, box="PlayStation")
        some = g("psx/1", "Final Fantasy VII", 30), g("psx/2", "Final Fantasy VII", 14), g("snes/3", "Chrono", 9)
        y = facts.Year(2031, games=some, seconds=53 * 3600)
        said = {r.small: r.big for r in favourite.rows(y, some[0])}
        self.assertEqual((said.get("as long as Final Fantasy VII"), said["as long as Chrono"]), (None, "3 TIMES"))
        self.assertEqual([g.key for g in favourite.games(y)], ["psx/1", "snes/3"])

    def test_which_games(self):
        """the first one, and the next when it is not far behind; never one that was hardly played"""
        of = lambda *hours: facts.Year(
            2031,
            games=tuple(facts.Game("a/%d" % i, "G%d" % i, int(h * 3600)) for i, h in enumerate(hours)),
            seconds=int(3600 * sum(hours)),
        )
        n = lambda *hours: len(favourite.games(of(*hours)))
        self.assertEqual([n(30, 20, 19), n(30, 2, 1), n(3, 0.9, 0.9), n(0.1), n(0.2), n()], [2, 1, 1, 0, 1, 0])


class Truth(Box):
    """years of which all is known: then a part of it is forgotten, as on a real box, and what the show says of the rest
    has to be true of the whole"""

    KINDS = "Racing", "Role-playing", "Puzzle", ""

    def live(self, r):
        """[(game, start, seconds played, controllers, was it seen?)] from 2030 to the first days of 2032"""
        begin, end = (time.mktime((*d, 12, 0, 0, 0, 0, -1)) for d in ((2030, 6, 1), (2032, 1, 20)))
        games = ["snes/G%d" % i if i % 3 else "gba/G%d" % i for i in range(r.randrange(1, 9))]
        love = [r.random() ** 3 for _ in games]
        some, at = [], begin
        while at < end:
            at += r.expovariate(1 / r.choice((0.3, 2, 9, 60))) * 86400 + 60
            long = r.choice((5, 600, 1800, 5400, 14400)) * r.uniform(0.6, 1.4)
            if at + long < end:
                some.append((r.choices(games, love)[0], int(at), int(long), r.choice((1, 1, 2)), r.random() < 0.95))
            at += long + 120
        return games, some

    def forget(self, r, games, some):
        """what the box has of it: the menu's lists, a copy of them, and a log that began one day and was off for a
        while"""
        text = lambda at, form="%Y%m%dT%H%M%S": time.strftime(form, time.localtime(at))
        last = some[-1][1] if some else 0
        began = r.uniform(some[0][1], last) if some and r.random() < 0.8 else None
        off = sorted(r.uniform(some[0][1], last) for _ in "ab") if some and r.random() < 0.3 else (0, 0)
        # a dinner in the middle of a game. Only the log knows of it, so there is none while it is off
        breaks = {}
        for x, after in zip(some, some[1:]):
            here = x[4] and x[2] >= 1800 and x[1] >= (began or 9e9) and not off[0] < x[1] < off[1]
            if here and after[1] > x[1] + x[2] + 1500 and r.random() < 0.2:
                breaks[x] = 1200
        said = lambda until: {
            g: [len(mine), sum(x[2] + 8 + breaks.get(x, 0) for x in mine), text(mine[-1][1] + mine[-1][2] + 4)]
            for g in games
            if (mine := [x for x in some if x[0] == g and x[1] < until])
        }
        now = said(9e9)
        for console in ("snes", "gba"):
            self.list(
                console,
                *(
                    game(g.split("/")[1] + ".bin", g.split("/")[1], *now.get(g, ()), genre=self.KINDS[i % 4])
                    for i, g in enumerate(games)
                    if g.startswith(console + "/")
                ),
            )
        lines, first = [], None
        for x in some:
            g, at, long, many, seen = x
            if began is None or at < began or off[0] < at < off[1] or long < playlog.LEAST:
                continue
            first = first or at
            form = {"start": text(at, playlog.FORM), "end": text(at + long + breaks.get(x, 0), playlog.FORM)}
            lines.append(
                {
                    "game": g + ".bin",
                    "name": "",
                    **form,
                    "minutes": round(long / 60) if seen else None,
                    "pads": many if seen else 0,
                }
            )
        self.log(*lines)
        before = {g: {"said": [[*s, text(first)]]} for g, s in said(first).items()} if first else {}
        if first and r.random() < 0.4:
            older = r.uniform(some[0][1], first)
            for g, s in said(older).items():
                before[g]["said"].insert(0, [*s, text(older)])
        self.put(playlog.BEFORE, json.dumps(before)) if first else None

    def check(self, r, games, some, y):
        year = [x for x in some if facts.its_year(time.localtime(x[1])) == 2031]
        # what the log leaves out as no play, and what the menu counts beside it: seconds for each start
        slack = 400 + 40 * len(some)
        # one that the log does not have is not told from what the games need to come and go, when it is as short as this
        hides = facts.BRIEF + 15 * len(some) + playlog.LEAST * (1 + sum(x[2] < playlog.LEAST for x in some))
        true = {g: sum(x[2] for x in year if x[0] == g) for g in games}
        near = lambda a, b: a <= b + slack
        for g in y.games:
            self.assertTrue(near(g.seconds, true[g.key]) and near(true[g.key], g.seconds + g.more), (g, true[g.key]))
        self.assertTrue(near(sum(true.values()), y.seconds + y.more), (y.seconds, y.more, true))
        played = lambda g, when: any(
            x[0] == g and x[2] >= facts.SHORT and when(facts.its_year(time.localtime(x[1]))) for x in some
        )
        shown = {g.key for g in y.games}
        # starts that were under 5 minutes on average are no plays
        real = {g for g in games if (its := [x[2] for x in some if x[0] == g]) and sum(its) >= facts.SHORT * len(its)}
        self.assertLessEqual(len([g for g in real if true[g] > slack and g not in shown]), y.missing)
        for g in y.new:
            self.assertFalse(played(g, lambda n: n < 2031), g)
        for g in y.old:
            self.assertTrue(any(x[0] == g and facts.its_year(time.localtime(x[1])) < 2031 for x in some), g)
        if y.comeback:
            key, days, back = y.comeback
            back = time.mktime(back)
            away = back - (days - 1) * 86400, back - 5
            between = [x for x in some if x[0] == key and away[0] < x[1] < away[1] and x[2] >= hides]
            self.assertEqual(between, [], "it was not away for so long")
        if y.streak:
            # a night that went on until 7 was one of the next day too
            days = {
                facts.evening(facts.Play("", 0, time.localtime(at), None))[:3]
                for x in some
                for at in (x[1], x[1] + x[2])
            }
            at = time.mktime((*y.streak[0][:3], 12, 0, 0, 0, 0, -1))
            for i in range(y.streak[2]):
                self.assertIn(time.localtime(at + i * 86400)[:3], days)
        if y.months:
            months = [0] * 12
            for x in year:
                months[facts.evening(facts.Play("", 0, time.localtime(x[1]), None)).tm_mon - 1] += x[2]
            self.assertTrue(near(max(months), months[y.months.index(max(y.months))]), (months, y.months))
        total = sum(true.values())
        most = lambda rows, name: near(max(rows.values()), rows[name])
        by = lambda key: {
            k: sum(true[g] for i, g in enumerate(games) if key(i, g) == k)
            for k in {key(i, g) for i, g in enumerate(games)}
        }
        number = lambda key: {
            k: sum(true[g] > 0 for i, g in enumerate(games) if key(i, g) == k)
            for k in {key(i, g) for i, g in enumerate(games)}
        }
        kinds = lambda i, g: genres.family(self.KINDS[i % 4])
        consoles = lambda i, g: g.split("/")[0]
        if y.consoles:
            self.assertTrue(
                most(by(consoles), y.consoles[0][0]) or most(number(consoles), y.consoles[0][0]), y.consoles
            )
        if PyQt5 and LINUX:
            import more

            at, them = more.Taste.lead(y)
            if them:
                self.assertTrue(most(by(kinds) if at == 1 else number(kinds), them[0][0]), (at, them, by(kinds)))
        if y.company and y.company.known:
            # before the log, starts that were short on average are no plays
            began = time.mktime(facts.when(playlog.began()))
            self.assertLessEqual(len([x for x in year if x[2] >= hides and x[1] >= began]), y.company.known)
            self.assertGreaterEqual(len([x for x in year if x[2] >= facts.BRIEF - 30]), y.company.known)
        for g in favourite.games(y):
            for row in favourite.rows(y, g):
                with self.subTest(row=row, game=g.name):
                    self.check_row(row, g, [x for x in year if x[0] == g.key], true, hides, slack, len(some))
        # what the hours and days say comes first; here it is about the time
        kind = facts.kind_of(y._replace(longest=None, plays=(), streak=None))
        name, line = kind[:2] if kind else ("", "")
        if name == "One True Love":
            self.assertTrue(near(0.6 * total, true[y.games[0].key]))
        for key, (its, _) in facts.BY_FAMILY.items():
            if name == its and line.endswith(" and friends"):
                g = y.games[0]
                self.assertEqual((key, line), (g.family, g.name + " and friends"))
                self.assertGreater(true[g.key], 0)
            elif name == its:
                mine = by(kinds)[key]
                self.assertTrue(near(0.5 * total, mine), line)
                if said := re.match(r"(\d+)%", line):
                    self.assertAlmostEqual(int(said[1]), 100 * mine / total, delta=1 + 100 * slack / total)
        if name == "Pocket Player":
            self.assertTrue(near(0.6 * total, by(consoles)["gba"]))
        return name

    def check_row(self, row, g, mine, true, hides, slack, n):
        """one thing on the page about one game. mine: all plays of it in this year, as they were"""
        evening = lambda x: facts.evening(facts.Play("", 0, time.localtime(x[1]), None))
        real = [x for x in mine if x[2] >= hides]
        some = [x for x in mine if x[2] >= facts.BRIEF - 30]
        numbers = [int(x) for x in re.findall(r"\d+", row.small)]
        if re.match(r"\w+ \d+ to \w+ \d+$", row.small):
            first, last = (time.strptime(d + " 2031", "%b %d %Y").tm_yday for d in row.small.split(" to "))
            days = {evening(x).tm_yday + 366 * (evening(x).tm_year > 2031) for x in some}
            self.assertTrue({first, last} <= days | {d - 366 for d in days}, days)
            self.assertLessEqual(int(row.big.split()[0]), len(days))
            self.assertFalse([x for x in real if not first <= evening(x).tm_yday <= last], "and on other days")
        elif " time in " in row.small or row.small in ("and on no other day", "the last day it was on"):
            said = time.strptime(row.big + " 2031", "%B %d %Y").tm_yday
            self.assertFalse([x for x in real if evening(x).tm_yday > said], "it was played after it")
        elif row.small.endswith(" of it"):
            months = {}
            for x in mine:
                months[evening(x).tm_mon] = months.get(evening(x).tm_mon, 0) + x[2]
            month = time.strptime(row.big, "%B").tm_mon
            self.assertLessEqual(max(months.values()), months[month] + slack)
        elif row.small == "in a row":
            self.assertLessEqual(int(row.big.split()[0]), len({evening(x)[:3] for x in mine}) + 1)
        elif re.match(r"\d+ of \d+ days$", row.small):
            on = {evening(x)[:3] for x in some if time.strftime("%A", evening(x)).upper() + "S" == row.big}
            self.assertLessEqual(numbers[0], len(on))
            self.assertLessEqual(len({evening(x)[:3] for x in real}), numbers[1])
        elif row.small == "the usual time":
            h = (
                int(row.big.split(":")[0].split()[0]) % 12 + 12 * ("PM" in row.big)
                if "M" in row.big
                else int(row.big[:2])
            )
            near = lambda x: (
                abs(((lambda s: s.tm_hour + s.tm_min / 60)(time.localtime(x[1])) - h + 12) % 24 - 12) <= 1.02
            )
            days = lambda them: len({evening(x)[:3] for x in them})
            self.assertGreaterEqual(days(filter(near, some)), 0.5 * days(real) - 0.01)
        elif row.small in ("the longest sitting", "in one go"):
            long = lambda text: sum(int(a) * {"h": 3600, "min": 60}[b] for a, b in re.findall(r"(\d+) (h|min)", text))
            self.assertTrue(any(abs(x[2] - long(row.big)) <= 90 for x in mine))
            if row.small.startswith("the longest"):
                self.assertLessEqual(max(x[2] for x in mine), long(row.big) + 90)
        elif row.small == "each time, on average":
            h, m = (int(x[1]) if (x := re.search(r"(\d+) " + unit, row.big)) else 0 for unit in ("h", "min"))
            each = [x[2] for x in mine]  # one that was over at once is a start too
            self.assertTrue(min(each) - 90 <= 3600 * h + 60 * m <= max(each) + 90, each)
        elif row.sort == "who":
            both = [x for x in some if x[3] > 1]
            if row.big == "EVERY TIME":
                self.assertFalse([x for x in real if x[3] < 2])
            else:
                self.assertLessEqual(int(row.big.split()[0]), len(both))
        elif row.big.endswith("%"):
            same = lambda key: (
                "Kart" in row.small or not row.small.startswith("of your") or key.split("/")[0] in row.small
            )
            all_ = sum(v for k, v in true.items() if same(k))
            self.assertAlmostEqual(
                int(row.big.strip("under %")), 100 * true[g.key] / all_, delta=1.5 + 100 * slack / all_
            )
        elif row.small.startswith("as long as"):
            other = next(k for k in true if k.endswith("/" + row.small.split()[-1]))
            times = 2 if row.big == "TWICE" else float(row.big.split()[0])
            self.assertLessEqual(times * true[other], true[g.key] + slack * times)
        elif row.sort == "kind":
            self.assertRegex(row.small, r"^(the only one|one of \d+) this year(, or more)?$")
        elif row.small.startswith("ahead of"):
            second = max((v for k, v in true.items() if k != g.key), default=0)
            self.assertLessEqual(second, true[g.key] + slack)
        else:
            self.assertIn(row.sort, ("age", "box"))
        return row.small

    def test_what_is_said_is_true(self):
        seen = {}
        for seed in range(int(os.environ.get("YEARS", 250))):
            r = random.Random(seed)
            games, some = self.live(r)
            for gone in (playlog.PLAYS, playlog.BEFORE):
                os.path.exists(self.d + gone) and os.remove(self.d + gone)
            self.forget(r, games, some)
            with self.subTest(seed=seed):
                y = self.year(whole=False)
                name = self.check(r, games, some, y)
                seen[name] = seen.get(name, 0) + 1
                for name in (
                    "new",
                    "old",
                    "comeback",
                    "streak",
                    "months",
                    "consoles",
                    "company",
                    "missing",
                    "more",
                    "day",
                ):
                    seen[name] = seen.get(name, 0) + bool(getattr(y, name))
        os.environ.get("YEARS") and print(seen)
        for name in (
            "new",
            "old",
            "comeback",
            "streak",
            "months",
            "consoles",
            "missing",
            "more",
            "The Racer",
            "One True Love",
        ):
            self.assertGreater(seen.get(name, 0), 3, name)


class Story(unittest.TestCase):
    def test_it_goes_on_by_itself(self):
        run = show.Run([2, 3, 2])
        turned = 0
        for _ in range(300):
            turned += run.step(0.02)
        self.assertEqual((turned, run.at, run.over), (2, 2, False))
        for _ in range(int(show.LAST / 0.1) + 20):
            run.step(0.1)
        self.assertTrue(run.over)

    def test_the_pad(self):
        run = show.Run([5, 5, 5])
        self.assertFalse(run.press("left"))
        self.assertTrue(run.press("right"))
        run.press("ok")
        run.step(9)
        self.assertEqual((run.at, run.t, run.held), (1, 0, True))
        run.press("ok")
        run.step(3)
        self.assertTrue(run.press("left"))
        self.assertEqual((run.at, run.t), (1, 0), "to its start first")
        run.press("left")
        self.assertEqual(run.at, 0)
        run.press("right")
        run.press("right")
        self.assertFalse(run.press("right"))
        run.press("ok")
        self.assertFalse(run.held, "the last page stays anyway")
        run.press("back")
        self.assertTrue(run.over)

    def test_it_is_not_held_for_ever(self):
        run = show.Run([5, 5])
        run.press("ok")
        for _ in range(show.HELD + 2):
            run.step(1)
        self.assertTrue(run.over)

    @unittest.skipUnless(LINUX, "needs Linux")
    def test_what_is_pressed(self):
        a, b = os.pipe()
        os.set_blocking(a, False)
        its = show.Buttons()
        taken = []

        class IO:
            ioctl = staticmethod(lambda fd, what, data=None: taken.append(what))

        old = pads.fcntl
        pads.fcntl = IO
        self.addCleanup(setattr, pads, "fcntl", old)
        its.all["event1"] = [a, {304: "ok", 305: "back", 307: "picture"}, False, 0, (-100, 100), 0]
        os.write(
            b,
            b"".join(
                pads.EVENT.pack(0, 0, *e)
                for e in (
                    (1, 304, 1),
                    (1, 304, 0),
                    (3, 16, -1),
                    (3, 16, 0),
                    (3, 0, 90),
                    (3, 0, 95),
                    (3, 0, 0),
                    (3, 0, -80),
                    (1, 999, 1),
                    (1, 307, 1),
                    (1, 305, 1),
                )
            ),
        )
        self.assertEqual(its.read(), ["ok", "left", "right", "left", "picture", "back"])
        self.assertIn(pads.GRAB, taken, "the menu does not hear it")
        os.close(b)

    def test_nothing_is_taken_while_it_is_held(self):
        """the menu would miss that the d-pad is let go, and scroll on behind the show"""
        now, down, taken = {16: 0, 17: 1, 0: 0, 1: 0}, [], []

        class IO:
            @staticmethod
            def ioctl(fd, what, data=None):
                if what == pads.GRAB:
                    taken.append(data)
                elif what == 0x80604518:
                    data[0] = 1 if down else 0
                elif 0x80184540 <= what < 0x80184580:
                    struct.pack_into("3i", data, 0, now[what - 0x80184540], -100, 100)

        self.addCleanup(setattr, pads, "fcntl", pads.fcntl)
        pads.fcntl = IO
        clock = [0.0]
        its = show.Buttons(clock=lambda: clock[0])
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        read = os.read
        self.addCleanup(setattr, os, "read", read)

        def nothing(*_):
            raise BlockingIOError

        os.read = nothing
        its.all["event1"] = [r, {}, False, 0, (-100, 100), 0.0]
        its.read()
        self.assertEqual(taken, [])
        now[17] = 0
        down.append(1)
        its.read()
        self.assertEqual(taken, [])
        down.clear()
        now[0] = 80
        its.read()
        self.assertEqual(taken, [])
        clock[0] = 9.0
        now[16] = 1
        its.read()
        self.assertEqual(taken, [])
        now[16] = 0
        its.read()
        self.assertEqual(taken, [1], "a stick that never rests is taken in the end")
        self.assertTrue(its.still())

    def test_the_keyboard(self):
        """no key reaches the menu"""

        class F:
            def __init__(self, do):
                self.do = do

            def __call__(self, *a):
                return self.do(*a)

        # 2: down, 3: up; the second one is held
        typed = [(2, 1), (3, 1), (2, 2), (2, 2), (2, 2), (2, 9)]
        asked = []
        down = [b"\0" * 32]
        now = [0.0]

        def held(_, at):
            ctypes.memmove(at, down[0], 32)

        def next_(_, at):
            e = ctypes.cast(at, ctypes.POINTER(show.Keys.Event))[0]
            e.type, e.code = typed.pop(0)

        class X:
            XGrabKeyboard = F(lambda *a: asked.append(1) or len(asked) < 2)
            XPending = F(lambda d: len(typed))
            XNextEvent = F(next_)
            XkbKeycodeToKeysym = F(lambda d, code, *_: {1: 0xFF0D, 2: 0xFF1B}.get(code, 0x61))
            XQueryKeymap = F(held)
            XkbSetDetectableAutoRepeat = F(lambda *a: 1)

        class Screen:
            x, display, root = X, 1, 2

        keys = show.Keys(Screen)
        self.assertEqual(keys.read(), ["ok", "back"])
        self.assertFalse(keys.held)
        keys.read()
        self.assertTrue(keys.held)
        keys.read()
        self.assertEqual(len(asked), 2, "once it is ours it is not asked for again")
        asked[:] = [1]
        down[0] = b"\0\4" + b"\0" * 30
        keys = show.Keys(Screen, lambda: now[0])
        keys.read()
        self.assertFalse(keys.held, "the menu has to hear that it goes up")
        down[0] = b"\0" * 32
        keys.read()
        self.assertTrue(keys.held)
        down[0] = b"\1" * 32
        keys = show.Keys(Screen, lambda: now[0])
        keys.read()
        self.assertFalse(keys.held)
        now[0] = 3.1
        keys.read()
        self.assertTrue(keys.held, "one that never goes up")

    def test_the_screensaver(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(show.awake(d + "/saver"))
            self.assertEqual(os.listdir(d), [])
            open(d + "/saver", "w").close()
            self.assertTrue(show.awake(d + "/saver"))
            self.assertIn("saver.ended", os.listdir(d))
        import importlib

        saver = importlib.import_module("saver")
        self.assertEqual((saver.SHOWN, saver.ENDED), (show.SAVER, show.SAVER + ".ended"), "where the screensaver looks")


class Entry(Box):
    def test_a_list_that_is_not_quite_xml(self):
        """the menu reads it, and "forest remove" must not fail for it"""
        for bad in (
            "<gameList>\n\t<game>\n\t\t<path>./A&B.sh</path>\n\t</game>\n</gameList>\n",
            "<gameList>\n\t<game>\n\t\t<path>./Pok\udce9.sh</path>\n\t</game>\n</gameList>\n",
            "<gameList>\n",
        ):
            with_ours = entry.row(bad, True)
            self.assertEqual(entry.row(with_ours, True), with_ours)
            self.assertEqual(entry.row(with_ours, False), bad)
            self.assertEqual(entry.row(bad, False), bad)
            self.assertEqual("Your Year" in with_ours, "</gameList>" in bad)
        self.put("/userdata/roms/ports/gamelist.xml", b"<gameList><game><path>./A&B\xe9.sh</path></game></gameList>")
        entry.job("on").work()
        entry.job("remove").work()
        self.assertIsNone(entry.job("remove").work)
        self.assertEqual(
            playlog.read(self.d + "/userdata/roms/ports/gamelist.xml"),
            b"<gameList><game><path>./A&B\xe9.sh</path></game></gameList>",
        )

    def test_a_row_without_an_end(self):
        """the one before ours, which is the owner's: only ours goes"""
        bad = "<gameList>\n\t<game>\n\t\t<path>./A&B.sh</path>\n"
        ours = "\t<game>\n\t\t<path>./%s</path>\n\t</game>\n" % entry.FILE
        self.assertEqual(entry.row(bad + ours + "</gameList>\n", False), bad + "</gameList>\n")

    def test_its_row(self):
        new = entry.row(None, True)
        self.assertIn("<name>Your Year in Games</name>", new)
        self.assertEqual(entry.row(new, True), new)
        mine = new.replace("What you played, how long, and what that says about you.", "mine")
        self.assertEqual(entry.row(mine, True), mine, "what the owner wrote stays")
        other = "<gameList>%s</gameList>" % game("Other.sh", "Other", 2, 200, "20310101T000000")
        both = entry.row(other, True)
        self.assertIn("Other", both)
        gone = entry.row(both, False)
        self.assertNotIn("Year", gone)
        self.assertIn("<playcount>2</playcount>", gone)
        self.assertEqual(entry.row(other, False), other)
        self.assertIsNotNone(entry.job("on").work)
        entry.job("on").work()
        self.assertIsNone(entry.job("on").work)
        entry.job("remove").work()
        self.assertIsNone(entry.job("remove").work)


@unittest.skipUnless(PyQt5, "needs PyQt5")
class Pages(Box):
    @classmethod
    def setUpClass(cls):
        cls.app = screens.start()

    def each(self, found, size=(1920, 1080)):
        s = show.Show(found, *size)
        return s, {type(p).__name__: p for p in s.pages}

    def looks(self, s, n, t):
        """a page as a picture, to compare it with another one. picture() paints on memory as it finds it, and at the edge
        some versions of Qt leave a 255th of what was there before"""
        from PyQt5 import QtGui

        im = QtGui.QImage(s.w, s.h, QtGui.QImage.Format_RGB32)
        im.fill(0)
        p = QtGui.QPainter(im)
        s.stage(p)
        s.page(p, s.pages[n], t)
        p.end()
        return im

    def test_what_there_is_not_enough_for_is_not_there(self):
        names = lambda y: list(self.each(y)[1])
        few, much, long = screens.years(self.d)
        self.assertEqual(names(facts.Year(2031)), ["Opening"])
        self.assertEqual(
            names(few), ["Opening", "Stack", "Taste", "Hours", "Level", "Boss", "Close", "Day", "Fighter", "Scores"]
        )
        one = facts.Year(2031, games=few.games[:1], seconds=few.games[0].seconds, kind=few.kind)
        self.assertEqual(names(one), ["Opening", "Boss", "Close", "Scores"])
        self.assertEqual(len(screens.every(self.each(much)[0]).pages), 24, "all that there are, four of them up close")

    def test_the_best_of_many(self):
        """as long as it may be, the same each time, what has to be there, and no two that tell the same"""
        import choice, more, pages, worlds

        _, much, long = screens.years(self.d)
        night = much._replace(
            day=(facts.evening(much.longest), [much.games[0].name], 80000),
            streak=None,
            series=None,
            months=(),
            company=None,
            away=(),
        )
        seen = set()
        for y in (much, long, night, much._replace(extras={}), much._replace(comeback=None, series=None)):
            got = choice.pick(y, choice.of_extras(y), choice.closeups(y))
            name = lambda some: [p.__name__ for p in some]
            self.assertEqual(name(got), name(choice.pick(y, choice.of_extras(y), choice.closeups(y))))
            self.assertIn("Close", name(got))
            self.assertEqual(len(got), len(set(got)))
            self.assertLessEqual({pages.Opening, worlds.Boss, pages.Fighter, pages.Scores}, set(got))
            self.assertEqual((got[0], got[-2:]), (pages.Opening, [pages.Fighter, pages.Scores]))
            self.assertTrue(80 <= sum(choice.seconds(p, y) for p in got) <= choice.LONG)
            said = [p.says(y) for p in got if p.says(y) is not None]
            self.assertEqual(len(said), len(set(said)))
            seen.add(tuple(name(got)))
        self.assertGreater(len(seen), 3, "another year looks different")
        self.assertEqual(pages.Day.says(night), more.Sitting.says(night), "one evening with one game")
        for page in choice.ORDER:
            if not isinstance(page, str) and page.fits(much) and hasattr(page, "worth"):
                self.assertTrue(0 < page.worth(much) <= 1, page)
                self.assertAlmostEqual(choice.seconds(page, much), page(much, 1, self.each(much)[0].area).long)

    def test_a_page_of_extras_that_breaks(self):
        """it is left out, and the show goes on"""
        for name, more in (("a", "raise ValueError"), ("b", "p.fillRect(self.area, C('#112233'))")):
            self.put(
                "/x/%s.py" % name,
                "NAME = %r\ndef facts(y, begun): return 1\ndef pages():\n    from kit import C\n    from pages import Page\n"
                "    class P%s(Page):\n        def draw(self, p, t): %s\n    return [P%s]\n" % (name, name, more, name),
            )
        few = screens.years(self.d)[0]
        self.swap(facts, "_extras", facts.load(self.d + "/x"))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            names = list(self.each(few._replace(extras={"a": 1, "b": 1}))[1])
        self.assertIn("Pb", names)
        self.assertNotIn("Pa", names)
        self.assertIn("extras: a", err.getvalue())

    def test_extras_that_say_something_odd(self):
        """whatever a file in extras/ answers, the show goes on without it"""
        page = "from pages import Page\nclass P(Page):\n    %s\n    def draw(self, p, t): %s\ndef pages(): return [P]\n"
        for name, more in (
            ("kind", "def kind(y): return 'Grandmaster'"),
            ("kind2", "def kind(y): return 1, None"),
            ("tile", "def tile(y): return 120, 'won'"),
            ("words", "def words(y): return 5"),
            ("none", "def pages(): return None"),
            ("one", "def pages(): return 7"),
            ("odd", "def pages(): return [int, 'x']"),
            ("fits", page % ("fits = staticmethod(lambda y: 1 / 0)", "pass")),
            ("worth", page % ("worth = staticmethod(lambda y: 'much')", "pass")),
            ("long", page % ("long = 9999", "pass")),
            ("says", page % ("says = staticmethod(lambda y: [])", "pass")),
            ("ground", page % ("ground = 'no colour'", "pass")),
            ("ink", page % ("ink = None", "pass")),
            ("ink2", page % ("ink = 'red'", "pass")),
            ("still", page % ("still = None", "pass")),
            ("late", page % ("long = 5", "1 / (not 3.05 < t < 3.1)")),
        ):
            self.put("/x/%s.py" % name, "NAME = %r\ndef facts(y, begun): return 1\n%s\n" % (name, more))
        # and of a game: the page is there, with what the box knows of it
        here = "def game(g): return %s\n"
        for name, more in (
            ("g_game", here % "1 / 0"),
            ("g_rows", here % "True" + "def rows(y): return [1, ('a',), ('12', 'things'), ('', 'x'), None]"),
            ("g_none", here % "True" + "def rows(y): return 5\ndef picture(y): return 'none'"),
            ("g_draw", here % "True" + "def picture(y):\n    def draw(p, t): 1 / (t < 3)\n    return draw"),
            ("g_page", here % "False" + page % ("long = 5", "pass")),
        ):
            self.put("/x/%s.py" % name, "NAME = %r\ndef facts(y, begun): return 1\n%s\n" % (name, more))
        few = screens.years(self.d)[0]
        self.swap(facts, "_extras", facts.load(self.d + "/x"))
        for name, more in (("g_game", 0), ("g_rows", 1), ("g_none", 0), ("g_draw", 0), ("g_page", 0)):
            with contextlib.redirect_stderr(io.StringIO()):
                s = show.Show(few._replace(extras={name: 1}), 640, 360)
                near = [p for p in s.pages if type(p).__name__ == "Close"]
                self.assertEqual([sum(r.sort == "own" for r in p.rows) for p in near][:1], [more], name)
                at = s.pages.index(near[0])
                self.looks(s, at, 2)
                a, b = self.looks(s, at, 8), show.Show(few, 640, 360)
                if name in ("g_none", "g_draw"):
                    self.assertEqual(a, self.looks(b, [type(p).__name__ for p in b.pages].index("Close"), 8), name)
        y = few._replace(extras={name: 1 for name in facts.extras() if name[:2] != "g_"})
        self.assertEqual(len(y.extras), 16)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(facts.kind_of(y), facts.kind_of(few))
            s = show.Show(y, 640, 360)
            names = [type(p).__name__ for p in s.pages]
            self.assertEqual(names.count("P"), 1, "the one that breaks in the middle is found out only there")
            at = names.index("P")
            self.assertIn("Scores", names)
            before = self.looks(s, at, 2)
            for t in (3.07, 4):
                self.assertEqual(self.looks(s, at, t), before)
        self.assertEqual(err.getvalue().count("extras: late"), 1)

    def test_the_example_in_the_docs(self):
        """the file for another game does what it says there"""
        from PyQt5 import QtGui

        with open(TOP + "/docs/features.md", encoding="utf-8") as f:
            text = f.read()
        code = re.search(r"### A page for another game.*?```python\n(.*?)```", text, re.S).group(1)
        self.put("/x/chess.py", code)
        self.put("/userdata/system/chess/scores.json", '{"2031": 120}')
        self.swap(facts, "_extras", facts.load(self.d + "/x"))
        self.list(
            "ports",
            game("Chess.sh", "Chess", 1, 9000, "20310401T162210", developer="Me", releasedate="19950101T000000"),
            game("B.sh", "B", 1, 4000, "20310402T162210"),
        )
        y = self.year(whole=False, begun=facts.begin(2031))
        self.assertEqual((y.extras, y.kind.name, y.kind.line), ({"chess": 120}, "Grandmaster", "120 games won"))
        self.assertEqual(
            (facts.ask("chess", "tile", y), facts.ask("chess", "words", y)), (("120", "games won"), "chess: 120 won")
        )
        near = self.each(y)[1]["Close"]
        self.assertEqual((near.g.name, near.rows[0][2:4]), ("Chess", ("120 WINS", "against the computer")))
        im = show.Show(y, 1920, 1080)
        at = [type(p).__name__ for p in im.pages].index("Close")
        im = im.picture(at, 6).toImage()
        self.assertIn(QtGui.QColor("#B58863").rgb(), {im.pixel(x, 540) for x in range(880)})
        for number, whole in ((2030, False), (2031, True)):
            self.assertEqual(self.year(number, whole=whole).extras, {})

    def test_a_world_for_each_family(self):
        """with a cover and without, with a name that has no end and with none that says anything, from the first moment
        to the last"""
        import worlds
        from PyQt5 import QtGui

        few, _, long = screens.years(self.d)
        im = QtGui.QPixmap(640, 360)
        for family in (*genres.LABELS, "", "one that is not known"):
            for g in (few.games[0], long.games[1]._replace(image="", logo=""), long.games[0]):
                y = few._replace(games=(g._replace(family=family), *few.games[1:]))
                s = show.Show(y, 640, 360)
                page = next(p for p in s.pages if isinstance(p, worlds.Boss))
                self.assertIs(type(page.scene), worlds.SCENES.get(family, worlds.Rays))
                for t in (0, 0.2, 1.75, 1.95, 2.2, 2.6, 3.3, 4.1, 5.5, 7, 8.4, 60):
                    p = QtGui.QPainter(im)
                    s.stage(p)
                    page.draw(p, t)
                    p.end()

    def test_a_machine_for_each_family(self):
        """whichever five stand there, the most played one in the middle"""
        import more
        from PyQt5 import QtGui

        few = screens.years(self.d)[0]
        im = QtGui.QPixmap(640, 360)
        keys = list(genres.LABELS)
        s = show.Show(few, 640, 360)
        for i in range(len(keys)):
            some = (keys[i:] + keys[:i])[: 1 + i % 5]
            y = few._replace(families=tuple((k, 5000 // (n + 1), 3) for n, k in enumerate(some)))
            page = more.Taste(y, s.u, s.area)
            self.assertEqual((page.keys[2], len(set(page.keys))), (some[0], 5))
            for t in (0.4, 1.1, 1.9, 2.4, 3, 7):
                p = QtGui.QPainter(im)
                s.stage(p)
                page.draw(p, t)
                p.end()

    def test_nothing_shines_through(self):
        """each page covers all of the screen, at any moment and in any shape: over pink it looks as over green"""
        import worlds
        from PyQt5 import QtGui

        much = screens.years(self.d)[1]
        for size in ((640, 360), (512, 384), (853, 360)):
            s = screens.every(show.Show(much, *size))
            for family in worlds.SCENES:
                y = much._replace(games=(much.games[0]._replace(family=family), *much.games[1:]))
                s.pages.append(worlds.Boss(y, s.u, s.area))
            for page in s.pages:
                for t in (0, 0.13, 0.9, 1.8, 2.05, 3.31, 4.7, page.long):
                    both = []
                    for colour in ("#FF00FF", "#00FF00"):
                        im = QtGui.QImage(*size, QtGui.QImage.Format_RGB32)
                        im.fill(QtGui.QColor(colour))
                        p = QtGui.QPainter(im)
                        s.stage(p)
                        s.page(p, page, t)
                        p.end()
                        both.append(im)
                    self.assertEqual(*both, (size, type(page).__name__, type(getattr(page, "scene", None)).__name__, t))

    def test_a_ground_covers_every_point(self):
        """also of a page that draws nothing itself, in sizes that are no even part of the stage"""
        import pages
        from PyQt5 import QtGui

        class Nothing(pages.Page):
            def draw(self, p, t):
                pass

        for size in ((640, 360), (512, 384), (853, 360), (1366, 768)):
            s, seen = show.Show(facts.Year(2031), *size), []
            for under in ("#000000", "#FFFFFF"):
                im = QtGui.QImage(*size, QtGui.QImage.Format_RGB32)
                im.fill(QtGui.QColor(under))
                p = QtGui.QPainter(im)
                s.stage(p)
                s.page(p, Nothing(s.year, s.u, s.area), 1)
                p.end()
                seen.append(im)
            self.assertEqual(*seen, size)

    def test_a_dark_logo_gets_a_light_plate(self):
        import kit
        from forest import look
        from PyQt5 import QtGui

        for colour, bits, ground in (
            ("#0E7A3C", None, look.CREAM),
            ("#0E7A3C", "#FFFFFF", "#17132B"),
            ("#FFD84A", None, "#17132B"),
        ):
            im = QtGui.QImage(400, 120, QtGui.QImage.Format_ARGB32)
            im.fill(0)
            p = QtGui.QPainter(im)
            p.fillRect(20, 20, 360, 80, QtGui.QColor(colour))
            bits and p.fillRect(20, 20, 140, 80, QtGui.QColor(bits))
            p.end()
            im.save(self.d + "/l.png")
            pix, *_ = kit.plate(facts.Game("a/b", "A", logo=self.d + "/l.png"), 400, 200, 1)
            self.assertEqual(pix.toImage().pixelColor(pix.width() // 2, 6).name().upper(), ground, (colour, bits))

    def test_colours_out_of_a_cover(self):
        """cream letters can be read on them, whatever the cover looks like, and what has to be seen can be"""
        import kit
        from forest import look
        from PyQt5 import QtGui

        def made(*colours):
            im = QtGui.QImage(60, 60, QtGui.QImage.Format_RGB32)
            p = QtGui.QPainter(im)
            for i, c in enumerate(colours):
                p.fillRect(0, i * 60 // len(colours), 60, 60, QtGui.QColor(c))
            p.end()
            im.save(self.d + "/c.png")
            return kit.dress(facts.Game("a/b", "A", image=self.d + "/c.png"), "#A3123A")

        for h in range(0, 360, 15):
            for s, v in ((255, 255), (120, 200), (255, 90)):
                c = made(QtGui.QColor.fromHsv(h, s, v), "#FFFFFF", QtGui.QColor.fromHsv((h + 150) % 360, 255, 255))
                self.assertGreaterEqual(kit.contrast(c.ground, look.CREAM), 4.5, (h, s, v, c))
                self.assertGreaterEqual(kit.contrast(c.pop, c.ground), 3, (h, s, v, c))
        self.assertEqual(made("#FFFFFF", "#101010", "#808080").ground, "#A3123A", "no colour in it")
        self.assertEqual(kit.dress(facts.Game("a/b", "A"), "#0E8A7D").ground, "#0E8A7D")
        red = made("#FFD800", "#D01818", "#D01818")
        self.assertGreater(
            QtGui.QColor(red.ground).red(), 3 * QtGui.QColor(red.ground).green(), "not the mud of a yellow"
        )

    def test_all_text_is_on_the_screen(self):
        """at the end of each page: what is written is inside of it, whatever the names and numbers are. Not the blocks
        of the level, which Pip has left behind"""
        import kit, more, pages, worlds, upclose

        said = []
        inside = [facts.extras()[n] for n in facts.extras()]
        self.assertEqual(len(inside), 3)
        say, small = kit.say, kit.small

        def say_(p, w, x, y, *a, align=0.0, **k):
            said.append((p.transform().mapRect(kit.R(x - w.wide * align, y - w.cap, w.wide, w.cap)), w.text))
            say(p, w, x, y, *a, align=align, **k)

        def small_(p, text, x, y, px, colour, align=0.0, room=None, bold=True):
            wide = small(p, text, x, y, px, colour, align, room, bold)
            said.append((p.transform().mapRect(kit.R(x - wide * align, y - px * 0.7, wide, px * 0.7)), text))
            return wide

        for where in (pages, more, worlds, upclose):
            self.swap(where, "say", say_)
            self.swap(where, "small", small_)

        def every(found, size):
            """the files in extras/ take them from the kit when their pages are made"""
            s = self.each(found, size)[0]
            with mock.patch.object(kit, "say", say_), mock.patch.object(kit, "small", small_):
                return screens.every(s)

        for found in screens.years(self.d):
            for size in ((1920, 1080), (1024, 768), (2560, 1080)):
                s = every(found, size)
                for i, page in enumerate(s.pages):
                    for t in (page.long - 0.7, page.long + 40):
                        said.clear()
                        s.picture(i, t)
                        for box, text in said:
                            if text and text != "Z" and not (type(page).__name__ == "Level" and text.isdigit()):
                                self.assertTrue(
                                    box.left() >= -2
                                    and box.top() >= -2
                                    and box.right() <= size[0] + 2
                                    and box.bottom() <= size[1] + 2,
                                    (size, type(page).__name__, text, box.getRect()),
                                )

    def test_with_larger_text(self):
        import kit

        self.addCleanup(setattr, kit, "GROW", 1.0)
        with with_(text="large"):
            self.test_all_text_is_on_the_screen()
            self.assertEqual(kit.GROW, 1.2)
            self.assertEqual((kit.grown(50), kit.grown(kit.grown(50)), kit.grown(200)), (60, 60, 200))

    def test_with_less_motion(self):
        """each page stands still, as it looks in the end, and the next one is there at once"""
        with with_(motion="less"):
            s, by = self.each(screens.years(self.d)[1], (640, 360))
            looks = []
            from PyQt5 import QtGui

            def drawn():
                im = QtGui.QImage(640, 360, QtGui.QImage.Format_RGB32)
                p = QtGui.QPainter(im)
                s.draw(p)
                p.end()
                return im

            while not s.run.last:
                if not looks or looks[-1] != s.looks():
                    looks.append(s.looks())
                    a = drawn()
                else:
                    self.assertEqual(a, drawn(), type(s.pages[s.run.at]).__name__)
                s.turn(lambda: s.run.step(0.4))
            self.assertIsNone(s.old)
            self.assertEqual(
                len(looks), len(s.pages) - 1 + 3, "one for each page, and one for each place of the countdown"
            )

    def test_every_moment_can_be_drawn(self):
        from PyQt5 import QtGui

        for found in screens.years(self.d)[:2]:
            s = screens.every(self.each(found, (640, 360))[0])
            im = QtGui.QPixmap(640, 360)
            for _ in range(int(sum(p.long for p in s.pages) / 0.13) + 20):
                p = QtGui.QPainter(im)
                s.draw(p)
                p.end()
                s.turn(lambda: s.run.step(0.13))
            self.assertTrue(s.run.last)
            for way in s.choice.WAYS:
                for x in (0, 0.01, 0.2, 0.5, 0.77, 1):
                    p = QtGui.QPainter(im)
                    s.stage(p)
                    way(p, im.copy(), x, s.area, "#000000")
                    p.end()

    def test_the_picture(self):
        s, _ = self.each(screens.years(self.d)[0], (640, 360))
        path = s.save()
        self.assertTrue(path.endswith("/userdata/screenshots/year-in-games-2031.png"))
        from PyQt5 import QtGui

        im = QtGui.QImage(path)
        self.assertEqual((im.width(), im.height(), s.said), (1920, 1080, "Saved"))

    def test_a_picture_that_is_none(self):
        import kit

        self.put("/bad.png", b"not a picture")
        g = facts.Game("a/b", "A name", image=self.d + "/bad.png")
        self.assertIsNone(kit.picture(g.image, 100, 100))
        self.assertGreater(kit.cover(g, 100, 140, 1, "#FFFFFF")[1], 0)
        self.assertGreater(kit.plate(g, 300, 100, 1)[1], 0)


class Site(Box):
    def test_what_the_site_said_is_kept(self):
        """no achievement-sync here: nothing is asked, and nothing is waited for"""
        begin = time.monotonic()
        self.swap(os.path, "exists", lambda p, was=os.path.exists: not p.endswith("sync.py") and was(p))
        won = SITE.Won(2031)
        self.assertEqual(won.get(), ())
        self.assertLess(time.monotonic() - begin, 1)
        self.put(won.keep, '[{"Title": "A"}]')
        self.assertEqual(SITE.Won(2031).get(), [{"Title": "A"}])


class Times(unittest.TestCase):
    @unittest.skipUnless(PyQt5, "needs PyQt5")
    def test_so_many_movies(self):
        import pages

        for minutes, want in (
            (32, "or 9 songs"),
            (120, "or a movie"),
            (170, "or a very long movie"),
            (185, "or 2 movies"),
            (300, "or 2 movies"),
            (24 * 60, "or 1 day without sleep"),
            (60 * 24 * 40, "or 12 flights to the Moon"),
        ):
            page = pages.Hours.__new__(pages.Hours)
            page.y = facts.Year(2031, seconds=minutes * 60)
            page.make()
            self.assertEqual(page.wit, want)


class Words(Box):
    def test_the_command(self):
        self.list("gba", *(game("G%d.gba" % i, "G%d" % i, 1, 4000, "2031%02d01T120000" % (i + 1)) for i in range(3)))
        self.swap(facts, "begin", lambda n: {})
        self.swap(facts, "births", lambda p: {})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(show.main(["--text", "2031"]), 0)
            self.assertEqual(show.main(["nonsense"]), 2)
        self.assertIn("2031: 3 games, 3 h 20 min", out.getvalue())


if __name__ == "__main__":
    unittest.main()
