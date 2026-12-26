"""Forest's settings in Batocera's own menu: what is chosen there and what is set elsewhere never fight, and the theme gets a line for everything"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import xml.etree.ElementTree as ET
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/menu-theme"]
import choices as c
import install
from forest import accent, menu, settings

THEME = """<theme defaultView="Tiles">
<subset name="hideLogo" displayName="Logo">
	<include name="Show"/>
</subset>
<view name="system, detailed, grid">
	<x><scrollSound>./_inc/sound/slide.wav</scrollSound>
	</x>
</view>
<view name="detailed">
	<y>
		<scrollSound>./_inc/sound/cursor.wav</scrollSound>
	</y>
</view>
<customView name="Tiles" inherits="grid"/>
</theme>
"""
EMPTY = '<?xml version="1.0"?>\n<config>\n\t<bool name="VSync" value="true" />\n</config>\n'


class Box(unittest.TestCase):
    """a box with a menu that does as EmulationStation does: it reads its file when it starts, keeps all in its memory, and
    writes all of it whenever something is changed"""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.addCleanup(setattr, accent, "ROOT", accent.ROOT)
        accent.ROOT = d.name
        for name in ("game-start", "game-close", "quick-panel", "game-saver", "sleep-timer", "menu-theme"):
            os.makedirs(d.name + c.SYS + "/" + name)
        self.said, self.ran, self.runs, self.code = [], [], 0, 0
        p = mock.patch.object(c, "session", lambda: "run %d" % self.runs)
        p.start()
        self.addCleanup(p.stop)
        self.put(menu.SETTINGS, EMPTY)

    def put(self, path, text):
        os.makedirs(os.path.dirname(accent.ROOT + path), exist_ok=True)
        with open(accent.ROOT + path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def get(self, path=menu.SETTINGS):
        with open(accent.ROOT + path, encoding="utf-8", newline="") as f:
            return f.read()

    def start(self):
        self.runs += 1
        self.memory = dict(re.findall(r'<string name="([^"]+)" value="([^"]*)"', self.get()))
        c.seen()

    def save(self):
        lines = "".join('\t<string name="%s" value="%s" />\n' % pair for pair in self.memory.items() if pair[1])
        self.put(menu.SETTINGS, EMPTY.replace("</config>", lines + "</config>"))

    def changed(self):
        def run(words, **_):
            self.ran.append([os.path.basename(words[1]), *words[2:]])
            return subprocess.CompletedProcess(words, self.code)

        return c.changed(lambda *a: self.said.append(a), run)

    def pick(self, **values):
        """the owner chooses in the menu. The first value of each is written down as nothing"""
        firsts = {one.name: next(iter(one.values)) for one in c.CHOICES}
        self.memory.update({"subset.forest-" + n: "" if v == firsts[n] else v for n, v in values.items()})
        self.save()
        return self.changed()

    def shown(self, name):
        return self.memory.get("subset.forest-" + name, "")


class Choices(Box):
    def test_every_value_is_one_that_forest_knows(self):
        """and the first one is how it comes: the menu does not write that one down"""
        for one in c.CHOICES:
            if one.name == "accent":
                self.assertEqual(list(one.values), list(accent.PRESETS))
                continue
            its = settings.ALL[one.name]
            for value in one.values:
                self.assertIsNotNone(settings.meant(one.name, value), (one.name, value))
            self.assertEqual(settings.meant(one.name, next(iter(one.values))), its.default, one.name)
            if isinstance(its.default, int) and not isinstance(its.default, bool):
                self.assertEqual(set(one.values), {str(n) for n in range(its.of[0], its.of[1] + 1)}, one.name)
            elif its.of:
                self.assertEqual(set(one.values), set(its.of), one.name)
            self.assertLess(len(one.label), 26)

    def test_only_what_is_there(self):
        os.rmdir(accent.ROOT + c.SYS + "/sleep-timer")
        self.assertNotIn("forest-sleep_then", c.theme(THEME))
        self.assertNotIn("sleep_then", c.in_menu(EMPTY))
        needs = {name for one in c.CHOICES for name in one.needs}
        with open(TOP + "/setup/manage.py", encoding="utf-8") as f:
            listed = re.search(r"\nIN_MENU = (.*)", f.read())[1]
        self.assertEqual(needs, set(re.findall(r'"([^"]+)"', listed)))  # their rows come and go with them

    def test_chosen_in_the_menu(self):
        self.start()
        self.assertEqual(self.pick(letters="hop", sounds="mist"), ["letters", "sounds"])
        self.assertEqual((settings.get("letters"), settings.get("sounds")), ("hop", "mist"))
        self.assertEqual((self.said, self.ran), ([], []))  # both count at once
        self.assertEqual(self.pick(letters="random"), ["letters"])
        self.assertEqual(settings.get("letters"), "random")
        self.assertEqual(self.pick(), [])

    def test_what_needs_the_theme_anew(self):
        self.start()
        self.pick(text="large")
        self.assertEqual(self.ran, [["setup_es.py", "on"]])
        self.assertEqual(self.said, [("/notify", "Text size: after the next start of the menu")])
        self.pick(accent="blue", motion="less", text="normal")
        self.assertEqual(self.ran[1:], [["accent.py", "blue"], ["setup_es.py", "on"]])  # the theme once, not for each
        self.code = 1
        self.pick(motion="full")
        self.assertEqual(self.said[-1], ("/notify", "Motion: the menu's theme stays"))

    def test_the_program_really_starts(self):
        """as changed() starts it"""
        shutil.copytree(TOP + "/menu-theme", accent.ROOT + c.SYS + "/menu-theme", dirs_exist_ok=True)
        shutil.copytree(TOP + "/forest", accent.ROOT + c.SYS + "/forest")
        env = {**os.environ, "FOREST_ROOT": accent.ROOT}
        for words, said in (((c.SYS + "/menu-theme/setup_es.py", "check"), "none"), ((c.COLOUR, "list"), "forest")):
            done = subprocess.run(c.command(*words), capture_output=True, text=True, env=env, cwd=accent.ROOT)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn(said, done.stdout)

    def test_set_elsewhere(self):
        """the menu still has the old choice in its memory, and writes it again with anything else. That is no new choice"""
        self.start()
        settings.put("letters", "snake")
        self.assertEqual(self.pick(clock="24"), ["clock"])
        self.assertEqual((settings.get("letters"), settings.get("clock")), ("snake", "24"))
        c.write()  # the menu ends
        self.start()
        self.assertEqual(self.shown("letters"), "snake")
        self.assertEqual(self.pick(), [])
        self.assertEqual(self.pick(letters="hop"), ["letters"])

    def test_the_box_is_switched_off_from_the_menu(self):
        """it writes its file from memory after its last word to us; or the power goes. The next start sees the old choice"""
        for word in (c.write, lambda: None):
            self.start()
            self.pick(letters="hop")
            settings.put("letters", "snake")  # from the phone
            word()
            self.save()
            self.assertEqual(self.changed(), [])
            self.start()
            self.assertEqual(self.pick(clock="24" if settings.get("clock") == "12" else "12"), ["clock"])
            self.assertEqual(settings.get("letters"), "snake")

    def test_when_it_has_gone(self):
        settings.put("letters", "hop")
        self.start()
        self.memory = {}
        self.save()
        looks = iter(("1", "1", None))
        self.assertTrue(c.after(sleep=lambda s: None, there=lambda: next(looks)))
        self.assertIn('"subset.forest-letters" value="hop"', self.get())
        self.assertFalse(c.after(wait=1, sleep=lambda s: None, there=lambda: "1"))

    def test_another_theme(self):
        """the menu empties the choices of the one before. Nobody has chosen that"""
        self.memory = {}
        self.start()
        self.memory["ThemeSet"] = c.NAME
        self.pick(letters="hop", clock="24")
        kept = dict(self.memory)
        self.memory = {"ThemeSet": "es-theme-carbon"}
        self.save()
        self.assertEqual(self.changed(), [])
        self.assertEqual((settings.get("letters"), settings.get("clock")), ("hop", "24"))
        self.memory = kept  # and back again: the menu keeps them in a file of its own
        self.save()
        self.assertEqual(self.changed(), [])

    def test_the_first_time(self):
        """nothing in the menu's file yet, and settings that were made before: they stay"""
        settings.put("sounds", "wood")
        self.memory = {}
        self.assertEqual(self.pick(clock="24"), [])  # a menu that was there before us: nobody knows what it had
        self.assertEqual(settings.get("sounds"), "wood")
        c.write()
        self.start()
        self.assertEqual(self.shown("sounds"), "wood")

    def test_the_menus_file(self):
        """what else is in it stays, and without a choice it is as it was"""
        for text in (EMPTY, EMPTY.replace("\n</config>\n", "</config>")):
            self.put(menu.SETTINGS, text)
            settings.put("letters", "hop")
            c.write()
            once = self.get()
            c.write()
            self.assertEqual(self.get(), once)
            ET.fromstring(once)
            self.assertIn("VSync", once)
            settings.put("letters", "random")
            c.write()
            self.assertEqual("".join(self.get().split()), "".join(text.split()))
        os.remove(accent.ROOT + menu.SETTINGS)
        c.write()
        self.assertFalse(os.path.exists(accent.ROOT + menu.SETTINGS))

    def test_a_value_without_a_row(self):
        """the menu would show the first one, and write that down with the next change"""
        accent.save("#2A5FB0")
        c.write()
        self.start()
        self.assertIn('<include name="#2A5FB0" displayName="Your own"/>', c.theme(THEME))
        accent.save("blue")  # from the phone; the menu that runs still has the other one
        self.assertIn('<include name="#2A5FB0" displayName="Your own"/>', c.theme(THEME))
        c.write()
        self.start()
        self.assertNotIn("Your own", c.theme(THEME))

    def test_a_value_that_nobody_knows(self):
        self.start()
        self.pick(letters="nonsense", clock="25")
        self.assertEqual((settings.get("letters"), settings.get("clock")), ("random", "auto"))

    def test_nothing_stays(self):
        """and when all comes back, what is in an old note is no choice"""
        self.start()
        self.pick(letters="hop")
        old = self.get(c.LAST)
        c.job("remove").work()
        self.assertEqual("".join(self.get().split()), "".join(EMPTY.split()))
        self.assertIsNone(c.job("remove").work)
        self.assertFalse(os.path.exists(accent.ROOT + c.LAST))
        self.start()
        self.put(c.LAST, old)  # "forest back"
        self.assertEqual(self.pick(clock="24"), [])
        self.assertEqual(settings.get("letters"), "hop")


class Theme(Box):
    def test_the_lines(self):
        text = c.theme(THEME)
        root = ET.fromstring(text)
        names = [s.get("name") for s in root.findall("subset")]
        self.assertEqual(names[-1], "hideLogo")  # the theme's own come after ours
        self.assertEqual(names[:-1], ["forest-" + one.name for one in c.CHOICES] + ["forest-gap"])
        for one in root.iter("scrollSound"):
            self.assertTrue(one.get("ifSubset").startswith("forest-sounds:"))
        self.assertEqual(len(list(root.iter("scrollSound"))), 2 * (1 + len(c.STYLES)))
        self.assertLess(text.index('<view name="detailed, grid">'), text.index("<customView"))

    def test_a_theme_that_is_not_known(self):
        for bad in (THEME.replace("slide.wav", "other.wav"), THEME.replace("<customView", "<custom")):
            self.assertRaises((AssertionError, ValueError), c.theme, bad)

    def test_the_sounds(self):
        """a short file for each that a theme names, and the installer brings them"""
        named = set(re.findall(r"\./_inc/sound/forest/([^<]+)<", c.theme(THEME)))
        here = {
            "%s/%s" % (style, file)
            for style in os.listdir(TOP + "/menu-theme/sounds")
            for file in os.listdir(TOP + "/menu-theme/sounds/" + style)
        }
        self.assertEqual(named, here)
        brought = {
            here_[len("menu-theme/sounds/") :]
            for here_, _ in install.FEATURES["menu-theme"].files
            if "/sounds/" in here_
        }
        self.assertEqual(brought, here)
        for name in here:
            with wave.open(TOP + "/menu-theme/sounds/" + name) as f:
                self.assertLess(f.getnframes() / f.getframerate(), 1.6, name)


class Together(Box):
    def test_a_box_from_choice_to_choice(self):
        """menu, phone and menu again"""
        self.start()
        self.pick(sounds="mist")
        with open(accent.ROOT + accent.FILE) as f:
            self.assertEqual(json.load(f)["sounds"], "mist")
        settings.put("sounds", "off")
        c.write()
        self.start()
        self.assertEqual(self.shown("sounds"), "")
        self.pick(sounds="reed")
        self.assertEqual(settings.get("sounds"), "reed")
        with mock.patch.object(settings, "put", side_effect=OSError):
            self.assertEqual(self.pick(clock="12"), ["clock"])


if __name__ == "__main__":
    unittest.main()
