import itertools, json, os, queue, re, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/game-saver"]
import saver as s

try:
    import PyQt5
except ImportError:
    PyQt5 = None

at = lambda h, m, day=(2026, 12, 23, 2): time.struct_time((*day[:3], h, m, 0, day[3], 1, 0))
GAME = s.Game("snes", "./A.sfc", "v", "A", played=7900, last="20261104")


def put(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf8") as f:
        f.write(text)


def roms(d):
    row = lambda n, **k: (
        "<game><path>./%s.x</path><name>%s</name>%s</game>"
        % (n, n, "".join("<%s>%s</%s>" % (a, b, a) for a, b in k.items()))
    )
    put(
        d + "/snes/gamelist.xml",
        "<gameList>"
        + row(
            "Seen",
            video="./v/a.mp4",
            desc="One\n two",
            releasedate="19940319T000000",
            gametime="700",
            lastplayed="20261104T101010",
        )
        + row("Hidden", video="./v/a.mp4", hidden="true")
        + row("No video")
        + row("Gone", video="./v/none.mp4", gametime="9000")
        + "</gameList>",
    )
    put(d + "/snes/v/a.mp4")
    put(
        d + "/gb/gamelist.xml",
        "<gameList>"
        + "".join(row("G%d : X" % i, video="./a.mp4", releasedate="0000", gametime="60") for i in range(50))
        + "</gameList>",
    )
    put(d + "/gb/a.mp4")
    put(d + "/bad/gamelist.xml", "<gameList><game>")
    return d


class Which(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = roms(d.name.replace("\\", "/"))

    def test_a_list(self):
        found = s.games(self.d + "/snes")
        self.assertEqual([g.name for g in found], ["Seen", "Gone"])
        g = found[0]
        self.assertEqual(
            (g.console, g.path, g.year, g.about, g.played, g.last),
            ("snes", "./Seen.x", "1994", "One two", 700, "20261104"),
        )
        self.assertTrue(os.path.exists(g.video))
        self.assertEqual((s.games(self.d + "/gb")[0].name, s.games(self.d + "/gb")[0].year), ("G0: X", ""))
        self.assertEqual(s.games(self.d + "/bad"), [])
        self.assertEqual(s.games(self.d + "/none"), [])

    def test_every_console_as_often(self):
        some = [g.console for g in itertools.islice(s.draw_lots(self.d), 40)]
        self.assertEqual(some.count("snes"), 20)
        self.assertEqual({g.console for g in itertools.islice(s.draw_lots(self.d, {"snes"}), 10)}, {"gb"})

    def test_ends_without_videos(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(list(s.draw_lots(d)), [])
            put(d + "/nes/gamelist.xml", "<gameList><game><path>./A.nes</path><name>A</name></game></gameList>")
            self.assertEqual(list(s.draw_lots(d, {"nes"}, lambda: {d + "/nes/A.nes"})), [])

    def test_all_consoles_hidden(self):
        """somebody who shows only lists: their games, and never a black screen while there is any other"""
        some = lambda *a: {(g.console, g.name) for g in itertools.islice(s.draw_lots(self.d, *a), 60)}
        all_ = {"snes", "gb"}
        path = lambda name: os.path.normpath(self.d + name)
        self.assertEqual(some(all_, lambda: {path("/gb/G7 : X.x"), path("/snes/Hidden.x")}), {("gb", "G7: X")})
        for listed in set, lambda: {path("/snes/Gone.x")}:
            self.assertEqual({c for c, _ in some(all_, listed)}, all_)
        # one console that is shown is enough
        self.assertEqual(some({"gb"}, lambda: {path("/gb/G7 : X.x")}), {("snes", "Seen")})

    def test_what_was_left_out_stays_out(self):
        """also when the list of the only console that is shown is gone in the middle of it"""
        lots = s.draw_lots(self.d, {"gb"})
        self.assertEqual(next(lots).console, "snes")
        os.remove(self.d + "/snes/gamelist.xml")
        self.assertEqual(list(lots), [])

    def test_what_is_in_the_lists(self):
        put(self.d + "/custom-R&B.cfg", "./roms/snes/A.sfc\n\n/userdata/roms/gb/./B.gb\n")
        put(self.d + "/custom-Off.cfg", "/userdata/roms/snes/C.sfc\n")
        self.assertEqual(
            s.listed(self.d + "/custom-%s.cfg", lambda: "R&amp;B,Gone"),
            {os.path.normpath("/userdata/roms/" + n) for n in ("snes/A.sfc", "gb/B.gb")},
        )
        self.assertEqual(s.listed(self.d + "/custom-%s.cfg", str), set())

    def test_pictures_where_there_is_no_video(self):
        put(
            self.d + "/nes/gamelist.xml",
            "<gameList><game><path>./A.nes</path><name>A</name><image>./i/a.PNG</image></game></gameList>",
        )
        put(self.d + "/nes/i/a.PNG")
        # the only console that is shown has pictures: they come before the videos of the hidden ones
        found = list(itertools.islice(s.draw_lots(self.d, {"snes", "gb"}), 3))
        self.assertEqual(
            [(g.name, os.path.basename(g.video), s.still(g.video)) for g in found], [("A", "a.PNG", True)] * 3
        )
        # with videos anywhere it is only those
        self.assertNotIn("nes", {g.console for g in itertools.islice(s.draw_lots(self.d), 20)})
        self.assertIn("loop=", s.graph((0, 0, 900, 900), 30, False, "m", still=True))
        self.assertNotIn("loop=", s.graph((0, 0, 900, 900), 30, False, "m"))

    def test_mine(self):
        self.assertEqual([g.name for g in s.mine(self.d)], ["Seen"])

    def test_mix(self):
        self.assertEqual("".join(itertools.islice(s.mix(iter("abcdefgh"), ["1"]), 9)), "ab1cd1ef1")
        self.assertEqual("".join(s.mix(iter("abcd"), [])), "abcd")
        self.assertEqual(
            {x for x in itertools.islice(s.mix(itertools.repeat("a"), ["1", "2", "3"]), 9)}, {"a", "1", "2", "3"}
        )

    def test_settings(self):
        put(
            self.d + "/s.cfg",
            '<config><bool name="ClockMode12" value="true" /><string name="HiddenSystems" value="gb;nes" /></config>',
        )
        self.assertEqual(
            (
                s.setting("ClockMode12", self.d + "/s.cfg"),
                s.setting("HiddenSystems", self.d + "/s.cfg"),
                s.setting("X", self.d + "/s.cfg"),
                s.setting("X", self.d + "/none"),
            ),
            ("true", "gb;nes", "", ""),
        )
        put(
            self.d + "/sys.cfg",
            "<systemList><system><name>snes</name><fullname>Super Nintendo Entertainment System</fullname></system><system><name>x</name></system></systemList>",
        )
        self.assertEqual(s.full_names(self.d + "/sys.cfg"), {"snes": "Super Nintendo"})
        self.assertEqual(s.full_names(self.d + "/none"), {})


class Says(unittest.TestCase):
    now = at(9, 5)

    def test_time(self):
        self.assertEqual(s.words(at(0, 5), True), ("12:05 AM", "Wednesday, December 23"))
        self.assertEqual(s.words(at(17, 9), True)[0], "5:09 PM")
        self.assertEqual(s.words(at(5, 9), False)[0], "05:09")

    def test_how_far(self):
        self.assertEqual(s.how_far(GAME, self.now, {}), ("2 h 11 min", "last in Nov", None))
        self.assertEqual(s.how_far(GAME, self.now, {"snes/A.sfc": [3, 35]})[2], (3, 35))
        self.assertEqual(s.how_far(GAME, self.now, {"snes/A.sfc": []})[2], None)
        self.assertEqual(
            s.how_far(GAME._replace(played=60000, last="20240726"), self.now, {})[:2], ("16 h", "last in Jul 2024")
        )
        self.assertEqual(
            s.how_far(GAME._replace(played=1800, last="20261204"), self.now, {})[:2], ("30 min", "last on Dec 4")
        )
        self.assertEqual(s.how_far(GAME._replace(played=7200, last=""), self.now, {})[:2], ("2 h", ""))

    def test_only_tried(self):
        self.assertIsNone(s.how_far(GAME._replace(played=599), self.now, {}))
        self.assertIsNone(s.how_far(GAME._replace(played=20), self.now, {"snes/A.sfc": [0, 35]}))
        self.assertEqual(s.how_far(GAME._replace(played=20), self.now, {"snes/A.sfc": [1, 35]})[::2], ("", (1, 35)))

    def test_a_line_of_your_own(self):
        with tempfile.TemporaryDirectory() as d:
            for text, want in (
                (
                    "Tonight|Movie night|Popcorn at eight | nine\n",
                    ("Tonight", "Movie night", "Popcorn at eight | nine"),
                ),
                ("Movie night|Popcorn", ("Movie night", "Popcorn")),
                ("Popcorn", ("Popcorn",)),
                ("", None),
                ("||", None),
                ("|x", ("x",)),
            ):
                put(d + "/l.txt", text)
                self.assertEqual(s.own_line(d + "/l.txt"), want)
            self.assertIsNone(s.own_line(d + "/none"))

    def test_title(self):
        for name, want in (
            ("Gran Turismo (USA) (Rev 1)", "Gran Turismo"),
            ("Last Story, The (USA) (En,Fr,Es)", "The Last Story"),
            ("Legend of Zelda, The - Twilight Princess (USA, Canada)", "The Legend of Zelda - Twilight Princess"),
            ("Resident Evil Zero (Disc 2)", "Resident Evil Zero (Disc 2)"),
            ("Ms. Pac-man (Namco)", "Ms. Pac-man (Namco)"),
            ("Resident Evil 3 - Nemesis (E) [SLES-02529]", "Resident Evil 3 - Nemesis"),
            ("Project+ (Brawlback)", "Project+ (Brawlback)"),
            ("(USA)", "(USA)"),
            ("Me, Myself and I", "Me, Myself and I"),
            ("Pikmin 2", "Pikmin 2"),
            ("007 : The World Is Not Enough", "007: The World Is Not Enough"),
        ):
            self.assertEqual(s.title(name), want)

    def test_degrees(self):
        with tempfile.TemporaryDirectory() as d:
            p = d + "/w.txt"
            put(p, "65\u00b0F  \u00b7  Rain  \u00b7  Somewhere\nTomorrow 68\u00b0F, Rain")
            now = os.path.getmtime(p)
            self.assertEqual(
                [s.degrees(now + h * 3600 + 1, p) for h in (0, 2.9, 3, -1)], ["65\u00b0F", "65\u00b0F", "", ""]
            )
            self.assertEqual(s.degrees(now, d + "/none"), "")

    def test_lines(self):
        wide = lambda t: 27 * len(t)
        self.assertEqual(s.even("Super Mario Galaxy 2", wide, 520), ["Super Mario", "Galaxy 2"])
        self.assertEqual(
            s.even("The Legend of Zelda: The Wind Waker", wide, 545), ["The Legend of Zelda:", "The Wind Waker"]
        )
        self.assertEqual(s.even("Metroid", wide, 520), ["Metroid"])
        self.assertEqual(
            s.even("Donaudampfschifffahrtsgesellschaft II", wide, 520), ["Donaudampfschifffahrtsgesellschaft", "II"]
        )
        for room in range(200, 900, 50):
            self.assertEqual(
                " ".join(s.even("A Boy and His Blob: Trouble on Blobolonia", wide, room)),
                "A Boy and His Blob: Trouble on Blobolonia",
            )

    def test_scroll(self):
        self.assertEqual(
            (
                s.scrolled(0, 900, 300),
                s.scrolled(s.REST, 900, 300),
                s.scrolled(s.REST + 1, 900, 300),
                s.scrolled(999, 900, 300),
                s.scrolled(999, 200, 300),
            ),
            (0, 0, s.PACE, 600, 0),
        )
        with mock.patch.object(s.settings, "calm", lambda: True):
            # page by page, each on a whole line, and at the end when the other one is
            for tall, seen, k in ((900, 300, 1), (430, 344, 1), (4000, 344, 1.5), (300, 344, 1)):
                way = [s.scrolled(t / 2, tall, seen, k) for t in range(999)]
                end = max(0, tall - seen)
                self.assertEqual((way[0], way[-1], way), (0, end, sorted(way)))
                steps = sorted(set(way))
                self.assertTrue(all(x % (s.LINE * k) == 0 for x in steps[:-1]), steps)
                self.assertTrue(all(b - a <= seen - s.LINE * k for a, b in zip(steps, steps[1:])))
                self.assertEqual(s.scrolled(s.REST + end / s.PACE / k + 0.1, tall, seen, k), end)
        way = [s.scrolled(t / 30, 900, 300) for t in range(900)]
        self.assertLessEqual({b - a for a, b in zip(way, way[1:])}, {0, 0.5, 1})


class Place(unittest.TestCase):
    def test_card(self):
        for size in ((640, 480), (854, 480), (534, 480), (480, 640), (1920, 1080), (160, 144)):
            for spot in s.SPOTS:
                # as far from the text as ever
                x, y, w, h = s.card(*size, spot)
                self.assertTrue(
                    x >= 1920 - s.RIGHT - s.WIDE - 2 + spot[0] and y >= 40 and x + w <= 1920 - 40 and y + h <= 1080 - 40
                )
                self.assertAlmostEqual(w / h, size[0] / size[1], delta=0.02)
                self.assertEqual([v % 3 for v in (x, y, w, h)], [0] * 4)

    def test_the_text_reaches_up_to_the_frame(self):
        sizes = []
        for size in ((854, 480), (640, 480), (534, 480), (480, 480), (480, 640)):
            x = s.card(*size)[0]
            room, k = s.column(x)
            sizes.append(k)
            self.assertGreaterEqual(k, 1)
            self.assertLess(k, 1.5)
            # not longer than some 60 letters
            self.assertTrue(abs(x - s.EDGE - s.GAP - room) < 1 or room == s.WIDEST, size)
            self.assertLess(room / k, 720)
        self.assertEqual(sizes, sorted(sizes))

    def test_seen_size(self):
        said = lambda **k: {"streams": [{"width": 720, "height": 480, **k}], "format": {"duration": "30.0"}}
        self.assertEqual(s.seen_size(said()), (720, 480, 30.0))
        self.assertEqual(s.seen_size(said(sample_aspect_ratio="8:9"))[0], 640)
        self.assertEqual(s.seen_size(said(sample_aspect_ratio="N/A"))[0], 720)
        self.assertEqual(s.seen_size(said(sample_aspect_ratio="0:1"))[0], 720)
        for bad in (
            {},
            {"streams": []},
            {"streams": [{"width": 1, "height": 1}], "format": {}},
            {"streams": [{"width": 720, "height": 480}], "format": {"duration": "2"}},
        ):
            self.assertIsNone(s.seen_size(bad))
        # the sound may be longer than the picture
        self.assertEqual(
            (
                s.seen_size(said(duration="12.5"))[2],
                s.seen_size(said(duration="31"))[2],
                s.seen_size(said(duration="N/A"))[2],
            ),
            (12.5, 30, 30),
        )

    def test_the_clock_goes_only_where_everything_moves(self):
        for n in range(3 * s.MOVE):
            whole = [s.clock_there(n, t, 30, shown) for t, shown in ((None, 0), (0.3, 0.4), (15, 1), (29.8, 0.3))]
            self.assertEqual(
                whole,
                [0, 0.4, 1, 1] if n and n % s.MOVE == 0 else [1, 1, 1, 0.3] if n % s.MOVE == s.MOVE - 1 else [1] * 4,
            )

    def test_stuck(self):
        self.assertFalse(s.stuck(14, None, 30))
        self.assertTrue(s.stuck(16, None, 30))
        self.assertFalse(s.stuck(40, 31, 30))
        self.assertTrue(s.stuck(60, 39, 30))

    def test_look_ahead(self):
        old = s.measure
        self.addCleanup(setattr, s, "measure", old)
        s.measure = lambda v: None if v == "bad" else (4, 3, 30)
        q = queue.Queue()
        s.look_ahead(iter([GAME, GAME._replace(video="bad"), GAME._replace(name="B")]), q)
        self.assertEqual([q.get()[0].name, q.get()[0].name, q.get()], ["A", "B", None])

    def test_only_videos_that_cannot_be_read(self):
        """empty, broken or too short: then the pictures, and not the same question all night"""
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.mkdir(d + "/nes")
        for name in "a.mp4", "a.png":
            open("%s/nes/%s" % (d, name), "w").close()
        with open(d + "/nes/gamelist.xml", "w") as f:
            f.write(
                "<gameList><game><path>./A.nes</path><name>A</name><video>./a.mp4</video><image>./a.png</image></game></gameList>"
            )
        asked = []
        old = s.measure
        self.addCleanup(setattr, s, "measure", old)
        self.addCleanup(s.unread.clear)
        s.measure = lambda path: (asked.append(path), None if path.endswith(".mp4") else (4, 3, 30))[1]
        q = queue.Queue()
        s.look_ahead(itertools.islice(s.draw_lots(d), 6), q)
        self.assertEqual([os.path.basename(p) for p in asked], ["a.mp4"] * 2 + ["a.png"] * 4)
        self.assertTrue(q.get()[0].video.endswith("a.png"))

    def test_a_text_without_spaces(self):
        """Japanese and Chinese have none: it goes on in the next line, at any letter"""
        fits = lambda n: lambda t: len(t) <= n
        wrap = s.qt.wrap
        self.assertEqual(wrap("\u3042" * 30, fits(13)), ["\u3042" * 13, "\u3042" * 13, "\u3042" * 4])
        self.assertEqual(
            wrap("Zelda \u3042\u3044\u3046\u3048\u304a", fits(3)), ["Zelda", "\u3042\u3044\u3046", "\u3048\u304a"]
        )
        self.assertEqual(
            wrap("a verylongwordindeed b", fits(8)), ["a", "verylongwordindeed", "b"], "a word stays whole"
        )
        self.assertEqual(wrap("one two three", fits(7)), ["one two", "three"])
        self.assertEqual((wrap("", fits(3)), wrap("\u3042\u3044", fits(0))), ([""], ["\u3042", "\u3044"]))

    def test_how_long_the_start_page_stays(self):
        def stays(*looks):
            """looks: (time, busy, refused, covered)"""
            way = s.Launch(100)
            return [not way.over(100 + t, *rest) for t, *rest in looks]

        self.assertEqual(
            stays(
                (0.2, False, False, False), (1, True, False, False), (3, True, False, False), (3.2, True, False, True)
            ),
            [True, True, True, False],
        )
        # not taken; the menu says nothing
        self.assertEqual(stays((0.2, False, True, False)), [False])
        self.assertEqual(
            stays((s.TAKES - 0.1, False, False, False), (s.TAKES + 0.1, False, False, False)), [True, False]
        )
        # a game without a window
        self.assertEqual(
            stays((1, True, False, False), (0.9 + s.GONE, True, False, False), (1.1 + s.GONE, True, False, False)),
            [True, True, False],
        )
        # a page of before the start says nothing
        self.assertEqual(stays((0.2, False, False, True)), [True])

    def test_comes_and_goes(self):
        """a game is gone before its video ends, or the last of it would vanish at once"""
        self.assertEqual([s.there(t, 30) for t in (None, 0, s.FADE, 15, 30 - s.EMPTY, 30)], [0, 0, 1, 1, 0, 0])
        self.assertTrue(0 < s.there(0.1, 30) < s.there(0.3, 30) < 1)
        steps = [s.shade(i / 100) for i in range(101)]
        self.assertEqual((steps[0], s.shade(s.LATE), steps[100]), (0, 0, s.STEPS))
        self.assertEqual(steps, sorted(steps))
        self.assertEqual(set(steps), set(range(s.STEPS + 1)))
        self.assertGreater(s.LATE, 0)
        self.assertIn("osc=no\n", s.CONF)
        end = re.search(r"fade=t=out:st=([\d.]+):d=([\d.]+)", s.graph(s.card(4, 3), 30, False, "m"))
        self.assertAlmostEqual(sum(map(float, end.groups())), 30 - s.EMPTY)

    def test_dark(self):
        self.assertEqual([h for h in range(24) if s.dark(at(h, 0))], [0, 1, 2, 3, 4, 5, 6, 23])

    def test_graph(self):
        for night in (False, True):
            g = s.graph(s.card(854, 480), 30, night, "/dev/shm/m.png")
            names = re.findall(r"\[(\w+)\]", g)
            self.assertEqual({names.count(n) for n in set(names) - {"vid1", "vo"}}, {2})
            self.assertTrue(g.startswith("[vid1]") and g.endswith("[vo]"))
            self.assertNotIn("%", g)


class Rests(unittest.TestCase):
    """no videos when nobody looks"""

    def test_after_hours_without_a_press(self):
        rest = s.Rest(100, "4")
        self.assertFalse(rest.due(100 + 4 * 3600 - 1))
        self.assertTrue(rest.due(100 + 4 * 3600))
        self.assertFalse(s.Rest(100, "never").due(1e9))

    def test_while_the_tv_is_off(self):
        rest = s.Rest(0, "4")
        rest.hear("off", 60)
        self.assertFalse(rest.due(60))  # it may have been a mistake
        rest.hear("off", 120)
        self.assertTrue(rest.due(120))
        rest.hear("unknown", 180)  # says nothing new
        self.assertTrue(rest.due(180))
        rest.hear("on", 240)
        self.assertFalse(rest.due(240))

    def test_one_no_is_not_enough(self):
        rest = s.Rest(0, "4")
        for now in range(60, 6000, 120):
            rest.hear("off", now)
            rest.hear("on", now + 60)
            self.assertFalse(rest.due(now + 60))

    def test_nobody_knows(self):
        """as if nothing had been asked"""
        rest = s.Rest(0, "4")
        for now in range(60, 4 * 3600, 60):
            rest.hear("", now)
            self.assertFalse(rest.due(now))
        self.assertTrue(rest.due(4 * 3600))

    def test_a_tv_that_comes_on_is_as_good_as_a_press(self):
        late = 5 * 3600
        for before in ("off", "off"), ("off", "off", ""), ("",) * s.SILENT, ("off",) + ("",) * s.SILENT:
            rest = s.Rest(0, "4")
            [rest.hear(said, late) for said in before]
            self.assertTrue(rest.due(late))
            rest.hear("on", late)
            self.assertFalse(rest.due(late + 3 * 3600))
            self.assertTrue(rest.due(late + 4 * 3600))
        # and one that was on all the time is not, however often it did not answer
        for before in ("on",), ("",), ("", ""), ("off",), ("off", "", "on", ""), ("",) * (s.SILENT - 1):
            rest = s.Rest(0, "4")
            [rest.hear(said, late) for said in (*before, "on")]
            self.assertTrue(rest.due(late), before)

    def test_when_it_asks(self):
        rest = s.Rest(0, "4")
        asked = []

        def until(end, says):
            for now in range(asked[-1] + 1 if asked else 0, end):
                if rest.asks(now):
                    asked.append(now)
                    rest.hear(says, now + 5)

        until(1000, "on")
        self.assertEqual(asked, [60, 360, 660, 960])
        until(1500, "off")
        self.assertEqual(asked[4:], [1260, 1325, 1385, 1445])
        until(1600, "on")
        self.assertEqual(asked[8:], [1505, 1565])
        until(2000, "on")
        self.assertEqual(asked[10:], [1865])
        late = rest.since + rest.after  # at rest it asks every minute: the TV may come on
        self.assertEqual([rest.asks(late + n) for n in (0, 30, 60)], [True, False, True])

    def test_the_clock_goes_from_place_to_place(self):
        clock, now, seen = s.RestingClock(0, (15, -9), s.HD, 1.0), 0, []
        for _ in range(400):
            now += 0.033
            seen.append(clock.step(now, 100, False) + (clock.alone,))
        first = [x for x in seen if not x[2]]
        self.assertEqual({x[0] for x in first}, {(15, -9)})
        self.assertGreater(first[0][1], 0.9)
        self.assertLess(first[-1][1], 0.1)
        self.assertEqual([x[1] for x in first], sorted((x[1] for x in first), reverse=True))
        there = seen[len(first) :]
        self.assertEqual({x[0] for x in there}, {s.resting_place(100 // s.STAYS, s.HD)})
        self.assertLess(there[1][1], 0.1)
        self.assertEqual(seen[-1][1], s.DIM)
        self.assertFalse(clock.moves)
        # five minutes later the next place: it goes, and comes there
        later = [clock.step(now + i * 0.05, 100 + s.STAYS, False) for i in range(1, 60)]
        now += 3
        places = [s.resting_place(100 // s.STAYS + i, s.HD) for i in (0, 1)]
        self.assertEqual([x for i, (x, _) in enumerate(later) if not i or x != later[i - 1][0]], places)
        self.assertLess(max(a for i, (x, a) in enumerate(later[1:]) if x != later[i][0]), 0.05)
        self.assertEqual(later[-1], (places[1], s.DIM))
        # and at the end it goes, and says so once it has gone, also when its place changes at that moment
        left = [clock.step(now + i * 0.1, 100 + s.STAYS + i, True) for i in range(1, 12)]
        self.assertEqual({x[0] for x in left if x}, {places[1]})
        self.assertLess(left[0][1], s.DIM)
        self.assertIsNone(left[-1])

    def test_no_flash_when_the_clock_had_gone(self):
        """before everything moves it goes with the video"""
        clock = s.RestingClock(0, (0, 0), s.HD, 0.0)
        where, seen = clock.step(0.03, 100, False)
        self.assertEqual((where, seen), (s.resting_place(100 // s.STAYS, s.HD), 0))

    def test_where_it_is(self):
        for on in s.HD, s.page(1024, 768), s.page(3440, 1440):
            tall = on.foot - (s.FOOT - s.CLOCK_TOP)
            before = None
            across, up = set(), set()
            for n in range(5_900_000, 5_900_300):
                x, y = s.resting_place(n, on)
                left, top = s.EDGE + x, tall + y
                self.assertTrue(s.EDGE <= left <= on.wide - s.RIGHT - s.BESIDE, left)
                self.assertTrue(s.TOP <= top <= tall, top)
                if before is not None:
                    self.assertGreater(abs(x - before), 0.35 * (on.wide - s.EDGE - s.RIGHT - s.BESIDE))
                before = x
                across.add(x // 100)
                up.add(y // 100)
            self.assertGreater(len(across), (on.wide - s.EDGE - s.RIGHT - s.BESIDE) // 100 - 1)
            self.assertGreater(len(up), (tall - s.TOP) // 100 - 1)

    @unittest.skipIf(os.name == "nt", "nice")
    def test_what_the_tv_says(self):
        with tempfile.TemporaryDirectory() as d:
            for text, said in (
                ("print('off')", "off"),
                ("import sys; print('on' if sys.argv[1:] == ['tv'] else '')", "on"),
                ("print('unknown')", ""),
                # it was asleep, and answers the second time
                (
                    "import os; p = __file__ + '.asked'; print('off' if os.path.exists(p) else 'unknown'); open(p, 'w')",
                    "off",
                ),
                ("print('Usage: on'); raise SystemExit(2)", ""),
                ("import sys; sys.stdout.buffer.write(b'\\xff')", ""),
            ):
                put(d + "/remote.py", text)
                with mock.patch.object(s, "REMOTE", d + "/remote.py"):
                    self.assertEqual(s.tv(), said)
            with mock.patch.object(s, "REMOTE", d + "/none.py"):
                self.assertEqual(s.tv(), "")


# The whole program with a player that only writes down what it is told, and a TV that says what the test wants. Prints
# what was seen on the way
PROGRAM = """
import json, os, sys, threading, time
sys.path[:0] = [%(top)r, %(top)r + "/game-saver"]
import saver as s
from PyQt5 import QtCore
seen, told, launched, says, press, ran = {}, [], [], ["on"], [False], []
# everything a little faster
s.LONGEST, s.FADE, s.SLOW, s.ASK, s.SOON = 1, 0.2, 0.3, 0.5, 0.5
s.SHOWN, s.ENDED, s.SHM, s.REMOTE = (%(dir)r + "/" + n for n in ("shown", "ended", "shm-%%d", "remote.py"))
for path in s.SHOWN, s.REMOTE:
    open(path, "w").close()

class Screen:
    size = lambda self: (1280, 720)
    cover = lambda self, colour: 1
    blank = lambda self, window: None
    windows = lambda self, w, h: set()
    hidden = lambda self, window: False

class Mpv:
    poll = kill = lambda self: None
    wait = lambda self, t: None

class Player:
    def __init__(self, window, heard):
        self.mpv, self.heard, self.on, self.ground = Mpv(), heard, set(), s.PAGE
        self.saver = sys._getframe(1).f_locals["self"]
        ran.append(self)

    def ask(self, *command, **named):
        if named.get("name") == "loadfile":
            told.append(time.monotonic())
            QtCore.QTimer.singleShot(30, lambda: self.heard("playback-restart", ""))
            QtCore.QTimer.singleShot(1030, lambda: self.heard("end-file", "eof"))
        elif command[0] == "overlay-add":
            self.on.add(command[1])
        elif command[0] == "overlay-remove":
            self.on.discard(command[1])
        elif command[0] == "set_property":
            self.ground = command[2]

class Presses:
    watch = lambda self, devices: None
    keep = lambda self: None

    def start(self):
        was, press[0] = press[0], False
        return was

games = lambda **k: iter(lambda: s.Game("snes", "./A.sfc", "v.mp4", "A", about="words " * 9), None)
for where, what, new in (
    (s.x11, "wait", lambda: None), (s.x11, "Screen", Screen), (s, "Player", Player), (s.pads, "Presses", Presses),
    (s.pads, "awake", lambda: []), (s.process, "only_copy", lambda p: True), (s.process, "menu", lambda: "1"),
    (s.process, "busy", lambda: False), (s.process, "time_limit", lambda n: None), (s, "over", lambda m, now: False),
    (s, "draw_lots", games), (s, "mine", lambda **k: []), (s, "measure", lambda v: (640, 480, 1.1)),
    (s, "own_line", lambda: ("A", "line")), (s, "tv", lambda: says[0]), (s.settings, "calm", lambda: False),
    (s, "ask_menu", lambda *a: launched.append(a)),
    # or it would move while the test looks, once in five minutes
    (s, "resting_place", lambda n, on: (300, -200)),
):
    assert hasattr(where, what), what
    setattr(where, what, new)

def until(what, most=20):
    end = time.monotonic() + most
    while not what() and time.monotonic() < end:
        time.sleep(0.01)
    return what()

def look(name):
    p = ran[-1]
    v = p.saver
    seen[name] = dict(on=sorted(p.on), ground=p.ground, games=len(told), rests=bool(v.resting), every=v.clock.interval(),
                      launched=len(launched), n=v.n)

def story():
    until(lambda: ran and ran[-1].saver.last and 2 in ran[-1].on)
    v = ran[-1].saver
    look("plays")
    says[0] = "off"
    lies = lambda: v.resting and v.resting.alone and not v.resting.moves and v.clock.interval() > 50
    until(lies)
    look("rests")
    press[0] = True
    time.sleep(1.5)
    look("start")
    v.heard.emit("gone", "")
    until(lambda: len(ran) > 1 and ran[-1].on)
    time.sleep(0.3)
    look("another player")
    says[0] = "on"
    until(lambda: not v.resting and v.last)
    look("again")
    press[0] = True
    until(lambda: launched, 5)
    seen["launched"] = launched
    print(json.dumps(seen), flush=True)
    os._exit(0)

threading.Thread(target=story, daemon=True).start()
s.main()
"""


@unittest.skipUnless(PyQt5 and os.name != "nt", "no PyQt5")
class Night(unittest.TestCase):
    def test_from_the_videos_to_the_rest_and_back(self):
        with tempfile.TemporaryDirectory() as d:
            ran = subprocess.run(
                [sys.executable, "-W", "ignore", "-c", PROGRAM % {"top": TOP, "dir": d}],
                env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                capture_output=True,
                text=True,
                timeout=90,
            )
        self.assertTrue(ran.stdout, ran.stderr)
        seen = json.loads(ran.stdout)
        page = {s.ROW, s.OWN_LINE, s.CLOCK, s.ABOUT, s.TITLE}
        at = seen["plays"]
        self.assertLessEqual(page, set(at["on"]))
        self.assertEqual((at["ground"], at["rests"], at["every"]), (s.PAGE, False, 33))
        rests = seen["rests"]
        self.assertEqual((rests["on"], rests["ground"], rests["every"]), ([s.CLOCK], "#000000", 100))
        for name in "start", "another player":
            # Start starts nothing, and there is no other video
            self.assertEqual(seen[name], rests, name)
        again = seen["again"]
        self.assertLessEqual(page, set(again["on"]))
        self.assertEqual((again["ground"], again["rests"], again["every"]), (s.PAGE, False, 33))
        self.assertGreater(again["games"], rests["games"])
        # it comes back in another place, with the clock not there before the game
        self.assertEqual((again["n"] % s.MOVE, again["n"] > 0), (0, True))
        self.assertEqual([x[0] for x in seen["launched"]], ["/launch"])


class Goes(unittest.TestCase):
    """each reason to go, one at a time"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for what, value in (("SHOWN", d.name + "/shown"), ("ENDED", d.name + "/ended")):
            self.swap(s, what, value)
        put(s.SHOWN)
        self.swap(s.process, "is_menu", lambda pid: True)
        self.swap(s.process, "busy", lambda: False)
        self.swap(s.process, "off", lambda name: False)

    def swap(self, where, what, value):
        was = getattr(where, what)
        setattr(where, what, value)
        self.addCleanup(setattr, where, what, was)

    def test_stays(self):
        self.assertFalse(s.over("1", time.time()))

    def test_screensaver_ended(self):
        os.remove(s.SHOWN)
        self.assertTrue(s.over("1", time.time()))

    def test_menu_gone(self):
        self.assertTrue(s.over(None, time.time()))
        s.process.is_menu = lambda pid: False
        self.assertTrue(s.over("1", time.time()))

    def test_waits_for_a_game_to_end(self):
        """and goes when the screensaver ends before the game does"""
        left = [3]
        naps = []

        def busy():
            left[0] -= 1
            return left[0] >= 0

        self.swap(s.process, "busy", busy)
        self.swap(s.process, "menu", lambda: "1")
        self.swap(s.process, "only_copy", lambda p: True)
        self.swap(s.time, "sleep", naps.append)
        self.swap(s.x11, "wait", lambda: self.fail("on the screen"))
        self.assertRaises(AssertionError, s.main)
        self.assertEqual(len(naps), 3)
        self.swap(s.process, "busy", lambda: True)
        self.swap(s.time, "sleep", lambda n: os.remove(s.SHOWN))
        self.assertEqual(s.main(), 0)

    def test_switched_off(self):
        s.process.off = lambda name: name == "game-saver"
        self.assertTrue(s.over("1", time.time()))

    def test_the_end_came_before_the_start(self):
        put(s.ENDED)
        now = time.time()
        self.assertTrue(s.over("1", now))
        self.assertFalse(os.path.exists(s.SHOWN))
        put(s.SHOWN)
        self.assertFalse(s.over("1", now + 300))
        self.assertFalse(s.over("1", now - 9 * 3600))  # the clock was put back since


@unittest.skipIf(os.name == "nt", "shell")
class Hooks(unittest.TestCase):
    def run_it(self, name, *words):
        with tempfile.TemporaryDirectory() as d:
            shown, ran = d + "/shown", d + "/ran"
            put(d + "/saver.py", "open(%r,'w').close()" % ran)
            wait = words[:1] in (("black",), ("random video",), ("slideshow",))
            if name == "screensaver-stop":
                put(shown)
            subprocess.run(
                ["sh", "%s/game-saver/%s.sh" % (TOP, name), *words],
                env={**os.environ, "GAME_SAVER": d + "/saver.py", "GAME_SAVER_SHOWN": shown},
                check=True,
                timeout=10,
            )
            for _ in range(60 if wait else 6):
                if os.path.exists(ran):
                    break
                time.sleep(0.05)
            return os.path.exists(shown), os.path.exists(ran)

    def test_start(self):
        for kind in ("black", "random video", "slideshow"):
            self.assertEqual(self.run_it("screensaver-start", kind), (True, True))
        for kind in ("dim", "suspend"):
            self.assertEqual(self.run_it("screensaver-start", kind), (False, False))
        self.assertEqual(self.run_it("screensaver-start"), (False, False))

    def test_stop(self):
        self.assertEqual(self.run_it("screensaver-stop"), (False, False))


@unittest.skipUnless(PyQt5, "needs PyQt5")
class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s.qt.offscreen()
        from PyQt5 import QtCore, QtGui, QtWidgets

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.q = (QtCore, QtGui)

    def drawn(self, im):
        """(left, top, right, bottom) of what is not clear"""
        spots = [
            (x, y) for x in range(0, im.width()) for y in range(0, im.height()) if im.pixelColor(x, y).alpha() > 40
        ]
        xs, ys = zip(*spots)
        return min(xs), min(ys), max(xs), max(ys)

    def test_title(self):
        plain, below = s.title_image(*self.q, "Metroid", "Game Boy", None, 400, None, 1, 1)
        l, t, r, b = self.drawn(plain)
        self.assertAlmostEqual(t, s.HEAD, delta=4)
        self.assertLess(b, below)
        more, low = s.title_image(
            *self.q, "The Legend of Zelda: The Wind Waker", "GameCube", ("2 h", "last in May", (3, 35)), 536, None, 1, 1
        )
        l, t, r, b = self.drawn(more)
        self.assertGreater(low, below + 90)
        self.assertLess(b, more.height() - 1)
        self.assertLess(b, low)
        self.assertLessEqual(r, 540)
        self.drawn(
            s.title_image(
                *self.q, "W" * 200, "x" * 200, ("599 min", "last in September 2024", (1000, 1000)), 536, None, 1, 1
            )[0]
        )

    def test_a_logo_in_its_place(self):
        from PyQt5 import QtGui

        sign = QtGui.QImage(300, 120, QtGui.QImage.Format_ARGB32_Premultiplied)
        sign.fill(QtGui.QColor("#ffcc00"))
        im, below = s.title_image(*self.q, "Metroid", "Game Boy", ("2 h", "", (3, 35)), 536, sign, 1, 1)
        l, t, r, b = self.drawn(im)
        self.assertEqual((l, t), (0, s.HEAD))
        self.assertLess(b, im.height() - 1)
        self.assertLess(b, below)
        self.assertEqual(im.pixelColor(299, s.HEAD + 119).name(), "#ffcc00")
        self.assertEqual(im.pixelColor(150, s.HEAD + 122).alpha(), 0)

    def test_the_line_on_top(self):
        pad = s.pads.Pad
        room = 1920 - s.EDGE - s.RIGHT
        ends = []
        for found in (
            [],
            [pad("a", "8BitDo")],
            [pad("a", "8BitDo", 5), pad("b", "Guitar"), pad("c", "x", 100), pad("d", "x", 60), pad("e", "x", 60)],
        ):
            im = s.top_image(*self.q, found, 1, 1)
            self.assertEqual(im.width(), room)
            l, t, r, b = self.drawn(im)
            self.assertGreater(t, 0)
            self.assertLess(b, 47)
            self.assertGreater(r, room - 6)
            ends.append(l)
        # over the widest picture
        self.assertEqual(ends, sorted(ends, reverse=True))
        self.assertGreater(ends[-1], room - 1160)

    def test_while_it_starts(self):
        im = s.start_image(*self.q, None, "Metroid", (1920, 1080), 1)
        from_, to = (im.pixelColor(x, y).alpha() for x, y in ((5, 5), (1915, 700)))
        self.assertEqual((from_, to), (0, 0))
        self.assertTrue(any(im.pixelColor(x, y).alpha() > 200 for x in range(700, 1200, 3) for y in range(200, 400, 3)))
        from forest import letters_in

        word = letters_in.make("hop", "Starting", 1920, 1080)
        im = s.word_image(self.q[1], word, 2)
        self.assertEqual((im.width(), im.height()), (word.area.width(), word.area.height()))
        self.assertTrue(
            any(im.pixelColor(x, y).alpha() > 200 for x in range(0, im.width(), 3) for y in range(0, im.height(), 3))
        )

    def test_about(self):
        ims = s.about_images(*self.q, "word " * 300, 536, 1)
        self.assertGreater(ims[0].height(), 1000)
        view = s.about_view(*self.q, ims, 20.5, 344, 1, 1)
        self.assertEqual(view.height(), 344)
        self.assertEqual(view.pixelColor(5, 0).alpha(), 0)
        short = s.about_images(*self.q, "word", 536, 1)
        self.assertLess(s.about_view(*self.q, short, 0, 344, 1, 1).height(), 60)

    def test_clock(self):
        for warm in ("", "104\u00b0F"):
            l, t, r, b = self.drawn(s.clock_image(*self.q, ("12:44 PM", "Wednesday, September 30", warm), 1, 1))
            self.assertLess(r, 1920 - s.RIGHT - s.WIDE - s.EDGE)
            self.assertGreaterEqual(t, 160 - (s.FOOT - s.CLOCK_TOP) - 1)

    def test_your_own_line(self):
        for parts in (
            ("Tonight",),
            ("Tonight", "Movie night"),
            ("Tonight", "Movie night", "A text that is much longer than any of them should ever be, " * 4),
        ):
            im = s.line_image(*self.q, parts, 1, 1)
            l, t, r, b = self.drawn(im)
            self.assertEqual(im.width(), 1920 - s.EDGE - s.RIGHT)
            self.assertGreater(t, 0)
            self.assertLess(b, im.height() - 1)
            self.assertLess(l, 5)
            self.assertEqual(r > 1000, len(parts) == 3)

    def test_shadow(self):
        im, x, y = s.shadow_image(*self.q, (680, 105, 200, 100), 1)
        self.assertEqual(im.pixelColor(im.width() // 2, im.height() // 2).alpha(), 0)
        self.assertGreater(im.pixelColor(im.width() // 2, 100 + 72 - 16 + 4).alpha(), 40)
        self.assertLess(im.pixelColor(0, im.height() // 2).alpha(), 4)
        half = s.faint(self.q[1], im, 0.5)
        at = im.width() // 2, 100 + 72 - 16 + 4
        self.assertEqual(half.size(), im.size())
        self.assertAlmostEqual(half.pixelColor(*at).alpha(), im.pixelColor(*at).alpha() / 2, delta=2)


if __name__ == "__main__":
    unittest.main()
