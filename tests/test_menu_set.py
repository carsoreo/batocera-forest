"""the menu's own settings that a feature needs: set once, given back, and what was changed in the menu meanwhile stays"""

import contextlib, io, os, shutil, sys, tempfile, unittest
import xml.etree.ElementTree as ET
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest import accent, menu, menu_files, menu_set as m  # noqa: E402


class Settings(unittest.TestCase):
    BARE = '<?xml version="1.0"?>\n<config>\n\t<bool name="X &amp; Y" value="true" />%s\n</config>\n'

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.closed = 0

        def closed(work):
            self.closed += 1
            work()

        self.real = menu_files.closed
        for target, name, value in ((accent, "ROOT", self.root), (menu_files, "closed", closed)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def here(self, *names):
        for n in names:
            menu_files.write(m.NEEDS[n].program, "")

    def put(self, **said):
        menu_files.write(
            menu.SETTINGS,
            self.BARE
            % "".join(
                '\n\t<%s name="%s" value="%s" />' % (n.kind, n.name, said[k])
                for k, n in ((k.replace("-", "_"), n) for k, n in m.NEEDS.items())
                if said.get(k)
            ),
        )

    def has(self):
        root = ET.fromstring(menu_files.read(menu.SETTINGS))
        self.assertEqual(root[0].get("name"), "X & Y")
        return {k: v for k, n in m.NEEDS.items() if (v := m.value(root, n)[1]) is not None}

    def run_it(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            m.main(list(words))
        return out.getvalue().strip()

    def test_only_for_what_is_here(self):
        self.put()
        self.here("song-card")
        self.assertIn("song-card", self.run_it("on"))
        self.assertEqual(self.has(), {"song-card": "false"})
        self.assertEqual(self.run_it("on"), "nothing to do")
        self.assertEqual(self.closed, 1)
        self.here("menu-theme", "game-saver")
        self.run_it("on")
        self.assertEqual(self.has(), {"song-card": "false", "menu-theme": "instant", "game-saver": "black"})
        self.assertEqual(self.closed, 2)
        self.assertIn("not installed", (os.remove(self.root + m.NEEDS["song-card"].program), self.run_it("check"))[1])

    def test_and_back(self):
        """each by itself, or all at once"""
        for before in ({}, {"menu_theme": "fade", "game_saver": "dim", "song_card": "true"}):
            self.setUp()
            self.here(*m.NEEDS)
            self.put(**before)
            was = self.has()
            self.run_it("on")
            self.run_it("off=song-card")
            self.assertEqual(
                self.has(),
                {**{k: v for k, v in was.items() if k == "song-card"}, "menu-theme": "instant", "game-saver": "black"},
            )
            self.assertEqual(self.run_it("off=song-card"), "nothing to do")
            self.run_it("off=menu-theme,game-saver")
            self.assertEqual(self.has(), was)
            self.assertEqual(self.closed, 3)
            self.assertFalse(os.path.exists(self.root + m.STATE))

    def test_what_does_as_well(self):
        """a screensaver over which ours plays too, or what the owner has set already: nothing is written, and it
        stays"""
        self.here(*m.NEEDS)
        self.put(menu_theme="instant", game_saver="random video", song_card="false")
        was = self.has()
        self.assertEqual(self.run_it("on"), "nothing to change")
        self.run_it("off=menu-theme,game-saver,song-card")
        self.assertEqual((self.has(), self.closed), (was, 0))

    def test_changed_in_the_menu_since(self):
        self.here("game-saver")
        self.put()
        self.run_it("on")
        self.put(game_saver="dim")
        self.assertEqual(self.run_it("on"), "nothing to do")
        self.run_it("off=game-saver")
        self.assertEqual((self.has(), self.closed), ({"game-saver": "dim"}, 1))

    def test_the_program_before_this_one(self):
        """it had a file of its own for the start of a game"""
        self.here("menu-theme")
        self.put(menu_theme="instant")
        menu_files.write(m.OLD, '"fade"\n')
        self.assertEqual(self.run_it("on"), "nothing to do")
        self.run_it("off=menu-theme")
        self.assertEqual(self.has(), {"menu-theme": "fade"})
        self.assertFalse(os.path.exists(self.root + m.OLD))
        self.assertEqual(self.run_it("off=menu-theme"), "nothing to do")

    def test_it_does_not_close(self):
        self.here("menu-theme")
        self.put(menu_theme="fade")
        with mock.patch.object(menu_files, "closed", side_effect=SystemExit):
            self.assertRaises(SystemExit, self.run_it, "on")
        self.assertEqual(self.has(), {"menu-theme": "fade"})
        self.assertEqual(self.run_it("off=menu-theme"), "nothing to do")

    def test_cut_off_between_the_two_files(self):
        """the next run makes it good, in both directions, and what was there before is not forgotten"""
        real = menu_files.write

        def cut(path, text):
            if path == menu.SETTINGS:
                raise OSError("no room")
            real(path, text)

        self.here("menu-theme", "song-card")
        self.put(menu_theme="fade")
        was = self.has()
        with mock.patch.object(menu_files, "write", cut):
            self.assertRaises(OSError, self.run_it, "on")
        self.assertEqual(self.has(), was)
        self.run_it("on")
        self.assertEqual(self.has(), {"menu-theme": "instant", "song-card": "false"})
        with mock.patch.object(menu_files, "write", cut):
            self.assertRaises(OSError, self.run_it, "off=menu-theme")
        self.run_it("on")
        self.assertEqual(self.has(), {"menu-theme": "instant", "song-card": "false"})
        self.run_it("off=menu-theme,song-card")
        self.assertEqual(self.has(), was)
        self.assertFalse(os.path.exists(self.root + m.STATE))

    def test_switched_off(self):
        self.here("song-card")
        self.put()
        menu_files.write(m.SYS + "/song-card.off", "")
        self.assertEqual(self.run_it("on"), "nothing to do")
        os.remove(self.root + m.SYS + "/song-card.off")
        self.run_it("on")
        self.assertEqual(self.has(), {"song-card": "false"})

    def test_two_programs_in_one_closing(self):
        """each reads the file anew, so the second keeps what the first has written"""
        self.here("song-card")
        self.put()
        rows = menu_files.read(menu.SETTINGS)
        two = self.root + "/two.py"
        with open(two, "w") as f:
            f.write(
                "from forest import menu, menu_files\ndef job(word):\n    def work(): t = menu_files.read(menu.SETTINGS); menu_files.write(menu.SETTINGS, t.replace('</config>', '<int name=\"%s\" value=\"1\" /></config>' % word))\n    return menu_files.Job(work) if word != 'no' else menu_files.Job()\n"
            )
        with contextlib.redirect_stdout(io.StringIO()) as out:
            menu_files.main([two, "X", m.__file__, "on", two, "no"])
        self.assertEqual(out.getvalue(), "done; done: song-card\n")
        self.assertEqual(self.closed, 1)
        self.assertEqual(self.has(), {"song-card": "false"})
        self.assertIn('name="X"', menu_files.read(menu.SETTINGS))
        self.assertNotEqual(rows, menu_files.read(menu.SETTINGS))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            menu_files.main([two, "no", m.__file__, "on"])
        self.assertEqual((out.getvalue(), self.closed), ("nothing to do\n", 1))

    def test_a_menu_that_does_not_answer_yet(self):
        """it is there, and would not hear the word to close"""
        said = []
        heard = iter([False, False, True])
        menus = iter(["7", "7", "7", None, "8"])
        with (
            mock.patch.object(menu_files, "answers", lambda: said.append("asks") or next(heard)),
            mock.patch.object(menu_files.time, "sleep", lambda s: None),
            mock.patch.object(menu_files.process, "menu", lambda *a: next(menus)),
            mock.patch.object(menu_files, "busy", lambda: False),
            mock.patch.object(menu_files, "held", lambda: False),
            mock.patch.object(menu_files, "guard", lambda: lambda: None),
            mock.patch.object(menu_files.signal, "signal"),
            mock.patch.object(menu_files.subprocess, "run", lambda words, **_: said.append(words[1])),
        ):
            self.real(lambda: said.append("work"), sleep=lambda s: None)
        self.assertEqual(said, ["asks", "asks", "asks", "suspend", "work", "resume"])

    def test_no_file(self):
        self.here("menu-theme")
        self.run_it("on")
        self.assertIn('value="instant"', menu_files.read(menu.SETTINGS))
        for words in ((), ("off",), ("off=x",), ("on", "x")):
            self.assertRaises(SystemExit, self.run_it, *words)


if __name__ == "__main__":
    unittest.main()
