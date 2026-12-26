"""install.py on a stand-in box: a folder. The same shell scripts run here as on the real one."""

import contextlib, io, os, shutil, subprocess, sys, tempfile, time, unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
import install as i

CARD, CUSTOM, MOVED, SONGS = "/userdata/system/controls-card/card.py", *i.OLD, "/userdata/system/services/song_card"
LINES = """
# Songs of the games menu: the card in the bottom right corner. Undo: delete this block
if [ "$1" = "start" ]; then
  ( while :; do python3 -I /userdata/system/bin/songcard.py; case $? in 3|143) break;; esac; sleep 5; done ) </dev/null >/dev/null 2>&1 &
fi
"""
PANEL = """
# The quick panel: home with minus on the pad. Undo: delete this block and pkill -f quick-panel/panel.py
if [ "$1" = "start" ]; then
  ( while :; do python3 -I /userdata/system/quick-panel/panel.py; case $? in 3|143) break;; esac; sleep 5; done ) </dev/null >/dev/null 2>&1 &
fi
"""
SONG, HOME = "/userdata/system/bin/songcard.py", "/userdata/system/quick-panel/panel.py"
TOOLS = {
    "batocera-settings-get": '[ "$1" = system.services ] && cat "$S"',
    "batocera-services": """case $1 in
enable) grep -qx "$2" "$S" || echo "$2" >> "$S" ;; disable) grep -vx "$2" "$S" > "$S.new"; mv "$S.new" "$S" ;; *) exit 1 ;; esac""",
}


class Folder(i.Box):
    def __init__(self, root, tools):
        self.root, self.tools, self.copies = root, tools, 0

    def command(self):
        return ["env", "S=%s/on" % self.tools, "PATH=%s:%s" % (self.tools, os.environ["PATH"]), "sh", "-s"]

    def send(self, folder, names):
        there = tempfile.mkdtemp(dir=self.root)
        self.copies += len(names)
        for n in names:
            shutil.copy(os.path.join(folder, n), there)
        return there


@unittest.skipUnless(os.name == "posix", "needs a POSIX shell")
class Install(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        tools = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tools)
        self.on = tools + "/on"
        for name, text in (*TOOLS.items(), ("on", "")):
            with open(tools + "/" + name, "w") as f:
                f.write("#!/bin/sh\n" * (name != "on") + text + "\n" * (name != "on"))
            os.chmod(tools + "/" + name, 0o755)
        self.box = Folder(self.root, tools)
        self.put(CUSTOM, "#!/bin/bash\necho mine\n", 0o700)

    def put(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(self.root + path), exist_ok=True)
        with open(self.root + path, "w") as f:
            f.write(text)
        os.chmod(self.root + path, mode)

    def read(self, path):
        with open(self.root + path) as f:
            return f.read()

    def services(self):
        with open(self.on) as f:
            return f.read().split()

    def run_it(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.code = i.main(list(args), self.box)
        return out.getvalue()

    def everything(self):
        found = {}
        for d, _, fs in os.walk(self.root + "/userdata"):
            for f in fs:
                p = os.path.join(d, f)
                with open(p, "rb") as b:
                    found[p[len(self.root) :]] = (b.read(), os.stat(p).st_mode & 0o777)
        return found

    def test_the_table(self):
        paths = [p for f in i.FEATURES.values() for _, p in f.files + f.painted]
        self.assertEqual(len(paths), len(set(paths)))
        for name, f in [("shared", i.shared()), *i.FEATURES.items()]:
            for mine, there in f.files:
                self.assertTrue(os.path.isfile(os.path.join(TOP, mine)), mine)
                self.assertTrue(there.startswith(("/userdata/system/", i.THEME + "/", i.PORTS + "/")), there)
            # Batocera takes no other names
            if f.service:
                self.assertRegex(f.service, r"^[A-Za-z_][A-Za-z0-9_]*$")
                self.assertEqual([p for _, p in f.files].count(i.SERVICES + "/" + f.service), 1)
            self.assertLessEqual({m for m, _ in f.painted}, {m for m, _ in f.files})

    def test_all_then_nothing_to_do(self):
        out = self.run_it("--all")
        self.assertIn("without menu-theme", out)
        self.assertIn("without online", out)
        self.assertEqual(self.run_it("--check").count("same"), len(i.FEATURES) - 1)
        self.theme()
        self.put(i.online.PROGRAMS["Slippi.sh"], "")
        self.run_it("--all")
        self.assertEqual(self.run_it("--check").count("same"), len(i.FEATURES) + 1)
        self.assertEqual(
            sorted(os.listdir(self.root + i.PORTS)), ["Slippi.sh", "Surprise Me.sh", "Your Year in Games.sh", "images"]
        )
        self.assertEqual(self.code, 0)
        # no work folder left
        self.assertIn("nothing to do", self.run_it())
        self.assertEqual(os.listdir(self.root), ["userdata"])
        for f in (CARD, "/userdata/system/scripts/controls-card.sh"):
            self.assertTrue(os.access(self.root + f, os.X_OK), f)
        self.assertEqual([p for p in self.everything() if p.endswith(".new")], [])

    def test_only_one_feature(self):
        self.run_it("controls-card")
        out = self.run_it("--check")
        self.assertEqual(self.code, 0)
        self.assertRegex(out, r"controls-card +same")
        self.assertRegex(out, r"song-card +not installed")
        self.assertEqual(self.read(CUSTOM), "#!/bin/bash\necho mine\n")

    def theme(self):
        self.put(i.THEME + "/theme.xml", "")

    def test_without_a_name(self):
        """on a new box what is recommended; later what is there, and no more"""
        self.assertIn("recommended", self.run_it())
        on = lambda: (
            {l.split()[0] for l in self.run_it("--check").splitlines() if l.split()[1:2] == ["same"]} - {"shared"}
        )
        self.assertEqual(on(), set(i.RECOMMENDED))
        self.run_it("chd")
        self.put(CARD, "old")
        self.assertNotIn("recommended", self.run_it())
        self.assertEqual(on(), {*i.RECOMMENDED, "chd"})

    def test_an_older_version_is_known(self):
        """a version that brings many files at once still finds the feature that an older one has put there"""
        table = i.FEATURES
        old = "motion_es.py polish_es.py forest_es.py setup_es.py scenes.py".split()  # menu-theme before it had sounds
        have = {i.SYS + "/menu-theme/" + n for n in old}
        box = mock.Mock(there=lambda paths: have & set(paths))
        self.assertEqual(i.there(box, table), ["menu-theme"])

    def test_painted_files(self):
        """a picture in the colour that was chosen is no difference; its green original is watched, and one that is gone
        is missed"""
        logo = i.THEME + "/Surprise Me/_inc/mainlogo.svg"
        self.theme()
        self.run_it("collections")
        green = self.read(logo)
        self.assertEqual(self.read("/userdata/system/collections/art/theme/Surprise Me/_inc/mainlogo.svg"), green)
        self.put(logo, "blue")
        self.assertRegex(self.run_it("--check"), r"collections +same")
        self.assertIn("nothing to do", self.run_it("collections"))
        self.assertEqual(self.read(logo), "blue")
        self.put("/userdata/system/collections/art/theme/Surprise Me/_inc/mainlogo.svg", "an old one")
        self.assertRegex(self.run_it("--check"), r"collections +differs")
        self.run_it("collections")
        self.assertEqual(self.read(logo), green)
        os.remove(self.root + logo)
        self.assertIn("missing: " + logo, self.run_it("--check"))
        self.run_it("collections")
        self.assertEqual(self.read(logo), green)

    def test_a_list_with_a_logo_of_ours_has_no_name_behind_it(self):
        """the theme hides the name for its own folders; for a list that it does not know it cannot"""
        its = {"auto-favorites", "ports"}  # it has these two
        self.theme()
        self.run_it("collections")
        logos = [n for n in os.listdir(TOP + "/collections/theme") if n not in {*its, "Online"}]
        self.assertGreater(len(logos), 4)
        for name in logos:
            self.assertIn("./../custom-collections/theme.xml", self.read("%s/%s/theme.xml" % (i.THEME, name)))
        for name in its:
            self.assertFalse(os.path.exists("%s%s/%s/theme.xml" % (self.root, i.THEME, name)))

    def test_accent(self):
        self.run_it("song-card")
        self.assertIn("saved #2C66B8", self.run_it("--accent", "blue"))
        self.assertEqual((self.code, self.read("/userdata/system/forest.json")), (0, '{"accent": "blue"}\n'))
        out = self.run_it("--accent", "x'; rm -rf $R; '")
        self.assertEqual(self.code, 1)
        self.assertIn("no colour", out)
        self.assertIn('"blue"', self.read("/userdata/system/forest.json"))
        self.assertIn("slate", self.run_it("--accent", "list"))
        self.run_it("--accent", "")
        self.assertEqual(self.code, 1)
        self.assertFalse(os.path.exists(self.root + CARD))

    def test_undo_gives_back_what_was_there(self):
        self.put(CARD, "old card", 0o700)
        self.put("/userdata/system/controls-card/note", "not ours")
        start = self.everything()
        self.run_it("controls-card", "song-card")
        self.assertNotEqual(self.read(CARD), "old card")
        self.put(CARD, "changed by hand")
        self.assertRegex(self.run_it("--check"), r"controls-card +differs")
        self.assertEqual(self.code, 1)
        # a second install must not take the hand-made one for the original
        self.run_it("controls-card")
        self.run_it("--undo", "controls-card")
        self.run_it("--undo", "song-card")
        self.assertEqual({p: v for p, v in self.everything().items() if "/forest" not in p}, start)
        self.assertIn("nothing to undo", self.run_it("--undo", "controls-card"))

    def test_same_files_are_left_alone(self):
        for mine, there in i.FEATURES["chd"].files:
            self.put(there, i.here(mine).decode())
        self.run_it("chd")
        self.assertIn("nothing to undo", self.run_it("--undo", "chd"))
        self.assertRegex(self.run_it("--check"), r"chd +same")

    def test_undo_leaves_no_empty_folders(self):
        self.put(i.PORTS + "/Other.sh", "mine")
        self.run_it("collections")
        self.assertTrue(os.access(self.root + "/userdata/system/bin/surprise", os.X_OK))
        self.assertFalse(os.path.exists(self.root + i.THEME))
        self.run_it("--undo", "collections")
        self.assertEqual(os.listdir(self.root + i.THEME) if os.path.isdir(self.root + i.THEME) else [], [])
        self.assertEqual(os.listdir(self.root + i.PORTS), ["Other.sh"])
        self.assertFalse(os.path.exists(self.root + "/userdata/system/collections"))

    def test_undo_ends_the_program(self):
        """only this one: the same file of another folder goes on"""
        self.run_it("quick-panel")
        path = "/userdata/system/quick-panel/panel.py"
        other = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, other)
        for f in (self.root + path, other + "/panel.py"):
            with open(f, "w") as t:
                t.write("import time; time.sleep(60)")
        runs, stays = (subprocess.Popen(["python3", "-I", f]) for f in (self.root + path, other + "/panel.py"))
        self.addCleanup(lambda: [(x.kill(), x.wait()) for x in (runs, stays)])
        self.assertIn("ended " + path, self.run_it("--undo", "quick-panel"))
        self.assertEqual(runs.wait(5), -15)
        self.assertIsNone(stays.poll())
        self.assertFalse(os.path.exists(self.root + path))

    def test_a_service(self):
        self.run_it("song-card")
        self.assertEqual(self.services(), ["song_card"])
        self.assertTrue(os.access(self.root + SONGS, os.X_OK))
        self.assertEqual(self.read(CUSTOM), "#!/bin/bash\necho mine\n")
        # switched off in Batocera's menu
        open(self.on, "w").close()
        self.assertRegex(self.run_it("--check"), r"song-card +same, its service is off")
        self.assertEqual(self.code, 0)
        self.put(SONG, "old")
        self.run_it("song-card")
        self.assertEqual(self.services(), [])
        os.remove(self.root + SONGS)
        self.assertRegex(self.run_it("--check"), r"(?s)song-card +differs.*missing: the service song_card")
        self.run_it("song-card")
        self.assertEqual(self.services(), ["song_card"])
        self.assertIn("nothing to do", self.run_it("song-card"))
        self.run_it("--undo", "song-card")
        self.assertEqual(self.services(), [])
        self.assertFalse(os.path.exists(self.root + SONGS))

    def test_the_old_lines_go(self):
        """from custom.sh, and from the service that Batocera 43 makes of it; what else is there stays, and so does who
        may run it"""
        for path in (CUSTOM, MOVED):
            with self.subTest(path):
                self.setUp()
                os.remove(self.root + CUSTOM)
                self.put(SONG, "mine")
                self.put(path, "#!/bin/bash\necho mine\n" + LINES + "echo later\n", 0o700)
                self.assertRegex(self.run_it("--check", "song-card"), "(?s)differs.*its old lines in " + path)
                self.run_it("song-card")
                self.assertEqual(self.read(path), "#!/bin/bash\necho mine\necho later\n")
                self.assertEqual(os.stat(self.root + path).st_mode & 0o777, 0o700)
                self.assertEqual(self.services(), ["song_card"])
                self.assertIn("nothing to do", self.run_it("song-card"))
                self.assertRegex(self.run_it("--check", "song-card"), r"song-card +same")
                # as before the first install
                self.run_it("--undo", "song-card")
                self.assertEqual(self.services(), [])
                self.assertEqual(self.read(path).split("\n# ")[0], "#!/bin/bash\necho mine\necho later\n")
                self.assertIn(LINES.strip(), self.read(path))

    def test_undo_after_batocera_moved_the_file(self):
        self.put(SONG, "mine")
        self.put(CUSTOM, "#!/bin/bash\necho mine\n" + LINES, 0o700)
        self.run_it("song-card")
        os.rename(self.root + CUSTOM, self.root + MOVED)
        self.run_it("--undo", "song-card")
        self.assertFalse(os.path.exists(self.root + CUSTOM))
        self.assertIn(LINES.strip(), self.read(MOVED))

    def test_an_update_from_0_5(self):
        """its installer kept the custom.sh from before; its undo has nothing to put back"""
        kept = i.BACKUP + "/song-card"
        self.put(kept + CUSTOM, "#!/bin/bash\necho mine\n")
        self.put(kept + "/added", "/userdata/system/bin/songcard.py\n")
        self.put(CUSTOM, "#!/bin/bash\necho mine\n" + LINES)
        self.run_it("song-card")
        self.run_it("--undo", "song-card")
        self.assertEqual(self.read(CUSTOM), "#!/bin/bash\necho mine\n")
        self.assertFalse(os.path.exists(self.root + SONGS))

    def test_undo_of_two_that_0_5_installed(self):
        """it wrote custom.sh for one after the other, so the copy of the second has the lines of the installer itself.
        They must not come back: they would start what is not there, every five seconds"""
        for moved in (False, True):
            with self.subTest(moved=moved):
                self.setUp()
                mine = "#!/bin/bash\necho mine\n"
                for name, path, before in (("song-card", SONG, mine), ("quick-panel", HOME, mine + LINES)):
                    self.put(i.BACKUP + "/" + name + CUSTOM, before)
                    self.put(i.BACKUP + "/" + name + "/added", path + "\n")
                    self.put(path, "0.5")
                self.put(MOVED if moved else CUSTOM, mine + LINES + PANEL)
                os.remove(self.root + CUSTOM) if moved else None
                self.run_it("song-card", "quick-panel")
                self.assertEqual(self.services(), ["song_card", "quick_panel"])
                self.assertEqual(self.read(MOVED if moved else CUSTOM), mine)
                for name in ("quick-panel", "song-card"):
                    self.run_it("--undo", name)
                    self.assertEqual(self.read(MOVED if moved else CUSTOM), mine)
                self.assertEqual(self.services(), [])
                self.assertFalse(os.path.exists(self.root + HOME))

    def test_undo_of_two_that_were_made_by_hand(self):
        for path in (SONG, HOME):
            self.put(path, "mine")
        self.put(CUSTOM, "#!/bin/bash\n" + LINES + PANEL + "exit 0\n")
        self.run_it("quick-panel", "song-card")
        self.assertEqual(self.read(CUSTOM), "#!/bin/bash\nexit 0\n")
        for name in ("quick-panel", "song-card"):
            self.run_it("--undo", name)
        text = self.read(CUSTOM)
        self.assertTrue(LINES.strip() in text and PANEL.strip() in text and text.endswith("\nexit 0\n"), text)
        self.assertEqual((self.read(HOME), self.read(SONG)), ("mine", "mine"))

    def test_somebodys_own_service_of_that_name(self):
        """is on afterwards if it was on before; ours does not switch it"""
        for on in ("", "song_card\n"):
            with self.subTest(on=on):
                self.setUp()
                self.put(SONGS, "#!/bin/bash\necho theirs\n", 0o755)
                with open(self.on, "w") as f:
                    f.write(on)
                self.run_it("song-card")
                self.run_it("--undo", "song-card")
                self.assertEqual(self.read(SONGS), "#!/bin/bash\necho theirs\n")
                self.assertEqual(self.services(), on.split())

    def test_no_service_no_change(self):
        """a Batocera without services: the old lines stay, for they are all that starts it"""
        os.remove(self.box.tools + "/batocera-services")
        self.put(CUSTOM, "#!/bin/bash\n" + LINES)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_it("song-card")
        self.assertEqual(self.read(CUSTOM), "#!/bin/bash\n" + LINES)

    def test_lines_without_an_end_are_left_alone(self):
        self.put(CUSTOM, LINES.replace("\nfi\n", "\n"))
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_it("song-card")
        self.assertEqual(self.read(CUSTOM), LINES.replace("\nfi\n", "\n"))
        self.assertEqual(self.services(), [])

    def test_switch(self):
        self.run_it("song-card")
        self.assertEqual(self.run_it("--set", "clock", "24"), "clock: 24\n")
        self.assertEqual(self.read("/userdata/system/forest.json"), '{"clock": "24"}\n')
        self.assertIn("24 *", self.run_it("--set"))
        self.assertIn("cannot be", self.run_it("--set", "clock", "x'; rm -rf $R; '"))
        self.assertEqual(self.code, 1)
        self.run_it("--off", "song-card")
        self.assertTrue(os.path.exists(self.root + "/userdata/system/song-card.off"))
        self.assertIn(", off", self.run_it("--check"))
        self.run_it("--on", "song-card")
        self.assertFalse(os.path.exists(self.root + "/userdata/system/song-card.off"))
        with self.assertRaises(SystemExit):
            self.run_it("--off", "pads")

    def test_check_changes_nothing(self):
        start = self.everything()
        self.run_it("--check")
        self.assertEqual(self.everything(), start)
        self.assertEqual(self.box.copies, 0)


@unittest.skipUnless(os.name == "posix", "needs a POSIX shell")
class Services(unittest.TestCase):
    """TMPDIR: where the scripts write their log. On the box that is /var/run, which only root may do"""

    def test_start_status_stop(self):
        for script, word in (("quick-panel/service.sh", "QUICK_PANEL"), ("song-card/service.sh", "SONG_CARD")):
            with self.subTest(script), tempfile.TemporaryDirectory() as d:
                with open(d + "/p.py", "w") as f:
                    f.write("import time\nopen(%r, 'a').write('x'); time.sleep(30)" % (d + "/log"))
                do = lambda what: subprocess.run(
                    ["bash", os.path.join(TOP, script), what],
                    env={**os.environ, word: d + "/p.py", "TMPDIR": d},
                    capture_output=True,
                    text=True,
                    timeout=5,
                ).stdout.strip()

                def until(want):
                    return any(do("status") == want or time.sleep(0.05) for _ in range(60))

                self.assertEqual(do("status"), "stopped")
                do("start")
                self.addCleanup(do, "stop")
                self.assertTrue(until("started"))
                do("start")
                time.sleep(0.3)
                # started once
                with open(d + "/log") as f:
                    self.assertEqual(f.read(), "x")
                do("stop")
                self.assertTrue(until("stopped"))
                time.sleep(0.3)
                self.assertEqual(do("status"), "stopped")

    def test_a_log_that_cannot_be_written(self):
        """a full disk, or no right to write there: the program is wanted, not its log"""
        with tempfile.TemporaryDirectory() as d:
            script = d + "/song_card"
            shutil.copy(TOP + "/song-card/service.sh", script)
            with open(d + "/p.py", "w") as f:
                f.write("open(%r, 'w').write('x'); raise SystemExit(3)" % (d + "/ran"))
            env = {**os.environ, "SONG_CARD": d + "/p.py", "TMPDIR": d + "/not there"}
            said = subprocess.run(["bash", script, "start"], env=env, timeout=5, capture_output=True, text=True)
            self.assertEqual((said.returncode, said.stderr), (0, ""))
            self.assertTrue(any(os.path.exists(d + "/ran") or time.sleep(0.05) for _ in range(60)))

    def test_stop_while_it_waits(self):
        """the program broke, and is about to be started again"""
        with tempfile.TemporaryDirectory() as d:
            with open(d + "/p.py", "w") as f:
                f.write("raise SystemExit('no Qt here')")
            script = d + "/song_card"
            shutil.copy(TOP + "/song-card/service.sh", script)
            do = lambda what: subprocess.run(
                ["bash", script, what], env={**os.environ, "SONG_CARD": d + "/p.py", "TMPDIR": d}, timeout=5
            )
            left = lambda: subprocess.run(["pgrep", "-f", script + " start"], capture_output=True, text=True).stdout
            do("start")
            time.sleep(0.4)
            self.assertTrue(left())
            do("stop")
            with open(d + "/song_card.log") as f:
                self.assertEqual(f.read(), "no Qt here\n")
            do("stop")
            time.sleep(0.2)
            self.assertEqual(left(), "")

    def test_stop_lets_the_shell_that_asked_live(self):
        with tempfile.TemporaryDirectory() as d:
            script = d + "/song_card"
            shutil.copy(TOP + "/song-card/service.sh", script)
            os.chmod(script, 0o755)
            self.assertEqual(
                subprocess.run(
                    ["bash", "-c", "%s stop; %s start; echo alive" % (script, script)],
                    env={**os.environ, "SONG_CARD": d + "/none.py", "TMPDIR": d},
                    capture_output=True,
                    text=True,
                    timeout=5,
                ).stdout,
                "alive\n",
            )
            subprocess.run([script, "stop"], timeout=5)

    def test_another_copy_has_it(self):
        """3 says so: then it is not started again and again"""
        with tempfile.TemporaryDirectory() as d:
            script = d + "/song_card"
            shutil.copy(TOP + "/song-card/service.sh", script)
            with open(d + "/p.py", "w") as f:
                f.write("raise SystemExit(3)")
            subprocess.run(
                ["bash", script, "start"], env={**os.environ, "SONG_CARD": d + "/p.py", "TMPDIR": d}, timeout=5
            )
            time.sleep(0.6)
            self.assertEqual(subprocess.run(["pgrep", "-f", script + " start"], capture_output=True).stdout, b"")


if __name__ == "__main__":
    unittest.main()
