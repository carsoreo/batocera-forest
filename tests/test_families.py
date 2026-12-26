"""Controllers of each kind as Batocera and the kernel know them: which one it is, what is printed on it, and what is made from that. The numbers are
those of real ones, from Batocera's table and the kernel's drivers; no controller is needed."""

import contextlib, io, json, os, sys, tempfile, unittest, unittest.mock

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, TOP + "/pads"]
from forest import accent, families as f, pads, settings
import wii_games

HAT = {"up": "h0 1", "right": "h0 2", "down": "h0 4", "left": "h0 8"}
WAYS = {"up": 544, "down": 545, "left": 546, "right": 547}
STICKS = {"joystick1left": "-0", "joystick1up": "-1", "joystick2left": "-3", "joystick2up": "-4"}
MOST = dict(b=304, a=305, pageup=310, pagedown=311, select=314, start=315, hotkey=316, l3=317, r3=318, **HAT, **STICKS)
MADE = [304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318]
ALL_AXES = [0, 1, 2, 3, 4, 5, 16, 17]
# name, (bus, maker, product, version), Batocera's row, the kernel's buttons and axes
REAL = {
    "xbox": (
        "Microsoft X-Box 360 pad",
        (3, 0x045E, 0x028E, 0x0114),
        dict(MOST, x=308, y=307, l2="+2", r2="+5"),
        MADE,
        ALL_AXES,
    ),
    "xbox one": (
        "Xbox Wireless Controller",
        (5, 0x045E, 0x0B13, 0x0515),
        dict(MOST, x=308, y=307, l2="+10", r2="+9", joystick2left="-2", joystick2up="-5"),
        [167] + MADE,
        [0, 1, 2, 5, 9, 10, 16, 17],
    ),
    "dualshock": (
        "Wireless Controller",
        (5, 0x054C, 0x09CC, 0x8100),
        dict(MOST, x=307, y=308, l2="+2", r2="+5"),
        sorted(MADE + [312, 313]),
        ALL_AXES,
    ),
    "dualsense": (
        "Sony Interactive Entertainment Wireless Controller",
        (3, 0x054C, 0x0CE6, 0x8111),
        dict(MOST, x=307, y=308, l2="+2", r2="+5"),
        sorted(MADE + [312, 313]),
        ALL_AXES,
    ),
    "switch": (
        "Nintendo Co., Ltd. Pro Controller",
        (3, 0x057E, 0x2009, 0x8111),
        dict(MOST, x=307, y=308, l2=312, r2=313),
        sorted(MADE + [309, 312, 313]),
        [0, 1, 3, 4, 16, 17],
    ),
    "2C": (
        "8BitDo Ultimate 2C Wireless Controller",
        (3, 0x2DC8, 0x310A, 0x0114),
        dict(MOST, x=308, y=307, l2="+2", r2="+5"),
        MADE,
        ALL_AXES,
    ),
    "SN30": (
        "8BitDo SN30 Pro+",
        (5, 0x2DC8, 0x6102, 0x0001),
        dict(MOST, a=304, b=305, x=307, y=308, l2="+10", r2="+9", joystick2left="-2", joystick2up="-5"),
        sorted(MADE + [306, 309, 312, 313]),
        [0, 1, 2, 5, 9, 10, 16, 17],
    ),
    "gamecube": (
        "Wii U GameCube Adapter Port 1",
        (3, 0x057E, 0x0337, 0),
        dict(
            a=304, b=308, x=305, y=307, pageup="b4", pagedown="b5", select=313, hotkey=313, start=315, **WAYS, **STICKS
        ),
        [304, 305, 307, 308, 310, 311, 313, 315, 544, 545, 546, 547],
        [0, 1, 2, 3, 4, 5],
    ),
    "n64": (
        "N64 Controller",
        (5, 0x057E, 0x2019, 0x8001),
        dict(
            b=304,
            a=305,
            x=314,
            y=308,
            l2=307,
            r2=306,
            l3=309,
            r3=313,
            pageup=310,
            pagedown=311,
            select=312,
            start=315,
            hotkey=316,
            joystick1left="-0",
            joystick1up="-1",
            **HAT,
        ),
        sorted(MADE[:-2] + [306, 309, 312, 313]),
        [0, 1, 16, 17],
    ),
    "no name": (
        "Generic   USB  Joystick",
        (3, 0x0079, 0x0006, 0x0110),
        dict(
            a=289,
            b=290,
            x=288,
            y=291,
            pageup=292,
            pagedown=293,
            l2=294,
            r2=295,
            select=296,
            hotkey=296,
            start=297,
            l3=298,
            r3=299,
            joystick2left="-3",
            joystick2up="-5",
            joystick1left="-0",
            joystick1up="-1",
            **HAT,
        ),
        list(range(288, 300)),
        [0, 1, 2, 3, 5, 16, 17],
    ),
    "two buttons": (
        "Strange pad",
        (3, 0x1234, 0x0001, 0x0001),
        dict(a=305, b=304, start=315, select=314, hotkey=314, joystick1left="-0", joystick1up="-1"),
        [304, 305, 314, 315],
        [0, 1],
    ),
}


def line(name, c):
    """a line of es_input.cfg: 304 a button, "-3" an axis and its way, "h0 4" the d-pad, "b4" a button whose code is
    missing there"""
    if isinstance(c, int):
        return '<input name="%s" type="button" id="9" value="1" code="%d" />' % (name, c)
    if c[0] == "b":
        return '<input name="%s" type="button" id="%s" value="1" />' % (name, c[1:])
    if c[0] == "h":
        return '<input name="%s" type="hat" id="0" value="%s" code="16" />' % (name, c.split()[1])
    return '<input name="%s" type="axis" id="9" value="%s1" code="%s" />' % (name, c[0].strip("+"), c[1:])


def bits(numbers):
    """as the kernel writes them"""
    whole = sum(1 << n for n in numbers)
    words = []
    while whole or not words:
        words.insert(0, "%x" % (whole & 2**64 - 1))
        whole >>= 64
    return " ".join(words)


@unittest.skipIf(os.name == "nt", 'no ":" in the names of files')
class Real(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        self.n = 20
        for path in ("/class", "/udev", "/userdata/system", "/profiles"):
            os.makedirs(self.d + path)
        rows = "".join(
            '<inputConfig type="joystick" deviceName="%s" deviceGUID="%s">%s</inputConfig>'
            % (name, "".join("%02x%02x0000" % (i & 255, i >> 8) for i in ids), "".join(line(*x) for x in row.items()))
            for name, ids, row, _, _ in REAL.values()
        )
        self.tables = (self.d + "/none.cfg", self.d + "/all.cfg")
        self.put("/all.cfg", "<inputList>%s</inputList>" % rows)
        for what, name, value in ((accent, "ROOT", self.d),):
            p = unittest.mock.patch.object(what, name, value)
            p.start()
            self.addCleanup(p.stop)

    def put(self, path, text):
        os.makedirs(os.path.dirname(self.d + path), exist_ok=True)
        with open(self.d + path, "w") as out:
            out.write(text)

    def plug(self, name, ids=None, keys=None, axes=None):
        """gives its device"""
        if name in REAL:
            name, ids, _, keys, axes = REAL[name]
        self.n += 1
        at = "/class/event%d" % self.n
        for path, text in (
            ("/dev", "13:%d" % (64 + self.n)),
            ("/device/name", name),
            ("/device/capabilities/key", bits(keys)),
            ("/device/capabilities/abs", bits(axes)),
            *zip(
                ("/device/id/bustype", "/device/id/vendor", "/device/id/product", "/device/id/version"),
                ("%04x" % i for i in ids),
            ),
        ):
            self.put(at + path, text + "\n")
        self.put("/udev/c13:%d" % (64 + self.n), "E:ID_INPUT_JOYSTICK=1\n")
        return "event%d" % self.n

    def awake(self):
        return pads.awake(self.d + "/class", self.d + "/udev", self.tables)

    def kind(self, **k):
        return pads.kind(self.awake(), **k)

    def test_each_kind(self):
        for name, kind, home, south, save in (
            ("xbox", "xbox", "home", "A", "home + X"),
            ("xbox one", "xbox", "home", "A", "home + X"),
            ("dualshock", "playstation", "PS", "\u00d7", "PS + \u25a1"),
            ("dualsense", "playstation", "PS", "\u00d7", "PS + \u25a1"),
            ("switch", "nintendo", "home", "B", "home + Y"),
            ("2C", "8bitdo", "home", "A", "home + X"),
            ("SN30", "8bitdo nintendo", "home", "B", "home + Y"),
            ("gamecube", "gamecube", "Z", "B", "Z + Y"),
            ("n64", "n64", "home", "A", "home + C left"),
            ("no name", "plain", "select", "\u2b19", "select + \u2b16"),
            ("two buttons", "plain", "select", "\u2b19", "select + \u2b16"),
        ):
            device = self.plug(name)
            pad = next(p for p in self.awake() if p.device == device)
            its = self.kind(first=device)
            self.assertEqual(
                (pad.kind, its.home, its.printed["south"], its.say("home + west"), its.shape),
                (kind, home, south, save, kind.split()[0]),
                name,
            )
            self.assertEqual(its.has >= {"south", "east", "start", "lstick"}, True, name)

    def test_what_it_has(self):
        has = lambda name: self.kind(first=self.plug(name)).has
        self.assertEqual(has("2C"), frozenset(f.PLACES))
        self.assertEqual(has("no name"), frozenset(f.PLACES) - {"home"})
        self.assertEqual(has("n64"), frozenset(f.PLACES) - {"rstick", "l3", "r3", "home"})
        self.assertEqual(has("gamecube"), frozenset(f.PLACES) - {"l2", "r2", "l3", "r3", "home"})
        self.assertEqual(has("two buttons"), {"south", "east", "start", "select", "lstick"})

    def test_a_button_without_its_code(self):
        """in Batocera's row for the GameCube adapter two are only counted: the fifth and the sixth"""
        its = pads.codes(self.plug("gamecube"), self.d + "/class", self.tables)
        self.assertEqual(
            (its.at["l1"], its.r1, its.minus, its.hotkey, its.ok, its.back),
            ((pads.KEY, 310, 1), 311, 313, 313, 308, 304),
        )
        self.assertEqual(its.ways, ((544, "up"), (545, "down"), (546, "left"), (547, "right")))

    def test_as_the_menu_finds_it(self):
        """the very same, else one with its numbers, else one with its name"""
        name, ids, _, keys, axes = REAL["no name"]
        codes = lambda *a: pads.codes(self.plug(*a, keys, axes), self.d + "/class", self.tables)
        self.assertEqual(codes(name, ids).start, 297)
        self.assertEqual(codes("Another name", ids).start, 297)
        self.assertEqual(codes(name, (5, 1, 2, 3)).start, 297)
        self.assertFalse(codes("Another name", (5, 1, 2, 3)).known)
        self.put(
            "/none.cfg",
            "<inputList>%s</inputList>"
            % '<inputConfig type="joystick" deviceName="Mine" deviceGUID="03000000790000000600000010010000"><input name="start" type="button" id="1" value="1" code="299" /></inputConfig>',
        )
        self.assertEqual(codes(name, ids).start, 297, "its own row is in the other file")
        self.assertEqual(codes("Another name", ids).start, 299)

    def test_player_1_counts(self):
        cube, sony, ours = (self.plug(n) for n in ("gamecube", "dualshock", "2C"))
        guitar = self.plug("CRKD Guitar", (3, 1, 2, 3), MADE, ALL_AXES)
        shape = lambda **k: self.kind(**k).shape
        self.assertEqual([shape(first=x) for x in (cube, sony, ours)], ["gamecube", "playstation", "8bitdo"])
        self.assertEqual(shape(), "playstation", "an adapter is there when nobody holds a controller of it")
        self.assertEqual((shape(first=guitar), shape(first="event99")), ("playstation", "playstation"))
        self.assertEqual(shape(first=cube, said="xbox"), "xbox")

    def test_only_the_adapter_is_there(self):
        """a GameCube controller is drawn when it plays; else what played last counts"""
        cube = self.plug("gamecube")
        self.assertEqual(self.kind().shape, "gamecube")
        f.remember("8bitdo")
        self.assertEqual((self.kind().shape, self.kind(first=cube).shape), ("8bitdo", "gamecube"))
        self.assertEqual(self.kind(first=cube, said="8bitdo"), f.KINDS["8bitdo"])

    def test_player_1_as_the_launcher_says(self):
        self.put(
            "/proc/77/cmdline",
            "\0".join(
                [
                    "python",
                    "/usr/bin/emulatorlauncher",
                    "-p1index",
                    "0",
                    "-p1devicepath",
                    "/dev/input/event23",
                    "-rom",
                    "x",
                ]
            ),
        )
        self.assertEqual(pads.first(self.d + "/proc"), "event23")
        self.put("/proc/77/cmdline", "sh")
        self.assertEqual(pads.first(self.d + "/proc"), "")

    def test_nobody_is_awake(self):
        """then it is the kind that played last"""
        self.assertEqual(self.kind().shape, "plain")
        f.remember("gamecube")
        self.assertEqual(self.kind().shape, "gamecube")
        f.remember("8bitdo nintendo")
        self.assertEqual(self.kind().printed["south"], "B")
        f.remember("guitar")
        f.remember("")
        self.assertEqual(f.last(), "8bitdo nintendo")
        self.put("/userdata/system/forest-pad", "rubbish")
        self.assertEqual(f.last(), "plain")
        self.assertEqual(os.listdir(self.d + "/userdata/system"), ["forest-pad"])

    def test_the_owner_says_it(self):
        self.plug("dualshock")
        settings.put("pad", "nintendo")
        its = self.kind()
        self.assertEqual((its.shape, its.has, its.home), ("nintendo", None, "home"))
        settings.put("pad", "playstation")
        self.plug("no name")
        self.assertEqual(
            pads.kind([p for p in self.awake() if p.kind == "plain"]).say("home + start"), "select + start"
        )
        settings.put("pad", "auto")
        self.assertEqual(self.kind().shape, "playstation")
        for choice in settings.ALL["pad"].of[1:]:
            self.assertEqual(f.KINDS[choice].shape, choice)

    def test_wii_profiles(self):
        """for each controller with enough buttons one of its own, and the one that comes along is what is made for its
        own controller"""
        for name in REAL:
            self.plug(name)
        made = dict(wii_games.profiles(self.d + "/profiles", self.d + "/class", self.tables))

        def said(name):
            with open("%s/profiles/%s Nunchuk.ini" % (self.d, name.replace(",", ""))) as text:
                return text.read()

        self.assertEqual(
            {n for n, ok in made.items() if not ok}, {REAL[n][0] for n in ("gamecube", "n64", "two buttons")}
        )
        with open(TOP + "/pads/dolphin/" + wii_games.OURS) as text:
            self.assertEqual(said(REAL["2C"][0]), text.read())
        text = said(REAL["dualshock"][0]).split("\n")
        for want in (
            "Device = evdev/0/Wireless Controller",
            "Buttons/A = `Button 0`",
            "Buttons/1 = `Button 3`",
            "Buttons/2 = `Button 2`",
            "Buttons/- = `Button 8`",
            "Shake/X = `Button 5`",
            "D-Pad/Up = `Axis 7-`",
            "D-Pad/Right = `Axis 6+`",
            "Nunchuk/Buttons/C = `Axis 2+`",
            "IR/Up = `Axis 4-`",
        ):
            self.assertIn(want, text)
        text = said(REAL["switch"][0]).split("\n")
        for want in ("Nunchuk/Buttons/C = `Button 7`", "IR/Left = `Axis 2-`", "Buttons/Home = `Button 12`"):
            self.assertIn(want, text)
        # it has a key that is no button of the pad's: Dolphin counts that too
        text = said(REAL["xbox one"][0]).split("\n")
        for want in ("Buttons/A = `Button 1`", "Nunchuk/Buttons/Z = `Axis 4+`"):
            self.assertIn(want, text)
        self.assertEqual(
            [n for n, ok in wii_games.profiles(self.d + "/profiles", self.d + "/class", self.tables) if ok],
            [],
            "each one once",
        )


class Names(unittest.TestCase):
    def test_by_number_and_by_name(self):
        for name, maker, product, want in (
            ("Microsoft X-Box 360 pad", 0x045E, 0x028E, "xbox"),
            ("Any name", 0x045E, 0x02EA, "xbox"),
            ("Generic X-Box pad", 1, 1, "xbox"),
            ("Steam Deck", 0x28DE, 0x1205, "steam deck"),
            ("Valve Steam Deck Controller", 0x28DE, 0x1205, "steam deck"),
            ("Wireless Steam Controller", 0x28DE, 0x1142, "xbox"),
            ("Sony PLAYSTATION(R)3 Controller", 0x054C, 0x0268, "playstation"),
            ("Something new", 0x054C, 0xFFFF, "playstation"),
            ("Pro Controller", 0x057E, 0x2009, "nintendo"),
            ("Joy-Con (L)", 0x057E, 0x2006, "plain"),
            ("Nintendo Wii Remote Pro Controller", 0x057E, 0x0330, "nintendo"),
            ("Nintendo Wii Remote", 0x057E, 0x0306, "plain"),
            ("MD/Gen Control Pad", 0x057E, 0x2017, "plain"),
            ("MD/Gen Control Pad", 0x057E, 0x201E, "plain"),
            ("SNES Controller", 0x057E, 0x2017, "nintendo"),
            ("Joy-Con (R)", 0x057E, 0x2007, "plain"),
            ("Nintendo Switch Combined Joy-Cons", 0x057E, 0x2008, "nintendo"),
            ("8BitDo Ultimate 2C Wireless", 0x2DC8, 0x301B, "8bitdo"),
            ("8BitDo Ultimate Mini Wired for Xbox", 0x2DC8, 0x2019, "8bitdo"),
            ("8BitDo Pro 2", 0x2DC8, 0x6006, "8bitdo nintendo"),
            ("8Bitdo FC30 Pro", 0x2DC8, 0x9000, "8bitdo nintendo"),
            ("8Bitdo SF30 Pro   8Bitdo SN30 Pro", 0x2DC8, 0x6001, "8bitdo nintendo"),
            ("8BitDo Ultimate Wireless Controller", 0x2DC8, 0x3106, "8bitdo plain"),
            ("8BitDo Ultimate Wireless / Pro 2 Wired Controller", 0x2DC8, 0x3106, "8bitdo plain"),
            ("8BitDo Pro 2 Wired Controller fox Xbox", 0x2DC8, 0x2000, "8bitdo"),
            ("SWITCH CO.,LTD. USB Gamepad", 0x2563, 0x0575, "plain"),
            ("Logitech G29", 0x046D, 0xC24F, "plain"),
            ("Saitek P3600", 0x06A3, 0xF51A, "plain"),
            ("8BitDo M30 gamepad", 0x2DC8, 0x5006, "8bitdo plain"),
            ("8Bitdo NES30 Arcade", 0x2DC8, 0x1080, "8bitdo plain"),
            ("8BitDo 64 BT", 0x2DC8, 0x3019, "n64"),
            ("8BitDo N64 Modkit", 0x2DC8, 0x2869, "n64"),
            ("SealieComputing N64 RetroPort", 0x1234, 4, "plain"),
            ("MAYFLASH GameCube Controller Adapter", 0x0079, 0x1843, "plain"),
            ("G27 Racing Wheel", 0x046D, 0xC29B, "plain"),
            ("DragonRise Inc.   Generic   USB  Joystick", 0x0079, 6, "plain"),
            ("CRKD Guitar", 0x3651, 0x1000, "guitar"),
            ("", 0, 0, "plain"),
        ):
            self.assertEqual(f.of(name, maker, product), want, name)

    def test_the_table(self):
        with open(TOP + "/forest/families.json", encoding="utf-8") as text:
            said = json.load(text)
        self.assertIn("Valve", said.pop("from"))
        self.assertEqual(sorted(said), ["nintendo", "playstation", "xbox"])
        every = " ".join(said.values()).split()
        self.assertEqual(len(every), len(set(every)), "in one family only")
        for one in every:
            self.assertRegex(one, r"^[0-9a-f]{4}:[0-9a-f]{4}$")

    def test_every_kind_says_something(self):
        for name, kind in f.KINDS.items():
            self.assertLessEqual(
                {"south", "east", "west", "north", "select", "start", "l1", "r1", "home"}, set(kind.printed), name
            )
            self.assertIsInstance(kind.say("home + up/down"), str)


if __name__ == "__main__":
    unittest.main()
