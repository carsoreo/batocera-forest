"""The quick panel and the sleep timer: what is logic in them. Needs no pad, no screen and no game."""

import importlib.util, json, os, signal, socket, subprocess, sys, tempfile, threading, time, unittest, unittest.mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP + "/quick-panel")
sys.path.insert(0, TOP + "/sleep-timer")
LINUX = sys.platform.startswith("linux")
import pads as p, panel as q, places, seats, timer
from forest import accent, look, online, process

try:
    import PyQt5
except ImportError:
    PyQt5 = None


def wait(for_, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if for_():
            return True
        time.sleep(0.02)
    return False


class Combination(unittest.TestCase):
    def feed(self, *events, wanted=("panel", "card")):
        c = p.Combo()
        return c, [c.feed(*e, wanted=wanted) if len(e) == 3 else c.tick(e[0]) for e in events]

    def test_opens(self):
        self.assertEqual(self.feed((p.HOME, True, 0), (p.MINUS, True, 0.3))[1], ["arm", "panel"])
        self.assertEqual(self.feed((p.HOME, True, 0), (p.RB, True, 0.3))[1], ["arm", "card"])

    def test_other_combinations_go_on(self):
        c, said = self.feed((p.HOME, True, 0), (p.START, True, 0.2), (p.START, False, 0.3), (p.HOME, False, 0.4))
        self.assertEqual(said, ["arm", "pass", None, None])
        self.assertEqual(c.phase, "idle")
        # the d-pad: rewind
        self.assertEqual(self.feed((p.HOME, True, 0), (0, True, 0.1))[1], ["arm", "pass"])
        # no controls here
        self.assertEqual(self.feed((p.HOME, True, 0), (p.RB, True, 0.1), wanted=("panel",))[1], ["arm", "pass"])

    def test_home_alone(self):
        self.assertEqual(self.feed((p.HOME, True, 0), (p.HOME, False, 0.1))[1], ["arm", "pass"])
        self.assertEqual(
            self.feed((p.HOME, True, 0), (0.5,), (1.01,), (2,), (p.HOME, False, 3))[1],
            ["arm", None, "pass", None, None],
        )
        # held for long, it still opens
        self.assertEqual(self.feed((p.HOME, True, 0), (1.01,), (p.MINUS, True, 2))[1], ["arm", "pass", "panel"])

    def test_minus_alone(self):
        self.assertEqual(self.feed((p.MINUS, True, 0), (p.MINUS, False, 1))[1], [None, None])

    def test_not_again_while_held(self):
        c = p.Combo()
        c.reset(p.HOME)
        self.assertEqual(
            [c.feed(p.MINUS, True, 0), c.feed(p.HOME, False, 1), c.feed(p.HOME, True, 2)], [None, None, "arm"]
        )


class Presses(unittest.TestCase):
    def test_names(self):
        b = p.Buttons()
        self.assertEqual(
            [b.feed(p.KEY, c, 1) for c in (p.A, p.B, p.HOME, p.RB)],
            [("ok", True), ("back", True), ("home", True), None],
        )
        self.assertIsNone(b.feed(p.KEY, p.A, 2))
        self.assertEqual(b.feed(p.KEY, p.A, 0), ("ok", False))

    def test_held_since_before(self):
        b = p.Buttons({p.HOME, p.MINUS})
        self.assertEqual([b.feed(p.KEY, p.HOME, v) for v in (0, 1)], [None, ("home", True)])

    def test_dpad(self):
        b = p.Buttons()
        self.assertEqual([b.feed(p.ABS, 17, v) for v in (-1, 0, 1)], [("up", True), ("up", False), ("down", True)])
        self.assertEqual(b.feed(p.ABS, 16, 1), ("right", True))

    def test_stick(self):
        b = p.Buttons()
        f = lambda v: b.feed(p.ABS, 1, v, -32768, 32767)
        self.assertEqual(
            [f(v) for v in (9000, 21000, 15000, 25000, 3000)], [None, ("down", True), None, None, ("down", False)]
        )
        self.assertEqual(b.feed(p.ABS, 1, 0, 0, 255), ("up", True))
        self.assertIsNone(b.feed(p.ABS, 3, 32767))  # the right stick


class Owed(unittest.TestCase):
    """what the game missed while the pad was ours"""

    H, M, A = (1, 316), (1, 314), (1, 304)

    def test_releases(self):
        self.assertEqual(p.owed({self.H: 1}, {self.H: 1}, {}), [(1, 316, 1), (1, 316, 0)])
        # home last
        self.assertEqual(
            p.owed({self.H: 1, self.M: 1}, {self.H: 1, self.M: 1}, {}),
            [(1, 314, 1), (1, 314, 0), (1, 316, 1), (1, 316, 0)],
        )
        self.assertEqual(p.owed({self.H: 1}, {self.H: 1}, {self.H: 1}), [])

    def test_another_combination(self):
        self.assertEqual(p.owed({self.H: 1}, {self.H: 1}, {self.H: 1, self.A: 1}), [(1, 304, 0), (1, 304, 1)])

    def test_our_presses_stay_ours(self):
        self.assertEqual(p.owed({}, {}, {self.A: 1}, presses=False), [])

    def test_changed_in_the_same_moment(self):
        self.assertEqual(p.owed({}, {self.M: 1}, {}), [(1, 314, 1), (1, 314, 0)])
        self.assertEqual(p.owed({self.M: 1}, {}, {}), [(1, 314, 1), (1, 314, 0)])

    def test_dpad(self):
        self.assertEqual(p.owed({(3, 17): 0}, {(3, 17): 0}, {(3, 17): -1}), [(3, 17, 0), (3, 17, -1)])


@unittest.skipUnless(LINUX, "needs Linux")
class Kernel(unittest.TestCase):
    """a stand-in for the kernel: grab and give back in the right order"""

    def pad(self, states):
        log = []
        pad = p.Pad.__new__(p.Pad)
        pad.path, pad.fd, pad.ranges, pad.grabbed, pad.combo, pad.homes = (
            "/dev/input/event9",
            0,
            {},
            False,
            p.Combo(),
            (p.HOME,),
        )
        pad.state = lambda: states.pop(0) if len(states) > 1 else states[0]
        pad.listen = lambda w: log.append(w)
        pad.read = lambda: log.append("read") or []
        pad.write = lambda e: log.append(e)
        old = p.fcntl.ioctl
        p.fcntl.ioctl = lambda fd, what, value: log.append(("grab", value))
        self.addCleanup(setattr, p.fcntl, "ioctl", old)
        return pad, log

    def test_order(self):
        home = {(1, p.HOME): 1}
        pad, log = self.pad([home, home, {}])
        pad.grab()
        pad.grab()
        self.assertEqual(log, [("grab", 1), "all"])
        log.clear()
        pad.give_back(False)
        self.assertEqual(log, [("grab", 0), "none", "read", [(1, 316, 1), (1, 316, 0)], "home"])
        self.assertFalse(pad.grabbed)
        log.clear()
        pad.give_back(False, "keys")
        self.assertEqual(log, ["keys"])

    def test_scan(self):
        with tempfile.TemporaryDirectory() as d:
            asked = []

            class Fake:
                def __init__(self, path):
                    asked.append(path)
                    self.path = path
                    if path.endswith("event1"):
                        raise ValueError

            for n in ("event1", "event10", "event2", "mouse0"):
                open(d + "/" + n, "w").close()
            all_ = p.Pads(d, Fake)
            new, gone = all_.scan()
            self.assertEqual([os.path.basename(x.path) for x in all_], ["event2", "event10"])
            self.assertEqual((len(new), gone), (2, []))
            # a keyboard is asked once
            asked.clear()
            all_.scan()
            self.assertEqual(asked, [])
            os.remove(d + "/event2")
            new, gone = all_.scan()
            self.assertEqual(([os.path.basename(x.path) for x in gone], len(all_)), (["event2"], 1))

    def test_battery(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(p.battery("event3", d), "")
            f = d + "/event3/device/device/power_supply/x"
            os.makedirs(f)
            with open(f + "/capacity_level", "w") as o:
                o.write("Unknown\n")
            self.assertEqual(p.battery("event3", d), "")
            with open(f + "/capacity", "w") as o:
                o.write("80\n")
            self.assertEqual(p.battery("event3", d), "80%")

    def test_names(self):
        self.assertEqual(p.short("8BitDo Ultimate 2C Wireless Controller"), "8BitDo Ultimate 2C")
        self.assertEqual(p.short("Controller"), "Controller")
        self.assertEqual(p.short("Wireless Controller"), "PlayStation")


class Kinds(unittest.TestCase):
    """what makes a combination on a pad of another kind, by Batocera's own table"""

    def codes(self, **k):
        return p.Codes(**{"known": True, **k})

    def test_the_hotkey_is_a_button_of_its_own(self):
        self.assertEqual(p.homes(self.codes()), {316: (True, {314: "panel", 311: "card", 315: "quit"})})
        c = p.Combo(p.homes(self.codes(hotkey=300, minus=296, r1=293)))
        self.assertEqual(
            [c.feed(p.HOME, True, 0), c.feed(300, True, 0), c.feed(296, True, 0.1)], [None, "arm", "panel"]
        )

    def test_the_hotkey_is_select(self):
        """a button of the games: it is not taken from them"""
        c = p.Combo(p.homes(self.codes(hotkey=296, minus=296, r1=293)))
        self.assertEqual(
            [c.feed(296, True, 0), c.feed(290, True, 0.1), c.tick(5), c.feed(293, True, 6)],
            ["watch", None, None, "panel"],
        )
        self.assertIsNone(c.feed(296, False, 7))
        self.assertEqual(c.phase, "idle")
        self.assertIsNone(c.feed(293, True, 8))

    def test_both(self):
        """the kernel knows a home button that the table does not name"""
        its = self.codes(hotkey=314)
        both = p.homes(its, True)
        self.assertEqual(both, {316: (True, {314: "panel", 311: "card", 315: "quit"}), 314: (False, {311: "panel"})})
        for order in ((316, 314), (314, 316)):
            c = p.Combo(both)
            said = [c.feed(code, True, 0) for code in order]
            self.assertIn("arm", said)
            if order[0] == 316:
                self.assertEqual(said, ["arm", "panel"])
        self.assertEqual(list(p.homes(its, True, played=True)), [316])
        self.assertEqual(p.homes(self.codes(hotkey=313, minus=313, r1=None)), {})
        self.assertEqual(p.homes(self.codes(hotkey=297, start=297, minus=None)), {})

    def test_its_own_buttons_in_the_panel(self):
        b = p.Buttons(its=self.codes(ok=290, back=289, ways=((292, "up"),)), homes=(296,))
        self.assertEqual(
            [b.feed(p.KEY, c, 1) for c in (290, 289, 292, 296, 300)],
            [("ok", True), ("back", True), ("up", True), ("home", True), None],
        )
        b = p.Buttons(its=self.codes(ok=305, back=304))
        self.assertEqual([b.feed(p.KEY, c, 1) for c in (304, 305)], [("back", True), ("ok", True)])


class VirtualPad:
    """a pad of the kernel's own making, and a program that reads it like a game does"""

    def __init__(self):
        import fcntl, struct

        there = set(os.listdir("/dev/input")) if os.path.isdir("/dev/input") else set()
        self.fd = os.open("/dev/uinput", os.O_WRONLY)
        for kind in (1, 3):
            fcntl.ioctl(self.fd, 0x40045564, kind)
        for code in (304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318):
            fcntl.ioctl(self.fd, 0x40045565, code)
        for code in (0, 1, 2, 3, 4, 5, 16, 17):
            fcntl.ioctl(self.fd, 0x40045567, code)
            low, high, noise = (-1, 1, 0) if code > 5 else (0, 255, 0) if code in (2, 5) else (-32768, 32767, 16)
            fcntl.ioctl(self.fd, 0x401C5504, struct.pack("Hxx6i", code, 0, low, high, noise, 0, 0))
        fcntl.ioctl(
            self.fd,
            0x405C5503,
            struct.pack("4H80sI", 3, 0x2DC8, 0x310A, 0x114, b"8BitDo Ultimate 2C Wireless Controller", 0),
        )
        fcntl.ioctl(self.fd, 0x5501)
        found = lambda: (
            [n for n in set(os.listdir("/dev/input")) - there if n.startswith("event")]
            if os.path.isdir("/dev/input")
            else []
        )
        assert wait(found)
        self.path = "/dev/input/" + found()[0]
        self.game = os.open(self.path, os.O_RDONLY | os.O_NONBLOCK)

    def send(self, *events):
        for e in events:
            os.write(self.fd, p.EVENT.pack(0, 0, *e) + p.EVENT.pack(0, 0, 0, 0, 0))

    def seen(self):
        """what the game got since the last time"""
        try:
            return [e[2:] for e in p.EVENT.iter_unpack(os.read(self.game, 9999 // 24 * 24)) if e[2]]
        except BlockingIOError:
            return []

    def close(self):
        os.close(self.game)
        os.close(self.fd)


# not on the box: a new pad there is a new player
@unittest.skipUnless(
    LINUX and os.access("/dev/uinput", os.W_OK) and not os.path.isdir("/userdata"), "needs /dev/uinput, and not the box"
)
class RealPad(unittest.TestCase):
    def setUp(self):
        self.real = VirtualPad()
        self.addCleanup(self.real.close)
        self.pad = p.Pad(self.real.path)
        self.addCleanup(self.pad.close)

    def test_what_it_is(self):
        self.assertEqual(p.short(self.pad.name), "8BitDo Ultimate 2C")
        self.assertEqual(self.pad.ranges[0], (-32768, 32767, 16))
        self.assertEqual(self.pad.battery(), "")

    def test_play_does_not_wake_us(self):
        self.real.send((3, 0, 20000), (1, 304, 1), (1, 304, 0), (3, 17, 1))
        self.assertEqual(self.pad.read(), [])
        self.assertEqual(len(self.real.seen()), 4)
        self.real.send((1, 316, 1))
        self.assertEqual(self.pad.read(), [(1, 316, 1)])
        self.pad.listen("keys")
        self.real.send((3, 0, 0), (1, 304, 1))
        self.assertEqual(self.pad.read(), [(1, 304, 1)])

    def test_another_combination_arrives(self):
        """home with plus still quits the game"""
        self.real.send((1, 316, 1))
        self.pad.read()
        self.pad.grab()
        self.assertEqual(self.real.seen(), [(1, 316, 1)])
        self.real.send((1, 315, 1))
        self.assertEqual(self.real.seen(), [])
        self.assertEqual(self.pad.read(), [(1, 315, 1)])
        self.pad.give_back(True, "keys")
        # we do not hear ourselves
        self.assertEqual(self.real.seen(), [(1, 315, 0), (1, 315, 1)])
        self.assertEqual(self.pad.read(), [])
        self.real.send((1, 315, 0), (1, 316, 0))
        self.assertEqual(self.real.seen(), [(1, 315, 0), (1, 316, 0)])
        self.assertEqual(len(self.pad.read()), 2)

    def test_rewind_arrives(self):
        self.real.send((1, 316, 1))
        self.pad.read()
        self.pad.grab()
        self.real.seen()
        self.real.send((3, 16, -1))
        self.pad.give_back(True, "keys")
        self.assertEqual(self.real.seen(), [(3, 16, 0), (3, 16, -1)])

    def test_nothing_leaks(self):
        """home with minus, down, A, close: the game sees home come and go, no more"""
        self.real.send((1, 316, 1))
        self.pad.read()
        self.pad.grab()
        self.real.send((1, 314, 1), (1, 316, 0), (1, 314, 0), (3, 17, 1), (3, 17, 0), (1, 304, 1))
        self.assertEqual(len(self.pad.read()), 6)
        self.assertFalse(self.pad.quiet())
        self.real.send((1, 304, 0))
        self.assertTrue(self.pad.quiet())
        self.assertEqual(self.real.seen(), [(1, 316, 1)])
        self.pad.give_back(False)
        self.assertEqual(self.real.seen(), [(1, 316, 1), (1, 316, 0)])
        self.real.send((1, 304, 1))
        self.assertEqual(self.real.seen(), [(1, 304, 1)])
        self.assertEqual(self.pad.read(), [])

    def test_a_button_still_held(self):
        self.pad.grab()
        self.real.send((1, 304, 1))
        self.pad.give_back(False)
        self.assertEqual(self.real.seen(), [])
        self.real.send((1, 304, 0))
        self.assertEqual(self.real.seen(), [(1, 304, 0)])

    def test_stick_moved_meanwhile(self):
        self.real.send((3, 0, 30000))
        self.real.seen()
        self.pad.grab()
        self.real.send((3, 0, 0), (3, 1, 20))
        self.pad.give_back(False)
        self.assertEqual(self.real.seen()[-1], (3, 0, 0))

    def test_more_than_the_kernel_keeps(self):
        """sticks that move while the program is busy push the releases out: nothing may count as held after that"""
        self.real.send((1, 316, 1))
        self.pad.read()
        self.pad.grab()
        b = self.pad.buttons = p.Buttons(self.pad.down())
        eat = lambda: [
            s for e in self.pad.read() if (s := b.feed(*e, *self.pad.ranges.get(e[1], (-32768, 32767, 0))[:2]))
        ]
        self.real.send((3, 17, 1))
        self.assertEqual(eat(), [("down", True)])
        stir = [(3, 3 + i % 2, i * 7) for i in range(3000)]
        self.real.send(*stir, (3, 17, 0), (1, 316, 0), *stir)
        self.assertEqual([s for s in eat() if s[1] or s[0] == "down"], [("down", False)])
        self.assertEqual(b.old, set())
        self.real.send((1, 316, 1))
        self.assertEqual(eat(), [("home", True)])

    def test_our_end_frees_it(self):
        code = (
            "import sys, time; sys.path.insert(0, %r); import pads; x = pads.Pad(%r); x.grab(); print(1, flush=True); time.sleep(60)"
            % (TOP + "/quick-panel", self.real.path)
        )
        other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        other.stdout.readline()
        self.real.send((1, 304, 1))
        self.assertEqual(self.real.seen(), [])
        other.kill()
        other.wait()
        other.stdout.close()
        self.real.send((1, 305, 1))
        self.assertEqual(self.real.seen(), [(1, 305, 1)])

    def test_asleep(self):
        os.close(self.real.fd)
        self.real.fd = os.open(os.devnull, os.O_RDONLY)
        with self.assertRaises(OSError):
            self.pad.read()
            self.pad.grab()


class Rows(unittest.TestCase):
    def make(self, place="game", **more):
        facts = dict(
            name="Super Metroid",
            keys={"save_state", "restore_state", "exit"},
            card=True,
            held=True,
            volume=40,
            choices=(15, 30, 60),
        )
        facts.update(more)
        return q.Panel(q.Facts(place, **facts))

    def keys(self, panel):
        return [r.key for r in panel.page().rows]

    def go(self, panel, key):
        while panel.page().rows[panel.focus].key != key:
            panel.press("down")

    def test_game(self):
        self.assertEqual(self.keys(self.make()), ["resume", "save", "controls", "volume", "sleep", "load", "quit"])
        self.assertEqual(self.keys(self.make(keys={"exit"}, card=False)), ["resume", "volume", "sleep", "quit"])
        self.assertEqual(self.make().page().sub, "Paused")
        self.assertEqual(self.make(held=False, clock="22:41").page().sub, "22:41")

    def test_online(self):
        """nothing to resume, save or load; B and home still close it"""
        m = self.make(card=False, held=False, online=True, clock="22:41")
        self.assertEqual(self.keys(m), ["volume", "sleep", "pads", "quit"])
        self.assertEqual(m.page().sub, "22:41")
        self.assertEqual((m.press("back"), m.press("home")), ("close", "close"))

    def test_menu(self):
        self.assertEqual(self.keys(self.make("menu")), ["volume", "sleep", "pads", "kodi", "restart", "off"])
        self.assertIn("surprise", self.keys(self.make("menu", surprise=True)))
        self.assertNotIn("sleep", self.keys(self.make("menu", choices=())))

    def test_what_is_not_there(self):
        """without its add-ons over Kodi, and where the menu cannot open it"""
        self.assertEqual(
            self.keys(self.make("kodi", volume=None, kodi_sleep=None)), ["pads", "games", "restart", "off"]
        )
        self.assertNotIn("kodi", self.keys(self.make("menu", kodi=False)))
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(places, "ADDONS", d + "/"):
            self.assertIsNone(places.kodi_timer())
            self.assertEqual(places.to_games()[0], "Application.Quit")
            os.mkdir(d + "/" + places.GAMES)
            self.assertEqual(places.to_games()[0], "Addons.ExecuteAddon")
            built, conf = d + "/built.json", d + "/batocera.conf"
            with (
                unittest.mock.patch.object(places.accent, "BUILT", built),
                unittest.mock.patch.object(places.menu.conf, "__defaults__", (conf,)),
            ):
                self.assertFalse(places.kodi_opens())
                open(built, "w").close()
                self.assertTrue(places.kodi_opens())
                for text, there in (
                    ("#kodi.enabled=0\n", True),
                    ("kodi.enabled=0\n", False),
                    ("kodi.enabled=0\nkodi.enabled=1 \n", True),
                ):
                    with open(conf, "w") as f:
                        f.write(text)
                    self.assertEqual(places.kodi_opens(), there, text)

    def test_kodi(self):
        self.assertEqual(self.keys(self.make("kodi", volume=None)), ["kodi-sleep", "pads", "games", "restart", "off"])

    def test_moves(self):
        m = self.make()
        m.press("up")
        self.assertEqual(m.focus, 6)
        m.press("down", True)
        self.assertEqual(m.focus, 6)
        m.press("down")
        self.assertEqual(m.focus, 0)
        m.press("up", True)
        self.assertEqual(m.focus, 0)

    def test_answers(self):
        m = self.make()
        self.assertEqual(m.press("ok"), "close")
        self.assertIsNone(m.press("left"))
        for key in ("save", "controls"):
            self.go(m, key)
            self.assertEqual(m.press("ok"), key)
        self.go(m, "volume")
        self.assertEqual(
            (m.press("right"), m.press("left", True), m.press("ok")), (("volume", 5), ("volume", -5), None)
        )
        self.assertEqual((m.press("back"), m.press("home"), m.press("home", True)), ("close", "close", None))

    def test_load_is_not_beside_save(self):
        for card in (True, False):
            keys = self.keys(self.make(card=card))
            self.assertGreater(keys.index("load") - keys.index("save"), 1)
        rows = {r.key: r.group for r in self.make().page().rows}
        self.assertEqual(rows["load"], rows["quit"])
        self.assertNotEqual(rows["load"], rows["save"])

    def test_load_and_quit_ask(self):
        for key, title in (("load", "Load?"), ("quit", "Quit?")):
            m = self.make()
            self.go(m, key)
            self.assertIsNone(m.press("ok"))
            page = m.page()
            self.assertEqual((page.title, page.rows[m.focus].label), (title, "Cancel"))
            self.assertIsNone(m.press("ok"))
            self.assertEqual(m.where, "main")
            m.press("ok")
            m.press("up")
            self.assertEqual(m.press("ok"), "yes-" + key)

    def test_turn_off_asks(self):
        for key in ("off", "restart"):
            # pressed twice by mistake
            m = self.make("menu")
            self.go(m, key)
            self.assertIsNone(m.press("ok"))
            self.assertIsNone(m.press("ok"))
            self.assertEqual(m.where, "main")
            m.press("ok")
            m.press("up")
            self.assertEqual(m.press("ok"), "yes-" + key)
            m.press("back")
            self.assertEqual((m.where, m.page().rows[m.focus].key), ("main", key))

    def test_timer_page(self):
        m = self.make()
        self.go(m, "sleep")
        m.press("ok")
        self.assertEqual(len(m.page().rows), 3)
        m.press("down")
        self.assertEqual(m.press("ok"), ("timer", 30))
        self.assertEqual(m.where, "main")
        m = self.make(minutes=12, chosen=30)
        self.go(m, "sleep")
        self.assertEqual(m.page().rows[m.focus].value, "12 min")
        m.press("ok")
        self.assertEqual((m.focus, m.page().rows[1].value), (1, "check"))
        self.go(m, "minutes")
        m.press("up")
        m.press("up")
        self.assertEqual(m.page().rows[m.focus].label, "Off")
        self.assertEqual(m.press("ok"), ("timer", 0))

    def test_controllers(self):
        m = self.make("menu", players=[("a", "One", ""), ("b", "Two", "80%")])
        self.go(m, "pads")
        m.press("ok", pad="b")
        self.assertEqual([r.label for r in m.page().rows], ["One", "Two", "Off", "Off"])
        self.assertEqual(m.pill(), 1)
        m.press("right", pad="a")
        self.assertEqual(m.pill(), 0)
        m.press("ok", pad="a")
        m.press("back")
        self.assertEqual(m.where, "main")

    def test_all_pictures_have_rows(self):
        for name, page, focus in q.states():
            self.assertTrue(page.rows and (focus is None or focus < len(page.rows)), name)


@unittest.skipUnless(LINUX, "needs Linux")
class Clock(unittest.TestCase):
    def test_another_time_zone(self):
        """the panel runs for weeks; the zone is set in the menu meanwhile"""
        with unittest.mock.patch.dict(os.environ, TZ="UTC0"):
            self.assertEqual(q.time_of_day(0), "00:00")
            os.environ["TZ"] = "XXX-9"
            self.assertEqual(q.time_of_day(0), "09:00")
        time.tzset()


class MainMenu(unittest.TestCase):
    """the first line of the main menu, as it was measured on the TV: green from y = 258 to 307"""

    def up(self, top=258, high=1080, green=(24, 117, 66)):
        k = high / 1080
        return q.main_menu(
            lambda x, y: green if top * k <= y < (top + 49) * k and 420 * k <= x < 1500 * k else (23, 25, 24), high
        )

    def test_other_shapes(self):
        for wide, high in (
            (1920, 1080),
            (1920, 1200),
            (1280, 800),
            (1280, 1024),
            (1024, 768),
            (2560, 1080),
            (3440, 1440),
            (1366, 768),
        ):
            k = high / 1080
            self.assertTrue(
                q.main_menu(
                    lambda x, y: (
                        (24, 117, 66) if 258 * k <= y < 307 * k and abs(x - wide / 2) < 530 * k else (23, 25, 24)
                    ),
                    high,
                    wide,
                ),
                (wide, high),
            )

    def test_up(self):
        self.assertTrue(self.up())
        self.assertTrue(self.up(high=2160))
        self.assertTrue(self.up(green=(26, 113, 68)))

    def test_the_colour_the_theme_was_built_with(self):
        """not the one that is set: the menu shows a new one after its next start, and the one before it until then"""
        blue = look.rgb("#2C66B8")
        with tempfile.TemporaryDirectory() as d, unittest.mock.patch.object(accent, "ROOT", d):
            os.makedirs(d + "/userdata/system/menu-theme")
            accent.save("blue")
            self.assertTrue(self.up())
            self.assertFalse(self.up(green=blue))
            accent.build("#2C66B8")
            self.assertTrue(self.up(green=blue))
            self.assertTrue(self.up())
            self.assertFalse(self.up(green=look.rgb("#B43F39")))
            self.assertFalse(self.up(green=(79, 79, 79)))

    def test_not_up(self):
        # none, the second line, still opening, another look
        self.assertFalse(self.up(top=2000))
        self.assertFalse(self.up(top=307))
        self.assertFalse(self.up(top=280))
        self.assertFalse(self.up(green=(79, 79, 79)))


class Places(unittest.TestCase):
    def proc(self, d, pid, *words, parent=1, state="S"):
        os.makedirs("%s/%d" % (d, pid))
        with open("%s/%d/cmdline" % (d, pid), "wb") as f:
            f.write(b"\0".join(w.encode() for w in words) + b"\0")
        with open("%s/%d/stat" % (d, pid), "w") as f:
            f.write("%d (a b) c) %s %d 1 1" % (pid, state, parent))

    def test_look(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(places.look(d), (None, None))
            self.proc(d, 5, "emulationstation", "--windowed")
            self.assertEqual(places.look(d), ("menu", None))
            self.proc(d, 6, "/bin/sh", "/usr/bin/batocera-kodi")
            self.assertEqual(places.look(d)[0], "kodi")
            self.proc(d, 7, "python", "/usr/bin/emulatorlauncher", "-system", "kodi", "-rom", "")
            self.assertEqual(places.look(d)[0], "kodi")
        with tempfile.TemporaryDirectory() as d:
            self.proc(
                d,
                7,
                "python",
                "/usr/bin/emulatorlauncher",
                "-p1index",
                "0",
                "-system",
                "snes",
                "-rom",
                "/userdata/roms/snes/Super Metroid (USA).zip",
                "-emulator",
                "libretro",
            )
            kind, game = places.look(d)
            self.assertEqual(
                (kind, game.system, game.emulator, game.name, game.pid),
                ("game", "snes", "libretro", "Super Metroid", 7),
            )
            self.assertTrue(game.there(d))
            self.assertFalse(places.Game(8, []).there(d))

    def test_netplay(self):
        self.assertTrue(places.Game(7, [b"-netplaymode", b"client", b"-system", b"snes"]).netplay)
        self.assertFalse(places.Game(7, [b"-system", b"snes"]).netplay)

    def test_online(self):
        for file in online.FILES:
            game = places.Game(
                7, [w.encode() for w in ("-system", "ports", "-rom", "/userdata/roms/ports/" + file, "-emulator", "sh")]
            )
            self.assertTrue(game.online and game.netplay, file)
            self.assertIsNone(q.controls(game))
        for system, rom in (
            ("ports", "/userdata/roms/ports/CloneHero.sh"),
            ("snes", "/userdata/roms/snes/Slippi.sh"),
            ("ports", ""),
        ):
            self.assertFalse(online.is_one(system, rom))

    def test_controls_of_a_steam_game(self):
        def name(rom, system="steam", emulator="steam"):
            found = q.controls(
                places.Game(7, [w.encode() for w in ("-system", system, "-rom", rom, "-emulator", emulator)])
            )
            return found and found[1]["name"]

        self.assertEqual(name("/userdata/roms/steam/Don't Starve.steam"), "Don't Starve")
        self.assertEqual(name("/userdata/roms/nes/a.nes", "nes", "libretro"), "NES")
        for rom in ("Steam.steam", "Not known.steam"):
            self.assertIsNone(name("/userdata/roms/steam/" + rom))

    def test_the_time_as_it_was_chosen(self):
        old = q.settings.twelve
        self.addCleanup(setattr, q.settings, "twelve", old)
        at = time.mktime((2026, 6, 6, 21, 5, 0, 0, 0, -1))
        for twelve, want in ((True, "9:05 PM"), (False, "21:05")):
            q.settings.twelve = lambda: twelve
            self.assertEqual(q.time_of_day(at), want)

    def test_surprise(self):
        self.assertEqual(places.SURPRISE, "/userdata/system/bin/surprise")

    def test_saving(self):
        """only where nothing is written over"""
        with tempfile.TemporaryDirectory() as d:

            def how(name="retroarch", keys=("save_state",), **said):
                with open(d + "/context", "w") as f:
                    json.dump({"name": name, "keys": {k: "KEY_F3" for k in keys}}, f)
                with open(d + "/cfg", "w") as f:
                    f.write("# a = b\nvideo_driver\n" + "".join('%s = "%s"\n' % k for k in said.items()))
                return places.saving(d + "/cfg", d + "/context")

            up = dict(savestate_auto_index="true")
            self.assertEqual(how(**up), "key")
            self.assertEqual(how(savestate_max_keep="0", **up), "key")
            self.assertEqual(how(savestate_auto_save="true", **up), "quit")
            self.assertEqual(
                [
                    how(),
                    how(savestate_auto_index="false"),
                    how(savestate_max_keep="3", **up),
                    how(keys=("exit",), **up),
                ],
                [""] * 4,
            )
            for name in ("dolphin", "pcsx2", "ppsspp", "melonds"):
                self.assertEqual(how(name, savestate_auto_save="true", **up), "", name)
            self.assertEqual(
                how(cheevos_enable="true", cheevos_hardcore_mode_enable="true", savestate_auto_save="true"), ""
            )
            self.assertEqual(places.saving(d + "/none", d + "/context"), "")

    def test_titles(self):
        for a, b in (
            ("Legend of Zelda, The - The Wind Waker (USA) (Rev 1).gcz", "The Legend of Zelda: The Wind Waker"),
            ("Mr. Boom.sh", "Mr. Boom"),
            ("a_b [!].nes", "a b"),
            ("(x).nes", "Game"),
        ):
            self.assertEqual(places.title("/r/" + a), b)

    def test_family(self):
        with tempfile.TemporaryDirectory() as d:
            self.proc(d, 7, "python", "emulatorlauncher")
            self.proc(d, 8, "retroarch", parent=7)
            self.proc(d, 9, "helper", parent=8, state="T")
            self.proc(d, 10, "python", "/usr/bin/evmapy", parent=7)
            self.proc(d, 11, "openbox", parent=2)
            self.assertEqual(places.family(7, d), [8, 9])
            self.assertTrue(places.stopped(9, d))
            self.assertFalse(places.stopped(8, d))

    def test_sounds(self):
        inputs = [
            {"index": 1, "client": "50", "mute": False, "properties": {}},
            {"index": 2, "client": "51", "mute": False, "properties": {"application.process.id": "8"}},
            {"index": 3, "client": "50", "mute": True, "properties": {"application.name": "RetroArch"}},
            {"index": 4, "client": "52", "mute": False},
        ]
        clients = [
            {"index": 50, "properties": {"application.process.id": "9"}},
            {"index": 52, "properties": {"application.process.id": "77"}},
        ]
        # one left mute counts too
        self.assertEqual(places.sounds([8, 9], inputs, clients), [(1, ""), (2, ""), (3, "RetroArch")])
        box = [{"index": 7, "properties": {"application.process.id": "3", "pipewire.sec.pid": 4242}}]
        one = [{"index": 1, "client": "7", "properties": {"application.process.id": "3"}}]
        # a game in a space of its own
        self.assertEqual(len(places.sounds([4200, 4242], one, box)), 1)
        self.assertEqual(places.sounds([4200], one, box), [])

    def test_context(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(places.knows(d + "/none"), ("", set()))
            with open(d + "/c", "w") as f:
                json.dump({"name": "retroarch", "keys": {"save_state": ["KEY_F3"], "exit": "KEY_ESC"}}, f)
            self.assertEqual(places.knows(d + "/c"), ("retroarch", {"save_state", "exit"}))


class Volume(unittest.TestCase):
    def setUp(self):
        self.ran = []
        self.level = "43"
        for name, stand_in in (
            ("run", lambda *w, wait=None: self.level + "\n" if wait else self.ran.append(w)),
            ("rpc", lambda m, a=None: self.ran.append((m, a)) or {"volume": 75}),
        ):
            self.addCleanup(setattr, places, name, getattr(places, name))
            setattr(places, name, stand_in)

    def test_box(self):
        v = places.Volume(False)
        self.assertEqual(v.level, 43)
        v.step(5)
        self.assertEqual(v.level, 45)
        v.step(-5)
        v.step(-5)
        self.assertEqual(v.level, 35)
        v.keep()
        self.assertEqual(self.ran[-1], ("batocera-settings-set", "audio.volume", "35"))
        self.assertIn(("batocera-audio", "setSystemVolume", "35"), self.ran)

    def test_limits(self):
        self.level = "98"
        v = places.Volume(False)
        v.step(5)
        v.step(5)
        self.assertEqual(v.level, 100)

    def test_kodi_leaves_the_box_alone(self):
        v = places.Volume(True)
        v.step(5)
        v.keep()
        self.assertEqual(v.level, 80)
        self.assertEqual(
            self.ran,
            [("Application.GetProperties", {"properties": ["volume"]}), ("Application.SetVolume", {"volume": 80})],
        )


class Kodi(unittest.TestCase):
    def test_rpc(self):
        with unittest.mock.patch.object(places.LINE, "ask", side_effect=lambda *a: a):
            self.assertEqual(places.rpc("A.B", {"x": 1}), ("A.B", {"x": 1}, 1.5))
        self.assertEqual(places.LINE.port, 9090)

    def test_builtin(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        s.settimeout(3)
        places.builtin("Quit", s.getsockname()[1])
        data = s.recv(999)
        s.close()
        self.assertEqual((len(data), data[:8], data[16:18], data[32:]), (38, b"XBMC\2\0\0\x0a", b"\0\6", b"\1Quit\0"))


@unittest.skipUnless(LINUX, "needs Linux")
class Held(unittest.TestCase):
    """real processes: a stand-in game stands still and goes on"""

    def setUp(self):
        self.top = subprocess.Popen(["sh", "-c", "sleep 60 & sleep 60; :"])
        self.addCleanup(self.end)
        self.assertTrue(wait(lambda: len(places.family(self.top.pid)) == 2))
        self.kids = places.family(self.top.pid)
        old = places.streams
        places.streams = lambda pids: []
        self.addCleanup(setattr, places, "streams", old)

    def end(self):
        places.tell(self.kids + [self.top.pid], signal.SIGKILL)
        self.top.wait()

    def game(self):
        return places.Game(self.top.pid, [b"-system", b"snes"])

    def still(self):
        return all(places.stopped(k) for k in self.kids)

    def runs(self):
        return not any(places.stopped(k) for k in self.kids)

    def test_hold_and_go(self):
        h = places.Hold(self.game())
        self.assertTrue(h.held and wait(self.still))
        self.assertFalse(places.stopped(self.top.pid))
        self.assertTrue(h.beat())
        h.go()
        self.assertTrue(wait(self.runs))
        self.assertFalse(h.held)
        h.go()

    def test_a_stream_is_not_held(self):
        self.assertFalse(places.Hold(places.Game(self.top.pid, [b"-system", b"moonlight"])).held)
        self.assertTrue(self.runs())

    def test_netplay_is_not_held(self):
        self.assertFalse(places.Hold(places.Game(self.top.pid, [b"-system", b"snes", b"-netplaymode", b"host"])).held)
        self.assertTrue(self.runs())

    def test_an_online_game_is_not_held(self):
        # nor mute
        with unittest.mock.patch.object(places, "streams", side_effect=AssertionError):
            self.assertFalse(
                places.Hold(
                    places.Game(self.top.pid, [b"-system", b"ports", b"-rom", b"/userdata/roms/ports/Brawl Online.sh"])
                ).held
            )
        self.assertTrue(self.runs())

    def panel(self, then):
        code = (
            "import sys, time; sys.path.insert(0, %r); import places; places.streams = lambda p: []; h = places.Hold(places.Game(%d, [b'-system', b'snes'])); print('held', flush=True); %s"
            % (TOP + "/quick-panel", self.top.pid, then)
        )
        done = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        done.stdout.readline()
        done.stdout.close()
        return done

    def test_the_panel_crashes(self):
        x = self.panel("time.sleep(60)")
        self.assertTrue(wait(self.still))
        x.kill()
        x.wait()
        self.assertTrue(wait(self.runs, 2))

    def test_the_panel_hangs(self):
        x = self.panel("time.sleep(60)")
        self.assertTrue(wait(self.still))
        self.assertTrue(wait(self.runs, 8))
        self.assertEqual(x.wait(2), -signal.SIGKILL)

    def test_the_guard_is_gone(self):
        h = places.Hold(self.game())
        self.addCleanup(h.guard.stdout.close)
        h.guard.kill()
        h.guard.wait()
        self.assertFalse(h.beat())
        h.go()
        self.assertTrue(wait(self.runs))


PACTL = """#!/bin/sh
# a sound server in a folder: a file for each stream that plays, with 1 in it when it is mute
cd "$(dirname "$0")/streams" || exit 1
case $* in
    *"list sink-inputs") s=; printf '['; for i in *; do [ -f "$i" ] || continue; m=false; [ "$(cat "$i")" = 1 ] && m=true; printf '%s{"index":%s,"client":"5","mute":%s,"properties":{"application.name":"RetroArch"}}' "$s" "$i" "$m"; s=,; done; echo ']' ;;
    *"list clients") printf '[{"index":5,"properties":{"application.process.id":"%s"}}]' "$(cat ../owner)" ;;
    set-sink-input-mute*) [ -f "$2" ] || exit 1; echo "$3" > "$2" ;;
esac
"""


@unittest.skipUnless(LINUX, "needs Linux")
class Sound(unittest.TestCase):
    """a stand-in for the sound server: a game never stays mute"""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.d)
        os.mkdir(self.d + "/streams")
        self.put("pactl", PACTL)
        os.chmod(self.d + "/pactl", 0o755)
        for where, name, value in (
            (places, "MUTED", self.d + "/cache/muted"),
            (places, "look", lambda proc=None: self.place),
        ):
            self.addCleanup(setattr, where, name, getattr(where, name))
            setattr(where, name, value)
        old = os.environ["PATH"]
        os.environ["PATH"] = self.d + ":" + old
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        self.top = subprocess.Popen(["sh", "-c", "sleep 60; :"])
        self.addCleanup(self.end)
        self.assertTrue(wait(lambda: places.family(self.top.pid)))
        self.kids = places.family(self.top.pid)
        self.put("owner", str(self.kids[0]))
        self.put("streams/3", "0")
        self.place = ("menu", None)

    def end(self):
        places.tell(self.kids + [self.top.pid], signal.SIGKILL)
        self.top.wait()

    def put(self, name, text):
        with open(self.d + "/" + name, "w") as f:
            f.write(text)

    def mute(self, n=3):
        with open("%s/streams/%d" % (self.d, n)) as f:
            return f.read().strip() == "1"

    def hold(self):
        return places.Hold(places.Game(self.top.pid, [b"-system", b"snes"]))

    def test_mute_and_back(self):
        h = self.hold()
        self.assertTrue(h.held and self.mute())
        self.assertEqual(places.muted(), {"RetroArch"})
        h.go()
        self.assertFalse(self.mute())
        self.assertEqual(places.muted(), set())
        self.assertFalse(os.path.exists(places.MUTED))

    def test_the_panel_crashes(self):
        code = (
            "import sys, time; sys.path.insert(0, %r); import places; places.MUTED = %r; h = places.Hold(places.Game(%d, [b'-system', b'snes'])); print('held', flush=True); time.sleep(60)"
            % (TOP + "/quick-panel", places.MUTED, self.top.pid)
        )
        x = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE)
        x.stdout.readline()
        x.stdout.close()
        self.assertTrue(self.mute())
        x.kill()
        x.wait()
        self.assertTrue(wait(lambda: not self.mute(), 3))

    def test_left_mute_by_an_older_one(self):
        self.put("streams/3", "1")
        h = self.hold()
        h.go()
        self.assertFalse(self.mute())

    def test_the_game_dies_while_mute(self):
        """the sound server mutes it again the next time it is started"""
        # nothing plays yet
        h = self.hold()
        os.remove(self.d + "/streams/3")
        h.go()
        self.assertEqual(places.muted(), {"RetroArch"})
        self.assertTrue(places.heal())
        self.put("streams/9", "1")
        self.assertTrue(places.heal())
        self.assertTrue(self.mute(9))
        self.place = ("game", None)
        self.assertFalse(places.heal())
        self.assertFalse(self.mute(9))
        self.assertEqual(places.muted(), set())

    def test_a_broken_memory(self):
        os.mkdir(self.d + "/cache")
        self.put("cache/muted", "{")
        self.assertFalse(places.heal())


class Sleep(unittest.TestCase):
    def test_runs_out(self):
        t = timer.Timer()
        self.assertEqual((t.left(0), t.wait(0), t.look(0)), (0, None, None))
        t.set(15, 100)
        self.assertEqual((t.left(100), t.left(101), t.left(990)), (15, 15, 1))
        self.assertEqual(t.wait(100), 840)
        self.assertEqual([t.look(s) for s in (900, 940, 941, 999)], [None, "warn", None, None])
        self.assertEqual(t.wait(941), 59)
        self.assertEqual([t.look(s) for s in (1000, 1001)], ["end", None])
        self.assertIsNone(t.at)

    def test_more(self):
        t = timer.Timer()
        t.set(15, 0)
        t.look(841)
        t.more()
        self.assertEqual((t.at, t.wait(841)), (1800, 899))
        self.assertEqual(t.look(1740), "warn")

    def test_off(self):
        t = timer.Timer()
        t.set(30, 0)
        t.set(0, 5)
        self.assertEqual((t.at, t.left(5)), (None, 0))

    def test_switch(self):
        old = q.process.off
        self.addCleanup(setattr, q.process, "off", old)
        q.process.off = lambda f: f == "sleep-timer"
        self.assertIsNone(q.sleep_timer())
        q.process.off = lambda f: f == "quick-panel"
        self.assertIsNone(q.sleep_timer())
        q.process.off = lambda f: False
        self.assertEqual(q.sleep_timer().CHOICES, (15, 30, 60))

    def test_words(self):
        self.assertEqual(timer.THEN, "stay")
        self.assertEqual(
            (timer.words(False)[0], timer.words(True)[0], timer.ends("23:04")),
            ("Quits in 1 min", "Saves and quits in 1 min", "Quits at 23:04"),
        )


@unittest.skipIf(os.name == "nt", "links need Linux")
class Lost(unittest.TestCase):
    """the controller that quits, as Batocera's evmapy has it open"""

    def test_deaf(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/evmapy")
            os.makedirs(d + "/proc/7/fd")
            deaf = lambda: places.deaf(d + "/evmapy", d + "/proc")

            def has(*files):
                for f in os.listdir(d + "/proc/7/fd"):
                    os.remove(d + "/proc/7/fd/" + f)
                for n, f in enumerate(files):
                    os.symlink(f, "%s/proc/7/fd/%d" % (d, n))

            # it does not run
            self.assertFalse(deaf())
            open(d + "/evmapy/event3.json", "w").close()
            self.assertFalse(deaf())
            with open(d + "/proc/7/cmdline", "w") as f:
                f.write("/usr/bin/python3\0/usr/bin/evmapy\0")
            # it has only begun
            has("/dev/uinput")
            self.assertFalse(deaf())
            has("/dev/uinput", "/dev/input/event3")
            self.assertFalse(deaf())
            has("/dev/uinput", "/dev/input/event3 (deleted)", "/dev/input/event9")
            self.assertTrue(deaf())
            # another one still quits
            open(d + "/evmapy/event4.json", "w").close()
            has("/dev/input/event3 (deleted)", "/dev/input/event4")
            self.assertFalse(deaf())
        self.assertFalse(places.deaf(d + "/gone"))


PROGRAM = r"""
import os, sys, tempfile, time
TOP = sys.argv[1]; sys.path[:0] = [TOP + "/quick-panel", TOP]
import pads, places, panel as q, seats as L
L.CALMS = L.ENOUGH = 0
from forest import process, qt, x11
qt.offscreen()
from PyQt5 import QtWidgets
app = QtWidgets.QApplication([]); app.setQuitOnLastWindowClosed(False)
def fail(*e): sys.__excepthook__(*e); os._exit(1)
sys.excepthook = fail

class Fake:
    # a pad without a kernel: tap() is a finger, log what the program does with it
    def __init__(self, path): self.path, self.name = path, "8BitDo Ultimate 2C Wireless Controller"; self.codes, self.homes = pads.Codes(), pads.homes(pads.Codes()); self.fd, self.end = os.pipe(); self.queue, self.now, self.log = [], set(), []; self.ranges = {0: (-32768, 32767, 16), 17: (-1, 1, 0)}; self.combo, self.buttons, self.grabbed, self.gone = pads.Combo(), pads.Buttons(), False, False; made.append(self)
    def press(self, code, down=1): (self.now.add if down else self.now.discard)(code); self.queue.append((1, code, down)); os.write(self.end, b"."); spin(.03)
    def tap(self, *codes):
        for c in codes: self.press(c); self.press(c, 0)
    def hat(self, value): self.queue.append((3, 17, value)); os.write(self.end, b"."); spin(.03)
    def move(self, n=1):
        for _ in range(abs(n)): self.hat(1 if n > 0 else -1); self.hat(0)
    def read(self):
        os.read(self.fd, 99)
        if self.gone: raise OSError(19, "gone")
        out, self.queue = self.queue, []; return out
    def down(self): return set(self.now)
    def quiet(self): return not self.now
    def moved(self, code, value): return bool(value)
    def ways(self): return dict(self.hold)
    hold = {}
    def grab(self): self.grabbed = True; self.log.append("grab")
    def give_back(self, presses, mask="home"): self.grabbed = False; self.log.append("back")
    def listen(self, what): self.mask = what
    def write(self, events): self.log += [e[1:] for e in events]
    def battery(self): return ""
    def close(self): pass
def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end: app.processEvents(); time.sleep(.002)
def until(what, seconds=3):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "too late"; spin(.01)

made, said = [], []; folder = tempfile.mkdtemp(); pads.INPUT = folder
for n in ("event1", "event2"): open(folder + "/" + n, "w").close()
real = pads.Pads; pads.Pads = lambda: real(folder, Fake)
class Game: system, emulator, core, rom, name, pid, online = "snes", "libretro", "snes9x", "/r/Super Metroid.zip", "Super Metroid", 7, False; players, netplay, plain = {}, False, True; alive = True; there = lambda self, proc=None: Game.alive
class Hold:
    held = True
    def __init__(self, game): said.append("hold")
    def beat(self): return True
    def go(self): said.append("go")
place = ["menu", None]
places.MUTED = folder + "/muted"; how = [""]; places.saving = lambda: how[0]; places.look = lambda proc=None: tuple(place); places.Hold = Hold; places.knows = lambda: ("retroarch", {"save_state", "restore_state", "exit"}); offs = set(); process.off = lambda f: f in offs
places.run = lambda *w, wait=None: "40" if wait else said.append(w); places.rpc = lambda m, a=None: said.append(m) or {"volume": 75}; places.builtin = lambda t: said.append(t)
places.SURPRISE = folder + "/none"; places.addon = lambda name: True; places.kodi_opens = lambda: True
places.power = lambda what, kodi: said.append((what, kodi)); places.hotkey = lambda n: said.append(n); places.tell = places.family = lambda *a: said.append("tell")
os.environ["CONTROLS_CARD_MAPPING"] = TOP + "/controls-card/mapping.json"
w = q.build(app); one, two = made; H, M, A, B, R = pads.HOME, pads.MINUS, pads.A, pads.B, pads.RB
def combo(pad=one, second=M): pad.press(H); pad.press(second); pad.press(second, 0); pad.press(H, 0)
def shut(): until(lambda: w.phase == "off")
def free(): return not any(p.grabbed for p in w.pads)

# the menu: both pads are taken, the panel slides in, volume, B closes and gives them back
combo(); assert w.phase == "open" and one.grabbed and two.grabbed; until(lambda: w.slide.phase == "stay"); assert w.window.isVisible() and w.window.x() == w.area.width() - w.window.width()
one.press(311); one.press(311, 0)
two.queue.append((3, 16, 1)); os.write(two.end, b"."); spin(.65); two.queue.append((3, 16, 0)); os.write(two.end, b"."); spin(.05); assert w.volume.level >= 50, w.volume.level         # held: it repeats
one.press(B); spin(.4); assert w.phase == "closing" and one.grabbed and not w.window.isVisible(); one.press(B, 0); shut(); assert free() and ("batocera-settings-set", "audio.volume", str(w.volume.level)) in said
assert not w.frames.isActive() and not w.second.isActive() and not w.rest.isActive()         # nothing ticks while it is away
# held for long it stops 20 higher; a pad that falls asleep meanwhile stops it at once
def right(pad, value): pad.queue.append((3, 16, value)); os.write(pad.end, b"."); spin(.02)
w_level = lambda: w.volume.level
combo(); start = w_level(); right(one, 1); spin(1.2); assert w_level() == start + 20, w_level(); right(one, 0); right(one, 1); right(one, 0); assert w_level() == start + 25; right(one, -1); until(lambda: w_level() == 0); right(one, 0)         # down is not held back
right(one, 1); right(one, 0); assert w_level() == 5
right(two, 1); level = w_level(); two.gone = True; os.write(two.end, b"."); spin(.7); assert w_level() == level and w.held is None, w_level()
os.remove(folder + "/event2"); spin(.3); open(folder + "/event2", "w").close(); until(lambda: len(w.pads) == 2); two = made[-1]; assert two.grabbed
# the second pad's home, held while the panel is open, does not free it
one.tap(B); shut(); two.press(H); assert two.combo.phase == "armed"; combo(); two.log.clear(); spin(1.2); assert w.phase == "open" and two.grabbed and two.log == []; two.press(H, 0); one.tap(B); shut(); assert free()
# other combinations go on to the others
one.log.clear(); one.press(H); assert one.grabbed; one.press(315); assert not one.grabbed and w.phase == "off"; one.press(315, 0); one.press(H, 0); assert one.combo.phase == "idle" and one.mask == "home"
one.press(H); spin(1.1); assert not one.grabbed; one.press(H, 0); assert one.mask == "home"
combo(two, R); assert w.phase == "off"                                                       # no controls in the menu
# home and START quit only where Batocera has lost its controller, and only a game
place[:] = ["game", Game()]; lost = [False]; places.deaf = lambda: lost[0]
combo(two, 315); assert "exit" not in said and w.phase == "off" and free(); lost[0] = True; two.press(315); two.press(315, 0); assert "exit" not in said          # START alone is the game's
combo(two, 315); assert said.count("exit") == 1 and w.phase == "off" and free() and two.combo.phase == "idle", (said[-3:], two.combo.phase); two.press(H); two.press(H, 0); assert two.combo.phase == "idle"
place[:] = ["menu", None]; combo(two, 315); assert said.count("exit") == 1
# a pad whose hotkey is Select: nothing is taken from the game, and R1 with it opens
was = two.codes, two.homes, two.combo; two.codes = pads.Codes(hotkey=M, known=True); two.homes = pads.homes(two.codes); two.combo = pads.Combo(two.homes)
two.press(M); assert not two.grabbed and two.mask == "keys"; two.press(M, 0); assert two.mask == "home" and two.combo.phase == "idle" and w.phase == "off"
two.press(M); spin(1.1); two.press(310); two.press(310, 0); assert w.phase == "off" and not two.grabbed; two.press(R); assert w.phase == "open"; two.press(R, 0); two.press(M, 0); one.tap(B); shut(); assert free() and two.mask == "home"
two.codes, two.homes, two.combo = was
# Kodi from the menu: only after the pads are back; the page is gone before the main menu is looked at, and that before A
alarms = []; w.guard = alarms.append; ups = []; looks = []; q.main_menu = lambda *a: looks.append(w.sheet.isVisible()) or ups and ups.pop(0)
count = lambda pad: [e[0] for e in pad.log if e[1:] == (1,)]
def kodi(): combo(); one.move(3); assert w.panel.page().rows[w.panel.focus].key == "kodi"; one.log[:] = []; looks.clear(); one.tap(A); shut()
ups[:] = [False, True]; kodi(); until(lambda: w.leaving); assert not one.grabbed; until(lambda: w.strength == 1); assert w.sheet.isVisible() and alarms[0] == q.HANGS and alarms[-2:] == [0, 4]       # no alarm of the open panel goes on under the page
combo(two); assert w.phase == "off" and not two.grabbed          # no panel under the page
until(lambda: (A, 0) in one.log); assert count(one) == [B] * 5 + [pads.START, A] and looks == [False, False] and one.log.index("back") < one.log.index((B, 1)) and not w.leaving and not w.sheet.isVisible() and alarms[-3:] == [0, 4, 0], (one.log, looks)
# it does not come up: START once more, then A; or B and START too, and nothing chosen
q.MENU_UP = .2; ups[:] = [False] * 3; more = lambda *a: looks.append(1) or count(one).count(pads.START) == 2; keep, q.main_menu = q.main_menu, more
kodi(); until(lambda: (A, 0) in one.log, 4); assert count(one) == [B] * 5 + [pads.START] * 2 + [A]
q.main_menu = lambda *a: False; kodi(); spin(4.2); assert count(one) == [B] * 5 + [pads.START, pads.START, B, pads.START] and not w.leaving and not w.sheet.isVisible() and free(); combo(); assert w.phase == "open"; one.tap(B); shut()
one.log.clear()
# turn off asks, and waits for the button
combo(); one.move(-1); one.tap(A); assert w.panel.where == "off" and w.phase == "open"; one.move(-1); one.press(A); spin(.3); assert ("off", False) not in said; one.press(A, 0); until(lambda: ("off", False) in said)
# a pad that falls asleep, one that wakes up
shut(); combo(); two.gone = True; os.write(two.end, b"."); spin(.05); assert len(w.pads) == 1; os.remove(folder + "/event2"); open(folder + "/event3", "w").close(); until(lambda: len(w.pads) == 2); three = made[-1]; assert three.grabbed; three.tap(B); shut(); assert not three.grabbed
# a game: held, saved after it goes on
place[:] = ["game", Game()]; said.clear(); combo(); assert said == ["hold"] and w.panel.page().sub.startswith("Paused"); one.move(1); one.tap(A); until(lambda: "save_state" in said); assert said.index("go") < said.index("save_state"); shut()
# an online game: no Paused, no Resume; Quit Game asks
Hold.held = False; Game.online = True; said.clear(); combo(); assert [r.key for r in w.panel.page().rows] == ["volume", "sleep", "pads", "quit"] and "Paused" not in w.panel.page().sub; one.move(-1); one.tap(A); one.move(-1); one.tap(A); until(lambda: "exit" in said); shut(); Hold.held = True; Game.online = False
# its controls: from the panel and straight away
combo(); one.move(2); until(lambda: w.picture); ahead = w.picture; one.tap(A); assert w.sheet.isVisible() and w.picture is ahead and w.picture.width() == w.area.width(); until(lambda: w.strength == 1 and not w.frames.isActive())
one.tap(B); assert w.sheet.isVisible() and w.shown.phase == "out"; one.tap(A); assert w.shown.phase in ("in", "stay"); until(lambda: w.strength == 1); one.tap(B)
# a held game does not draw itself again: its picture stays, under the panel, and presses go to the panel
until(lambda: w.still); clean = w.clean; assert clean and w.under is clean and w.sheet.isVisible() and w.window.isVisible() and w.phase == "open"
ups = []
for name in ("window", "sheet"): getattr(w, name).raise_ = lambda name=name: ups.append(name)
w.look(); assert ups == ["window"]; at = w.panel.focus; one.move(1); assert w.panel.focus == at + 1; one.move(-1); until(lambda: not w.frames.isActive()); assert w.sheet.isVisible()
one.tap(A); assert not w.still and w.under is not clean and ups[-1] == "sheet"; until(lambda: w.strength == 1); one.tap(B); until(lambda: w.still); assert w.under is clean and ups[-1] == "window"
# whatever ends it, the panel goes first, over the picture, then the picture: B, the game that ends, the guard that is gone, the sleep timer
order = []; real_hide = w.sheet.hide; w.sheet.hide = lambda: (order.append((w.phase, w.window.isVisible())), real_hide())
def ended(): shut(); assert order == [("closing", False)] and not w.sheet.isVisible() and not w.window.isVisible() and not w.still and w.clean is None and w.under is None and free(), order; order.clear()
def again(): combo(); one.move(2); until(lambda: w.picture); one.tap(A); until(lambda: w.shown.phase == "stay"); one.tap(B); until(lambda: w.still)
one.tap(B); ended()
again(); Game.alive = False; ended(); Game.alive = True
again(); beat = Hold.beat; Hold.beat = lambda self: False; ended(); Hold.beat = beat
again(); w.close(); ended()
# home while the picture fades: the game has only just gone on
combo(); one.move(2); until(lambda: w.picture); one.tap(A); until(lambda: w.shown.phase == "stay"); w.hide_card(); spin(.1); w.close(); ended()
# a game that is not held draws itself
Hold.held = False; combo(); one.move(2); until(lambda: w.picture); assert w.clean is None; one.tap(A); until(lambda: w.shown.phase == "stay"); one.tap(B); until(lambda: not w.sheet.isVisible()); assert w.phase == "open"; one.tap(B); shut(); Hold.held = True; order.clear()
combo(); one.move(2); until(lambda: w.picture)
# with a compositor a held game is black as soon as anything lies over it: its picture is there before the panel, until that has gone
one.tap(B); shut(); order.clear(); x11.composited = lambda: True; shown = []; real_show = w.window.show; w.window.show = lambda: (shown.append(w.still and w.sheet.isVisible() and w.under is w.clean), real_show())
combo(); assert shown == [True]; one.move(1); assert w.panel.focus; one.tap(B); ended()
again(); one.tap(B); ended(); combo(one, R); assert not w.still; one.tap(B); shut(); order.clear()
Hold.held = False; combo(); assert not w.sheet.isVisible(); one.tap(B); shut(); Hold.held = True
x11.composited = lambda: False; combo(); assert shown[-1] is False; one.move(2); until(lambda: w.picture)
# home from the picture: the picture goes, then the panel, and the game goes on at once
one.tap(A); until(lambda: w.shown.phase == "stay"); said.clear(); one.tap(H); assert said == ["go"] and w.window.isVisible(); until(lambda: not w.sheet.isVisible()); assert w.window.isVisible() and w.slide.phase != "off"; shut(); assert not w.window.isVisible()
said.clear(); combo(one, R); assert w.sheet.isVisible() and not w.window.isVisible() and said == ["hold"]; one.tap(B); shut(); assert said[-1] == "go" and not w.sheet.isVisible() and free()
# a controller goes off in the game: the panel comes by itself, held, with the reason in the title
from forest import settings, touch; process.age = lambda pid: 99; places.can_wait = lambda game: not game.netplay; most = ["1"]; places.picked = lambda game: ("/r/Super Metroid.zip", most[0]); L.BLINK = .1; L.CALMS, L.ENOUGH = .3, 9; types = [False]
class Hands: plays = lambda self, path: path in played; types = lambda self: types[0]; look = rest = lambda self: None
class Keys: hit = False; pressed = lambda self: Keys.hit; close = lambda self: None
played = {one.path}; w.quits = -99; w.hands = Hands(); touch.Keys = Keys; settings.get = (lambda real_get: lambda name: answer[0] if name == "controller_off" else real_get(name))(settings.get); answer = ["pause"]
def gone(pad): pad.gone = True; os.write(pad.end, b"."); os.remove(pad.path); until(lambda: pad.path not in w.pads.all)
def comes(name): open(folder + "/" + name, "w").close(); until(lambda: folder + "/" + name in w.pads.all); return w.pads.all[folder + "/" + name]
def game(**more): place[:] = ["game", Game()]; place[1].pid = next(numbers); place[1].players = {p.path: n for n, p in enumerate(w.pads, 1)}; [setattr(place[1], *m) for m in more.items()]; said.clear()
import itertools; numbers = itertools.count(100); title = lambda: w.panel.page().title; assert w.phase == "off" and [os.path.basename(p.path) for p in w.pads] == ["event1", "event3"]
# the second one had been lying there: nothing
game(); gone(three); spin(.4); assert w.phase == "off" and said == [] and not w.missing
# player 1 plays, and is alone by now: no hint for a button that nobody has; keys that go down as it comes on do nothing
gone(one); until(lambda: w.phase == "open"); assert said[0] == "hold" and title() == "Controller 1 is off" and w.panel.page().hints == (("home", "Turn on"),), (title(), w.panel.page().hints); until(lambda: w.typed)
until(lambda: w.slide.phase == "stay"); one = comes("event8"); assert w.phase == "open" and one.grabbed and title() == "Super Metroid" and w.panel.page().hints[0][1] == "Select"; one.press(H); one.press(H, 0); assert w.phase == "open"; spin(.3); assert "go" not in said
one.tap(A); shut(); assert said[-1] == "go" and free() and w.typed is None and not w.off
# it is away for a moment only; or it comes back while the panel slides in
L.BLINK = .5; played = {one.path}; game(); gone(one); one = comes("event8"); spin(.7); assert w.phase == "off" and said == []; L.BLINK = .1
# two play: the other one says to go on without. Then it is not asked for again
two = comes("event2"); played = {one.path, two.path}; game(); assert place[1].players == {two.path: 1, one.path: 2}; gone(one); until(lambda: w.phase == "open"); assert title() == "Controller 2 is off" and w.panel.page().hints[0][1] == "Select"
for _ in range(5): two.tap(A, B, 307); two.hat(1); two.hat(0)          # still fighting: none of it is for the panel
assert w.phase == "open" and w.panel.focus == 0 and w.panel.where == "main" and "go" not in said; spin(.35); two.tap(A); shut(); spin(.3); assert w.phase == "off" and "save_state" not in said
# both, one after the other, and a key of the keyboard lets it go on
one = comes("event8"); game(); gone(one); until(lambda: w.phase == "open"); gone(two); until(lambda: title() == "Controllers 1 and 2 are off"); Keys.hit = True; until(lambda: w.phase == "off"); Keys.hit = False; assert said[-1] == "go"
# opened by hand, and then the last one goes off: a key does it there too
two = comes("event2"); game(); place[1].players = {two.path: 1}; combo(two); assert w.typed is None and title() == "Super Metroid"; gone(two); until(lambda: w.typed and title() == "Controller is off"); Keys.hit = True; until(lambda: w.phase == "off"); Keys.hit = False
# a d-pad that is held as the panel comes is the game's: neither it nor a press beside it counts before it is let go
two = comes("event2"); one = comes("event8"); played = {one.path, two.path}; game(); two.hold = {17: 1}; gone(one); until(lambda: w.phase == "open"); spin(.5); two.tap(A); assert w.phase == "open" and w.panel.focus == 0; two.hold = {}; two.hat(0); spin(.35); two.tap(A); shut(); gone(two)
# while the controls lie over the game: the panel, for it says what has happened
two = comes("event2"); one = comes("event8"); played = {one.path, two.path}; game(); combo(two, R); assert w.only_card; gone(one); until(lambda: w.phase == "open" and not w.only_card); assert title() == "Controller 2 is off" and w.window.isVisible() and said.count("hold") == 2; w.close(); shut(); assert not w.off; gone(two)
# not when it is not wanted, online, with a game that cannot be held, right after the start, on the way out, or when it is the menu
def quiet(what): global one; one = comes("event8"); played.add(one.path); game(); what(); gone(one); spin(.4); assert w.phase == "off" and "go" not in said, (w.phase, said)
quiet(lambda: answer.__setitem__(0, "play on")); answer[0] = "pause"
quiet(lambda: setattr(place[1], "netplay", True)); quiet(lambda: setattr(Hold, "held", False)); assert said == ["hold"]; Hold.held = True
process.age = lambda pid: 3; quiet(lambda: None); process.age = lambda pid: 99
quiet(lambda: combo(one, 315)); assert w.quits > 0; w.quits = -99
quiet(lambda: offs.add("quick-panel")); offs.clear(); quiet(lambda: place.__setitem__(slice(None), ["menu", None])); quiet(lambda: setattr(one, "name", "mayflash GameCube Controller Adapter"))
# the last one, that nobody touches: the game waits too, but not for a game with a keyboard
played = set(); one = comes("event8"); game(); gone(one); until(lambda: w.phase == "open"); assert title() == "Controller is off"; w.close(); shut()
types[0] = True; one = comes("event8"); game(); gone(one); spin(.4); assert w.phase == "off"; types[0] = False
place[:] = ["menu", None]; # somebody is late: a notice, a row in the panel, and the game again with both
from forest import families; q.known.kind = lambda *a, **k: families.KINDS["8bitdo"]; most[0] = "1-2"; w.quits = -99; L.TOLD = .4; free_ = [False]; places.menu_free = lambda: free_[0]; places.launch = lambda rom: said.append("launch " + rom)
def late(name="event2"): x = comes(name); spin(.35); return x
one = comes("event8"); game(); two = late(); assert w.card.isVisible() and w.words == ("Controller 2 can join", "Home + Minus, then Restart", "pads") and not w.warns() and "keys" not in (getattr(one, "mask", ""), getattr(two, "mask", "")), w.words
until(lambda: not w.card.isVisible()); assert w.phase == "off"; combo(two); assert w.panel.page().rows[w.panel.focus].key == "join" and w.panel.page().rows[1].label == "Restart with 2 Players"; until(lambda: not w.frames.isActive()); two.tap(B); shut()
combo(one); assert w.panel.focus == 0; one.move(1); how[0] = "quit"; one.tap(A); assert w.panel.page().sub == "Unsaved progress is lost" and w.panel.focus == 1 and w.phase == "open"; one.tap(B, B); shut(); combo(one); one.move(1); one.tap(A); assert w.panel.page().sub == "Continues from here"; how[0] = ""
said.clear(); one.move(-1); one.tap(A); until(lambda: "exit" in said); Game.alive = False; place[:] = ["menu", None]; spin(1.5); assert said[-1] == "exit"; free_[0] = True; until(lambda: "launch /r/Super Metroid.zip" in said); Game.alive = True; assert w.phase == "off" and w.quits == -L.QUITS
# a row that comes and goes does not move the pill to another one; there is no third player in a game for two
gone(two); game(); combo(one); one.move(2); assert w.panel.lies() == "controls"; two = comes("event2"); assert w.panel.lies() == "controls" and w.panel.focus == 3 and w.pill == 3, (w.panel.focus, w.pill)
one.move(-2); assert w.panel.lies() == "join"; three = comes("event3"); assert w.panel.page().rows[1].label == "Restart with 2 Players"; one.tap(A); assert w.panel.where == "join"; gone(three); assert w.panel.where == "join"; gone(two); until(lambda: w.panel.where == "main"); assert w.panel.focus == 0 and "join" not in [r.key for r in w.panel.page().rows]
one.tap(B); shut(); two = comes("event2"); w.untell()
# in the new game both have a place. The menu comes back with nothing said of a game for one, one that is full, one that cannot be started again as it was, or over the sleep timer's notice
def silent(what, undo): game(); gone(two); what(); w.quits = -99; globals().__setitem__("two", late()); assert not w.card.isVisible(); combo(one); assert "join" not in [r.key for r in w.panel.page().rows]; one.tap(B); shut(); undo()
game(); combo(one); assert "join" not in [r.key for r in w.panel.page().rows]; one.tap(B); shut()
answer[0] = "play on"; one_ = lambda: setattr(place[1], "players", {one.path: 1})
silent(lambda: (one_(), most.__setitem__(0, "1")), lambda: most.__setitem__(0, "")); silent(lambda: (one_(), setattr(Game, "plain", False)), lambda: setattr(Game, "plain", True)); silent(lambda: (one_(), setattr(place[1], "netplay", True)), lambda: None); silent(lambda: setattr(place[1], "players", {}), lambda: None)
answer[0] = "pause"; w.untell(); until(lambda: not w.card.isVisible()); gone(one); gone(two); spin(.3); w.phase != "off" and w.close(); shut(); place[:] = ["menu", None]
one, three = comes("event1"), comes("event3"); combo.__defaults__ = (one, M); L.CALMS = L.ENOUGH = 0; place[:] = ["game", Game()]; said.clear()
# load and quit ask first
for up, word in ((2, "restore_state"), (1, "exit")): said.clear(); combo(); one.move(-up); one.tap(A); one.tap(A); assert w.phase == "open" and word not in said; one.tap(A); one.move(-1); one.tap(A); until(lambda: word in said); assert said.index("go") < said.index(word); shut()
# the game ends under it
combo(); Game.alive = False; until(lambda: w.phase == "off"); Game.alive = True
# Kodi: its own timer, its own volume; ours stops
w.timer.set(30, time.monotonic()); w.arrange(); place[:] = ["kodi", None]; said.clear(); combo(); assert w.timer.at is None and not w.nap.isActive(); until(lambda: said.count("Dialog.Close(1170)") == 2); one.move(1); one.tap(A); until(lambda: any("sleep_timer" in s for s in said if isinstance(s, str))); shut(); assert ("batocera-settings-set",) not in [s[:1] for s in said if isinstance(s, tuple)]
# the sleep timer: the notice, a button, the end
place[:] = ["game", Game()]; combo(); one.move(4); one.tap(A); one.tap(A); assert w.timer.chosen == 15; one.tap(B); shut(); assert w.nap.isActive()
def jump(s): w.timer.at = time.monotonic() + s; w.arrange()
jump(60.05); until(lambda: w.card.isVisible()); assert one.mask == three.mask == "keys"; until(lambda: w.note.phase == "stay" and not w.frames.isActive()); assert w.card.y() + w.card.height() == w.area.height() - int(round(48 * w.card.unit)); one.tap(A); assert not w.warns() and w.card.isVisible() and w.timer.left(time.monotonic()) in (15, 16) and one.mask == "home" and w.phase == "off"; until(lambda: not w.card.isVisible()); assert not w.frames.isActive()
def night(saves):       # what is said from the notice to the end
    how[0] = saves; Game.alive = True; place[:] = ["game", Game()]; said.clear(); w.timer.set(15, time.monotonic()); jump(60.05); until(lambda: w.card.isVisible()); notice = w.words[0]
    jump(.05); until(lambda: "exit" in said, 6); Game.alive = False; place[:] = ["menu", None]; until(lambda: not w.ending, 6); spin(.1); assert not w.card.isVisible(); return notice, list(said)
assert night("key") == ("Saves and quits in 1 min", ["save_state", "exit"])
assert night("quit") == ("Saves and quits in 1 min", ["exit"])
assert night("") == ("Quits in 1 min", ["exit"])                    # no slot is written over, none is promised, and the box stays on
# in the menu there is nothing to quit
said.clear(); w.timer.set(15, time.monotonic()); jump(60.05); spin(.3); assert not w.card.isVisible() and w.timer.at is None
# switched off while it runs
Game.alive = True; place[:] = ["game", Game()]; w.timer.set(15, time.monotonic()); offs.update(("quick-panel", "sleep-timer")); jump(60.05); spin(.3); assert not w.card.isVisible() and w.timer.at is None
offs.clear(); w.timer.set(15, time.monotonic()); jump(60.05); until(lambda: w.card.isVisible()); offs.update(("quick-panel", "sleep-timer")); jump(.05); spin(1.5); assert said == [] and w.timer.at is None and not w.ending and not w.card.isVisible()
# another colour was chosen while it waited: the panel and the controls picture have it the next time
from forest import accent; accent.ROOT = folder; os.makedirs(folder + "/userdata/system"); accent.save("blue"); offs.clear(); w.timer.set(0, 0); w.ending = False; Game.alive = True; place[:] = ["game", Game()]
combo(); until(lambda: w.phase == "open" and w.picture); seen = lambda image: {image.pixelColor(x, y).name() for x in range(2, image.width(), 9) for y in range(2, image.height(), 9)}
for image in (w.picture, w.window.grab().toImage()): assert "#2c66b8" in seen(image) and "#187542" not in seen(image), seen(image)
print("all")
"""


class Off(unittest.TestCase):
    """a controller goes off in a game"""

    def test_whose_it_was(self):
        named = lambda paths, name="8BitDo": dict.fromkeys(paths, name)
        s = seats.Seats()
        s.of((7, {"a": 1, "b": 2, "c": 3}))
        self.assertEqual(s.change(named("x"), {}), {}, "it was not in the game")
        self.assertEqual(s.change(named("b"), {}), {2: "b"})
        self.assertEqual((s.at, set(s.free), s.all), ({"a": 1, "c": 3}, {2}, 3))
        s.of((7, {"a": 1, "b": 2, "c": 3}))
        self.assertEqual(set(s.free), {2}, "still the same game")
        # an emulator knows it by its name; it comes back as another device; one more has no place
        s.change({}, named("p", "Xbox"))
        self.assertEqual((s.at, set(s.free)), ({"a": 1, "c": 3}, {2}))
        s.change({}, named("nm"))
        self.assertEqual((s.at, s.free), ({"a": 1, "c": 3, "n": 2}, {}))
        # two at once: each gets its own again, whatever the order
        self.assertEqual(s.change(named("ac"), named("ca")), {1: "a", 3: "c"})
        self.assertEqual((s.at, s.free), ({"a": 1, "c": 3, "n": 2}, {}))
        s.of((8, {"n": 1}))
        self.assertEqual((s.at, s.free), ({"n": 1}, {}), "the next game")

    def test_what_opens_the_panel(self):
        from forest import families

        select = dict(hotkey=314)
        for homes, kind, want in (
            (p.homes(p.Codes()), "8bitdo", "Home + Minus"),
            (
                p.homes(p.Codes(**select), True),
                "xbox",
                "Home + Select",
            ),  # the kernel knows a home button, the table does not
            (p.homes(p.Codes(**select)), "xbox", "Select + RB"),
            (p.homes(p.Codes(**select)), "playstation", "Select + R1"),
            (p.homes(p.Codes()), "playstation", "PS + Select"),
            (p.homes(p.Codes(hotkey=317)), "xbox", "L3 + Select"),  # another button of its own
        ):
            its = families.KINDS[kind]
            its = its._replace(hot="l3") if 317 in homes else its._replace(hot="select") if 316 not in homes else its
            self.assertEqual(p.opens(homes, its), want)

    def test_where_a_stick_rests(self):
        pad = p.Pad.__new__(p.Pad)
        pad.ranges, pad.rests = {}, {}
        for code, value, low, high in ((0, -300, -32768, 32767), (1, 131, 0, 255), (2, 0, 0, 255), (5, 3, 0, 1023)):
            pad.ranges[code], pad.rests[code] = (low, high, 0), p.rest(value, low, high)
        for code, value, want in (
            (0, 900, 0), (0, 20000, 1), (0, -20000, 1),
            (1, 128, 0), (1, 119, 0), (1, 255, 1), (1, 0, 1),  # a stick of a PlayStation
            (2, 9, 0), (2, 200, 1), (5, 40, 0), (5, 1000, 1),  # triggers
            (16, -1, 1), (16, 0, 0),
        ):  # fmt: skip
            self.assertEqual(bool(pad.moved(code, value)), bool(want), (code, value))

    def test_calm(self):
        """a press is meant for the panel once the controller was left alone for a second, or after three"""

        def first(presses, holds=()):
            c = seats.Calm(100)
            return next((t for t in presses if not c.busy(100 + t, True, t in holds)), None)

        often = [n / 10 for n in range(1, 50)]
        self.assertEqual(first(often), 3.0, "in the middle of a fight")
        self.assertEqual(first([0.2, 0.5, 1.4, 2.5]), 2.5)
        self.assertEqual(first([1.2]), 1.2, "nobody was pressing")
        self.assertEqual(first([1.2, 2.3], holds=(1.2,)), 2.3, "the stick was still held")
        self.assertEqual(first([0.8, 1.6, 2.4, 3.2]), 3.2, "impatient")
        c = seats.Calm(100)
        self.assertTrue(c.busy(100.5, False, False))
        self.assertFalse(c.busy(101.1, True, False), "a stick that trembles, or a button let go, is no press")

    def test_without_a_controller(self):
        for system, many, want in (
            ("snes", None, 0),
            ("snes", 1, 0),
            ("ports", None, 1),
            ("ports", 4, 0),
            ("dos", None, 1),
        ):
            self.assertEqual(seats.padless(system, many), bool(want), (system, many))

    def test_online(self):
        for name, want in (
            ("Slippi.sh", 1),
            ("Slippi Skins.sh", 1),
            ("20XX.sh", 1),
            ("Brawlback.sh", 1),
            ("Project+.sh", 0),
            ("CloneHero.sh", 0),
        ):
            self.assertEqual(online.is_one("ports", "/userdata/roms/ports/" + name), bool(want), name)

    def test_how_many_can_play(self):
        for said, want in (("1", 1), ("1-4", 4), ("8+", 8), ("2-24", 24), ("", None), (None, None)):
            self.assertEqual(seats.most(said), want, said)

    def test_what_the_menu_started(self):
        with tempfile.TemporaryDirectory() as d:
            say = lambda text: open(d + "/game.xml", "w").write(text)
            game = lambda rom: places.Game(5, [b"-system", b"snes", b"-rom", rom.encode()])
            row = "<gameList><game><path>/userdata/roms/snes/A.zip</path><players>1-2</players></game></gameList>"
            ask = lambda rom: places.picked(game(rom), d + "/game.xml")
            self.assertEqual(ask("/userdata/roms/snes/A.zip"), ("/userdata/roms/snes/A.zip", ""), "it says nothing")
            say(row)
            self.assertEqual(ask("/userdata/roms/snes/A.zip"), ("/userdata/roms/snes/A.zip", "1-2"))
            self.assertEqual(ask("/var/run/squash/A/a.sfc"), ("/userdata/roms/snes/A.zip", "1-2"), "it was packed")
            self.assertEqual(ask("/userdata/roms/snes/B.zip"), ("/userdata/roms/snes/B.zip", ""), "the one before")
            say("<gameList><game>")
            self.assertEqual(ask("/userdata/roms/snes/A.zip")[1], "")

    def test_the_same_start_once_more(self):
        for more, want in (
            ("", 1),
            ("-netplaymode client", 0),
            ("-autosave 0", 0),
            ("-state_file a.state3", 0),
            ("-autosave 1 -state_file a.state.auto", 1),
        ):
            words = ("emulatorlauncher -system snes -rom /r/a.sfc " + more).encode().split()
            self.assertEqual(places.Game(5, words).plain, bool(want), more)

    def test_does_the_game_wait(self):
        for players, gone, plays, types, without, want in (
            ("ab", "b", {2}, False, False, {2}),
            ("ab", "b", (), False, False, ()),  # it lay on the table
            ("ab", "ab", {1}, False, False, {1, 2}),
            ("a", "a", (), False, False, {1}),  # the last one: nobody is left
            ("a", "a", (), True, False, ()),  # somebody plays with the keyboard
            ("a", "a", (), False, True, ()),  # that may be, there
            ("a", "a", {1}, False, True, {1}),
            ("", "", (), False, False, ()),
        ):
            s = seats.Seats()
            s.of((1, {p: n for n, p in enumerate(players, 1)}))
            its = s.change(dict.fromkeys(gone, "x"), {})
            self.assertEqual(
                seats.waits(set(its), s, plays, types, without), set(want), (players, gone, plays, without)
            )
        s = seats.Seats()
        s.of((1, {"a": 1}))
        s.change({"a": "x"}, {})
        s.change({}, {"a": "x"})
        self.assertEqual(seats.waits({1}, s, {1}, False, False), set(), "it is back already")

    def test_words(self):
        for numbers, all_, want in (
            ((1,), 1, "Controller is off"),
            ((2,), 2, "Controller 2 is off"),
            ((1, 2), 2, "Controllers 1 and 2 are off"),
            ((3, 1, 4), 4, "Controllers 1, 3 and 4 are off"),
        ):
            self.assertEqual(seats.words(numbers, all_), want)

    def test_who_plays(self):
        class One:
            def __init__(self, path, pad):
                self.pad, self.say, self.closed = pad, False, False

            def touched(self):
                if self.say is None:
                    raise OSError
                return self.say

            def close(self):
                self.closed = True

        there, now = [("k", False), ("a", True), ("b", True)], [1000]
        h = seats.Hands(lambda: there, One, lambda: now[0])
        h.look()
        self.assertTrue(h.plays("a") and h.plays("b"), "somebody has just switched them on")
        self.assertFalse(h.types() or h.plays("x"))
        for _ in range(20):
            now[0] += seats.EVERY
            h.all["a"].say = True
            h.look()
        self.assertTrue(h.plays("a"))
        self.assertFalse(h.plays("b"))
        h.all["k"].say, a = True, h.all["a"]
        a.say = None
        there.pop(1)
        h.look()
        self.assertTrue(h.types() and h.plays("a") and a.closed and "a" not in h.all, "gone, but not long ago")
        h.rest()
        self.assertEqual(h.all, {})

    def test_the_launcher_s_players(self):
        words = b"emulatorlauncher -p1index 0 -p1devicepath /dev/input/event7 -p1name A -p2devicepath /dev/input/event9 -system snes -emulator libretro -rom /r/a.sfc"
        self.assertEqual(places.Game(5, words.split()).players, {"/dev/input/event7": 1, "/dev/input/event9": 2})
        self.assertEqual(places.Game(5, b"emulatorlauncher -system snes -rom /r/a.sfc".split()).players, {})

    @unittest.skipUnless(LINUX, "no /proc here")
    def test_age(self):
        x = subprocess.Popen(["sleep", "9"])
        self.addCleanup(x.wait)
        self.addCleanup(x.kill)
        time.sleep(0.3)
        self.assertTrue(0.2 < process.age(x.pid) < 5, process.age(x.pid))
        self.assertEqual(process.age(0), 0)

    def test_low(self):
        for text, want in (
            ("80%", 0),
            ("21%", 0),
            ("20%", 1),
            ("5%", 1),
            ("Low", 1),
            ("Normal", 0),
            ("", 0),
            ("Critical", 1),
        ):
            self.assertEqual(bool(p.low(text)), bool(want), text)


# what goes wrong only when two things come together
TOGETHER = """
import itertools; numbers = itertools.count(100); title = lambda: w.panel.page().title; w.quits = -99; L.TOLD = .4
# a controller was set up in the menu while others are awake: all are opened anew, each once, and all are given back after the panel
table = folder + "-es_input.cfg"; open(table, "w").close(); pads.TABLES = (table, *pads.TABLES[1:]); three = comes("event3"); spin(.2)
before = dict(w.pads.all); os.utime(table, ns=(5, 5)); four = comes("event4"); spin(.3); assert sorted(w.pads.all) == sorted({*before, four.path}) and all(w.pads.all[p] is not before[p] for p in before), (w.pads.all, before)
one, two = (w.pads.all[folder + "/event%d" % n] for n in (1, 2)); game(); combo(one); assert len([p for p in w.pads if p.grabbed]) == len(w.pads) == 4; one.tap(B); shut(); assert not any(p.grabbed for p in w.pads)
gone(four); gone(three)
# the last minute of the sleep timer begins while the panel is open: the next press is for the notice, so that lies on top
game(); combo(one); w.timer.set(15, time.monotonic()); w.timer.at = time.monotonic() + 60.05; w.arrange(); until(lambda: w.card.isVisible()); ups = []
for name in ("window", "sheet", "card"): getattr(w, name).raise_ = lambda name=name: ups.append(name)
w.look(); assert ups[-1] == "card", ups; w.timer.set(0, 0); w.arrange(); until(lambda: not w.card.isVisible()); one.tap(B); w.phase != "off" and w.close(); shut()
# the sound server takes its time for one step: the last one arrives all the same
class Slow:
    def __init__(self): self.end = time.monotonic() + .4
    def poll(self): return None if time.monotonic() < self.end else 0
    def wait(self, *a): return 0
loud, real_run = [], places.run; places.run = lambda *a, **k: (loud.append(a[-1]), Slow())[1] if "setSystemVolume" in a else real_run(*a, **k)
game(); combo(one); w.volume.level = w.from_ = 40; w.volume.step(5); w.act(("volume", 5)); assert loud == ["45"] and w.volume.level == 50, (loud, w.volume.level); until(lambda: loud == ["45", "50"]); places.run = real_run; one.tap(B); shut()
# the keys that quit were for the game before: whoever is late in the new one hears of it
most[0] = "1-4"; gone(two); w.quits = time.monotonic(); process.age = lambda pid: 99; game(); two = comes("event2"); spin(.4); assert not w.card.isVisible(); gone(two)
process.age = lambda pid: .01; L.JOINS = 0; game(); w.quits = time.monotonic() - 5; process.age = lambda pid: 3; two = comes("event2"); until(lambda: w.card.isVisible()); assert w.words[0] == "Controller 2 can join", w.words; until(lambda: not w.card.isVisible()); process.age = lambda pid: 99; w.quits = -99
# with large letters a row that comes, or a title of two lines, makes the panel smaller, and nothing runs into the hints
import draw; draw.settings.larger = lambda: 1.2; gone(two); game(); combo(one); big, wide = w.window.unit, w.window.width(); until(lambda: w.slide.phase == "stay"); two = comes("event2"); until(lambda: any(r.key == "join" for r in w.panel.page().rows)); w.look()
last = draw.places(w.panel.page())[-1]; assert w.window.unit < big and w.window.width() < wide and (last + draw.ROW / 2 + draw.EDGE + 50) * w.window.unit <= w.window.height() + 1, (big, w.window.unit, last); until(lambda: not w.frames.isActive()); assert w.window.x() + w.window.width() == w.area.x() + w.area.width()
one.tap(B); shut()
print("all")
"""


@unittest.skipUnless(PyQt5 and LINUX, "no PyQt5 here")
class Program(unittest.TestCase):
    """the whole program, off screen, with stand-ins for the pads, the game and the box"""

    def test_all(self):
        done = subprocess.run([sys.executable, "-c", PROGRAM, TOP], capture_output=True, text=True, timeout=90)
        errors = [l for l in done.stderr.splitlines() if "This plugin does not support" not in l]
        self.assertEqual((done.stdout, errors), ("all\n", []))

    def test_two_things_at_once(self):
        ways = PROGRAM.split("the panel comes by itself, held, with the reason in the title\n")[1].split(
            "import itertools"
        )[0]
        code = PROGRAM.split("# the menu: both pads are taken")[0] + ways + TOGETHER
        done = subprocess.run([sys.executable, "-c", code, TOP], capture_output=True, text=True, timeout=60)
        errors = [l for l in done.stderr.splitlines() if "This plugin does not support" not in l]
        self.assertEqual((done.stdout, errors), ("all\n", []))

    def test_it_hangs(self):
        """in the menu, where no game's guard looks after it: it ends, and with it the pads are free"""
        # Python itself is stuck
        code = (
            PROGRAM.split("# the menu: both pads are taken")[0]
            + "q.HANGS = 2; combo(); assert w.phase == 'open'; print('open', flush=True); import ctypes; spin(1.5); ctypes.PyDLL(None).sleep(30)"
        )
        x = subprocess.Popen([sys.executable, "-c", code, TOP], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(x.stdout.close)
        self.addCleanup(x.kill)
        self.assertEqual(x.stdout.readline(), b"open\n")
        self.assertEqual(x.wait(6), -signal.SIGALRM)


@unittest.skipUnless(PyQt5 and LINUX, "no PyQt5 here")
class Pictures(unittest.TestCase):
    def test_all_states(self):
        with tempfile.TemporaryDirectory() as d:
            done = subprocess.run(
                [sys.executable, TOP + "/quick-panel/panel.py", "--png", d], capture_output=True, text=True, timeout=60
            )
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertEqual(len(os.listdir(d)), len(q.states()) + 4)
            code = "import sys; from PyQt5.QtGui import QImage; i = QImage(sys.argv[1]); print(i.width(), i.height(), i.pixelColor(260, 700).name(), i.pixelColor(300, 262).name())"
            said = subprocess.run(
                [sys.executable, "-c", code, d + "/game.png"], capture_output=True, text=True
            ).stdout.split()
            self.assertEqual(said, ["520", "1080", look.PANEL.lower(), look.GREEN.lower()])


if __name__ == "__main__":
    unittest.main()
