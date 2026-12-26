"""The shared module, and rules for the whole repository."""

import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest import accent, counts, logo, look, menu, motion, pads, process, qt, x11  # noqa: E402

LINUX = sys.platform.startswith("linux")
try:
    import PyQt5
except ImportError:
    PyQt5 = None


class Look(unittest.TestCase):
    def test_colours(self):
        self.assertEqual(look.rgb(look.GREEN), (0x18, 0x75, 0x42))
        self.assertEqual(look.rgb(look.GREEN, 255), (0x18, 0x75, 0x42, 255))

    def test_text_can_be_read(self):
        def light(c):
            return sum(w * ((v / 255 + 0.055) / 1.055) ** 2.4 for w, v in zip((0.2126, 0.7152, 0.0722), look.rgb(c)))

        def contrast(a, b):
            a, b = sorted((light(a), light(b)))
            return (b + 0.05) / (a + 0.05)

        for text in (look.CREAM, look.DIM):
            for under in (look.BG, look.PANEL):
                self.assertGreater(contrast(text, under), 7)
        self.assertGreater(contrast(look.CREAM, look.GREEN), 4.5)
        self.assertGreater(contrast(look.GREEN, look.PANEL), 3)

    def test_fonts_are_there(self):
        for kind in ("Light", "Regular", "Bold"):
            self.assertTrue(os.path.isfile(look.font_file(kind)), kind)


class Motion(unittest.TestCase):
    def test_curves(self):
        for f, a, b in ((motion.ease, 0, 1), (motion.leave, 1, 0)):
            self.assertEqual((f(-1), f(0), f(1), f(2)), (a, a, b, b))

    def test_tube(self):
        """an old TV: a point, a line, and the line opens"""
        self.assertEqual((motion.tube(0), motion.tube(1)), ((0, 0), (1, 1)))
        wide, high = motion.tube(0.35)
        self.assertGreater(wide, 0.9)
        self.assertEqual(high, 0)
        self.assertEqual(motion.tube(0.5)[0], 1)

    def test_fade(self):
        self.assertEqual(motion.fade(0, 4), (0, 1))
        self.assertEqual(motion.fade(1, 4), (1, 1))
        self.assertEqual(motion.fade(4, 4), (1, 0))
        self.assertEqual(motion.fade(9, 4), (1, 0))

    def test_slide(self):
        s = motion.Slide(1.0)
        self.assertEqual(s.part(5), 0)
        s.start(5)
        self.assertEqual((s.part(5), s.part(5.5), s.phase), (0, 1, "stay"))
        self.assertEqual(s.part(6.3), 1)
        self.assertEqual(s.phase, "out")
        self.assertEqual((s.part(6.5), s.phase), (0, "off"))

    def test_frame(self):
        """never slower than the screen; a screen that does not say gets 16 ms"""
        self.assertEqual(
            [motion.frame(r) for r in (120, 119.88, 60, 59.94, 24, 0, None, 1000)], [8, 8, 16, 16, 41, 16, 16, 4]
        )

    def test_fast_first(self):
        """both ways: most of the way is over at half time"""
        self.assertGreater(motion.ease(0.5), 0.8)
        self.assertLess(motion.leave(0.5), 0.2)

    def test_back_in_from_the_way_out(self):
        s = motion.Slide(1.0)
        s.start(0)
        s.part(0.5)
        s.go(0.5)
        was = s.part(0.55)
        self.assertTrue(0 < was < 1)
        s.start(0.55)
        self.assertEqual((s.phase, s.moves), ("in", True))
        self.assertAlmostEqual(s.part(0.55), was)
        self.assertEqual((s.part(0.8), s.moves), (1, False))
        # it had long gone
        s.go(0.8)
        s.start(9)
        self.assertEqual(s.part(9), 0)

    def test_less_motion(self):
        """there at once and gone at once, and it stays as long"""
        with mock.patch.object(motion, "calm", lambda: True):
            s = motion.Slide(1.0)
            s.start(0)
            self.assertEqual((s.part(0), s.phase, s.moves), (1, "stay", False))
            self.assertEqual(s.part(0.9), 1)
            self.assertEqual((s.part(1.01), s.phase), (0, "off"))
            s.start(5)
            s.go(5.5)
            self.assertEqual((s.part(5.5), s.phase), (0, "off"))
            s.start(6)
            s.go(6)
            s.start(6)
            self.assertEqual(s.part(6), 1)

    def test_turning_round_does_not_jump(self):
        s = motion.Slide(1.0)
        s.start(0)
        was = s.part(0.06)
        s.go(0.06)
        self.assertEqual(s.phase, "out")
        self.assertAlmostEqual(s.part(0.06), was)
        # already on its way
        at = s.at
        s.go(0.07)
        self.assertEqual(s.at, at)
        s.drop()
        s.go(1)
        self.assertEqual(s.phase, "off")


class Process(unittest.TestCase):
    def test_what_runs(self):
        with tempfile.TemporaryDirectory() as d:

            def run(pid, *words):
                os.makedirs(d + "/" + pid)
                with open(d + "/" + pid + "/cmdline", "wb") as f:
                    f.write(b"\0".join(words) + b"\0")

            # a kernel thread or one that has just gone
            os.makedirs(d + "/self")
            os.makedirs(d + "/7")
            run("11", b"/bin/bash", b"/usr/bin/emulationstation-standalone")
            self.assertIsNone(process.menu(d))
            run("12", b"/usr/bin/emulationstation", b"--windowed")
            self.assertEqual(process.menu(d), "12")
            self.assertFalse(process.busy(d))
            run("13", b"tail", b"-f", b"-n", b"kodi.bin")
            self.assertFalse(process.busy(d))
            run("14", b"/usr/lib/kodi/kodi.bin", b"--standalone")
            self.assertTrue(process.busy(d))
            self.assertIsNone(process.find(process.GAME, 3, d))
            run("15", b"python3", b"/usr/bin/emulatorlauncher", b"-system")
            self.assertEqual(process.find(process.GAME, 3, d), "15")
            self.assertTrue(process.is_game("15", d))
            self.assertFalse(process.is_game("14", d))
            self.assertFalse(process.is_game("99", d))

    def test_the_launcher_of_batocera_44(self):
        for words, want in (
            ((b"python3", b"/usr/bin/batocera-launch", b"-system"), True),
            ((b"/usr/bin/batocera-launch", b"-system"), True),
            ((b"sh", b"-c", b"batocera-launch -system"), False),
            ((b"nano", b"/x/batocera-launch.log"), False),
        ):
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(d + "/15")
                with open(d + "/15/cmdline", "wb") as f:
                    f.write(b"\0".join(words) + b"\0")
                self.assertEqual((process.is_game("15", d), process.busy(d)), (want, want), words)

    def test_hotkeys(self):
        with tempfile.TemporaryDirectory() as d:
            paths, nothing = (d + "/context", d + "/state"), {"name": "", "keys": {}}
            keys = {"exit": ["KEY_LEFTSHIFT", "KEY_ESC"], "save_state": "KEY_F3"}
            self.assertEqual(process.hotkeys(paths), nothing)
            for path, text in (
                (paths[1], {"context": {"name": "retroarch", "keys": keys}, "include_common": True}),
                (paths[0], {"name": "retroarch", "keys": keys}),
            ):
                with open(path, "w") as f:
                    json.dump(text, f)
                self.assertEqual(process.hotkeys(paths), {"name": "retroarch", "keys": keys})
                os.remove(path)
            for broken in ("", "[]", "null", '{"name": "x"}', '{"context": null}', '{"keys": 3}', '{"ke'):
                with open(paths[0], "w") as f:
                    f.write(broken)
                self.assertEqual(process.hotkeys(paths), nothing, broken)

    def test_off(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(process.off("a", d + "/%s.off"))
            open(d + "/a.off", "w").close()
            self.assertTrue(process.off("a", d + "/%s.off"))

    @unittest.skipUnless(LINUX, "needs Linux")
    def test_only_copy(self):
        with tempfile.TemporaryDirectory() as d:
            lock = process.only_copy(d + "/lock")
            self.assertTrue(lock)
            self.assertIsNone(process.only_copy(d + "/lock"))
            lock.close()
            again = process.only_copy(d + "/lock")
            self.assertTrue(again)
            again.close()

    @unittest.skipUnless(LINUX, "needs Linux")
    def test_an_error_ends_it_quietly(self):
        code = (
            "import sys; sys.path.insert(0, %r); from forest import process; process.time_limit(5); raise OSError" % TOP
        )
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=5)
        self.assertEqual((done.returncode, done.stderr), (0, b""))


class Menu(unittest.TestCase):
    def test_answers(self):
        said = {"/runningGame": b'{"msg":"NO GAME RUNNING"}', "/reloadgames": b"OK"}
        asked = []

        class Web(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self):
                asked.append((self.command, self.path))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(said[self.path])

            do_GET = do_POST = answer

        web = http.server.HTTPServer(("127.0.0.1", 0), Web)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        old, menu.URL = menu.URL, "http://127.0.0.1:%d" % web.server_port
        try:
            self.assertIsNone(menu.running())
            said["/runningGame"] = b'{"path":"/userdata/roms/nes/a.nes"}'
            self.assertEqual(menu.running()["path"], "/userdata/roms/nes/a.nes")
            menu.reload()
            self.assertEqual(asked[-1], ("GET", "/reloadgames"))
            web.shutdown()
            web.server_close()
            with self.assertRaises(OSError):
                menu.running()
            # the menu ends in the middle of its answer
            for half in (b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{", b"what\r\n\r\n"):
                with socket.create_server(("127.0.0.1", 0)) as s:
                    menu.URL = "http://127.0.0.1:%d" % s.getsockname()[1]

                    def once():
                        c, _ = s.accept()
                        c.recv(4096)
                        c.sendall(half)
                        c.close()

                    t = threading.Thread(target=once, daemon=True)
                    t.start()
                    with self.assertRaises(OSError):
                        menu.running()
                    t.join()
        finally:
            menu.URL = old


class Counts(unittest.TestCase):
    def test_a_full_disk(self):
        """nothing is lost and nothing is left behind, for it is tried after every game"""
        with tempfile.TemporaryDirectory() as d:
            path = d + "/counts.json"
            counts.change({"a": [1, 2]}, path)
            there = sorted(os.listdir(d))
            with mock.patch.object(counts.json, "dump", side_effect=OSError(28, "No space left on device")):
                counts.change({"b": [1, 2]}, path)
            self.assertEqual(sorted(os.listdir(d)), there)
            self.assertEqual(counts.read(path), {"a": [1, 2]})
            counts.change({"b": [1, 2]}, path)
            self.assertEqual(len(counts.read(path)), 2)


class Window(unittest.TestCase):
    @unittest.skipUnless(PyQt5, "no PyQt5 here")
    def test_never_takes_the_focus(self):
        code = (
            """if 1:
            import sys; sys.path.insert(0, %r)
            from forest import qt; qt.offscreen()
            from PyQt5 import QtCore, QtWidgets; Qt = QtCore.Qt; app = QtWidgets.QApplication([])
            for through in (False, True):
                w = qt.window(click_through=through)(); f = w.windowFlags()
                assert f & Qt.WindowDoesNotAcceptFocus and f & Qt.BypassWindowManagerHint and f & Qt.WindowStaysOnTopHint and f & Qt.FramelessWindowHint
                assert bool(f & Qt.WindowTransparentForInput) == through and w.focusPolicy() == Qt.NoFocus
                assert w.testAttribute(Qt.WA_ShowWithoutActivating) and w.testAttribute(Qt.WA_OpaquePaintEvent)
            assert qt.font(30, bold=True).bold() and qt.font(30).pixelSize() == 30"""
            % TOP
        )
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    @unittest.skipUnless(shutil.which("Xvfb"), "needs Xvfb")
    def test_is_there_a_compositor(self):
        """asked at each game that the panel holds: no answer may end the program. Somebody who owns the word of the
        first screen is one"""
        r, w = os.pipe()
        x = subprocess.Popen(
            ["Xvfb", "-displayfd", str(w), "-nolisten", "tcp"], pass_fds=(w,), stderr=subprocess.DEVNULL
        )
        self.addCleanup(x.wait)
        self.addCleanup(x.kill)
        os.close(w)
        with os.fdopen(r) as f:
            at = ":" + f.readline().strip()
        code = (
            """if 1:
            import sys, ctypes; sys.path.insert(0, %r); from forest import x11
            print(x11.composited(), x11.composited()); s = x11.Screen(); x, d = s.x, ctypes.c_void_p(s.display)
            x.XCreateSimpleWindow.restype = x.XInternAtom.restype = ctypes.c_ulong; one = x.XCreateSimpleWindow(d, ctypes.c_ulong(s.root), 0, 0, 1, 1, 0, 0, 0)
            x.XSetSelectionOwner(d, ctypes.c_ulong(x.XInternAtom(d, b"_NET_WM_CM_S0", 0)), ctypes.c_ulong(one), 0); x.XSync(d, 0); print(x11.composited())"""
            % TOP
        )
        done = subprocess.run(
            [sys.executable, "-c", code], env=dict(os.environ, DISPLAY=at), capture_output=True, text=True
        )
        self.assertEqual((done.stdout, done.stderr), ("False False\nTrue\n", ""))

    @unittest.skipUnless(LINUX, "needs Linux")
    def test_no_screen(self):
        code = "import sys; sys.path.insert(0, %r); from forest import x11; x11.Screen()" % TOP
        done = subprocess.run(
            [sys.executable, "-c", code], env=dict(os.environ, DISPLAY=":99"), capture_output=True, text=True
        )
        self.assertIn("OSError", done.stderr)


@unittest.skipUnless(LINUX, "needs Linux")
class Hooks(unittest.TestCase):
    """from Batocera 44 on the launcher's pipes are open in its hooks a second time, under any number, and it waits for
    the end of them: no game would start"""

    def test_nothing_keeps_the_launchers_pipes(self):
        import fcntl  # not on Windows

        with tempfile.TemporaryDirectory() as folder:
            for name in ("card.py", "close.py", "unlocked.py", "playlog.py", "now.json"):
                with open(folder + "/" + name, "w") as f:
                    f.write("import sys, time\nif 'stop' not in sys.argv and 'start' not in sys.argv: time.sleep(20)\n")
            with open(folder + "/picked", "w") as f:
                f.write("Party Games\n")
            os.mkdir(folder + "/bin")
            os.symlink("/bin/true", folder + "/bin/iptables")
            env = {
                **os.environ,
                "PATH": folder + "/bin:" + os.environ["PATH"],
                "CONTROLS_CARD_DIR": folder,
                "CONTROLS_CARD_PID": folder + "/card.pid",
                "CONTROLS_CARD_OFF": folder + "/no",
                "GAME_CLOSE_DIR": folder,
                "GAME_CLOSE_OFF": folder + "/no",
                "GAME_CLOSE_PID": folder + "/close.pid",
                "UNLOCKED_DIR": folder,
                "UNLOCKED_OFF": folder + "/no",
                "UNLOCKED_PICKED": folder + "/picked",
                "PLAY_LOG": folder + "/playlog.py",
                "PLAY_LOG_OFF": folder + "/no",
                "PLAY_LOG_PID": folder + "/log.pid",
                "PLAY_LOG_WAIT": "0",
            }
            for hook, runs in (
                ("controls-card/controls-card.sh", "card.py"),
                ("game-close/game-close.sh", "close.py"),
                ("unlocked/unlocked.sh", "unlocked.py"),
                ("year-in-games/play-log.sh", "playlog.py"),
            ):
                r, w = os.pipe()
                high = [
                    fcntl.fcntl(w, fcntl.F_DUPFD, n) for n in (9, 19, 22)
                ]  # the next free ones: others may be taken
                self.addCleanup(subprocess.run, ["pkill", "-f", folder + "/" + runs])
                hooked = subprocess.Popen(
                    ["bash", "%s/%s" % (TOP, hook), "gameStart", "n64", "libretro", "x", "/a.z64"],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=w,
                    stderr=w,
                    pass_fds=(w, *high),
                )
                for fd in (w, *high):
                    os.close(fd)
                said = []
                reader = threading.Thread(target=lambda: said.append(os.read(r, 1000)), daemon=True)
                reader.start()
                reader.join(10)
                self.assertEqual((hook, said), (hook, [b""]))
                os.close(r)
                # it does run
                self.assertEqual(hooked.wait(5), 0)
                self.assertEqual(
                    subprocess.run(["pgrep", "-f", folder + "/" + runs], stdout=subprocess.DEVNULL).returncode, 0, hook
                )


class Key(unittest.TestCase):
    """from Batocera 44 on the screen lets in only programs that have its key"""

    def test_where_it_is(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ):
            os.environ.pop("XAUTHORITY", None)
            with mock.patch.object(x11, "KEY", folder + "/key"):
                # up to 43 there is none
                x11.key()
                self.assertNotIn("XAUTHORITY", os.environ)
                open(folder + "/key", "w").close()
                qt.screen()
                self.assertEqual(os.environ["XAUTHORITY"], folder + "/key")
                os.environ["XAUTHORITY"] = "/mine"
                x11.key()
                self.assertEqual(os.environ["XAUTHORITY"], "/mine")


@unittest.skipUnless(os.path.exists(TOP + "/.git"), "not a checkout")
class Repository(unittest.TestCase):
    def files(self):
        listed = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard"], cwd=TOP, capture_output=True, text=True
        ).stdout.splitlines()
        if not listed:
            self.skipTest("git lists nothing here")
        return [
            f
            for f in listed
            if not f.endswith((".ttf", ".png", ".jpg", ".webp", ".wav")) and os.path.isfile(os.path.join(TOP, f))
        ]

    def test_nothing_private(self):
        """no addresses of the home network, no e-mail, no keys, no paths of the PC"""
        private = re.compile(
            r"\b(?:192\.168|10\.\d+|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+\b|(?!root@batocera\.local\b)\b[\w.+-]+@[\w-]+\.[a-z]{2,}|BEGIN [A-Z ]*PRIVATE KEY|[Cc]:[\\/]+Users[\\/]|/home/\w+"
        )
        for f in self.files():
            if f == "forest/fonts/OFL.txt" or f == "tests/test_shared.py":
                continue
            with open(os.path.join(TOP, f), encoding="utf-8") as text:
                self.assertIsNone(private.search(text.read()), f)

    def test_line_ends(self):
        for f in self.files():
            with open(os.path.join(TOP, f), "rb") as text:
                self.assertFalse(b"\r" in text.read(), f)

    def test_python_compiles(self):
        for f in self.files():
            if f.endswith(".py"):
                with open(os.path.join(TOP, f), encoding="utf-8") as text:
                    compile(text.read(), f, "exec")

    def test_colours_come_from_look(self):
        """a feature that writes one of our colours, or any green of its own, stays as it is when the owner chooses
        another accent"""
        # a guitar's green fret; the player and the fret of the lists' logos, which paint.py takes care of; a pumpkin's stem
        real = {
            "controls-card/guitar.py": {"#2FA866"},
            "collections/art.py": {"#34B86C"},
            "forest/letters_season.py": {"#5E8C3A"},
            # the year in games: hills and grass; road signs, and two of many bright papers and blocks; grass and a pipe
            "year-in-games/more.py": {"#3E9C6A", "#4FAE55", "#66B7A0"},
            "year-in-games/upclose.py": {"#1B7A4B", "#0E8069", "#0FA38C"},
            "year-in-games/worlds.py": {"#0E3B23", "#0E6B35", "#14503A", "#17603A", "#1F7A53", "#268A48", "#2F9E55"},
        }
        ours = {look.BG, look.PANEL, look.LINE, look.CREAM, look.DIM}
        home = accent.oklch(accent.channels(accent.DEFAULT))[2]

        def green(c):
            _, strong, hue = accent.oklch(accent.channels(c))
            return strong > 0.03 and abs(hue - home) < 0.5

        self.assertTrue(all(map(green, accent.ROLES.values())))
        self.assertFalse(any(map(green, ours)))
        for f in self.files():
            if f.endswith(".py") and not f.startswith("tests/") and f not in ("forest/look.py", "forest/accent.py"):
                with open(os.path.join(TOP, f), encoding="utf-8") as text:
                    said = text.read()
                found = {"#" + c.upper() for c in re.findall(r"""["']#?([0-9a-f]{6})["']""", said, re.I)} | {
                    "#%02X%02X%02X" % tuple(map(int, c))
                    for c in re.findall(r"QColor\((\d{1,3}), (\d{1,3}), (\d{1,3})\b", said)
                }
                self.assertEqual({c for c in found if c in ours or green(c)} - real.get(f, set()), set(), f)


def rows(wide, high, paint):
    """a picture as logo.judge() takes it. paint(x, y): a colour, or None where there is nothing"""
    return [[(*c, 255) if (c := paint(x, y)) else (0, 0, 0, 0) for x in range(wide)] for y in range(high)]


class Logo(unittest.TestCase):
    WHITE, BLACK, NAVY = (250, 250, 250), (10, 10, 10), (20, 20, 90)
    inside = staticmethod(lambda x, y, edge=0: 10 + edge <= x < 90 - edge and 5 + edge <= y < 35 - edge)

    def test_what_can_be_read(self):
        for colour, want in ((self.WHITE, True), (self.BLACK, False), (self.NAVY, False), ((230, 60, 40), True)):
            box, ok = logo.judge(rows(100, 40, lambda x, y: colour if self.inside(x, y) else None))
            self.assertEqual(box, (0.1, 0.125, 0.9, 0.875))
            self.assertEqual(ok, want, colour)
        # dark with a light edge
        self.assertTrue(
            logo.judge(
                rows(
                    100,
                    40,
                    lambda x, y: None if not self.inside(x, y) else self.BLACK if self.inside(x, y, 2) else self.WHITE,
                )
            )[1]
        )
        # a light spot in the dark
        self.assertFalse(
            logo.judge(
                rows(
                    100,
                    40,
                    lambda x, y: None if not self.inside(x, y) else self.WHITE if self.inside(x, y, 11) else self.BLACK,
                )
            )[1]
        )
        # a bright sign, and the name beside it dark
        self.assertFalse(
            logo.judge(
                rows(100, 40, lambda x, y: None if not self.inside(x, y) else self.WHITE if x < 45 else self.BLACK)
            )[1]
        )

    def test_no_logo(self):
        # nothing, and a whole picture
        self.assertIsNone(logo.judge(rows(100, 40, lambda x, y: None)))
        self.assertIsNone(logo.judge(rows(100, 40, lambda x, y: self.WHITE)))

    def test_fit(self):
        for size in ((400, 50), (300, 150), (200, 200), (100, 300), (30, 20)):
            w, h = logo.fit(size, 500, 150)
            self.assertTrue(w <= 500 and h <= 150 and w * h <= 0.63 * 500 * 150, (size, w, h))
            self.assertAlmostEqual(w / h, size[0] / size[1], delta=0.1 * size[0] / size[1])

    @unittest.skipUnless(PyQt5, "needs PyQt5")
    def test_load(self):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        from PyQt5 import QtGui, QtWidgets

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        with tempfile.TemporaryDirectory() as d:
            i = QtGui.QImage(600, 300, QtGui.QImage.Format_ARGB32)
            i.fill(0)
            p = QtGui.QPainter(i)
            p.fillRect(150, 100, 300, 90, QtGui.QColor("#ffcc00"))
            p.end()
            i.save(d + "/a.png")
            with open(d + "/a.png", "rb") as f:
                held = f.read()
            for source in (d + "/a.png", held):
                im = logo.load(source, 500, 150)
                self.assertAlmostEqual(im.width() / im.height(), 300 / 90, delta=0.15)
                self.assertEqual(im.pixelColor(im.width() // 2, im.height() // 2).name(), "#ffcc00")
            i.fill(QtGui.QColor(5, 5, 5, 200))
            i.save(d + "/b.png")
            for source in (d + "/none.png", b"", b"no picture", "", None, d + "/b.png"):
                self.assertIsNone(logo.load(source, 500, 150))
            # a few KB in the file, gigabytes in memory
            with mock.patch.object(logo, "MOST", 600 * 300 - 1):
                self.assertIsNone(logo.load(d + "/a.png", 500, 150))
        del app


class Pads(unittest.TestCase):
    def test_awake(self):
        with tempfile.TemporaryDirectory() as d:

            def device(n, name, keys="7cdb000000000000 0 0 0 0", joystick=1):
                at = "%s/class/event%d" % (d, n)
                os.makedirs(at + "/device/capabilities")
                os.makedirs(d + "/udev", exist_ok=True)
                for path, text in (
                    (at + "/device/capabilities/key", keys),
                    (at + "/dev", "13:%d" % (64 + n)),
                    (at + "/device/name", name),
                    (
                        "%s/udev/c13:%d" % (d, 64 + n),
                        "E:ID_INPUT_JOYSTICK=1\n" if joystick else "E:ID_INPUT_KEYBOARD=1\n",
                    ),
                ):
                    with open(path, "w") as f:
                        f.write(text + "\n")

            self.assertEqual(pads.awake(d + "/class", d + "/udev"), [])
            # no ":" in the names of files
            if os.name == "nt":
                return
            device(10, "8BitDo Ultimate 2C Wireless Controller")
            device(9, "CRKD Guitar")
            device(3, "A keyboard", joystick=0)
            device(4, "Sensors of a controller", "0")
            self.assertEqual(
                pads.awake(d + "/class", d + "/udev"),
                [pads.Pad("event9", "Guitar", kind="guitar"), pads.Pad("event10", "8BitDo Ultimate 2C", kind="8bitdo")],
            )

    def test_the_buttons_of_each_kind(self):
        """from Batocera's tables: what was set in the menu first. One that is in none has the usual ones"""
        row = lambda name, guid, **k: (
            '<inputConfig type="joystick" deviceName="%s" deviceGUID="%s">%s</inputConfig>'
            % (
                name,
                guid,
                "".join(
                    '<input name="%s" type="%s" id="1" value="1" code="%s" />' % (n, "hat" if c == 16 else "button", c)
                    for n, c in k.items()
                ),
            )
        )
        old = "03004f1f790000000600000010010000"
        with tempfile.TemporaryDirectory() as d:
            at = d + "/event7/device"
            os.makedirs(at + "/id")
            own, all_ = d + "/own.cfg", d + "/all.cfg"

            def put(path, text):
                with open(path, "w") as f:
                    f.write(text)

            def device(name, *ids):
                put(at + "/name", name + "\n")
                [put("%s/id/%s" % (at, n), i + "\n") for n, i in zip(("bustype", "vendor", "product", "version"), ids)]

            put(
                all_,
                '<inputList><inputConfig type="keyboard" deviceName="Keyboard" deviceGUID="-1"><input name="start" type="key" id="32" value="1" /></inputConfig>%s%s</inputList>'
                % (
                    row(
                        "Generic USB Joystick",
                        old,
                        a=289,
                        b=290,
                        start=297,
                        select=296,
                        hotkey=296,
                        pagedown=293,
                        up=16,
                    ),
                    row("Other", old, a=1, start=2),
                ),
            )
            # no such device
            get = lambda: pads.codes("/dev/input/event7", d, (own, all_))
            self.assertEqual(get(), pads.Codes())
            just = lambda: get()._replace(at=None)
            device("Generic USB Joystick", "0003", "0079", "0006", "0110")
            self.assertEqual(just(), pads.Codes(297, 290, 289, 296, 293, 296, (), True))
            device("A clone", "0003", "0079", "0006", "0110")
            self.assertEqual(get().start, 297)
            put(
                own,
                "<inputList>%s</inputList>" % row("Generic USB Joystick", old, a=304, b=305, start=299, up=292, x=307),
            )
            self.assertEqual(just(), pads.Codes(299, 305, 304, None, None, None, ((292, "up"),), True))
            put(own, "not xml")
            os.utime(own, (5, 5))
            self.assertEqual(get().start, 297)
            device("Strange Joystick", "0003", "0079", "0006", "0111")
            self.assertEqual(get(), pads.Codes())

    def test_a_button_in_the_list(self):
        self.assertTrue(pads.has("7cdb000000000000 0 0 0 0", 315))
        self.assertFalse(pads.has("73db000000000000 0 0 0 0", 315))
        self.assertFalse(pads.has("", 315))
        self.assertFalse(pads.has("ffff", 315))
        self.assertTrue(pads.has("8000", 15))

    @unittest.skipUnless(LINUX, "needs a pipe with a name")
    def test_start(self):
        with tempfile.TemporaryDirectory() as d:
            os.mkfifo(d + "/event5")
            far = os.open(d + "/event5", os.O_RDWR)
            p = pads.Presses(d)
            p.watch(["event5", "event6"])
            self.assertEqual(list(p.files), ["event5"])
            self.assertFalse(p.start())
            send = lambda *presses: [
                os.write(far, pads.EVENT.pack(0, 0, kind, code, value)) for kind, code, value in presses
            ]
            for presses, want in (
                (((1, 304, 1), (0, 0, 0), (1, 304, 0)), False),
                (((3, 315, 1),), False),
                (((1, 315, 1),), True),
                (((1, 315, 2),), False),
                (((1, 315, 0),), False),
                (((1, 316, 1), (1, 315, 1), (1, 315, 0), (1, 316, 0)), False),
                (((1, 315, 1), (1, 315, 0)), True),
            ):
                send(*presses)
                self.assertEqual(p.start(), want, presses)
            took, held = [], []
            old = pads.fcntl
            self.addCleanup(setattr, pads, "fcntl", old)

            def ioctl(fd, what, value):
                if what == pads.GRAB:
                    took.append((fd, what, value))
                elif what == 0x80604518 and held:  # which buttons are down
                    value[39] = 8

            pads.fcntl = type("", (), {"ioctl": staticmethod(ioctl)})
            fd = p.files["event5"]
            # held: not yet; and only once
            send((1, 315, 1))
            p.keep()
            self.assertEqual(took, [])
            send((1, 315, 0))
            held.append("since before anybody listened")
            p.keep()
            self.assertEqual(took, [])
            held.clear()
            p.keep()
            p.keep()
            self.assertEqual(took, [(fd, pads.GRAB, 1)])
            p.watch([])
            self.assertEqual((p.files, p.kept), ({}, set()))
            self.assertFalse(p.start())
            os.close(far)


if __name__ == "__main__":
    unittest.main()
