"""setup.sh and the command "forest", the whole way: from a web server onto a stand-in box, a folder. The same programs run here as on a real one."""

import json, os, re, shutil, signal, subprocess, sys, tempfile, time, unittest, unittest.mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, os.path.dirname(os.path.abspath(__file__)), TOP + "/setup"]
import install as i

READY = os.name == "posix" and all(shutil.which(x) for x in ("curl", "git", "bash", "pgrep"))
if READY:
    import standin

SYS, SETUP, YOURS = i.SYS, i.SYS + "/forest-setup", i.SYS + "/forest-yours"
CARD, SONG, SONGS = SYS + "/controls-card/card.py", SYS + "/bin/songcard.py", i.SERVICES + "/song_card"


@unittest.skipUnless(READY, "needs a POSIX shell, curl and git")
class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.top)
        cls.server = s = standin.Server(cls.top)
        cls.addClassCleanup(s.close)
        s.make("0.6.0")

    def setUp(self):
        self.server.use("0.6.0")
        folder = tempfile.mkdtemp(dir=self.top)
        self.box = b = standin.Folder(folder)
        self.addCleanup(b.close)

    def line(self, *args, **more):
        return self.box.line(self.server, *args, **more)

    def forest(self, *args, **more):
        return self.box.forest(*args, **more)

    def ok(self):
        self.assertEqual(self.box.code, 0, self.box.out)

    def no(self, *words):
        self.assertNotEqual(self.box.code, 0, self.box.out)
        for w in words:
            self.assertIn(w, self.box.out)


class Whole(Case):
    def test_install_use_and_remove(self):
        b = self.box
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho mine\n", 0o700)
        b.put(SYS + "/.bashrc", "alias x=y\n")
        b.put(CARD, "somebody's", 0o700)
        start = b.everything()
        self.line("--features", "song-card,controller-check")
        self.ok()
        self.assertEqual(b.services(), ["song_card"])
        self.assertTrue(b.there(CARD), "what a feature needs comes along")
        self.assertFalse(b.there(SYS + "/quick-panel"))
        self.assertEqual(len(b.runs()), 1, "the service runs at once")
        self.assertIn('"audio.display_titles" value="false"', b.read(SYS + "/configs/emulationstation/es_settings.cfg"))
        self.assertIn("alias x=y\n# Forest", b.read(SYS + "/.bashrc"))
        self.assertIn("/userdata/system/bin", b.read(SYS + "/.profile"))
        out = self.forest()
        self.ok()
        self.assertRegex(out, r"song-card +on")
        self.assertIn("Batocera 42", out)
        self.assertIn("Not installed: ", out)
        self.assertNotIn("Changed", out)
        self.forest("off", "song-card")
        self.ok()
        self.assertRegex(self.forest(), r"song-card +off")
        self.assertTrue(b.there(SYS + "/song-card.off"))
        self.forest("on", "song-card")
        self.assertFalse(b.there(SYS + "/song-card.off"))
        self.forest("add", "sleep-timer")
        self.ok()
        self.assertEqual(sorted(b.services()), ["quick_panel", "song_card"])
        self.assertEqual(len(b.runs("sleeper2.py")), 1)
        self.forest("remove", "quick-panel")
        self.no("sleep-timer would not work without it")
        self.forest("remove", "quick-panel", "sleep-timer", "--yes")
        self.ok()
        self.assertEqual(b.services(), ["song_card"])
        self.assertEqual(b.runs("sleeper2.py"), [])
        self.assertFalse(b.there(SYS + "/quick-panel"))
        self.forest("off", "song-card")
        b.put(SYS + "/achievement-counts.json", "{}")
        self.forest("remove")
        self.no("--yes")
        self.forest("remove", "--yes")
        self.ok()
        self.assertEqual(b.everything(), start)
        self.assertEqual(b.services(), [])
        self.assertEqual(b.runs(), [])
        self.assertEqual(
            sorted(os.listdir(b.root + SYS)),
            [".bashrc", "batocera.conf", "configs", "controls-card", "custom.sh"],
            "no empty folder of ours",
        )

    def test_all(self):
        """without the theme: what needs it is left out, and said. With it: made, and given back by remove"""
        b = self.box
        b.games()
        self.line("--all")
        self.ok()
        self.assertIn("without menu-theme: it needs the theme", b.out)
        self.assertIn("without online: it needs Slippi or Project+", b.out)
        self.assertFalse(b.there(i.THEME))
        self.assertFalse(b.there(i.PORTS + "/Slippi.sh"))
        self.assertTrue(b.there(i.PORTS + "/Surprise Me.sh"))
        self.assertTrue(b.there(SYS + "/chd/chd.py"))
        self.assertIn("Surprise Me", b.read(SYS + "/configs/emulationstation/es_settings.cfg"))
        b.theme()
        theme = b.everything("/userdata/system", "/usr/bin")
        self.line("--all")
        self.ok()
        self.assertIn("new       menu-theme", b.out)
        self.assertEqual(b.read(i.THEME + "/snes/theme.xml"), "green")
        self.assertTrue(b.there(i.THEME + "/Party Games/theme.xml"))
        self.assertIn("instant", b.read(SYS + "/configs/emulationstation/es_settings.cfg"))
        b.put(i.THEME + "/nes/theme.xml", "by hand")
        b.put(SYS + "/achievement-sync/key", "secret")
        self.forest("remove", "--yes")
        self.ok()
        self.assertIn("  %s/achievement-sync/key" % SYS, b.out)
        self.assertEqual(b.read(YOURS + "/themes/es-theme-retrofix/nes/theme.xml"), "by hand")
        left = {p: v for p, v in b.everything("/userdata/system").items() if "/ports/" not in p}
        self.assertEqual(left, {p: v for p, v in theme.items() if "/ports/" not in p})
        self.assertNotIn("Surprise", b.read(SYS + "/configs/emulationstation/es_settings.cfg"))
        self.assertEqual(
            sorted(p for p in b.everything() if p.startswith(SYS) and "configs" not in p and "yours" not in p),
            [SYS + "/achievement-sync/key", SYS + "/batocera.conf"],
        )

    def test_from_the_menus_own_terminal(self):
        """its file manager is open, and the menu waits for it: what has to close the menu comes when that is closed, by
        itself"""
        b, settings = self.box, SYS + "/configs/emulationstation/es_settings.cfg"
        b.put("/filemanagerlauncher", "sleep 60; :")
        b.games()

        def until(what):
            end = time.time() + 20
            while not what() and time.time() < end:
                time.sleep(0.1)
            self.assertTrue(what())

        def files():
            x = subprocess.Popen(["bash", b.root + "/filemanagerlauncher"], start_new_session=True)
            self.addCleanup(x.wait)
            self.addCleanup(x.kill)
            return x

        x = files()
        self.line("--features", "collections,controls-card")
        self.ok()
        self.assertIn("close this window and the file manager", b.out)
        self.assertNotIn("Surprise Me", b.read(settings))
        self.assertIn("Then this is done by itself: collections\n", self.forest())
        self.assertNotIn("Not done", b.out, "nothing has gone wrong")
        x.kill()
        x.wait()
        until(lambda: b.there(settings) and "Surprise Me" in b.read(settings))
        until(lambda: not re.search("Not done|by itself", self.forest()))
        x = files()
        self.forest("remove", "controls-card", "--yes")
        self.ok()
        self.assertNotIn("close this window", b.out)
        self.assertFalse(b.there(CARD))
        self.forest("remove", "--yes")
        self.ok()
        self.assertIn("close this window", b.out)
        self.assertNotIn("Removed", b.out)
        time.sleep(1.5)
        self.assertTrue(b.there(SETUP))
        self.assertIn("Surprise Me", b.read(settings))
        x.kill()
        x.wait()
        until(lambda: not b.there(SETUP))
        self.assertNotIn("Surprise Me", b.read(settings))

    def test_more_than_one_word_while_it_waits(self):
        """the menu's file manager is open: the last word counts, and nothing is forgotten"""
        b, settings = self.box, SYS + "/configs/emulationstation/es_settings.cfg"
        b.put("/filemanagerlauncher", "sleep 60; :")
        b.games()

        def until(what):
            end = time.time() + 20
            while not what() and time.time() < end:
                time.sleep(0.1)
            self.assertTrue(what())

        def files():
            x = subprocess.Popen(["bash", b.root + "/filemanagerlauncher"], start_new_session=True)
            self.addCleanup(x.wait)
            self.addCleanup(x.kill)
            return x

        gone = lambda: (
            not subprocess.run(["pgrep", "-f", b.root + SETUP + "/.*manage.py after"], stdout=subprocess.PIPE).stdout
        )

        def close(x):
            x.kill()
            x.wait()
            until(gone)

        x = files()
        self.line("--features", "collections")
        self.ok()
        self.forest("add", "sleep-timer")
        self.ok()
        self.forest("back", "--yes")
        self.ok()
        self.assertIn("Then this is done by itself: collections\n", self.forest())
        # the one that waits is gone, after a restart for instance: then it does not come by itself
        subprocess.run(["pkill", "-9", "-f", b.root + SETUP + "/.*manage.py after"])
        until(gone)
        self.assertIn("Not done yet: collections", self.forest())
        self.forest("add", "chd")
        self.ok()
        close(x)
        self.assertIn("Surprise Me", b.read(settings))
        self.assertNotIn("Not done", self.forest())
        x = files()
        self.forest("remove", "collections", "--yes")
        self.ok()
        self.assertIn("forest remove collections", self.forest())
        self.forest("add", "song-card")
        self.ok()
        self.assertNotIn("forest remove", self.forest())
        self.assertIn("Then this is done by itself: song-card\n", b.out)
        close(x)
        self.assertRegex(self.forest(), r"collections +on")
        self.assertRegex(self.forest(), r"song-card +on")
        self.assertIn("display_titles", b.read(settings))
        for words, there in (("off on", True), ("off on off", False)):
            x = files()
            [self.forest(w, "song-card") for w in words.split()]
            close(x)
            self.assertEqual("display_titles" in b.read(settings), there, words)
        x = files()
        self.forest("remove", "--yes")
        self.assertIn("Then this is done by itself:  forest remove\n", self.forest())
        close(x)
        self.assertFalse(b.there(SETUP))
        self.assertNotIn("Surprise Me", b.read(settings))

    def test_a_removal_that_nobody_waits_for(self):
        """typed in the menu's own terminal, and then the box was switched off: it is not carried out with something else,
        weeks later"""
        b = self.box
        b.put("/filemanagerlauncher", "sleep 60; :")
        self.line("--features", "song-card,sleep-timer")
        self.ok()
        waits = lambda: (
            subprocess.run(["pgrep", "-f", b.root + SETUP + "/.*manage.py after"], stdout=-3).returncode == 0
        )

        def until(what):
            end = time.time() + 20
            while not what() and time.time() < end:
                time.sleep(0.1)
            self.assertTrue(what())

        for words in (
            ("off", "song-card"),
            ("set", "clock", "24"),
            ("colour", "blue"),
            ("add", "chd"),
            ("back", "--yes"),
        ):
            with self.subTest(words):
                x = subprocess.Popen(["bash", b.root + "/filemanagerlauncher"], start_new_session=True)
                self.addCleanup(x.wait)
                self.addCleanup(x.kill)
                self.forest("remove", "--yes")
                self.assertIn("forest remove", self.forest())
                self.assertTrue(waits())
                subprocess.run(["pkill", "-9", "-f", b.root + SETUP + "/.*manage.py after"])
                until(lambda: not waits())
                self.assertIn("Not done:  forest remove\n", self.forest())
                self.forest(*words)
                self.ok()
                x.kill()
                x.wait()
                until(lambda: not waits())
                self.assertTrue(b.there(SETUP))
                self.assertNotIn("forest remove", self.forest())

    def test_a_removal_that_waits_and_a_newer_word(self):
        """ "forest back" takes its place too; what is refused does not"""
        b = self.box
        b.put("/filemanagerlauncher", "sleep 60; :")
        self.line("--features", "song-card,sleep-timer")
        self.forest("add", "chd")
        self.ok()
        x = subprocess.Popen(["bash", b.root + "/filemanagerlauncher"], start_new_session=True)
        self.addCleanup(x.wait)
        self.addCleanup(x.kill)
        self.forest("remove", "--yes")
        for words in (("set", "clock", "99"), ("colour", "nonsense"), ("off", "chd"), ("remove", "pads", "--yes")):
            self.forest(*words)
            self.assertNotEqual(b.code, 0, words)
            self.assertIn("forest remove", self.forest(), words)
        self.forest("back", "--yes")
        self.ok()
        self.assertNotIn("forest remove", self.forest())
        x.kill()
        x.wait()
        time.sleep(3)
        self.assertTrue(b.there(SETUP))
        self.assertRegex(self.forest(), r"Not installed: (.|\n)*chd")

    def test_a_removal_that_cannot_begin(self):
        """the menu's file cannot be read: nothing was changed, and that is true of an edited theme file as well"""
        b = self.box
        b.theme()
        self.line("--features", "menu-theme,collections")
        self.ok()
        b.put(i.THEME + "/snes/theme.xml", "by hand")
        b.put(SYS + "/configs/emulationstation/es_settings.cfg", '<?xml version="1.0"?>\n<config>\n\t<bool name=\n')
        self.forest("remove", "--yes")
        self.no("It did not work", "Everything is as it was before")
        self.assertEqual(b.read(i.THEME + "/snes/theme.xml"), "by hand")
        self.assertFalse(b.there(YOURS + "/themes"))

    def test_another_theme_is_shown(self):
        """the theme is changed, but nobody sees it until it is chosen: that is said, and no more once it is"""
        b = self.box
        b.theme()
        self.line("--features", "menu-theme")
        self.ok()
        self.assertIn("Choose RetroFix", b.out)
        self.assertIn("Choose RetroFix", self.forest())
        path = SYS + "/configs/emulationstation/es_settings.cfg"
        b.put(
            path, b.read(path).replace("</config>", '\t<string name="ThemeSet" value="es-theme-retrofix" />\n</config>')
        )
        self.assertRegex(self.forest(), r"menu-theme +on\n")

    def test_a_theme_that_is_not_known(self):
        """it stays as it was; the rest is installed, and it is tried again"""
        b = self.box
        b.theme()
        b.put(i.THEME + "/strange", "")
        b.put(SYS + "/x", "")
        self.line("--features", "menu-theme")
        self.ok()
        self.assertIn("not known", b.out)
        self.assertEqual(
            (b.read(i.THEME + "/snes/theme.xml"), b.there(i.THEME + "/_inc/assets/forest-a.png")), ("red", False)
        )
        self.assertIn("Not done yet: menu-theme", self.forest())
        os.remove(b.root + i.THEME + "/strange")
        self.line()
        self.ok()
        self.assertEqual(b.read(i.THEME + "/snes/theme.xml"), "green")
        self.assertNotIn("Not done", self.forest())


class Refused(Case):
    """nothing is changed, and one line says why"""

    def same(self, *words, args=("--all",), **more):
        start = self.box.everything()
        self.line(*args, **more)
        self.no(*words)
        self.assertEqual(self.box.everything(), start)
        self.assertFalse(self.box.there(SETUP))
        self.assertEqual(self.box.services(), [])

    def test_the_box(self):
        b = self.box
        b.put("/usr/share/batocera/batocera.version", "41 2025/01/01")
        self.same("Batocera 41", "42 to 44", "--force")
        b.put("/usr/share/batocera/batocera.version", "45-dev-abc 2026")
        self.same("45")
        self.line("--features", "pads", "--force")
        self.ok()
        self.forest("remove", "--yes")
        self.ok()
        b.put("/usr/share/batocera/batocera.version", "44 2026/11/17")
        b.put("/usr/share/batocera/batocera.arch", "x86-64-v3")
        self.same("Wayland")
        b.put("/usr/share/batocera/batocera.arch", "x86_64")
        os.remove(b.stubs + "/evdev.py")
        shutil.rmtree(b.stubs + "/PyQt5")
        standin.put(b.stubs + "/PyQt5/__init__.py", "")
        standin.put(b.stubs + "/evdev.py", "raise ImportError")
        self.same("no PyQt5", "no evdev")
        os.remove(b.root + "/usr/share/batocera/batocera.version")
        self.same("not a Batocera box")

    def test_the_download(self):
        """broken off, changed, not there, no answer"""
        s = self.server
        name = s.folder + "/batocera-forest-0.6.0.tar"
        with open(name, "rb") as f:
            data = f.read()
        self.addCleanup(standin.put, name, data)
        standin.put(name, data[:100000])
        self.same("checksum")
        standin.put(name, data.replace(b"import", b"imp0rt", 1))
        self.same("checksum")
        os.remove(name)
        self.same("There is no http")
        standin.put(name, data)
        self.same("No answer", env={"FOREST_FROM": "http://127.0.0.1:9"})
        self.same("broke off", env={"FOREST_FROM": "http://127.0.0.1:%d" % self.cut(data)})
        # the script itself is cut
        self.same(shell='curl -fsSL "$0/setup.sh" | head -c 3000 | bash -s -- "$@"; exit 1')

    def cut(self, data):
        """a server that promises more than it gives"""
        import socket, threading

        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(5)
        self.addCleanup(s.close)

        def serve():
            while True:
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                c.recv(4096)
                c.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: %d\r\n\r\n" % len(data) + data[:50000])
                c.close()

        threading.Thread(target=serve, daemon=True).start()
        return s.getsockname()[1]

    def test_the_words(self):
        self.same("no terminal", "quick-panel", args=())
        self.same("There is no nonsense", args=("--features", "nonsense"))
        self.same("not installed here", args=("--update",))
        self.same("menu-theme needs the theme", args=("--features", "menu-theme"))

    def test_dry_run(self):
        start = self.box.everything()
        self.line("--all", "--dry-run")
        self.ok()
        self.assertIn("new       quick-panel", self.box.out)
        self.assertEqual(self.box.everything(), start)
        self.assertFalse(self.box.there(SETUP))


class Broken(Case):
    """a change that does not come to its end"""

    def state(self):
        return self.box.everything(SETUP), self.box.services()

    def test_a_step_that_fails(self):
        b = self.box
        b.put(CARD, "somebody's")
        start = b.everything()
        self.line("--features", "controls-card,quick-panel", env={"BREAK": "quick_panel"})
        self.no("Everything is as it was before")
        self.assertEqual(b.everything(), start)
        self.assertFalse(b.there(SETUP))
        self.line("--features", "controls-card,song-card")
        self.ok()
        before = self.state()
        self.forest("add", "quick-panel", env={"BREAK": "quick_panel"})
        self.no("Everything is as it was before")
        self.assertEqual(self.state(), before)
        self.assertEqual(len(b.runs()), 1)
        self.assertRegex(self.forest(), r"song-card +on")

    def kill(self, where, *args):
        """the box is switched off right after this function"""
        tree = self.box.read(SETUP + "/current").strip()
        program = "%s/%s/setup" % (SETUP, tree)
        return self.box.run(
            [
                sys.executable,
                "-c",
                "import sys, os; sys.path.insert(0, %r); import manage as m\nt = %s; old = getattr(*t)\ndef cut(*a, **k): old(*a, **k); os.kill(os.getpid(), 9)\nsetattr(*t, cut); m.main(sys.argv[1:])"
                % (self.box.root + program, where),
                *args,
            ],
            self.box.env,
        )

    def test_switched_off_in_the_middle(self):
        b = self.box
        self.line("--features", "song-card")
        self.ok()
        before = self.state()
        for where in ("(m.install, 'install')", "(m, 'command')", "(m, 'write')"):
            with self.subTest(where):
                self.kill(where, "add", "controls-card", "quick-panel")
                self.assertEqual(b.code, -9)
                self.assertIn("cut off", self.forest())
                self.line()
                self.ok()
                self.assertIn("put back", b.out)
                self.assertEqual(self.state()[1], ["song_card"])
                self.assertEqual(self.state(), before)
        self.kill("(m.install, 'undo')", "remove", "--yes")
        self.assertEqual(b.code, -9)
        self.assertFalse(b.there(SONG))
        self.line()
        self.ok()
        self.assertEqual(self.state(), before)

    def test_switched_off_while_it_is_put_back(self):
        self.line("--features", "song-card")
        self.ok()
        before = self.state()
        self.kill("(m.install, 'install')", "add", "controls-card")
        self.kill("(m.before, 'move')", "off", "song-card")
        self.assertEqual(self.box.code, -9)
        self.line()
        self.ok()
        self.assertEqual(self.state(), before)

    def test_a_removal_that_is_cut_off_makes_no_copies(self):
        """what was there before Forest is in its place for a moment, and is not taken for something new"""
        b = self.box
        b.put(CARD, "somebody's")
        self.line("--features", "controls-card")
        before = self.state()
        self.kill("(m.install, 'undo')", "remove", "--yes")
        self.assertEqual(b.read(CARD), "somebody's")
        self.line()
        self.ok()
        self.assertEqual(self.state(), before)

    def test_two_at_once(self):
        import fcntl

        b = self.box
        self.line("--features", "pads")
        os.makedirs(b.root + "/var/run", exist_ok=True)
        with open(b.root + "/var/run/forest-setup.lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            start = b.everything()
            self.line()
            self.no("another window")
            self.forest("add", "chd")
            self.no("another window")
            self.assertEqual(b.everything(), start)
        self.line()
        self.ok()

    def test_the_terminal_goes(self):
        """a lost connection, or Ctrl-C, in the middle"""
        b = self.box
        self.line("--features", "pads")
        before = self.state()
        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            standin.put(
                b.tools + "/batocera-services",
                "#!/bin/sh\n[ $1 != enable ] || { kill -%d $(ps -o ppid= -p $PPID); sleep 1; }\n" % sig,
                0o755,
            )
            self.forest("add", "song-card")
            self.no("it was stopped", "Everything is as it was before")
            self.assertEqual(self.state(), before)


class Owner(Case):
    """what belongs to the owner, and what the other way of installing does on the same box"""

    def pc(self, what, *args):
        """install.py, as from a PC"""
        import contextlib, io

        old = dict(os.environ)
        os.environ.update({k: self.box.env[k] for k in ("ON", "PATH", "BREAK", "TMPDIR")})
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                what(i.Here(self.box.root), *args)
        finally:
            os.environ.clear()
            os.environ.update(old)

    def test_back_leaves_what_was_written_since(self):
        b = self.box
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho old\n")
        b.put(SYS + "/.bashrc", "alias a=b\n")
        self.line("--features", "pads")
        self.ok()
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho new\n")
        b.put(SYS + "/.bashrc", b.read(SYS + "/.bashrc") + "alias c=d\n")
        b.put(i.SERVICES + "/custom_service", "mine")
        b.put(SYS + "/.bash_profile", "mine")
        b.put(SYS + "/pads/wii_games.py", "my own")
        self.forest("back")
        self.ok()
        self.assertEqual(
            [
                b.read(p)
                for p in (SYS + "/custom.sh", SYS + "/.bashrc", i.SERVICES + "/custom_service", SYS + "/.bash_profile")
            ],
            ["#!/bin/bash\necho new\n", "alias a=b\nalias c=d\n", "mine", "mine"],
        )
        self.assertEqual(b.read(YOURS + "/system/pads/wii_games.py"), "my own")
        self.assertFalse(b.there(SYS + "/.profile"))
        self.assertFalse(b.there(SETUP))

    def test_the_same_after_a_power_cut(self):
        b = self.box
        self.line("--features", "pads")
        kill = Broken.kill
        kill(self, "(m.install, 'install')", "add", "song-card")
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho new\n")
        self.line()
        self.ok()
        self.assertIn("put back", b.out)
        self.assertIn("echo new", b.read(SYS + "/custom.sh"))
        self.assertFalse(b.there(SONG))

    def test_old_lines_come_back(self):
        """the lines of 0.5 in custom.sh: back with "back", also beside what was written since"""
        from test_install import LINES

        b = self.box
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho mine\n" + LINES)
        start = b.read(SYS + "/custom.sh")
        self.line("--features", "song-card")
        self.assertNotIn("songcard", b.read(SYS + "/custom.sh"))
        self.forest("back")
        self.assertEqual(b.read(SYS + "/custom.sh"), start)
        self.line("--features", "song-card")
        b.put(SYS + "/custom.sh", "#!/bin/bash\necho later\n")
        self.forest("back")
        self.ok()
        self.assertIn("you have changed it since", b.out)
        self.assertIn("later", b.read(SYS + "/custom.sh"))
        self.assertEqual(b.read(YOURS + "/system/custom.sh.before"), start)

    def test_a_removal_that_is_cut_off_brings_the_theme_and_the_lists_back(self):
        b = self.box
        b.theme()
        b.games()
        self.line("--features", "menu-theme,collections")
        self.ok()
        settings = SYS + "/configs/emulationstation/es_settings.cfg"
        kill = Broken.kill
        on = lambda: (
            b.read(i.THEME + "/snes/theme.xml"),
            "Surprise Me" in b.read(settings),
            "instant" in b.read(settings),
        )
        self.assertEqual(on(), ("green", True, True))
        for where in ("(m.install, 'undo')", "(m, 'run')"):
            kill(self, where, "remove", "--yes")
            self.assertEqual(b.code, -9)
            self.line()
            self.ok()
            self.assertEqual(on(), ("green", True, True), where)
            self.assertNotIn("Not done", self.forest())
        kill(self, "(m.install, 'undo')", "remove", "menu-theme", "--yes")
        self.forest("add", "pads")
        self.ok()
        self.assertEqual(on(), ("green", True, True))

    def test_settings(self):
        """one command; what has to run for it to be seen runs by itself, and only then"""
        b = self.box
        b.games()
        self.line("--features", "collections")
        self.ok()
        menu = SYS + "/configs/emulationstation/es_settings.cfg"
        shown = lambda: re.search(r'CollectionSystemsCustom" value="([^"]*)"', b.read(menu))[1]
        self.assertEqual(shown(), "Surprise Me")
        out = self.forest("set")
        self.ok()
        self.assertRegex(out, r"clock +auto")
        self.assertRegex(out, r"accent +forest")
        self.forest("set", "clock", "24")
        self.ok()
        self.assertNotIn("menu may close", b.out)
        self.assertEqual(self.forest("set", "clock"), "clock: 24\n")
        self.assertEqual(self.forest("clock"), "clock: 24\n")
        self.forest("set", "lists", "party", "guitar")
        self.ok()
        self.assertIn("menu may close", b.out)
        self.assertEqual(shown(), "")
        self.forest("lists", "all")
        self.ok()
        self.assertEqual(shown(), "Surprise Me")
        self.assertNotIn("StartupSystem", b.read(menu))
        self.forest("set", "continue_playing", "start")
        self.assertIn('"StartupSystem" value="recent"', b.read(menu))
        for words in (("set", "clock", "25"), ("set", "nonsense"), ("set", "nonsense", "1")):
            self.forest(*words)
            self.assertNotEqual(b.code, 0, words)
        start = b.everything()
        self.forest("set", "clock", "12", "--dry-run")
        self.assertEqual(b.everything(), start)
        self.assertEqual(
            json.loads(b.read(SYS + "/forest.json")), {"clock": "24", "games": {"continue_playing": "start"}}
        )
        self.forest("remove", "--yes")
        self.ok()
        self.assertNotIn("recent", b.read(menu))
        self.assertIn("yours, and stays", b.out)
        self.line("--features", "sleep-timer")
        self.assertEqual(self.forest("clock"), "clock: 24\n")

    def test_a_theme_file_that_was_edited(self):
        b = self.box
        b.theme()
        self.line("--features", "menu-theme")
        b.put(i.THEME + "/snes/theme.xml", "by hand")
        mine = b.read(SYS + "/menu-theme/files.json")
        b.run([sys.executable, b.root + SYS + "/menu-theme/setup_es.py", "on"], b.env)
        self.ok()
        self.assertEqual(
            (b.read(i.THEME + "/snes/theme.xml"), b.read(YOURS + "/themes/es-theme-retrofix/snes/theme.xml")),
            ("green", "by hand"),
        )
        os.remove(b.root + SYS + "/menu-theme/files.json")
        b.run([sys.executable, b.root + SYS + "/menu-theme/setup_es.py", "on"], b.env)
        self.assertEqual(b.read(SYS + "/menu-theme/files.json"), mine)
        self.assertFalse(b.there(YOURS + "/themes/es-theme-retrofix/snes/theme.xml.2"), "what is ours is no copy")

    def test_both_ways_on_one_box(self):
        b = self.box
        b.put(SONG, "somebody's")
        start = b.everything()
        self.line("--features", "controls-card")
        self.pc(i.install, ["song-card"])
        self.assertRegex(self.forest(), r"song-card +on")
        self.forest("back")
        self.ok()
        self.assertIn("def ", b.read(SONG))
        self.assertEqual(b.read(i.BACKUP + "/song-card" + SONG), "somebody's")
        self.line()
        self.ok()
        self.forest("remove", "--yes")
        self.ok()
        self.assertEqual(b.everything(), start)
        self.assertEqual((b.services(), b.runs()), ([], []))

    def test_an_own_command_of_that_name(self):
        b = self.box
        b.put(SYS + "/bin/forest", "#!/bin/sh\necho trees\n", 0o755)
        start = b.everything()
        self.line("--features", "pads")
        self.assertIn("pads", self.forest())
        self.line("--features", "chd")
        self.forest("remove", "--yes")
        self.ok()
        self.assertEqual(b.everything(), start)

    def test_small_words(self):
        self.line("--features", "song-card,pads")
        self.forest("off", "song-card", "pads")
        self.no("forest remove pads")
        self.assertFalse(self.box.there(SYS + "/song-card.off"))
        self.assertIn("forest back", self.forest("help"))
        self.assertIn("forest colour", self.box.out)

    def test_the_colour(self):
        """follows an update, and what you have chosen stays when all else goes; what was coloured is no change of the
        owner's, what he has drawn is"""
        b = self.box
        b.theme()
        self.line("--features", "menu-theme,collections")
        theme = b.read(i.THEME + "/Surprise Me/theme.xml")
        self.assertIn("slate", self.forest("colour", "list"))
        self.forest("colour", "nonsense")
        self.assertNotEqual(b.code, 0)
        logo = i.THEME + "/Surprise Me/_inc/mainlogo.svg"
        b.put(logo, "drawn")
        b.put(i.THEME + "/snes/theme.xml", "by hand")
        self.forest("colour", "blue")
        self.assertIn("saved #2C66B8", b.out)
        self.assertIn("blue", b.read(SYS + "/forest.json"))
        self.assertEqual(b.read(YOURS + logo[len("/userdata") :]), "drawn")
        self.assertEqual(b.read(YOURS + "/themes/es-theme-retrofix/snes/theme.xml"), "by hand")
        self.assertNotIn("Changed by you", self.forest())
        shutil.rmtree(b.root + YOURS)
        self.assertEqual(
            b.read(i.THEME + "/Surprise Me/theme.xml"), theme.replace("187542", "2C66B8").replace("2FA866", "4894FF")
        )
        self.line()
        self.ok()
        self.assertIn("Nothing differs", b.out)
        self.assertIn("2C66B8", b.read(i.THEME + "/Surprise Me/theme.xml"))
        self.forest("remove", "--yes")
        self.ok()
        self.assertRegex(b.out, r"(?s)yours, and stays:.*/forest\.json")
        self.assertIn("blue", b.read(SYS + "/forest.json"))
        self.assertEqual(b.read(i.THEME + "/snes/theme.xml"), "red")
        self.assertEqual([p for p in b.everything() if p.startswith(YOURS) and not p.endswith("paint.py")], [])

    BG, BLUE = i.THEME + "/Party Games/_inc/bg.jpg", i.THEME + "/Party Games/theme.xml"

    def test_a_theme_edit_outlives_a_colour_that_was_cut_off(self):
        b = self.box
        b.theme()
        self.line("--features", "menu-theme")
        b.put(i.THEME + "/snes/theme.xml", "by hand")
        b.put(i.THEME + "/nes/theme.xml", "by hand too")
        themer = b.read(SYS + "/menu-theme/forest_es.py")
        b.put(SYS + "/menu-theme/forest_es.py", themer + "os.kill(os.getppid(), 9)\n")
        self.forest("colour", "blue")
        self.assertIn("Not done yet: ", self.forest())
        b.put(SYS + "/menu-theme/forest_es.py", themer)
        self.forest("colour", "blue")
        self.ok()
        self.assertNotIn("Not done", self.forest())
        self.assertEqual(b.read(YOURS + "/themes/es-theme-retrofix/snes/theme.xml"), "by hand")
        self.assertEqual(b.read(i.THEME + "/nes/theme.xml"), "by hand too")
        self.forest("remove", "menu-theme", "--yes")
        self.ok()
        self.assertEqual(
            (b.read(YOURS + "/themes/es-theme-retrofix/nes/theme.xml"), b.read(i.THEME + "/nes/theme.xml")),
            ("by hand too", "red"),
        )

    def test_pictures_of_the_lists(self):
        """in the chosen colour after "back" too, and one that the owner has drawn is copied before anything writes over
        it"""
        b = self.box
        b.theme()
        self.line("--features", "menu-theme,collections")
        mine = YOURS + self.BG[len("/userdata") :]
        self.forest("add", "pads")
        self.forest("colour", "blue")
        self.ok()
        self.assertIn("2C66B8", b.read(self.BLUE))
        self.assertFalse(b.there(YOURS))
        self.forest("back")
        self.ok()
        self.assertIn("2C66B8", b.read(self.BLUE))
        self.assertFalse(b.there(YOURS), "what paint.py made is not the owner's")
        self.forest("add", "pads")
        b.put(self.BG, "drawn")
        self.forest("back")
        self.ok()
        self.assertEqual(b.read(mine), "drawn")
        shutil.rmtree(b.root + YOURS)
        self.assertNotEqual(b.read(self.BG), "drawn")
        b.put(self.BG, "drawn")
        os.remove(b.root + i.PORTS + "/images/surprise-tile.png")
        self.line()
        self.ok()
        self.assertEqual(b.read(mine), "drawn")
        self.assertTrue(b.there(i.PORTS + "/images/surprise-tile.png"))
        shutil.rmtree(b.root + YOURS)
        b.run([sys.executable, b.root + SYS + "/forest/accent.py", "red"], b.env)
        self.forest("colour", "teal")
        self.ok()
        self.assertFalse([p for p in b.everything() if p.startswith(YOURS)])

    def test_nothing_of_the_theme_when_an_add_fails(self):
        b = self.box
        b.theme()
        self.line("--features", "pads")
        self.forest("colour", "blue")
        start = b.everything(SETUP)
        theme = b.read(i.THEME + "/snes/theme.xml")
        standin.put(b.tools + "/batocera-services", "#!/bin/sh\nexit 1\n", 0o755)
        self.forest("add", "menu-theme", "song-card")
        self.no("Everything is as it was before")
        self.assertEqual(b.everything(SETUP), start)
        self.assertEqual(theme, "red")

    def test_dry_run_of_each(self):
        b = self.box
        self.line("--features", "song-card")
        start = b.everything()
        for words in (
            ("off", "song-card"),
            ("on", "song-card"),
            ("colour", "blue"),
            ("add", "pads"),
            ("remove",),
            ("back",),
        ):
            self.forest(*words, "--dry-run")
            self.assertIn("Nothing was changed", b.out, words)
            self.assertEqual(b.everything(), start, words)

    def test_back_after_a_removal(self):
        """a file that the owner has made where one of ours was"""
        b = self.box
        self.line("--features", "pads,song-card")
        wii = i.DOLPHIN + "/8BitDo Nunchuk.ini"
        self.forest("remove", "pads", "--yes")
        b.put(wii, "my own")
        self.forest("back")
        self.ok()
        self.assertEqual(b.read(YOURS + wii[len("/userdata") :]), "my own")
        self.assertNotEqual(b.read(wii), "my own")

    def test_a_link_for_the_shell(self):
        b = self.box
        b.put(SYS + "/dots/bashrc", "alias a=b\n")
        os.symlink("dots/bashrc", b.root + SYS + "/.bashrc")
        start = b.everything()
        self.line("--features", "pads")
        two = b.read(SYS + "/dots/bashrc")
        self.assertIn("# Forest", two)
        self.forest("add", "chd")
        b.put(SYS + "/dots/bashrc", two + "alias c=d\n")
        self.forest("back")
        self.ok()
        self.assertEqual(b.read(SYS + "/dots/bashrc"), two + "alias c=d\n")
        b.put(SYS + "/dots/bashrc", two)
        self.forest("remove", "--yes")
        self.ok()
        self.assertEqual(b.everything(), start)

    def test_steam_games(self):
        """entries of ours come, and go with the feature, also when it is switched off; the games in Steam, and an entry
        made by hand, stay"""
        b = self.box
        steam = "/userdata/saves/flatpak/data/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"
        roms = "/userdata/roms/steam/"
        b.env.update(https_proxy="http://127.0.0.1:9", http_proxy="http://127.0.0.1:9", no_proxy="127.0.0.1")
        for app, name in ((11, "One"), (22, "Two")):
            b.put(
                "%s/appmanifest_%d.acf" % (steam, app),
                '"AppState"\n{\n\t"appid"\t\t"%d"\n\t"name"\t\t"%s"\n\t"StateFlags"\t\t"4"\n}\n' % (app, name),
            )
            b.put("%s/common/%s/game" % (steam, name), "x")
        b.put(roms + "Mine.steam", "steam://rungameid/22\n")
        start = b.everything()
        there = lambda: any(
            b.there(roms + "One.steam") and "One" in b.read(SYS + "/steam-games/entries.json") or time.sleep(0.1)
            for _ in range(150)
        )

        def done():
            return any(
                not subprocess.run(
                    ["pgrep", "-f", b.root + SYS + "/steam-games/entries.py"], stdout=subprocess.DEVNULL
                ).returncode
                == 0
                or time.sleep(0.1)
                for _ in range(150)
            )

        self.line("--features", "steam-games")
        self.ok()
        self.assertTrue(there())
        self.assertTrue(done())
        self.assertFalse(b.there(roms + "Two.steam"))
        self.line()
        self.ok()
        self.assertTrue(b.there(roms + "One.steam"))
        Broken.kill(self, "(m.install, 'undo')", "remove", "--yes")
        self.assertEqual(b.code, -9)
        self.assertFalse(b.there(roms + "One.steam"))
        self.line()
        self.ok()
        self.assertTrue(there(), "a removal that was cut off")
        self.assertTrue(done())
        self.forest("off", "steam-games")
        self.forest("remove", "steam-games", "--yes")
        self.ok()
        self.assertEqual(b.everything(), start)
        self.line("--features", "steam-games")
        self.assertTrue(there())
        self.assertTrue(done())
        b.put(roms + "One.steam", "steam://rungameid/555\n")
        self.forest("remove", "--yes")
        self.ok()
        self.assertIn("555", b.read(roms + "One.steam"))


class Update(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        s = cls.server
        text = standin.take(s.repo + "/install.py")
        table = text.replace(
            '("controls-card/guitar.py", SYS + "/controls-card/guitar.py"),',
            '("controls-card/more.py", SYS + "/controls-card/more.py"),',
        )
        assert text != table
        s.make(
            "0.7.0",
            install_DOT_py=table,
            controls_DASH_card__more_DOT_py="new = 1\n",
            controls_DASH_card__guitar_DOT_py=None,
            song_DASH_card__songcard_DOT_py=standin.take(TOP + "/song-card/songcard.py") + "# newer\n",
            CHANGELOG_DOT_md="# Changelog\n\n## 0.7.0 (2027-01-01)\n\n- a new thing\n\n## 0.6.0 (x)\n\n- an old thing\n",
        )
        # cannot be read by bash: the copying stops half way
        s.make("0.7.1", song_DASH_card__service_DOT_sh="#!/bin/bash\nif then\n")

    def test_the_line_again(self):
        b = self.box
        b.put(SYS + "/controls-card/note", "not ours")
        start = b.everything()
        self.line("--features", "controls-card,song-card,pads")
        self.forest("off", "song-card")
        b.put(SYS + "/forest.json", '{"accent": "blue"}\n')
        b.put(SYS + "/controls-card/mapping.json", "my buttons")
        b.put(SONG, "my own card")
        old = b.runs()
        wii = i.DOLPHIN + "/8BitDo Nunchuk.ini"
        os.remove(b.root + wii)
        self.server.use("0.7.0")
        self.forest("update", "--dry-run")
        self.ok()
        self.assertNotIn("newer", b.read(SONG))
        self.forest("update")
        self.ok()
        for text in (
            "From 0.6.0 to 0.7.0",
            "- a new thing",
            "stays     %s/controls-card/mapping.json" % SYS,
            "goes      controls-card: %s/controls-card/guitar.py" % SYS,
            "changes   song-card",
        ):
            self.assertIn(text, b.out)
        self.assertNotIn("an old thing", b.out)
        self.assertIn("# newer", b.read(SONG))
        self.assertEqual(b.read(YOURS + "/system/bin/songcard.py"), "my own card")
        self.assertEqual(b.read(SYS + "/controls-card/mapping.json"), "my buttons")
        self.assertTrue(b.there(wii))
        self.assertFalse(b.there(SYS + "/controls-card/guitar.py"))
        self.assertTrue(b.there(SYS + "/controls-card/more.py"))
        self.assertTrue(b.there(SYS + "/song-card.off"))
        self.assertIn("blue", b.read(SYS + "/forest.json"))
        self.assertEqual(len(b.runs()), 1)
        self.assertNotEqual(b.runs(), old, "it runs in its new version")
        out = self.forest()
        self.assertIn("Forest 0.7.0", out)
        self.assertIn("Changed by you: %s/controls-card/mapping.json" % SYS, out)
        self.line()
        self.ok()
        self.assertIn("mapping.json: you have changed it", b.out)
        self.forest("remove", "--yes")
        self.ok()
        self.assertEqual(
            {
                p: v
                for p, v in b.everything().items()
                if not p.startswith(YOURS) and p not in (SYS + "/forest.json", SYS + "/forest.json.lock")
            },
            start,
        )
        self.assertEqual(b.read(YOURS + "/system/controls-card/mapping.json"), "my buttons")

    def test_no_older_version(self):
        """whoever answers in place of the server cannot bring back one with a hole in it"""
        b = self.box
        self.server.use("0.7.0")
        self.line("--features", "song-card")
        self.ok()
        start = b.everything(SETUP)
        self.server.use("0.6.0")
        self.forest("update")
        self.no("0.7.0 is on the box", "Nothing was changed")
        self.assertEqual(b.everything(SETUP), start)
        self.forest("update", "--force")
        self.ok()
        self.assertIn("From 0.7.0 to 0.6.0", b.out)
        self.assertIn("Forest 0.6.0", self.forest())

    def test_no_update_over_an_open_line(self):
        """after a trial from another server: http is only for this box itself"""
        b = self.box
        self.line("--features", "pads")
        note = SETUP + "/state.json"
        said = json.loads(b.read(note))
        for place in ("http://192.0.2.1/setup.sh", "http://127.0.0.1.example.org/setup.sh", "ftp://127.0.0.1/setup.sh"):
            b.put(note, json.dumps({**said, "from": place}))
            self.forest("update")
            self.no("Run the line of the README")
        b.put(note, json.dumps(said))
        self.forest("update")
        self.ok()

    def test_an_update_that_fails(self):
        b = self.box
        self.line("--features", "controls-card,song-card")
        start = b.everything(SETUP)
        self.server.use("0.7.1")
        self.forest("update")
        self.no("Everything is as it was before")
        self.assertEqual(b.everything(SETUP), start)
        self.assertIn("Forest 0.6.0", self.forest())
        self.assertEqual(b.services(), ["song_card"])
        self.assertEqual(len(b.runs()), 1)
        self.assertEqual(len([n for n in os.listdir(b.root + SETUP) if n.startswith("0.")]), 1)

    def test_back(self):
        b = self.box
        b.put(CARD, "somebody's")
        start = b.everything()
        self.line("--features", "controls-card,song-card")
        one = b.everything(SETUP)
        self.server.use("0.7.0")
        self.line()
        self.ok()
        self.assertEqual(len([n for n in os.listdir(b.root + SETUP) if n.startswith("0.")]), 2)
        # that is no change: "back" still means the one before
        self.forest("update")
        self.ok()
        self.assertIn("Nothing differs", b.out)
        self.forest("back")
        self.ok()
        self.assertIn("Undone: update to 0.7.0", b.out)
        self.assertEqual(b.everything(SETUP), one)
        self.assertIn("Forest 0.6.0", self.forest())
        self.assertEqual(len(b.runs()), 1)
        self.forest("back")
        self.no("nothing to go back to")
        self.forest("add", "pads")
        self.ok()
        self.forest("remove", "pads", "--yes")
        self.ok()
        self.forest("back")
        self.ok()
        self.assertRegex(self.forest(), r"pads +on")
        self.forest("remove", "--yes")
        self.line("--features", "controls-card,song-card")
        b.put(SYS + "/forest/__pycache__/x.pyc", "")
        self.forest("off", "song-card")
        self.forest("back")
        self.ok()
        self.assertFalse(b.there(SYS + "/forest"))
        self.assertEqual(b.everything(), start)
        self.assertEqual((b.services(), b.runs()), ([], []))
        self.assertFalse(b.there(SETUP))

    def test_a_box_that_was_set_up_from_a_pc(self):
        """its features are found by their files; "back" leaves them as they were"""
        b = self.box
        box = i.Here(b.root)
        old = dict(os.environ)
        os.environ.update({k: b.env[k] for k in ("ON", "PATH", "BREAK", "TMPDIR")})
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        import contextlib, io

        with contextlib.redirect_stdout(io.StringIO()):
            i.install(box, ["controls-card", "chd", "song-card"])
        os.makedirs(b.root + SYS + "/backups", exist_ok=True)
        start = b.everything()
        self.line("--dry-run")
        self.ok()
        self.assertIn("Nothing differs", b.out)
        self.assertEqual(b.everything(), start)
        self.line()
        self.ok()
        out = self.forest()
        self.assertRegex(out, r"controls-card +on")
        self.assertRegex(out, r"chd +on")
        self.assertTrue(b.there(i.CHD + "/chd.py"))
        self.assertNotIn("pads  ", out)
        self.forest("back")
        self.ok()
        self.assertEqual(b.everything(), start)
        self.assertEqual(b.services(), ["song_card"])


@unittest.skipUnless(READY, "needs a POSIX shell")
class Parts(unittest.TestCase):
    def test_what_closes_the_menu(self):
        """the theme's program of 0.6.0 cannot work while others hold the menu closed: it runs by itself, as it did"""
        import manage

        off = ("menu-theme", *manage.THEME_OFF)
        self.assertEqual(manage.END[-1], off)
        with open(TOP + "/menu-theme/setup_es.py", "rb") as f:
            now = f.read()
        for text, groups in ((now, 1), (now.replace(b"\ndef job(", b"\ndef main_("), 2), (None, 2)):
            with unittest.mock.patch.object(manage, "read", lambda path, text=text: text):
                self.assertEqual(len(manage.at_once([manage.END[-3], manage.END[-2], off])), groups)
        self.assertFalse(manage.closes(("menu-theme", manage.THEME_OFF[0], "on")))

    def test_every_feature_has_its_words(self):
        import manage

        self.assertEqual(set(manage.MORE), set(i.FEATURES), "a feature needs a line in MORE, in setup/manage.py")
        for n, m in manage.MORE.items():
            self.assertLessEqual(len(m.about), 60, n)
            self.assertLessEqual(set(m.needs), set(i.FEATURES))
        self.assertTrue(all(x in i.RECOMMENDED for n in i.RECOMMENDED for x in manage.MORE[n].needs))
        self.assertLessEqual({s[0] for s in manage.START + manage.END}, set(i.FEATURES))
        paths = {p for f in (i.shared(), *i.FEATURES.values()) for _, p in f.files}
        self.assertLessEqual({SYS + s[1] for s in manage.START + manage.END}, paths)

    def test_an_older_version_from_a_pc_is_known(self):
        """as in test_install.py: the sounds that have come since do not count"""
        import manage

        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(manage, "ROOT", d):
            os.makedirs(d + SYS + "/menu-theme")
            for n in "motion_es polish_es forest_es setup_es scenes".split():
                open("%s%s/menu-theme/%s.py" % (d, SYS, n), "w").close()
            self.assertEqual(list(manage.adopted(i.FEATURES)), ["menu-theme"])

    def test_the_address(self):
        """is in one place of the program, and the README says the same"""
        script = standin.take(TOP + "/setup.sh")
        repo = next(x for x in script.split("\n") if x.startswith("REPO=")).split()[0][5:]
        self.assertIn(
            "curl -fsSL https://raw.githubusercontent.com/%s/main/setup.sh | bash" % repo,
            standin.take(TOP + "/README.md"),
        )
        self.assertIn("/%s/main/setup.sh | bash" % repo, script)
        for folder, _, names in os.walk(TOP + "/setup"):
            for n in names:
                n.endswith(".py") and self.assertNotIn(repo, standin.take(folder + "/" + n))

    def test_the_archive_is_the_same_everywhere(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = (standin.Server(d + "/" + x) for x in "ab")
            self.addCleanup(a.close)
            self.addCleanup(b.close)
            os.utime(a.repo + "/install.py", (1, 1))
            a.make("1.0")
            b.make("1.0")
            self.assertEqual(a.scripts, b.scripts)
            names = subprocess.run(
                ["tar", "-tf", a.folder + "/batocera-forest-1.0.tar"], stdout=subprocess.PIPE, text=True
            ).stdout.split("\n")
            self.assertIn("setup/manage.py", names)
            self.assertNotIn("setup.sh", names)
            self.assertIn("forest/fonts/OFL.txt", names)
            self.assertIn("LICENSE", names)
            for f in i.FEATURES.values():
                for mine, _ in f.files:
                    self.assertIn(mine, names)

    def test_every_controller(self):
        from choose import DOWN, GO, LEAVE, TICK, UP, buttons
        from forest.pads import Codes

        self.assertEqual(buttons(Codes()), {304: TICK, 305: LEAVE, 315: GO, 544: UP, 545: DOWN})
        its = buttons(Codes(297, 290, 289, ways=((292, "up"), (294, "down"), (293, "left"))))
        self.assertEqual(
            [its.get(c) for c in (290, 289, 297, 292, 294, 293, 304)], [TICK, LEAVE, GO, UP, DOWN, None, None]
        )

    def test_the_list(self):
        from choose import DOWN, TICK, UP, List, keys

        page = List([("a", "one", ""), ("b", "two", ""), ("c", "three", "not here")], ["a", "c"], {"b": ["a"]})
        self.assertEqual(page.ticked, {"a"})
        page.press(TICK)
        self.assertEqual(page.ticked, set())
        page.press(DOWN)
        page.press(TICK)
        self.assertEqual(page.ticked, {"a", "b"})
        page.press(UP)
        page.press(TICK)
        self.assertEqual(page.ticked, set())
        page.press(UP)
        page.press(TICK)
        self.assertEqual((page.at, page.ticked), (2, set()))
        lines = page.lines(30, 24)
        self.assertTrue(all(len(x[1] if isinstance(x, tuple) else x) <= 40 for x in lines))
        self.assertIn("not here", "".join(x[1] for x in lines if isinstance(x, tuple)))
        for high in (5, 8):
            self.assertTrue(any(isinstance(x, tuple) and x[0] for x in page.lines(80, high)))
        self.assertEqual(keys("\x1b[A\x1b[Bz \x1b[5~q"), [UP, DOWN, TICK, "leave"])

    def test_the_list_in_a_terminal(self):
        """a terminal of its own, as setup.sh gives it: ticks one off, one on, and starts"""
        import pty
        import select

        with tempfile.TemporaryDirectory() as d:
            s = standin.Server(d + "/s")
            self.addCleanup(s.close)
            s.make("0.6.0")
            b = standin.Folder(d + "/b")
            self.addCleanup(b.close)
            pid, fd = pty.fork()
            if not pid:
                os.execvpe(
                    "bash",
                    ["bash", "-c", 'curl -fsSL "$0/setup.sh" | bash', s.at],
                    {**b.env, "FOREST_FROM": s.at, "TERM": "xterm"},
                )
            text = b""

            def until(word, limit=60):
                nonlocal text
                end = time.time() + limit
                while word not in text and time.time() < end:
                    if not select.select([fd], [], [], 1)[0]:
                        continue
                    try:
                        text += os.read(fd, 65536)
                    except OSError:
                        break
                self.assertIn(word, text)

            until(b"install 9")
            text = b""
            os.write(fd, b" ")
            until(b"install 7")
            os.write(fd, b"\x1b[B\x1b[B\r")
            until(b"is on this box")
            _, code = os.waitpid(pid, 0)
            self.assertEqual(code, 0)
            self.assertFalse(b.there(SYS + "/quick-panel"))
            self.assertTrue(b.there(CARD))
            os.close(fd)


if __name__ == "__main__":
    unittest.main()
