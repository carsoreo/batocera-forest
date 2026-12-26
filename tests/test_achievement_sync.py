import contextlib, http.client, io, json, os, sys, tempfile, threading, unittest, urllib.error

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/achievement-sync"]
import sync as s
from forest import counts

ROW = "<game><path>./%s</path><name>%s</name><cheevosHash>%s</cheevosHash></game>"
SNES = (
    "<gameList>"
    + ROW % ("A.sfc", "Something", "AB12")
    + ROW % ("B.sfc", "B", "cd34")
    + ROW % ("Hack.sfc", "Zelda Hard", "ff")
    + ROW % ("Zelda hack.sfc", "Twin", "00")
    + "</gameList>"
)
CUBE = (
    "<gameList>"
    + ROW % ("W.rvz", "The Legend of Zelda : The Wind Waker", "11")
    + ROW % ("T.rvz", "Twin", "")
    + "</gameList>"
)
LISTS = {
    3: [
        {"ID": 228, "Title": "A", "NumAchievements": 35, "Hashes": ["ab12"]},
        {"ID": 9, "Title": "B", "NumAchievements": 12, "Hashes": ["CD34"]},
        {"ID": 10, "Title": "Twin", "NumAchievements": 5, "Hashes": []},
    ],
    16: [
        {
            "ID": 50,
            "Title": "Legend of Zelda, The: The Wind Waker | Kaze no Takt",
            "NumAchievements": 99,
            "Hashes": ["ee"],
        },
        {"ID": 51, "Title": "~Hack~ Kaze no Takt", "NumAchievements": 3},
        {"ID": 60, "Title": "Twin", "NumAchievements": 1},
        {"ID": 61, "Title": "Twin", "NumAchievements": 2},
        {"ID": 52, "Title": "Legend of Zelda, The: The Wind Waker [Subset - Hard]", "NumAchievements": 4},
    ],
}
HAVE = [
    {"GameID": 228, "NumAwarded": 3, "MaxPossible": 35},
    {"GameID": 50, "NumAwarded": 1, "MaxPossible": 99},
    {"GameID": 777, "NumAwarded": 2, "MaxPossible": 4},
]


class Sync(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.asked = []
        self.broken = None
        for name, value in (("CONF", "/b.conf"), ("KEY", "/key"), ("KEEP", "/games.json")):
            self.swap(s, name, self.d + value)
        self.swap(s, "account", lambda f=s.account: f(s.CONF, s.KEY))
        self.swap(s, "games", lambda c, f=s.games: f(c, self.d + "/roms"))
        self.swap(s.counts, "change", lambda new, f=counts.change: f(new, self.d + "/counts.json"))
        self.swap(s.time, "sleep", lambda n: None)
        self.now = 1e9
        self.swap(s.time, "time", lambda: self.now)
        self.swap(s.process, "off", lambda n: False)
        self.swap(s.process, "only_copy", lambda p: True)
        self.swap(s.urllib.request, "urlopen", self.site)
        self.put(
            "/b.conf",
            "global.retroachievements.username=somebody\nglobal.retroachievements.password=secret\nglobal.retroachievements.token=token\n",
        )
        self.put("/key", "abcDEF123456\n")
        self.put("/roms/snes/gamelist.xml", SNES)
        self.put("/roms/gamecube/gamelist.xml", CUBE)

    def swap(self, where, what, value):
        was = getattr(where, what)
        setattr(where, what, value)
        self.addCleanup(setattr, where, what, was)

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.d + path), exist_ok=True)
        with open(self.d + path, "w", encoding="utf8") as f:
            f.write(text)

    def site(self, request, timeout):
        url = request.full_url
        self.asked.append(url)
        if self.broken:
            raise self.broken
        q = dict(p.split("=") for p in url.split("?")[1].split("&"))
        said = (
            {"Total": len(HAVE), "Results": HAVE[int(q["o"]) : int(q["o"]) + 2]}
            if "CompletionProgress" in url
            else LISTS[int(q["i"])]
        )
        return contextlib.nullcontext(io.StringIO(json.dumps(said)))

    def run_it(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.code = s.main(list(argv or ["now"]))
        self.out = out.getvalue()
        return counts.read(self.d + "/counts.json")

    def lists_asked(self):
        return sum("GetGameList" in u for u in self.asked)

    def test_counts(self):
        """by fingerprint; by name only where the discs are packed: the hack of a SNES game is not the game"""
        self.assertEqual(self.run_it(), {"snes/A.sfc": [3, 35], "snes/B.sfc": [0, 12], "gamecube/W.rvz": [1, 99]})
        self.assertEqual((self.code, len(self.asked)), (0, 4))
        self.run_it()
        self.assertEqual(self.lists_asked(), 2)
        self.now += s.MONTH + 1
        self.run_it()
        self.assertEqual(self.lists_asked(), 4)

    def test_the_rest_stays(self):
        self.put("/counts.json", '{"gb/X": [1, 2], "snes/A.sfc": [1, 35]}')
        found = self.run_it()
        self.assertEqual((found["gb/X"], found["snes/A.sfc"]), ([1, 2], [3, 35]))

    def test_uses_the_public_api_with_the_owners_key(self):
        self.run_it()
        self.assertTrue(
            all(u.startswith("https://retroachievements.org/API/") and "y=abcDEF123456" in u for u in self.asked)
        )
        self.assertFalse(any("secret" in u or "token" in u for u in self.asked))

    def test_never_says_who(self):
        for broken in (None, urllib.error.HTTPError("https://x?y=abcDEF123456&u=somebody", 401, "no", {}, None)):
            self.broken = broken
            for argv in ("now", "check"):
                self.run_it(argv)
                self.assertTrue(self.out)
                self.assertFalse([w for w in ("somebody", "secret", "abcDEF123456") if w in self.out])
        with open(s.KEEP) as f:
            self.assertNotIn("somebody", f.read())

    def test_no_key_no_question(self):
        os.remove(s.KEY)
        self.run_it()
        self.assertEqual((self.code, self.asked), (1, []))
        self.assertIn("no key", self.out)
        self.run_it("last")
        self.assertEqual(self.out, "")
        for bad in ("", "a b", "http://x"):
            self.put("/key", bad)
            self.run_it()
            self.assertEqual(self.asked, [])

    def test_one_question_when_the_site_says_no(self):
        self.put("/counts.json", '{"snes/A.sfc": [2, 35]}')
        for broken in (
            urllib.error.HTTPError("u", 429, "slow down", {}, None),
            OSError(),
            http.client.IncompleteRead(b""),
            ValueError(),
        ):
            self.broken = broken
            self.asked.clear()
            self.assertEqual(self.run_it(), {"snes/A.sfc": [2, 35]})
            self.assertEqual((self.code, len(self.asked)), (1, 1))

    def test_after_a_game_not_more_than_every_ten_minutes(self):
        self.broken = OSError()
        self.run_it("last")
        self.run_it("last")
        self.assertEqual(len(self.asked), 1)
        self.now += s.PAUSE
        self.run_it("last")
        self.assertEqual(len(self.asked), 2)

    def test_the_clock_was_a_year_ahead(self):
        self.now += 400 * 86400
        self.run_it("last")
        self.now -= 400 * 86400
        self.asked.clear()
        self.run_it("last")
        self.assertEqual((len(self.asked), self.lists_asked()), (4, 2))

    def test_an_empty_list_is_not_kept(self):
        was = LISTS[3]
        self.addCleanup(LISTS.__setitem__, 3, was)
        LISTS[3] = []
        self.assertNotIn("snes/A.sfc", self.run_it())
        LISTS[3] = was
        self.assertIn("snes/A.sfc", self.run_it())

    def test_check_writes_nothing(self):
        self.assertEqual(self.run_it("check"), {})
        self.assertFalse(os.path.exists(s.KEEP))
        self.assertIn("games have achievements", self.out)

    def test_an_answer_of_another_shape(self):
        HAVE.append({"x": 1})
        self.addCleanup(HAVE.pop)
        self.run_it()
        self.assertEqual(self.code, 1)
        self.assertIn("something new", self.out)

    def test_names(self):
        self.assertEqual(s.known(LISTS[16])["names"], {"legendofzeldawindwaker": "50", "kazenotakt": "50"})
        self.assertEqual(s.key("Pok\u00e9mon XD : Gale of Darkness (USA)"), s.key("Pokemon XD: Gale of Darkness"))


class Counts(unittest.TestCase):
    def test_many_at_once(self):
        """the card and the sync at the end of the same game"""
        with tempfile.TemporaryDirectory() as d:
            p = d + "/c.json"
            jobs = [threading.Thread(target=lambda i=i: counts.change({"g/%d" % i: [i, 99]}, p)) for i in range(12)]
            for one in jobs if os.name != "nt" else jobs[:1]:
                one.start()
                one.join() if os.name == "nt" else None
            for one in jobs if os.name != "nt" else []:
                one.join()
            self.assertEqual(len(counts.read(p)), 12 if os.name != "nt" else 1)
            self.assertEqual([f for f in os.listdir(d) if f.startswith(".counts")], [])

    def test_a_broken_file(self):
        with tempfile.TemporaryDirectory() as d:
            for text in ("[1", "[1]", ""):
                with open(d + "/c.json", "w") as f:
                    f.write(text)
                self.assertEqual(counts.read(d + "/c.json"), {})
                counts.change({"a": [1, 2]}, d + "/c.json")
                self.assertEqual(counts.read(d + "/c.json"), {"a": [1, 2]})


if __name__ == "__main__":
    unittest.main()
