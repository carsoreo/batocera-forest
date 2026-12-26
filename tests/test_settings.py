"""forest.json: what counts, what is written down, and what nobody may lose"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest import accent, settings as s  # noqa: E402

with open(os.path.join(TOP, "tests", "settings.json"), encoding="utf-8") as f:
    SHARED = json.load(f)


class Box(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, accent, "ROOT", accent.ROOT)
        accent.ROOT = d.name
        os.makedirs(d.name + accent.SYS)
        self.path = d.name + accent.FILE

    def file(self, text):
        if text is None:
            return os.path.exists(self.path) and os.remove(self.path)
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def said(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.code = s.main(list(words))
        return out.getvalue() + err.getvalue()


class File(Box):
    def test_as_every_project_reads_it(self):
        for case in SHARED["read"]:
            self.file(case["file"])
            self.assertEqual({n: s.get(n) for n in case["want"]}, case["want"], case["file"])

    def test_as_every_project_writes_it(self):
        for case in SHARED["write"]:
            self.file(case["file"])
            s.put(*case["set"])
            self.assertEqual(self.said(), case["want"], case["file"])

    def test_defaults_are_what_they_can_be(self):
        for name, one in s.ALL.items():
            self.assertRegex(name, "^[a-z_]+$")
            self.assertEqual(s.sense(name, one.default), one.default, name)
            self.assertTrue(one.about)
            self.assertLess(len(one.about), 130, name)
            # what is shown can be typed
            self.assertEqual(s.meant(name, s.shown(one.default)), one.default, name)

    def test_how_long(self):
        for minutes, want in (
            (0, "0 min"),
            (51, "51 min"),
            (60, "1 h"),
            (79, "1 h 19 min"),
            (599, "9 h 59 min"),
            (641, "10 h"),
        ):
            self.assertEqual(s.long(minutes), want)

    def test_the_docs_have_them_all(self):
        with open(os.path.join(TOP, "docs", "features.md"), encoding="utf-8") as f:
            rows = {
                l.split("|")[1].strip(" `"): l.split("|")[2].strip(" `")
                for l in f.read().split("## Settings")[1].split("\n## ")[0].splitlines()
                if l.startswith("| `")
            }
        self.assertEqual(set(rows), set(s.ALL) - {"language"})  # that one does nothing yet
        for name, said in rows.items():
            self.assertEqual(said, "all four" if name == "lists" else s.shown(s.ALL[name].default), name)

    def test_what_they_mean(self):
        day = time.struct_time((2026, 12, 24, 21, 5, 0, 3, 358, 0))
        self.assertEqual(s.date(day), "Thursday, December 24")
        conf = accent.ROOT + s.menu.CONF
        with open(conf, "w") as f:
            f.write("system.language=de_DE\n")
        self.assertEqual(s.date(day), "Thursday, 24 December")
        s.put("date", "month first")
        self.assertEqual(s.date(day), "Thursday, December 24")
        self.assertEqual(s.warmth("65\u00b0F"), "65\u00b0F")
        s.put("temperature", "C")
        self.assertEqual(
            [s.warmth(t) for t in ("65\u00b0F", "-4 \u00b0F", "18\u00b0C", "warm")],
            ["18\u00b0C", "-20\u00b0C", "18\u00b0C", "warm"],
        )
        s.put("temperature", "F")
        self.assertEqual(s.warmth("18\u00b0C"), "64\u00b0F")
        night = lambda: [h for h in range(24) if s.at_night(h)]
        self.assertEqual(night(), [0, 1, 2, 3, 4, 5, 6, 23])
        s.put("night", "1-3")
        self.assertEqual(night(), [1, 2])
        s.put("night", "none")
        self.assertEqual(night(), [])
        self.assertIsNone(s.meant("night", "25-3"))

    def test_ours_has_a_part_of_its_own(self):
        for name, one in s.ALL.items():
            if one.shared:
                continue
            other = next(
                v
                for v in (
                    (not one.default,)
                    if isinstance(one.default, bool)
                    else (one.default + 1, one.default - 1)
                    if isinstance(one.default, int)
                    else (one.default[1:], one.of)
                    if isinstance(one.default, tuple)
                    else one.of or ("x", "none")
                )
                if v != one.default and s.sense(name, v) is not None
            )
            self.file('{"accent": "blue", "kodi": {"a": 1}, "games": {"later": 5}}')
            s.put(name, other)
            self.assertEqual(s.get(name), other)
            self.assertEqual(
                self.said(),
                {
                    "accent": "blue",
                    "kodi": {"a": 1},
                    "games": {"later": 5, name: list(other) if isinstance(other, tuple) else other},
                },
            )
            s.put(name, one.default)
            self.assertEqual(self.said(), {"accent": "blue", "kodi": {"a": 1}, "games": {"later": 5}})
            self.assertEqual(s.get(name), one.default)

    def test_a_damaged_file_costs_nobody_a_setting(self):
        """what can be read of it stays, also the parts of the other projects, and the file is kept beside; an earlier
        one that was kept is never written over"""
        path = accent.ROOT + accent.FILE
        whole = '{"remote": {"name": "TV"}, "kodi": {"photos": "/a,]"}, "accent": "blue"}'
        names = ".broken", ".broken2", ".broken3"

        def more():
            out = {}
            for n in names:
                if os.path.exists(path + n):
                    with open(path + n, "rb") as f:
                        out[n] = f.read()
            return out

        for n, (data, want) in enumerate(
            (
                (whole.replace('}, "kodi', ',}, "kodi').encode(), json.loads(whole)),
                (b"\xef\xbb\xbf" + whole.encode(), json.loads(whole)),
                (whole[:-4].encode(), {"remote": {"name": "TV"}, "kodi": {"photos": "/a,]"}}),
            )
        ):
            with open(path, "wb") as f:
                f.write(data)
            s.put("clock", "24")
            self.assertEqual(self.said(), {**want, "clock": "24"})
            self.assertEqual(more()[names[n]], data)
        with open(path, "wb") as f:
            f.write(data)
        accent.save("red")
        self.assertEqual(self.said()["accent"], "red")
        self.assertEqual(len(more()), 3, "the same one is not kept twice")
        for data in (b"", b"  ", b"[1]", b"rubbish"):
            with open(path, "wb") as f:
                f.write(data)
            s.put("clock", "12")
            self.assertEqual(self.said(), {"clock": "12"})

    @unittest.skipIf(os.name == "nt", "no such locks here")
    def test_two_at_the_same_moment(self):
        """none loses what the other has written; one that hangs holds nobody up for long"""
        import fcntl

        # without the pause one may take all the turns, and the other goes on without after two seconds
        code = (
            "import sys; sys.path.insert(0, %r); import time; from forest import accent\nfor n in range(40): accent.change(lambda said: said.update({sys.argv[1]: said.get(sys.argv[1], 0) + 1})); time.sleep(.03)"
            % TOP
        )
        both = [
            subprocess.Popen([sys.executable, "-c", code, name], env={**os.environ, "FOREST_ROOT": accent.ROOT})
            for name in "ab"
        ]
        self.assertEqual([p.wait(60) for p in both], [0, 0])
        self.assertEqual(self.said(), {"a": 40, "b": 40})
        with open(accent.ROOT + accent.FILE + ".lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            t = time.monotonic()
            s.put("clock", "24")
            self.assertLess(time.monotonic() - t, 5)
            self.assertEqual(self.said()["clock"], "24")
        self.assertEqual(
            sorted(os.listdir(os.path.dirname(accent.ROOT + accent.FILE))), ["forest.json", "forest.json.lock"]
        )

    def test_nonsense_is_the_default(self):
        for name, one in s.ALL.items():
            for bad in (None, {}, [1], "no such value" if one.of and not one.shared else {}, 1e9):
                self.file(json.dumps({name: bad, "games": {name: bad}}))
                self.assertEqual(s.get(name), one.default, (name, bad))


class Command(Box):
    def test_all_of_them(self):
        out = self.run_it()
        self.assertEqual(self.code, 0)
        for name in s.ALL:
            self.assertIn(name, out)

    def test_change_and_take_back(self):
        self.assertIn("clock: 24", self.run_it("clock", "24"))
        self.assertEqual(self.said(), {"clock": "24"})
        self.run_it("clock", "default")
        self.assertEqual(self.said(), {})
        for words in (("clock", "25"), ("nothing", "x")):
            self.assertTrue(self.run_it(*words))
            self.assertEqual(self.code, 1)
            self.assertEqual(self.said(), {})
        for words in (("clock",), ("--x", "y"), ("a", "b", "c")):
            self.run_it(*words)
            self.assertEqual(self.code, 2)


class Clock(Box):
    evening = time.struct_time((2026, 6, 6, 21, 5, 0, 5, 157, 1))

    def test_twelve(self):
        menu = accent.ROOT + s.menu.SETTINGS
        os.makedirs(os.path.dirname(menu))
        self.assertFalse(s.twelve())
        with open(menu, "w") as f:
            f.write('<config><bool name="ClockMode12" value="true" /></config>')
        self.assertTrue(s.twelve())
        self.assertEqual(s.clock(self.evening), "9:05 PM")
        s.put("clock", "24")
        self.assertFalse(s.twelve())
        self.assertEqual(s.clock(self.evening), "21:05")
        s.put("clock", "12")
        os.remove(menu)
        self.assertTrue(s.twelve())


if __name__ == "__main__":
    unittest.main()
