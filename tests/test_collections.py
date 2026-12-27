"""The four lists and Surprise Me, on a small box in a folder: odd names, missing tags, the owner's own changes."""

import contextlib, io, json, os, random, shutil, subprocess, sys, tempfile, time, unittest
import xml.etree.ElementTree as ET
from unittest import mock
from xml.sax.saxutils import escape

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
sys.path.append(os.path.join(TOP, "collections"))
import lists, surprise
from forest import accent, menu, menu_files, online, process

SETTINGS = '<?xml version="1.0"?>\n<config>\n\t<bool name="X &amp; Y" value="true" />\n\t<string name="CollectionSystemsCustom" value="Best of N64,Best of Wii" />\n</config>\n'
ODD = "Tom & Jerry \"Fists\" <1> 'n' Fury (USA) [!].z64"


class Case(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for target, name, value in (
            (lists, "ROOT", self.root),
            (accent, "ROOT", self.root),
            (surprise, "LOCK", os.path.join(self.root, "lock")),
        ):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        if os.name == "nt":  # a quote or < cannot be in a file name there
            real, self.gone = lists.there, set()

            def there(path):
                return path not in self.gone if any(c in path for c in '"<>') else real(path)

            p = mock.patch.object(lists, "there", there)
            p.start()
            self.addCleanup(p.stop)
        self.put(lists.SETTINGS, SETTINGS)
        # no menu here
        p = mock.patch.object(menu, "ask", side_effect=OSError)
        p.start()
        self.addCleanup(p.stop)

    def put(self, path, text=""):
        path = self.root + path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def system(self, name, rows, files=True):
        """rows: (file, name, players, rating, hidden)"""

        def tag(t, v):
            return "" if v is None else "<%s>%s</%s>" % (t, escape(str(v)), t)

        self.put(
            "/userdata/roms/%s/gamelist.xml" % name,
            '<?xml version="1.0"?>\n<gameList>%s</gameList>'
            % "".join(
                "<game>"
                + tag("path", "./" + f)
                + tag("name", n)
                + tag("players", p)
                + tag("rating", r)
                + ("<hidden>true</hidden>" if h else "")
                + "</game>"
                for f, n, p, r, h in rows
            ),
        )
        for f, *_ in rows if files else ():
            if os.name != "nt" or not any(c in f for c in '"<>'):
                self.put("/userdata/roms/%s/%s" % (name, f))
        return ["/userdata/roms/%s/%s" % (name, f) for f, *_ in rows]

    def best(self, name, paths):
        self.put(lists.LISTS % ("Best of " + name), "".join(p + "\n" for p in paths))

    def choose(self, **said):
        self.put("/userdata/system/forest.json", json.dumps({"games": said}))

    def shown(self):
        return [n for n in lists.names_in(lists.read(lists.SETTINGS)) if n in lists.NAMES]

    def on(self):
        for path, text in lists.plan(True)[0].items():
            lists.write(path, text) if text is not None else os.remove(self.root + path)

    def get(self, path):
        with open(self.root + path) as f:
            return f.read()

    def small(self):
        """a box with something of everything"""
        a = self.system(
            "n64",
            (
                (ODD, "Tom & Jerry", "1-4", 0.7, 0),
                ("Kart.z64", "Kart", "1-4", 0.9, 0),
                ("Solo.z64", "Solo", "1", 1, 0),
                ("No tag.z64", None, None, None, 0),
                ("Hidden.z64", "Hidden", "1-4", 1, 1),
                ("Not best.z64", "Not best", "1-4", 1, 0),
                ("tetris (USA).z64", "The New Tetris", "1-2", "x", 0),
                ("Jet.z64", "Jet Force Gemini", "4", 1, 0),
            ),
        )
        b = self.system("gamecube", (("Kart.gcz", "Kart", "1-4", 0.8, 0), ("Three.gcz", "Three", "3", 0.75, 0)))
        c = self.system(
            "wii",
            (
                ("Side.wbfs", "Side", "1-4", 0.6, 0),
                ("Wave.wbfs", "Wave", "1-4", 1, 0),
                ("Guitar Hero 3.wbfs", "Guitar Hero III : Legends", "1-2", 0.9, 0),
            ),
        )
        self.put(lists.CONF, 'x=1\nwii["Side.wbfs"].controller_mode=side\nwii["Wave.wbfs"].tv_mode=1\n')
        d = self.system(
            "ps2",
            (
                ("Four.chd", "Four", "1-4", 1, 0),
                ("GH2.chd", "Guitar Hero II (USA)", "2", 0.9, 0),
                ("GH1.chd", "Guitar Hero", "2", 0.9, 1),
            ),
        )
        e = self.system("ports", (("CloneHero.sh", "Clone Hero", None, None, 0),))
        self.put(lists.ENTRY, "#!/bin/bash\n")
        self.best("N64", a[:5] + a[6:])
        self.best("GameCube", b)
        self.best("Wii", c)
        self.best("PS2", d)
        return a, b, c, d, e


class Lists(Case):
    def test_party(self):
        a, b, c, *_ = self.small()
        # the better Kart once; no Wave (no pad layout), no PS2; Tetris by name, though its tag says 2
        self.assertEqual(lists.party(), [a[1], b[1], a[0], c[0], a[6]])

    def test_a_wii_game_with_a_sign_that_batocera_leaves_out(self):
        self.best("Wii", self.system("wii", (("No. #1 = Fun.wbfs", "Fun", "1-4", 0.6, 0),)))
        self.put(lists.CONF, 'wii["No. 1  Fun.wbfs"].controller_mode=side\n')
        self.assertEqual(lists.party(), ["/userdata/roms/wii/No. #1 = Fun.wbfs"])

    def test_the_limit_spares_the_short_list(self):
        games = self.system(
            "n64",
            [("G%d.z64" % i, "Game %d" % i, "4", 0.9, 0) for i in range(80)] + [("p.z64", "Mario Party", None, 0.1, 0)],
        )
        self.best("N64", games)
        found = lists.party()
        self.assertEqual(len(found), 60)
        self.assertEqual(found[-1], games[-1])

    def test_guitar(self):
        *_, c, d, e = self.small()
        self.assertEqual(lists.guitar(), [e[0], d[1], c[2]])

    def test_names(self):
        self.assertEqual(
            lists.key("Pokémon XD: Gale of Darkness"), lists.key("POKEMON XD : Gale of Darkness (USA) [!]")
        )
        self.assertEqual(lists.key("Tom & Jerry"), lists.key("Tom and Jerry"))

    def test_party_json(self):
        with open(os.path.join(TOP, "collections", "party.json"), encoding="utf-8") as f:
            wish = json.load(f)
        for k in ("always", "never"):
            self.assertLessEqual(set(wish[k]), set(wish["systems"]))
        for s in wish["systems"]:
            self.assertEqual(
                {lists.key(n) for n in wish["always"].get(s, ())} & {lists.key(n) for n in wish["never"].get(s, ())},
                set(),
            )

    def test_lines_as_the_menu_writes_them(self):
        self.assertEqual(
            lists.lines("./roms/n64/a.z64\r\n# note\n\n/userdata/roms/n64/a.z64\n/userdata/roms/n64/b  .z64\n"),
            ["/userdata/roms/n64/a.z64", "/userdata/roms/n64/b  .z64"],
        )

    def test_twice_is_nothing_to_do(self):
        self.small()
        self.on()
        self.assertEqual(lists.plan(True)[0], {})
        self.assertEqual(lists.read(lists.LISTS % "Surprise Me"), lists.ENTRY + "\n")
        self.assertIn(ODD, lists.read(lists.LISTS % "Party Games"))

    def test_the_owners_changes_stay(self):
        a, b, *_ = self.small()
        self.on()
        path = lists.LISTS % "Party Games"
        now = [p for p in lists.lines(lists.read(path)) if p != a[1]] + [a[2]]
        self.put(path, "".join("." + p[len("/userdata") :] + "\n" for p in now))  # as the menu saves it
        for _ in range(3):
            self.on()
            found = lists.lines(lists.read(path))
            # the other Kart may take its place
            self.assertNotIn(a[1], found)
            self.assertIn(b[0], found)
            self.assertEqual(found[-1], a[2])
        # and changed back
        self.put(path, a[1] + "\n" + lists.read(path).replace(a[2] + "\n", ""))
        self.on()
        found = lists.lines(lists.read(path))
        self.assertIn(a[1], found)
        self.assertNotIn(a[2], found)

    def test_a_list_made_by_hand_before_us(self):
        a, *_ = self.small()
        self.put(lists.LISTS % "Guitar", a[2] + "\n")
        self.put(lists.SETTINGS, SETTINGS.replace("Best of Wii", "Best of Wii,Guitar"))
        self.on()
        self.on()
        self.assertEqual(lists.lines(lists.read(lists.LISTS % "Guitar"))[-1], a[2])
        with mock.patch.object(menu_files, "closed", lambda work: work()), contextlib.redirect_stdout(io.StringIO()):
            lists.main(["remove"])
        self.assertEqual(lists.read(lists.LISTS % "Guitar"), a[2] + "\n")
        self.assertEqual(lists.names_in(lists.read(lists.SETTINGS)), ["Best of N64", "Best of Wii", "Guitar"])
        self.assertFalse(lists.there(lists.LISTS % "Party Games"))

    def test_a_game_that_is_gone_is_not_one_taken_out(self):
        a, *_ = self.small()
        self.on()
        kart = self.root + a[1]
        path = lists.LISTS % "Party Games"
        os.rename(kart, kart + "x")
        self.on()
        self.assertNotIn(a[1], lists.lines(lists.read(path)))
        os.rename(kart + "x", kart)
        self.on()
        self.assertIn(a[1], lists.lines(lists.read(path)))

    def test_no_drive_keeps_the_lists(self):
        self.small()
        self.on()
        was = lists.read(lists.LISTS % "Party Games")
        shutil.rmtree(self.root + "/userdata/roms/n64")
        shutil.rmtree(self.root + "/userdata/roms/gamecube")
        shutil.rmtree(self.root + "/userdata/roms/wii")
        self.on()
        self.assertEqual(lists.read(lists.LISTS % "Party Games"), was)

    def test_settings(self):
        new = lists.settings(SETTINGS, True, sort=True)
        root = ET.fromstring(new)
        self.assertEqual(
            root.find("string").get("value"), "Best of N64,Best of Wii,Party Games,Guitar,Surprise Me,Online"
        )
        self.assertEqual(root.find("bool").get("name"), "X & Y")
        self.assertEqual(root.find("int").attrib, {"name": "Party Games.sort", "value": "3"})
        self.assertEqual(lists.settings(new, True, sort=True), new)
        back = ET.fromstring(lists.settings(new, False, sort=False))
        self.assertEqual([x.attrib for x in back], [x.attrib for x in ET.fromstring(SETTINGS)])
        self.assertIn("Party Games,Guitar", lists.settings(None, True))
        self.assertEqual(lists.settings(SETTINGS, False), SETTINGS)
        self.assertIn("Best of Wii,Guitar", lists.settings(new, False, ["Guitar"]))

    def test_continue_playing(self):
        """from each to each, and back to what was there before us"""
        value = lambda text: tuple(
            next((x.get("value") for x in ET.fromstring(text).iter("string") if x.get("name") == n), None)
            for n in ("CollectionSystemsAuto", "StartupSystem")
        )
        rows = lambda auto, opens: SETTINGS.replace(
            "<config>",
            "<config>"
            + "".join(
                '<string name="%s" value="%s" />' % r
                for r in (("CollectionSystemsAuto", auto), ("StartupSystem", opens))
                if r[1]
            ),
        )
        for before, with_ in (
            ((None, None), "all,favorites,recent"),
            (("all,favorites", "snes"), "all,favorites,recent"),
            (("all", None), "all,recent"),
            (("recent,all", "recent"), "recent,all"),
        ):
            text = rows(*before)
            state = {"as": "no"}
            home = tuple(b if b != "all,favorites" else None for b in before[:1]) + before[1:]
            for to in ("shown", "start", "shown", "no", "start", "no", "shown", "start", "no"):
                text, state = lists.last_games(text, state, to)
                want = {"no": home, "shown": (with_, before[1]), "start": (with_, "recent")}[to]
                self.assertEqual(value(text), want, (before, to))
                self.assertEqual(state["as"], to)
        # chosen in the menu since
        text, state = lists.last_games(rows(None, "snes"), {"as": "no"}, "start")
        text, state = lists.last_games(text.replace('value="recent"', 'value="nes"'), state, "shown")
        self.assertEqual(value(text)[1], "nes")

    def test_a_start_that_was_yours_stays(self):
        self.small()
        self.put(
            lists.SETTINGS,
            lists.read(lists.SETTINGS).replace("</config>", '<string name="StartupSystem" value="recent" /></config>'),
        )
        self.on()
        with contextlib.redirect_stdout(io.StringIO()):
            files = lists.plan(False, True)[0]
        self.assertIn('name="StartupSystem" value="recent"', files.get(lists.SETTINGS, lists.read(lists.SETTINGS)))

    def test_the_menu_opens_where_you_want(self):
        starts = lambda: 'name="StartupSystem" value="recent"' in lists.read(lists.SETTINGS)
        has = lambda: "recent" in lists.read(lists.SETTINGS)
        self.small()
        self.on()
        self.assertTrue(has())
        self.assertFalse(starts())
        self.choose(continue_playing="start")
        self.on()
        self.assertTrue(starts())
        self.assertEqual(lists.plan(True)[0], {})
        self.choose(continue_playing="shown")
        self.on()
        self.assertFalse(starts())
        self.assertEqual(lists.plan(True)[0], {})
        self.setUp()
        self.small()
        self.choose(continue_playing="no")
        self.on()
        self.assertFalse(has())

    def test_from_a_version_that_did_not_ask(self):
        """the menu opened on the list then: it goes on so, and can be changed from now on"""
        for old in (True, "ours"):
            self.setUp()
            self.small()
            self.choose(continue_playing="start")
            self.on()
            os.remove(self.root + "/userdata/system/forest.json")
            was = json.loads(lists.read(lists.STATE))
            del was["last"]
            self.put(lists.STATE, json.dumps({**was, "playing": old}))
            text = lists.read(lists.SETTINGS)
            with (
                mock.patch.object(menu_files, "closed", lambda work: work()),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                lists.main(["on"])
            self.assertEqual(lists.read(lists.SETTINGS), text)
            self.assertEqual(
                json.loads(self.get("/userdata/system/forest.json")), {"games": {"continue_playing": "start"}}
            )
            self.choose(continue_playing="shown")
            self.on()
            self.assertNotIn("StartupSystem", lists.read(lists.SETTINGS))

    def test_no_and_then_yes(self):
        self.small()
        self.choose(continue_playing="no")
        self.on()
        self.assertNotIn("recent", lists.read(lists.SETTINGS))
        self.choose(continue_playing="start")
        self.on()
        self.assertIn('name="StartupSystem" value="recent"', lists.read(lists.SETTINGS))

    def test_each_list_by_itself(self):
        self.small()
        self.on()
        self.assertEqual(self.shown(), ["Party Games", "Guitar", "Surprise Me"])
        all_ = {n: lists.read(lists.LISTS % n) for n in self.shown()}
        for keep in (("party",), ("guitar", "surprise"), (), ("party", "guitar", "surprise", "online")):
            self.choose(lists=keep)
            self.on()
            names = [n for n in lists.NAMES if lists.SHORT[n] in keep and n != "Online"]
            self.assertEqual(sorted(self.shown()), sorted(names))
            self.assertEqual(lists.plan(True)[0], {}, keep)
            for n in all_:
                self.assertEqual(lists.read(lists.LISTS % n), all_[n] if n in names else None, (keep, n))
            entry = next(
                (
                    g
                    for g in ET.fromstring(lists.read("/userdata/roms/ports/gamelist.xml")).iter("game")
                    if g.findtext("name") == "Surprise Me"
                ),
                None,
            )
            self.assertEqual(entry is not None and entry.findtext("hidden") != "true", "surprise" in keep)

    def test_a_list_that_goes_leaves_what_is_yours(self):
        self.small()
        self.on()
        mine = "/userdata/roms/n64/Solo.z64"
        self.put(lists.LISTS % "Guitar", lists.read(lists.LISTS % "Guitar") + mine + "\n")
        self.choose(lists=["party"])
        self.on()
        self.assertEqual(lists.lines(lists.read(lists.LISTS % "Guitar")), [mine])
        self.assertIn("Guitar", self.shown())

    def test_real_remotes(self):
        """then no Wii game needs a layout for a pad"""
        self.small()
        wave = "/userdata/roms/wii/Wave.wbfs"
        self.assertNotIn(wave, lists.party())
        self.put(lists.CONF, lists.read(lists.CONF) + "wii.emulatedwiimotes=0\n")
        self.assertIn(wave, lists.party())

    def test_party_games_of_your_own(self):
        self.small()
        self.put(
            "/userdata/system/collections/party-own.json", json.dumps({"always": {"n64": ["Solo"]}, "most": "many"})
        )
        self.assertIn("/userdata/roms/n64/Solo.z64", lists.party())
        self.assertEqual(lists.wishes()["most"], 60)
        self.put("/userdata/system/collections/party-own.json", "{")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertNotIn("/userdata/roms/n64/Solo.z64", lists.party())
        self.assertIn("party-own.json", err.getvalue())

    def test_without_lists_named_best_of(self):
        """a box of somebody else: favourites, else what is rated well, else all"""
        rows = [("G%d.z64" % i, "G%d" % i, "1-4", r, 0) for i, r in enumerate((0.9, 0.8, 0.3, 0.1))]
        paths = self.system("n64", rows)
        self.assertEqual(lists.good(), paths[:2])
        self.assertEqual(set(lists.party()), set(paths[:2]))
        text = lists.read("/userdata/roms/n64/gamelist.xml")
        few = text.replace("<name>G3</name>", "<name>G3</name><favorite>true</favorite>")
        self.put("/userdata/roms/n64/gamelist.xml", few)
        self.assertEqual(lists.good(), paths[:2])
        self.choose(surprise_from="favorites")
        self.assertEqual(lists.good(), paths[3:])
        self.choose(surprise_from="all")
        self.assertEqual(lists.good(), paths)
        self.choose(surprise_from="best of")
        self.assertEqual(lists.good(), [])
        self.choose()
        self.put("/userdata/roms/n64/gamelist.xml", text.replace("</name>", "</name><favorite>true</favorite>"))
        lists.ENOUGH, old = 3, lists.ENOUGH
        self.addCleanup(setattr, lists, "ENOUGH", old)
        self.assertEqual(lists.good(), paths)
        self.put("/userdata/roms/n64/gamelist.xml", text.replace("<rating>", "<x>").replace("</rating>", "</x>"))
        self.assertEqual(lists.good(), paths)

    def test_the_menu_opens_there_until_you_say_otherwise(self):
        self.small()
        self.choose(continue_playing="start")
        self.on()
        text = lists.read(lists.SETTINGS)
        self.assertIn('name="StartupSystem" value="recent"', text)
        self.put(
            lists.SETTINGS, text.replace('name="StartupSystem" value="recent"', 'name="StartupSystem" value="snes"')
        )
        self.on()
        self.assertIn('name="StartupSystem" value="snes"', lists.read(lists.SETTINGS))

    def test_the_order_is_set_once(self):
        self.small()
        self.on()
        self.assertIn("Party Games.sort", lists.read(lists.SETTINGS))
        # by name again: the menu then writes no order
        self.put(lists.SETTINGS, lists.settings(lists.read(lists.SETTINGS), True, sort=False, empty=["Online"]))
        self.assertEqual(lists.plan(True)[0], {})

    def test_entry(self):
        old = "<gameList><game><path>./A.sh</path><name>A &amp; B</name><playcount>3</playcount></game></gameList>"
        new = lists.entry(old, True)
        games = ET.fromstring(new).findall("game")
        self.assertEqual([g.findtext("name") for g in games], ["A & B", "Surprise Me"])
        self.assertEqual(games[0].findtext("playcount"), "3")
        self.assertEqual(lists.entry(new, True), new)
        off = lists.entry(new, False)
        self.assertEqual(ET.fromstring(off).findall("game")[1].findtext("hidden"), "true")
        self.assertEqual(lists.entry(off, False), off)
        self.assertIsNone(ET.fromstring(lists.entry(off, True)).findall("game")[1].find("hidden"))
        self.assertEqual(len(ET.fromstring(lists.entry(off, False, True)).findall("game")), 1)

    def test_off_and_remove(self):
        self.small()
        self.on()
        with mock.patch.object(menu_files, "closed", lambda work: work()), contextlib.redirect_stdout(io.StringIO()):
            lists.main(["off"])
            self.assertNotIn("Guitar", lists.read(lists.SETTINGS))
            self.assertTrue(lists.there(lists.LISTS % "Guitar"))
            lists.main(["remove"])
            self.assertFalse(lists.there(lists.LISTS % "Guitar"))
            self.assertFalse(lists.there(lists.STATE))
            self.assertTrue(lists.there(lists.LISTS % "Best of N64"))

    def online(self, *programs):
        for path in lists.NEEDS:
            with open(TOP + "/collections/ports/" + os.path.basename(path)) as f:
                self.put(path, f.read())
        for path in programs or lists.NEEDS.values():
            self.put(path)
        self.put(
            lists.ROMS + "/ports/gamelist.xml",
            "<gameList><game><path>./CloneHero.sh</path><name>Clone Hero</name></game><game><path>./Slippi.sh</path><name>Slippi</name><playcount>3</playcount></game></gameList>",
        )

    def net(self):
        return [p for p in lists.NEEDS if p != lists.COUCH]

    def port(self, file, tag):
        return next(
            g
            for g in ET.fromstring(lists.read(lists.ROMS + "/ports/gamelist.xml")).findall("game")
            if g.findtext("path") == "./" + file
        ).findtext(tag)

    def test_online(self):
        self.online()
        self.on()
        self.assertEqual(lists.lines(lists.read(lists.LISTS % "Online")), self.net())
        self.assertEqual(lists.plan(True)[0], {})
        self.assertIn("Online", lists.names_in(lists.read(lists.SETTINGS)))
        for path, card in lists.CARDS.items():
            if path in lists.NEEDS:
                self.assertEqual(
                    [self.port(os.path.basename(path), t) for t in (*card, "favorite", "hidden")],
                    [*card.values(), "true", None],
                )
        self.assertEqual([os.path.basename(p) for p in self.net()], list(online.FILES))
        self.assertEqual(sorted(self.net(), key=lambda p: lists.CARDS[p]["sortname"]), self.net())
        self.assertEqual(self.port("Slippi.sh", "playcount"), "3")
        self.assertIsNone(self.port("CloneHero.sh", "favorite"))

    def test_project_plus_without_the_internet(self):
        """an entry of its own: the first party game, not in the list Online, and not a game that the quick panel leaves
        running"""
        self.online()
        self.on()
        party, net = (lists.lines(lists.read(lists.LISTS % n)) for n in ("Party Games", "Online"))
        self.assertEqual(party[0], lists.COUCH)
        self.assertNotIn(lists.COUCH, net)
        self.assertEqual(
            (
                self.port("Project+.sh", "name"),
                self.port("Project+.sh", "players"),
                self.port("Project+.sh", "favorite"),
            ),
            ("Project+", "1-4", "true"),
        )
        self.assertFalse(online.is_one("ports", lists.COUCH))
        os.remove(self.root + lists.NEEDS[lists.COUCH])
        self.on()
        self.assertNotIn(lists.COUCH, lists.lines(lists.read(lists.LISTS % "Party Games")))
        self.assertEqual(self.port("Project+.sh", "hidden"), "true")

    def test_party_games_stay_when_the_drive_is_missing(self):
        """the consoles' folders are not there for once, Project+ is"""
        self.small()
        self.online()
        self.on()
        path = lists.LISTS % "Party Games"
        before = lists.lines(lists.read(path))
        self.assertGreater(len(before), 3)
        for system in ("n64", "gamecube", "wii", "snes", "dreamcast"):
            shutil.rmtree(self.root + lists.ROMS + "/" + system, True)
        self.on()
        self.assertEqual(lists.lines(lists.read(path)), before)

    def test_a_file_of_somebody_else(self):
        """with the name of one of ours: neither hidden, nor given our pictures"""
        ports = lists.ROMS + "/ports/gamelist.xml"
        self.small()
        self.put(lists.ROMS + "/ports/Slippi.sh", "#!/bin/bash\nexec flatpak run mine\n")
        self.put(ports, "<gameList><game><path>./Slippi.sh</path><name>Mine</name></game></gameList>")
        self.on()
        row = next(g for g in ET.fromstring(lists.read(ports)) if g.findtext("path") == "./Slippi.sh")
        self.assertEqual({x.tag: x.text for x in row}, {"path": "./Slippi.sh", "name": "Mine"})
        self.assertNotIn("Online", self.shown())
        self.remove()
        self.assertIn("<name>Mine</name>", lists.read(ports))

    def test_when_the_feature_online_goes(self):
        self.small()
        self.online()
        self.on()
        self.assertIn("Online", self.shown())
        for path in lists.NEEDS:
            os.remove(self.root + path)
        self.on()
        self.assertNotIn("Online", self.shown())
        self.assertNotIn("20XX", lists.read(lists.ROMS + "/ports/gamelist.xml"))
        self.assertIsNone(self.port("Slippi.sh", "favorite"))
        self.assertEqual(self.port("Slippi.sh", "playcount"), "3")
        self.assertEqual(lists.plan(True)[0], {})

    def test_nothing_to_pick_from(self):
        """no games, no Surprise Me"""
        self.put(lists.ENTRY, "#!/bin/bash\n")
        self.on()
        self.assertEqual(self.shown(), [])
        self.assertIsNone(lists.read(lists.ROMS + "/ports/gamelist.xml"))
        self.system("nes", (("A.zip", "A", "1", 0.1, 0),))
        self.on()
        self.assertEqual(self.shown(), ["Surprise Me"])

    def test_the_last_games_go_too(self):
        """the list that we have added goes with us; one that was there stays"""
        for before in (None, "all,favorites,recent", "all"):
            self.setUp()
            self.small()
            text = lists.read(lists.SETTINGS)
            if before:
                self.put(
                    lists.SETTINGS,
                    text.replace("</config>", '<string name="CollectionSystemsAuto" value="%s" /></config>' % before),
                )
            for path, new in lists.plan(True)[0].items():
                lists.write(path, new) if new is not None else os.remove(self.root + path)
            self.assertIn("recent", lists.read(lists.SETTINGS))
            self.remove()
            row = next(
                (
                    x.get("value")
                    for x in ET.fromstring(lists.read(lists.SETTINGS)).iter("string")
                    if x.get("name") == "CollectionSystemsAuto"
                ),
                None,
            )
            self.assertEqual(row, before)

    def test_online_without_a_program(self):
        slippi, *_, pack = self.net()
        self.online(lists.NEEDS[slippi])
        self.on()
        path = lists.LISTS % "Online"
        self.assertEqual(lists.lines(lists.read(path)), [slippi])
        self.assertEqual(
            (self.port("20XX.sh", "hidden"), self.port("20XX.sh", "favorite"), self.port("Slippi.sh", "hidden")),
            ("true", None, None),
        )
        self.put(lists.NEEDS[pack])
        self.on()
        self.assertEqual(lists.lines(lists.read(path)), [slippi, pack])
        self.assertEqual((self.port("20XX.sh", "hidden"), self.port("20XX.sh", "favorite")), (None, "true"))
        for p in (slippi, pack):
            os.remove(self.root + lists.NEEDS[p])
        self.on()
        self.assertEqual(lists.lines(lists.read(path)), [])
        self.assertEqual(self.port("Slippi.sh", "hidden"), "true")
        self.assertNotIn("Online", lists.names_in(lists.read(lists.SETTINGS)))
        self.assertEqual(lists.plan(True)[0], {})

    def test_online_favourites_once(self):
        self.online()
        self.on()
        ports = lists.ROMS + "/ports/gamelist.xml"
        for gone in ("", "<favorite>false</favorite>"):
            self.put(ports, lists.read(ports).replace("<favorite>true</favorite>", gone, 1))
            self.on()
            self.assertEqual(lists.read(ports).count("<favorite>true</favorite>"), 4)
            self.put(ports, lists.read(ports).replace("<favorite>false</favorite>", ""))
            self.put(
                ports,
                lists.read(ports).replace(
                    "<playcount>3</playcount>", "<playcount>3</playcount><favorite>true</favorite>"
                ),
            )

    def test_online_the_owners_changes_stay(self):
        self.online()
        slippi = next(iter(lists.NEEDS))
        path, ports = lists.LISTS % "Online", lists.ROMS + "/ports/gamelist.xml"
        self.put(path, slippi + "\n")
        self.put(lists.LISTS % "Guitar", "")
        self.on()
        self.put(lists.LISTS % "Guitar", slippi + "\n")
        # out, and in again
        whole = lists.read(path)
        self.put(path, whole.replace(slippi + "\n", ""))
        self.on()
        self.assertNotIn(slippi, lists.read(path))
        self.put(path, whole)
        self.on()
        self.assertIn(slippi, lists.read(path))
        self.put(
            ports,
            lists.read(ports).replace("<playcount>3</playcount>", "<playcount>3</playcount><hidden>true</hidden>"),
        )
        self.on()
        self.assertEqual(self.port("Slippi.sh", "hidden"), "true")
        os.remove(self.root + lists.NEEDS[slippi])
        self.on()
        self.assertNotIn(slippi, lists.read(path))
        self.put(lists.NEEDS[slippi])
        self.on()
        self.assertIn(slippi, lists.read(path))
        self.assertIsNone(self.port("Slippi.sh", "hidden"))
        self.remove()
        self.assertEqual((lists.read(path), lists.read(lists.LISTS % "Guitar")), (slippi + "\n",) * 2)

    def test_online_off_and_remove(self):
        self.online()
        self.on()
        with mock.patch.object(menu_files, "closed", lambda work: work()), contextlib.redirect_stdout(io.StringIO()):
            lists.main(["off"])
        self.assertIsNone(self.port("Slippi.sh", "hidden"))
        self.assertNotIn("Online", lists.names_in(lists.read(lists.SETTINGS)))
        self.on()
        self.remove()
        self.assertEqual(
            {
                g.findtext("path"): {x.tag: x.text for x in g}
                for g in ET.fromstring(lists.read(lists.ROMS + "/ports/gamelist.xml"))
            },
            {
                "./CloneHero.sh": {"path": "./CloneHero.sh", "name": "Clone Hero"},
                "./Slippi.sh": {"path": "./Slippi.sh", "playcount": "3"},
            },
        )
        self.assertFalse(lists.there(lists.LISTS % "Online"))

    def test_online_remove_keeps_the_owners_row(self):
        self.online()
        ports = lists.ROMS + "/ports/gamelist.xml"
        mine = "<name>My Slippi</name><desc>Mine.</desc><playcount>3</playcount><gametime>90</gametime><favorite>true</favorite>"
        # "on" never ran
        self.put(ports, lists.read(ports).replace("<name>Slippi</name><playcount>3</playcount>", mine))
        self.remove()
        self.assertEqual(
            [self.port("Slippi.sh", t) for t in ("name", "desc", "playcount", "gametime", "favorite")],
            ["My Slippi", "Mine.", "3", "90", "true"],
        )

    def test_online_after_the_first_three(self):
        """a box that has the three lists already, and a list Online of the owner's"""
        a, *_ = self.small()
        self.on()
        was = json.loads(lists.read(lists.STATE))
        del was["Online"], was["marked"]
        self.put(lists.STATE, json.dumps(was))
        self.put(lists.LISTS % "Online", a[2] + "\n")
        self.online()
        self.on()
        self.assertEqual(lists.lines(lists.read(lists.LISTS % "Online")), [*self.net(), a[2]])
        self.remove()
        self.assertEqual(lists.read(lists.LISTS % "Online"), a[2] + "\n")

    def remove(self):
        with mock.patch.object(menu_files, "closed", lambda work: work()), contextlib.redirect_stdout(io.StringIO()):
            lists.main(["remove"])

    def test_remove_without_a_state_leaves_the_owners_list(self):
        a, *_ = self.small()
        own = "# mine\n" + a[2] + "\n"
        self.put(lists.LISTS % "Guitar", own)
        shown = SETTINGS.replace("Best of Wii", "Best of Wii,Guitar")
        self.put(lists.SETTINGS, shown)
        self.remove()
        self.assertEqual((lists.read(lists.LISTS % "Guitar"), lists.read(lists.SETTINGS)), (own, shown))
        # twice
        self.on()
        self.remove()
        self.assertEqual(lists.read(lists.LISTS % "Guitar"), own)
        self.remove()
        self.assertEqual(lists.read(lists.LISTS % "Guitar"), own)

    def test_what_was_taken_out_stays_out_after_all_was_removed(self):
        """forest remove, and forest back"""
        a, b, *_ = self.small()
        slippi = next(p for p in lists.NEEDS if p.endswith("/Slippi.sh"))
        self.put(slippi, "#!/bin/bash\nexec %s\n" % lists.NEEDS[slippi])
        self.put(lists.NEEDS[slippi])
        self.on()
        path = lists.LISTS % "Party Games"
        self.assertIn(a[1], lists.lines(lists.read(path)))
        self.put(path, "".join(p + "\n" for p in lists.lines(lists.read(path)) if p != a[1]))
        ports = lists.ROMS + "/ports/gamelist.xml"
        self.assertIn(slippi, lists.favorites("ports"))
        self.put(ports, lists.read(ports).replace("<favorite>true</favorite>", ""))
        self.remove()
        self.assertFalse(lists.there(lists.STATE))
        for _ in range(2):
            self.on()
            self.assertNotIn(a[1], lists.lines(lists.read(path)))
            self.assertNotIn(slippi, lists.favorites("ports"), "the owner had taken the star away")
            self.assertFalse(lists.there(lists.TAKEN), "from here on the list itself knows it")
        self.assertEqual(lists.plan(True)[0], {})
        # nothing was taken out: nothing is left behind, and a file that says nothing does no harm
        self.put(path, lists.read(path) + a[1] + "\n")
        self.put(ports, lists.read(ports).replace("<name>Slippi", "<favorite>true</favorite><name>Slippi"))
        self.on()
        self.remove()
        self.assertFalse(lists.there(lists.TAKEN), lists.read(lists.TAKEN))
        for text in (
            "",
            "[]",
            '{"out": 3}',
            "{",
            '{"out": {"Party Games": [[], 3]}, "unmarked": [3, {}]}',
            '{"out": {"Party Games": 3}, "unmarked": []}',
            '{"out": [], "unmarked": null}',
        ):
            self.put(lists.TAKEN, text)
            self.on()
            self.assertIn(a[1], lists.lines(lists.read(path)))
            self.remove()

    def test_what_was_taken_out_waits_for_its_list(self):
        """while the list is not chosen, also over a removal of everything"""
        a, *_ = self.small()
        self.on()
        path = lists.LISTS % "Party Games"
        self.put(path, "".join(p + "\n" for p in lists.lines(lists.read(path)) if p != a[1]))
        real = lists.chosen.get
        without = lambda name: [n for n in real(name) if n != "party"] if name == "lists" else real(name)
        for way in "chosen again", "removed", "removed first":
            with self.subTest(way):
                if way == "removed first":
                    self.remove()
                with mock.patch.object(lists.chosen, "get", without):
                    self.on()
                    self.assertEqual(lists.taken()["out"], {"Party Games": [a[1]]})
                    self.assertEqual(lists.plan(True)[0], {})
                if way == "removed":
                    self.remove()
                self.on()
                self.assertNotIn(a[1], lists.lines(lists.read(path)))
                self.assertFalse(lists.there(lists.TAKEN))

    def test_a_star_that_was_taken_away_waits_for_its_game(self):
        """the feature online comes back a week after the lists"""
        self.small()
        slippi = next(p for p in lists.NEEDS if p.endswith("/Slippi.sh"))
        start = "#!/bin/bash\nexec %s\n" % lists.NEEDS[slippi]
        self.put(slippi, start)
        self.put(lists.NEEDS[slippi])
        self.on()
        ports = lists.ROMS + "/ports/gamelist.xml"
        self.put(ports, lists.read(ports).replace("<favorite>true</favorite>", ""))
        self.remove()
        os.remove(lists.ROOT + slippi)
        for _ in range(2):
            self.on()
            self.assertEqual(lists.taken()["unmarked"], [slippi])
        self.remove()
        self.assertEqual(lists.taken()["unmarked"], [slippi])
        self.on()
        self.put(slippi, start)
        self.on()
        self.assertNotIn(slippi, lists.favorites("ports"))
        self.assertFalse(lists.there(lists.TAKEN))
        self.assertEqual(lists.plan(True)[0], {})

    def test_one_bad_sign_does_not_cost_a_console(self):
        a, *_ = self.small()
        file = lists.ROMS + "/n64/gamelist.xml"
        found = lists.party()
        self.put(file, lists.read(file).replace("Tom &amp; Jerry", "Tom & Jerry").replace("Solo", "So&#11;lo"))
        self.assertEqual(lists.party(), found)

    def test_a_list_is_read_once(self):
        """a plan asks for the same lists many times, and the menu is closed meanwhile"""
        self.small()
        read = []
        real = lists.gamelist.games
        with mock.patch.object(lists.gamelist, "games", lambda path: (read.append(path), real(path))[1]):
            lists._rows.clear()
            lists.plan(True)
            self.assertEqual(len(read), len(set(read)), read)
            # the menu has written it anew
            self.put(lists.ROMS + "/n64/gamelist.xml", "<gameList/>")
            self.assertEqual(lists.games("n64"), {})

    def test_a_list_of_ports_that_cannot_be_read(self):
        """a bare & or a byte of another age in it: it stays as it is, that is said once, and all else goes on"""
        self.small()
        self.put(lists.ENTRY)
        ports = self.root + "/userdata/roms/ports/gamelist.xml"
        for text in (
            b"<gameList><game><path>./x.sh</path><name>Tom & Jerry</name></game></gameList>",
            b"<gameList><game><path>./x.sh</path><name>Pok\xe9</name></game></gameList>",
        ):
            os.makedirs(os.path.dirname(ports), exist_ok=True)
            lists.warn.cache_clear()
            out = io.StringIO()
            with open(ports, "wb") as f:
                f.write(text)
            with contextlib.redirect_stderr(out):
                self.on()
                self.assertEqual(self.shown(), [n for n in lists.NAMES if n in self.shown()])
                [lists.plan(False, True) for _ in range(3)]
                self.assertNotIn(ports, lists.plan(False, True)[0])
            self.assertEqual(out.getvalue().count("cannot be read"), 1)
            with open(ports, "rb") as f:
                self.assertEqual(f.read(), text)

    def test_remove_keeps_games_added_since(self):
        a, *_ = self.small()
        self.put(lists.LISTS % "Guitar", a[2] + "\n")
        self.on()
        for name in ("Guitar", "Party Games"):
            self.put(lists.LISTS % name, lists.read(lists.LISTS % name) + "./roms/n64/Not best.z64\n")
        self.remove()
        self.assertEqual(lists.read(lists.LISTS % "Guitar"), a[2] + "\n" + a[5] + "\n")
        self.assertEqual(lists.read(lists.LISTS % "Party Games"), a[5] + "\n")
        self.assertEqual(
            lists.names_in(lists.read(lists.SETTINGS)), ["Best of N64", "Best of Wii", "Party Games", "Guitar"]
        )
        self.assertFalse(lists.there(lists.LISTS % "Surprise Me"))
        self.assertFalse(lists.there(lists.STATE))

    def test_a_held_start_is_busy(self):
        with (
            mock.patch.object(process, "busy", lambda: False),
            mock.patch.object(process, "find", lambda names, first: "9" if b"card.py" in names else None),
        ):
            self.assertTrue(menu_files.busy())
        with mock.patch.object(process, "busy", lambda: False), mock.patch.object(process, "find", lambda *a: None):
            self.assertFalse(menu_files.busy())

    def test_6000_games(self):
        games = self.system(
            "n64", [("Game %d (USA).z64" % i, "Game & %d" % i, "1-4", i / 6000, 0) for i in range(6000)], files=False
        )
        self.best("N64", games)
        with mock.patch.object(lists, "there", lambda p: True):
            start = time.perf_counter()
            self.assertEqual(lists.party()[0], games[-1])
            self.assertLess(time.perf_counter() - start, 3)

    def test_check_changes_nothing(self):
        self.small()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(lists, "write", side_effect=AssertionError):
            lists.main(["check"])
        self.assertIn("Party Games: 5", out.getvalue())


class Closed(Case):
    """the menu is closed before the work and started again after it, whatever happens"""

    def run_it(self, work, pids, busy=False, flag=True):
        done = []
        pids = iter(pids)
        waits = os.path.join(self.root, "waits")
        if flag:
            self.put("/waits")
        with (
            mock.patch.object(menu_files, "busy", lambda: busy),
            mock.patch.object(process, "menu", lambda: next(pids)),
            mock.patch.object(menu_files.signal, "signal"),
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(menu_files.subprocess, "run", lambda words, **_: done.append(words[1])),
            mock.patch.object(menu_files, "WAITS", waits),
            mock.patch.object(menu_files, "answers", lambda: True),
            mock.patch.object(menu_files, "guard", lambda: lambda: None),
        ):
            try:
                menu_files.closed(lambda: work(done), 1, lambda s: None)
            except (SystemExit, ValueError) as e:
                done.append(type(e).__name__)
        return done

    def test_order(self):
        self.assertEqual(
            self.run_it(lambda d: d.append("work"), ["5", "5", None, None, "6"]), ["suspend", "work", "resume"]
        )

    def test_an_error_still_starts_it(self):
        self.assertEqual(self.run_it(lambda d: int("x"), ["5", None, "6"]), ["suspend", "resume", "ValueError"])

    def test_not_open(self):
        self.assertEqual(self.run_it(lambda d: d.append("work"), [None]), ["work"])

    def test_does_not_close(self):
        self.assertEqual(self.run_it(lambda d: d.append("work"), ["5"] * 9), ["suspend", "SystemExit"])

    def test_closes_at_the_last_moment(self):
        self.assertEqual(
            self.run_it(lambda d: d.append("work"), ["5"] * 6 + ["6"], flag=False), ["suspend", "resume", "SystemExit"]
        )

    def test_asks_again_until_it_is_there(self):
        self.assertEqual(
            self.run_it(lambda d: d.append("work"), ["5", None] + [None] * 50 + ["6"]),
            ["suspend", "work", "resume", "resume"],
        )

    def test_a_game_runs(self):
        self.assertEqual(self.run_it(lambda d: d.append("work"), ["5"], True), ["SystemExit"])


BOX = """#!/bin/sh
# Batocera's service and what starts the menu, in short. The menu is a sleep with its name
cd "$(dirname "$0")" || exit 1
case $1 in
    loop) while [ -e on ]; do [ -e slow ] && sleep 2; bash -c 'exec -a emulationstation sleep 60'; [ -e please ] && rm -f please && read -r _ < fifo; done ;;
    suspend) touch please; pkill -x -f "emulationstation 60" ;;
    resume) echo resume > fifo ;;
esac
"""


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("pidof"), "needs Linux")
class Killed(unittest.TestCase):
    """real processes: whatever becomes of the program, the menu is there again"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        os.mkfifo(self.d + "/fifo")
        open(self.d + "/on", "w").close()
        with open(self.d + "/service", "w") as f:
            f.write(BOX)
        os.chmod(self.d + "/service", 0o755)
        self.box = subprocess.Popen([self.d + "/service", "loop"], start_new_session=True)
        self.addCleanup(self.end)
        self.until(self.up)

    def end(self):
        os.remove(self.d + "/on")
        os.killpg(self.box.pid, 9)
        self.box.wait()

    def up(self):
        return (
            subprocess.run(
                ["pgrep", "-g", str(self.box.pid), "-f", "^emulationstation 60"], stdout=subprocess.DEVNULL
            ).returncode
            == 0
        )

    def until(self, what):
        end = time.monotonic() + 8
        while not what():
            self.assertLess(time.monotonic(), end)
            time.sleep(0.05)

    def run_it(self, seconds):
        code = (
            "import sys, time; sys.path[:0] = sys.argv[1:3]; from forest import accent, menu_files as m; d = sys.argv[3]; m.SERVICE, m.WAITS, accent.ROOT, m.busy, m.answers = d + '/service', d + '/please', d, lambda: False, lambda: True\n"
            "real = m.guard; m.guard = lambda: real(.5)\ndef work(): print('work', flush=True); time.sleep(float(sys.argv[4]))\nm.closed(work)"
        )
        x = subprocess.Popen(
            [sys.executable, "-c", code, TOP, TOP + "/collections", self.d, str(seconds)],
            stdout=subprocess.PIPE,
            start_new_session=True,
        )
        self.addCleanup(x.stdout.close)
        return x

    def test_killed_while_the_menu_is_closed(self):
        x = self.run_it(60)
        x.stdout.readline()
        self.assertFalse(self.up())
        x.kill()
        x.wait()
        self.until(self.up)

    def test_a_menu_that_takes_long(self):
        """a second "resume" finds nobody that listens: it must not stay and start the menu again when Kodi has closed
        it"""
        x = self.run_it(60)
        x.stdout.readline()
        open(self.d + "/slow", "w").close()
        x.kill()
        x.wait()
        self.until(self.up)
        left = lambda: (
            subprocess.run(["pgrep", "-f", self.d + "/service resume"], stdout=subprocess.DEVNULL).returncode == 0
        )
        time.sleep(1.2)
        self.assertFalse(left())

    def test_all_goes_well(self):
        x = self.run_it(0.1)
        self.assertEqual(x.wait(9), 0)
        self.assertTrue(self.up())

    def test_two_at_once(self):
        a = self.run_it(1)
        a.stdout.readline()
        b = self.run_it(0)
        self.assertIn(b"waiting", b.stdout.readline())
        self.assertEqual(b.stdout.readline(), b"work\n")
        a.wait(2)
        b.wait(9)
        self.assertTrue(self.up())


class Surprise(Case):
    def test_pick(self):
        a, *_ = self.small()
        pool = lists.best_of()
        self.assertIn(a[4], pool)
        rng = random.Random(1)
        seen = {surprise.pick(pool, {a[1]}, rng)[0] for _ in range(300)}
        self.assertNotIn(a[4], seen)
        self.assertNotIn(a[1], seen)
        self.assertIn(a[0], seen)
        self.assertEqual(seen, set(pool) - {a[1], a[4], "/userdata/roms/ps2/GH1.chd"})
        self.assertIsNone(surprise.pick([a[4], "/userdata/roms/n64/gone.z64", "/etc/passwd"], set()))

    def test_hidden_just_now(self):
        a, *_ = self.small()
        rows = json.dumps([{"path": a[0], "hidden": "true"}, {"path": a[1], "hidden": "false"}])
        with mock.patch.object(menu, "ask", lambda path: rows):
            self.assertIsNone(surprise.pick([a[0]], set()))
            self.assertEqual(surprise.pick([a[1]], set())[1], "Kart")

    def test_played(self):
        rows = [
            {"path": "/userdata/roms/n64/%d" % i, "lastplayed": "202612%02dT000000" % (i + 1)} for i in range(25)
        ] + [{"path": lists.ENTRY, "lastplayed": "20270101T000000"}, {"path": "/x"}]
        with mock.patch.object(menu, "ask", lambda path: json.dumps(rows)):
            found = surprise.played()
        self.assertEqual((len(found), found[0], found[-1]), (20, "/userdata/roms/n64/24", "/userdata/roms/n64/5"))
        self.put(
            "/userdata/roms/n64/gamelist.xml",
            "<gameList><game><path>./a</path><lastplayed>20260101T000000</lastplayed></game><game><path>./b</path></game></gameList>",
        )
        self.best("N64", ["/userdata/roms/n64/a", "/userdata/roms/n64/b"])
        with mock.patch.object(menu, "ask", side_effect=OSError):
            self.assertEqual(surprise.played(), ["/userdata/roms/n64/a"])

    def go(self, *words, runs=False, kodi=False, starts=True, card=False):
        """(what was sent to the menu, what was said)"""
        sent, out, box = [], io.StringIO(), {"game": runs}

        def ask(path, data=None, timeout=10):
            if data is None:
                return "[]"
            sent.append((path, data))
            box["game"] = starts
            return ""

        def find(names, first):
            return "9" if (kodi if names == process.KODI else card if names == (b"card.py",) else box["game"]) else None

        def kill(words, **_):
            sent.append(words[1])
            box["game"] = False

        with (
            mock.patch.object(menu, "ask", ask),
            mock.patch.object(menu, "running", lambda: {} if box["game"] else None),
            mock.patch.object(process, "find", find),
            mock.patch.object(process, "busy", lambda: box["game"] or kodi),
            mock.patch.object(process, "only_copy", lambda p: True),
            mock.patch.object(surprise.subprocess, "run", kill),
            mock.patch.object(surprise, "started", lambda: box["game"]),
            contextlib.redirect_stdout(out),
        ):
            try:
                surprise.main(list(words))
            except SystemExit as e:
                out.write(str(e))
        return sent, out.getvalue().strip()

    def test_start(self):
        self.small()
        sent, said = self.go()
        self.assertEqual(sent[0][0], "/launch")
        self.assertIn(sent[0][1], lists.best_of())
        self.assertTrue(said)
        self.assertEqual(surprise.picks(), [sent[0][1]])

    def test_never_the_same_again(self):
        self.small()
        n = len({p for p in lists.best_of() if surprise.pick([p], set())})
        got = [self.go()[0][0][1] for _ in range(n)]
        # all played: then any but the last
        self.assertEqual(len(set(got)), n)
        self.assertNotEqual(self.go()[0][0][1], got[-1])

    def test_while_something_runs(self):
        self.small()
        self.assertEqual(self.go(runs=True)[0], [])
        self.assertEqual(self.go(kodi=True)[0], [])
        self.assertEqual(self.go("else", kodi=True)[0], [])
        sent, _ = self.go("else", runs=True)
        self.assertEqual((sent[0], sent[1][0]), ("--emukill", "/launch"))

    def test_a_start_that_is_held(self):
        self.small()
        # no second one behind it
        for words in ((), ("else",)):
            self.assertEqual(self.go(*words, card=True)[0], [])
        sent, _ = self.go("else", runs=True)
        self.assertEqual((sent[0], sent[1][0]), ("--emukill", "/launch"))
        # 20 seconds until the menu says so
        waits = []
        states = iter([None] * 80 + [{}])
        with mock.patch.object(menu, "running", lambda: next(states)):
            self.assertTrue(surprise.started(sleep=waits.append))
        self.assertEqual(sum(waits), 20)
        with mock.patch.object(menu, "running", lambda: None):
            self.assertFalse(surprise.started(sleep=waits.append))
        self.assertEqual(sum(waits), 45)

    def test_free_waits_for_the_card(self):
        cards = iter(["9", "9", None])
        waits = []
        with (
            mock.patch.object(menu, "running", lambda: None),
            mock.patch.object(process, "busy", lambda: False),
            mock.patch.object(process, "find", lambda names, first: next(cards) if names == (b"card.py",) else None),
        ):
            self.assertTrue(surprise.free(30, False, waits.append))
        self.assertEqual(len(waits), 2)

    def test_dry_and_errors(self):
        self.assertIn("no game", self.go()[1])
        self.small()
        sent, said = self.go("--dry")
        self.assertEqual(sent, [])
        self.assertTrue(said)
        self.assertEqual(surprise.picks(), [])
        self.assertIn("did not start", self.go(starts=False)[1])
        self.assertEqual(surprise.picks(), [])
        self.assertIn("surprise else", self.go("other")[1])

    def test_free(self):
        states = iter([{"path": lists.ENTRY.replace(" ", "\\ ")}, OSError(), None])

        def running():
            s = next(states)
            if isinstance(s, OSError):
                raise s
            return s

        with (
            mock.patch.object(menu, "running", running),
            mock.patch.object(process, "busy", lambda: False),
            mock.patch.object(process, "find", lambda *a: None),
        ):
            self.assertTrue(surprise.free(30, True, lambda s: None))
        with (
            mock.patch.object(menu, "running", lambda: {"path": "/userdata/roms/n64/other"}),
            mock.patch.object(process, "find", lambda *a: None),
        ):
            self.assertFalse(surprise.free(30, True, lambda s: None))


class Theme(unittest.TestCase):
    def test_a_picture_of_ours_with_an_old_name_is_renewed(self):
        text = lists.entry(None, True)
        self.assertEqual(lists.entry(text, True), text)
        self.assertEqual(lists.entry(text.replace("marquee.svg", "marquee.png"), True), text)
        mine = text.replace("./images/surprise-tile.png", "./images/mine.png")
        self.assertEqual(lists.entry(mine, True), mine)

    def test_each_list_has_its_pictures(self):
        for name in lists.NAMES:
            folder = os.path.join(TOP, "collections", "theme", name)
            ET.parse(folder + "/theme.xml")
            # the list dims white ones; the picture has colours
            paints = lambda f: {p.get("fill") for p in ET.parse(folder + "/_inc/" + f).getroot()}
            self.assertEqual(paints("syslogo.svg"), {"#FFFFFF"})
            self.assertGreater(len(paints("mainlogo.svg")), 1)
            with open(folder + "/_inc/bg.jpg", "rb") as f:
                self.assertEqual(f.read(2), b"\xff\xd8")


if __name__ == "__main__":
    unittest.main()
