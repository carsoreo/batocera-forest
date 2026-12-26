"""Party Games with everything unlocked: only from that list, only for games with codes, and every file is put back."""

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
import zlib

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, os.path.join(TOP, "unlocked")]
import unlocked as u  # noqa: E402

LINUX = sys.platform.startswith("linux")
HEAD, CODES_REAL = b"GP7E01\0\0", u.codes()
CODES = {
    "gamecube": {
        "GP7E01": {
            "name": "Mario Party 7",
            "revision": 0,
            "unlocks": "x",
            "codes": [{"type": "gecko", "title": "Everything"}],
        },
        "GTSE01": {
            "name": "Own lines",
            "unlocks": "x",
            "codes": [{"type": "ar", "title": "All", "lines": ["04123456 60000000"]}],
        },
    },
    "n64": {
        "0011223344556677": {
            "name": "Mario Kart 64",
            "unlocks": "x",
            "codes": [{"type": "gameshark", "title": 'Gold "cups"', "lines": ["8018EDF0 0001", "8018EDF1 0002"]}],
        }
    },
}


class Codes(unittest.TestCase):
    def test_the_list(self):
        all_ = u.codes()
        self.assertGreater(sum(map(len, all_.values())), 8)
        for system, games in all_.items():
            self.assertIn(system, ("gamecube", "wii", "n64"))
            for key, g in games.items():
                self.assertTrue(g["name"] and g["unlocks"] and g["codes"], key)
                self.assertRegex(key, r"^[0-9A-F]{16}$" if system == "n64" else r"^[A-Z0-9]{6}$")
                for c in g["codes"]:
                    self.assertIn(c["type"], ("gameshark",) if system == "n64" else ("gecko", "ar", "onframe"))
                    self.assertTrue(system != "n64" or c["lines"], key)
                    for line in c.get("lines", ()):
                        self.assertRegex(
                            line, r"^[0-9A-F]{8} [0-9A-F]{4}$" if system == "n64" else r"^[0-9A-F]{8} [0-9A-F]{8}$", key
                        )


class Disc(unittest.TestCase):
    def of(self, data):
        with tempfile.NamedTemporaryFile(delete=False) as f:
            f.write(data)
        try:
            return u.disc_id(f.name)
        finally:
            os.remove(f.name)

    def test_every_format(self):
        block = HEAD + bytes(200)
        packed = zlib.compress(block)
        table = lambda flag, n: (
            struct.pack("<IIQQII", 0xB10BC001, 0, 0, 0, 16384, 2) + struct.pack("<QQ", flag, n) + bytes(8)
        )
        for data in (
            block,
            b"WBFS" + bytes(0x1FC) + block,
            b"CISO" + bytes(0x7FFC) + block,
            b"RVZ\1" + bytes(0x54) + block,
            table(0, len(packed)) + packed,
            table(1 << 63, (1 << 63) | len(block)) + block,
        ):
            self.assertEqual(self.of(data), ("GP7E01", 0))
        for data in (b"", b"GP7", bytes(300), b"\x01\xc0\x0b\xb1"):
            self.assertIsNone(self.of(data))
        self.assertIsNone(u.disc_id("/nowhere"))


class Ini(unittest.TestCase):
    def test_new_and_there(self):
        self.assertEqual(u.ini(None, {"Core": ["A = 1"]}), "[Core]\nA = 1\n")
        self.assertEqual(
            u.ini(
                "[Core]\nA = 0\nB = 2\n\n[Gecko]\n$x\n01 02",
                {"Core": ["A = 1"], "Gecko": ["$y", "03 04"], "Gecko_Enabled": ["$y"]},
            ),
            "[Core]\nB = 2\nA = 1\n[Gecko]\n$x\n01 02\n$y\n03 04\n[Gecko_Enabled]\n$y\n",
        )
        self.assertEqual(u.ini("[Gecko_Enabled]\r\n$y\r\n", {"Gecko_Enabled": ["$y"]}), "[Gecko_Enabled]\n$y\n")
        self.assertEqual(
            u.ini("[Gecko]\n$x\n60000000 00000000\n", {"Gecko": ["$y", "60000000 00000000"]}),
            "[Gecko]\n$x\n60000000 00000000\n$y\n60000000 00000000\n",
        )


class Start(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.old = u.ROOT, u.codes
        u.ROOT = self.dir
        u.codes = lambda: CODES
        self.rom = "/Mario Party 7 (USA).iso"
        with open(self.dir + self.rom, "wb") as f:
            f.write(HEAD + bytes(100))
        u.write(u.PICKED, "Party Games\n")
        u.write(u.GAME, self.rom + "\n")
        self.ini = u.DOLPHIN + "/GameSettings/GP7E01.ini"

    def tearDown(self):
        u.ROOT, u.codes = self.old

    def test_dolphin(self):
        mine = "[Controls]\nPadType0 = 6\nPadProfile1 = Mine\n[Video_Settings]\nX = 1\n"
        u.write(self.ini, mine)
        self.assertTrue(u.start("gamecube", "dolphin", "dolphin", self.rom))
        text = u.read(self.ini)
        self.assertNotIn("Pad", text)
        for part in ("X = 1", "EnableCheats = True", "GC-party/Card A", "[Gecko_Enabled]\n$Everything"):
            self.assertIn(part, text)
        self.assertTrue(os.path.isdir(self.dir + u.DOLPHIN + "/GC-party/Card A"))
        u.stop()
        self.assertEqual(u.read(self.ini), mine)
        self.assertIsNone(u.read(u.NOW))

    def test_wii(self):
        CODES["wii"] = {
            "RMCE01": {
                "name": "Mario Kart Wii",
                "unlocks": "x",
                "codes": [{"type": "gecko", "title": "All", "lines": ["04123456 60000000"]}],
            }
        }
        self.addCleanup(CODES.pop, "wii")
        with open(self.dir + "/kart.wbfs", "wb") as f:
            f.write(b"WBFS" + bytes(0x1FC) + b"RMCE01\0\0")
        u.write(u.GAME, "/kart.wbfs")
        u.write(u.DOLPHIN + "/Wii/shared2/sys/SYSCONF", "mine")
        self.assertTrue(u.start("wii", "dolphin", "dolphin", "/kart.wbfs"))
        self.assertEqual(u.read(u.DOLPHIN + "/Wii-party/shared2/sys/SYSCONF"), "mine")
        u.write(u.DOLPHIN + "/Wii-party/shared2/sys/SYSCONF", "party")
        u.stop()
        self.assertTrue(u.start("wii", "dolphin", "dolphin", "/kart.wbfs"))
        self.assertEqual(
            (u.read(u.DOLPHIN + "/Wii-party/shared2/sys/SYSCONF"), u.read(u.DOLPHIN + "/Wii/shared2/sys/SYSCONF")),
            ("party", "mine"),
        )
        self.assertIn(
            "[Dolphin.General]\nNANDRootPath = /userdata/saves/dolphin-emu/Wii-party\n",
            u.read(u.DOLPHIN + "/GameSettings/RMCE01.ini"),
        )

    def test_only_from_the_list(self):
        for text in ("gamecube\n", "", None):
            u.write(u.PICKED, text)
            self.assertFalse(u.is_on("gamecube", self.rom))
            self.assertFalse(u.start("gamecube", "dolphin", "dolphin", self.rom))
            self.assertIsNone(u.read(self.ini))

    def test_not_when_something_else_starts_it(self):
        """Kodi or Surprise Me, while the list is open and the cursor is on another game"""
        for text in ("/other.iso\n", "", None):
            u.write(u.GAME, text)
            self.assertFalse(u.start("gamecube", "dolphin", "dolphin", self.rom))
            self.assertIsNone(u.read(self.ini))

    def test_the_copy_of_the_console_is_whole_or_not_there(self):
        CODES["wii"] = {
            "RMCE01": {"name": "Mario Kart Wii", "unlocks": "x", "codes": [{"type": "gecko", "title": "All"}]}
        }
        self.addCleanup(CODES.pop, "wii")
        with open(self.dir + "/kart.wbfs", "wb") as f:
            f.write(b"WBFS" + bytes(0x1FC) + b"RMCE01\0\0")
        u.write(u.GAME, "/kart.wbfs")
        u.write(u.DOLPHIN + "/Wii/a", "1")
        u.write(u.DOLPHIN + "/Wii/b", "2")
        u.write(u.DOLPHIN + "/Wii-party.new/a", "half")
        self.assertTrue(u.start("wii", "dolphin", "dolphin", "/kart.wbfs"))
        self.assertEqual((u.read(u.DOLPHIN + "/Wii-party/a"), u.read(u.DOLPHIN + "/Wii-party/b")), ("1", "2"))
        self.assertFalse(os.path.exists(self.dir + u.DOLPHIN + "/Wii-party.new"))
        u.write(u.DOLPHIN + "/Backup/SYSCONF", "party")
        u.stop()
        self.assertFalse(os.path.exists(self.dir + u.DOLPHIN + "/Backup"))

    def test_a_console_that_does_not_fit(self):
        """nothing is copied and nothing is changed: a full disk would cost the game its save. And one that takes long
        goes on where it was"""
        CODES["wii"] = {
            "RMCE01": {"name": "Mario Kart Wii", "unlocks": "x", "codes": [{"type": "gecko", "title": "All"}]}
        }
        self.addCleanup(CODES.pop, "wii")
        where = self.dir + u.DOLPHIN
        with open(self.dir + "/kart.wbfs", "wb") as f:
            f.write(b"WBFS" + bytes(0x1FC) + b"RMCE01\0\0")
        u.write(u.GAME, "/kart.wbfs")
        u.write(u.DOLPHIN + "/Wii/a", "1" * 50)
        u.write(u.DOLPHIN + "/Wii/b", "2" * 50)
        go = lambda: u.start("wii", "dolphin", "dolphin", "/kart.wbfs")
        room = lambda n: unittest.mock.patch.object(
            u.shutil, "disk_usage", lambda p: unittest.mock.Mock(free=u.SPARE + n)
        )
        with room(99):
            self.assertFalse(go())
        os.mkdir(self.dir + "/far")
        u.write("/far/c", "3" * 50)
        if LINUX:
            os.symlink(self.dir + "/far", where + "/Wii/link")
            # what a link leads to is copied too
            with room(149):
                self.assertFalse(go())
            os.remove(where + "/Wii/link")
        self.assertEqual(os.listdir(where), ["Wii"])
        self.assertIsNone(u.read(u.NOW))
        copied = []
        real = u.shutil.copy2

        def cut(a, b):
            if copied:
                raise KeyboardInterrupt
            copied.append(os.path.basename(a))
            return real(a, b)

        with unittest.mock.patch.object(u.shutil, "copy2", cut), self.assertRaises(KeyboardInterrupt):
            go()
        self.assertIsNone(u.read(u.NOW))
        self.assertFalse(os.path.exists(where + "/Wii-party"))
        more = lambda a, b: copied.append(os.path.basename(a)) or real(a, b)
        with unittest.mock.patch.object(u.shutil, "copy2", more), room(50):
            self.assertTrue(go())
        self.assertEqual(sorted(copied), ["a", "b"])
        self.assertEqual((u.read(u.DOLPHIN + "/Wii-party/a"), u.read(u.DOLPHIN + "/Wii-party/b")), ("1" * 50, "2" * 50))

    def test_another_revision_or_game(self):
        for head in (b"GP7E01\0\1", b"GXXE01\0\0"):
            with open(self.dir + self.rom, "wb") as f:
                f.write(head + bytes(100))
            self.assertFalse(u.start("gamecube", "dolphin", "dolphin", self.rom))
        self.assertFalse(u.start("dreamcast", "flycast", "flycast", self.rom))

    def test_after_a_power_cut(self):
        """the files are put back by the next start, also of a game without codes"""
        self.assertTrue(u.start("gamecube", "dolphin", "dolphin", self.rom))
        u.write(u.PICKED, "snes")
        self.assertFalse(u.start("snes", "libretro", "snes9x", "/x"))
        self.assertIsNone(u.read(self.ini))

    def test_twice(self):
        u.write(self.ini, "[A]\n")
        u.start("gamecube", "dolphin", "dolphin", self.rom)
        u.start("gamecube", "dolphin", "dolphin", self.rom)
        u.stop()
        self.assertEqual(u.read(self.ini), "[A]\n")
        u.stop()
        self.assertEqual(u.read(self.ini), "[A]\n")

    def test_a_cartridge(self):
        head = bytes.fromhex("80371240 0000000F 80000400 00001449 0011223344556677")
        same = self.dir + "/x"
        for data in (
            head,
            b"".join(head[i + 1 : i + 2] + head[i : i + 1] for i in range(0, 24, 2)),
            b"".join(head[i : i + 4][::-1] for i in range(0, 24, 4)),
        ):
            with open(same, "wb") as f:
                f.write(data)
            self.assertEqual(u.cartridge(same), "0011223344556677")
        for data in (b"", bytes(24)):
            with open(same, "wb") as f:
                f.write(data)
            self.assertIsNone(u.cartridge(same))

    def test_gameshark(self):
        self.assertEqual(u.pokes(["80000010 00FF", "81000020 1234"]), {0x10: 0xFF, 0x20: 0x12, 0x21: 0x34})
        self.assertEqual(
            u.pokes(["50000302 0001", "80000010 0005", "80000030 0001"]), {0x10: 5, 0x12: 6, 0x14: 7, 0x30: 1}
        )
        self.assertRaises(ValueError, u.pokes, ["D0000010 0001"])
        self.assertEqual(u.commands({0x20: 1, 0x21: 2, 0x22: 3, 0x23: 4}), ["WRITE_CORE_RAM 20 04 03 02 01"])
        self.assertEqual(u.commands({0xA4938: 0x0F, 0xA4939: 0xF0}), ["WRITE_CORE_RAM a493a f0 0f"])
        for g in CODES_REAL["n64"].values():
            self.assertTrue(u.commands(u.pokes([l for c in g["codes"] for l in c["lines"]])), g["name"])

    def test_how_a_code_is_named(self):
        self.assertEqual(
            (u.named("Gecko", "QOL - Unlock Everything [gamemasterplc]"), u.named("ActionReplay", "All [Datel]")),
            ("$QOL - Unlock Everything", "$All [Datel]"),
        )

    def test_n64(self):
        with open(self.dir + "/Mario Kart 64 (USA).n64", "wb") as f:
            f.write(bytes.fromhex("80371240 0000000F 80000400 00001449 0011223344556677"))
        u.write(u.GAME, "/Mario Kart 64 (USA).n64")
        u.write(
            u.RETROARCH + "/Mupen64Plus-Next/Mario Kart 64 (USA).cfg",
            'video_smooth = "true"\nsavefile_directory = "/mine"\n',
        )
        self.assertTrue(u.is_on("n64", "/Mario Kart 64 (USA).n64"))
        self.assertTrue(u.start("n64", "libretro", "mupen64plus-next", "/Mario Kart 64 (USA).n64"))
        folder = "/Mupen64Plus-Next/Mario Kart 64 (USA)"
        text = u.read(u.RETROARCH + folder + ".cfg")
        [
            self.assertIn(x, text)
            for x in (
                'video_smooth = "true"',
                'savefile_directory = "/userdata/saves/n64-party"',
                'savestate_directory = "/userdata/saves/n64-party"',
            )
        ]
        self.assertNotIn("/mine", text)
        self.assertIn('network_cmd_enable = "true"', text)
        u.stop()
        self.assertEqual(u.read(u.RETROARCH + folder + ".cfg"), 'video_smooth = "true"\nsavefile_directory = "/mine"\n')
        self.assertFalse(u.start("n64", "mupen64plus", "gliden64", "/x/Mario Kart 64 (USA).n64"))


@unittest.skipUnless(LINUX, "a hook of the box")
class Hook(unittest.TestCase):
    def test_says_nothing_and_never_fails(self):
        with tempfile.TemporaryDirectory() as d:
            env = {**os.environ, "UNLOCKED_DIR": d, "UNLOCKED_OFF": d + "/off", "UNLOCKED_PICKED": d + "/list"}
            with open(d + "/unlocked.py", "w") as f:
                f.write("import sys; open(%r,'a').write(' '.join(sys.argv[1:])+'\\n')" % (d + "/log"))

            def hook(*w):
                r = subprocess.run(["sh", TOP + "/unlocked/unlocked.sh", *w], env=env, capture_output=True)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))
                return open(d + "/log").read().split("\n")[:-1] if os.path.exists(d + "/log") else []

            words = ("gamecube", "dolphin", "dolphin", "/x/a b.rvz")
            self.assertEqual(hook("gameStart", *words), [])
            open(d + "/list", "w").write("Party Games\n")
            self.assertEqual(hook("gameStart", *words), ["start gamecube dolphin dolphin /x/a b.rvz"])
            open(d + "/now.json", "w").close()
            self.assertEqual(hook("gameStop", *words)[-1], "stop")
            open(d + "/off", "w").close()
            self.assertEqual(hook("gameStart", *words)[-1], "stop")
            os.remove(d + "/now.json")
            self.assertEqual(len(hook("gameStop", *words)), 3)
            hook()
            hook("other")

    def test_the_port_stays_closed(self):
        """RetroArch would listen to the whole network: without iptables the game starts as it is"""
        with tempfile.TemporaryDirectory() as d:
            for name, text in (
                (
                    "python3",
                    'echo "$2" >> "$UNLOCKED_DIR/log"; case $2 in start) : > "$UNLOCKED_DIR/now.json" ;; stop) rm "$UNLOCKED_DIR/now.json" ;; esac',
                ),
                ("iptables", "exit 1"),
                ("list", ""),
            ):
                with open(d + "/" + name, "w") as f:
                    f.write("#!/bin/sh\n%s\n" % text if text else "Party Games\n")
                os.chmod(d + "/" + name, 0o755)
            env = {
                **os.environ,
                "PATH": d + ":" + os.environ["PATH"],
                "UNLOCKED_DIR": d,
                "UNLOCKED_OFF": d + "/off",
                "UNLOCKED_PICKED": d + "/list",
            }
            self.assertEqual(
                subprocess.run(
                    ["sh", TOP + "/unlocked/unlocked.sh", "gameStart", "n64", "libretro", "mupen64plus-next", "/x.z64"],
                    env=env,
                ).returncode,
                0,
            )
            time.sleep(0.2)
            with open(d + "/log") as f:
                self.assertEqual(f.read().split(), ["start", "stop"])
            self.assertFalse(os.path.exists(d + "/now.json"))


if __name__ == "__main__":
    unittest.main()
