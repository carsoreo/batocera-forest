"""GameCube and Wii discs to .rvz on a stand-in box, with a stand-in DolphinTool and the converter tests' games menu.
After every scenario each entry of the game list, the playlists and the collection must name a file that exists."""

import json
import os
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
import zlib
import http.server

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(TOP, "rvz")]
import image
from test_chd import Menu, read

# discs of some hundred KB
SMALL = {"ONE": 0x8000 * 9 + 512, "TWO": 0x8000 * 20 + 512, "CUBE": 0x8000 * 5 + 512}
ZELDA, DOOR, ONE, TWO = (
    "The Legend of Zelda - Twilight Princess .wbfs",
    "Paper Mario - The Thousand-Year Door .gcz",
    "Tales/Tales (Disc 1).gcz",
    "Tales/Tales (Disc 2).gcz",
)
ODD = 'It\'s  "Go! Go!" & [v1] Pokémon.iso'
EMPTY = "Cube.ciso"
CUBES = {DOOR, ONE, TWO, ODD, EMPTY}


def disc(seed, blocks=5, wii=False):
    """an image with a hole in block 2"""
    data = bytearray(b"".join(bytes([seed + i if i != 2 else 0]) * 0x8000 for i in range(blocks)) + bytes([seed]) * 512)
    data[0x18:0x20] = struct.pack(">II", 0x5D1C9EA3 if wii else 0, 0 if wii else 0xC2339F3D)
    return bytes(data)


def wbfs(data, size=1 << 15):
    count = -(-SMALL["TWO"] // size)
    table, body = [0] * count, b""
    for i in range(0, len(data), size):
        block = data[i : i + size].ljust(size, b"\0")
        if block.strip(b"\0"):
            table[i // size] = len(body) // size + 1
            body += block
    head = (b"WBFS" + struct.pack(">I", 99) + bytes([9, size.bit_length() - 1, 0, 0, 1])).ljust(512, b"\0")
    return (head + data[:256] + struct.pack(">%dH" % count, *table)).ljust(size, b"\0") + body


def ciso(data, size=1 << 15):
    blocks = [data[i : i + size].ljust(size, b"\0") for i in range(0, len(data), size)]
    return (
        b"CISO"
        + struct.pack("<I", size)
        + bytes(1 if b.strip(b"\0") else 0 for b in blocks).ljust(0x8000 - 8, b"\0")
        + b"".join(b for b in blocks if b.strip(b"\0"))
    )


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        for k, v in SMALL.items():
            self.addCleanup(setattr, image, k, getattr(image, k))
            setattr(image, k, v)

    def back(self, data, name="a.wbfs"):
        src, dst = os.path.join(self.top, name), os.path.join(self.top, "out.iso")
        with open(src, "wb") as f:
            f.write(data)
        image.unpack(src, dst)
        return read(dst, None)

    def test_the_same_bytes_come_out(self):
        for blocks in (9, 20):
            self.assertEqual(self.back(wbfs(disc(1, blocks, True))), disc(1, blocks, True))
            self.assertEqual(self.back(ciso(disc(1, blocks, True))), disc(1, blocks, True))
        self.assertEqual(self.back(ciso(disc(1))), disc(1))

    def test_what_is_not_as_expected_is_refused(self):
        good = wbfs(disc(1, 9, True))
        two = bytearray(good)
        two[13] = 1
        none = bytearray(good)
        none[12] = 0
        for bad in (
            good[:-0x8000],
            good[: -1000 - 0x7E00],
            bytes(two),
            bytes(none),
            good[:600],
            ciso(disc(1))[:-0x8000],
            ciso(disc(1, 7)),
            ciso(b"\1" * 0x28000),
            good[:-1] + b"?",
        ):
            with self.assertRaises(ValueError):
                self.back(bad)
        with open(os.path.join(self.top, "a.wbf1"), "wb"):
            pass
        with self.assertRaises(ValueError):
            self.back(good)


@unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux")
class RvzTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Menu)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Menu.late, Menu.fails = None, False
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.data, self.tool = self.top + "/userdata", self.top + "/tool"
        self.cube, self.wii, self.exe = (
            self.data + "/roms/gamecube",
            self.data + "/roms/wii",
            self.data + "/system/dolphintool",
        )
        fake = self.put(self.top + "/wine/lib/wine/x86_64-unix/wine64", read(HERE + "/fakedolphintool.py", None))
        os.chmod(fake, stat.S_IRWXU)
        change = [
            ("WAIT = 30", "WAIT = .3"),
            ('"/userdata', '"' + self.data),
            ("/usr/wine/wine-tkg", self.top + "/wine"),
            ("localhost:1234", "127.0.0.1:%d" % self.server.server_port),
            ("LIMIT = 1800", "LIMIT = 2"),
            ("time.sleep(60)", "time.sleep(.1)"),
            ('KEEP_FREE = settings.get("rvz_free") ', "KEEP_FREE = 0 "),
            ('"/var/run', '"' + self.top),
            ("time.sleep(.2)", "time.sleep(.02)"),
            ("time.sleep(20)", "time.sleep(.1)"),
            ("kodi.Line(", 'kodi.Line(int(os.environ.get("KODI", 1)), '),
        ]
        shutil.copytree(TOP + "/forest", self.top + "/forest", ignore=shutil.ignore_patterns("fonts", "__pycache__"))
        change += [("%s = %d" % (k, getattr(image, k)), "%s = %d" % (k, v)) for k, v in SMALL.items() if k == "ONE"]
        for name in ("chd/chd.py", "chd/chd2.py", "rvz/rvz.py", "rvz/image.py"):
            text = read(TOP + "/" + name)
            for a, b in change:
                text = text.replace(a, b)
            if name.endswith("image.py"):
                text = re.sub(r"(?m)^ONE, TWO, CUBE = .*", "ONE, TWO, CUBE = %(ONE)d, %(TWO)d, %(CUBE)d" % SMALL, text)
            self.put(self.tool + "/" + os.path.basename(name), text)
        self.put(self.exe + "/DolphinTool.exe", b"MZ")
        os.makedirs(self.exe + "/prefix")
        for i, n in enumerate((DOOR, ONE, TWO)):
            self.put(self.cube + "/" + n, b"FGCZ" + zlib.compress(disc(20 * i + 1), 0))
        self.put(self.cube + "/" + ODD, disc(90))
        self.put(self.cube + "/" + EMPTY, ciso(disc(100)))
        self.put(self.cube + "/Tales.m3u", "%s\n%s\n" % (ONE, TWO))
        self.put(self.wii + "/" + ZELDA, wbfs(disc(5, 20, True)))
        self.put(self.wii + "/Channel.wad", b"wad")
        self.lists(self.cube, [DOOR, ODD, ONE, TWO, EMPTY, "Tales.m3u"])
        self.lists(self.wii, [ZELDA, "Channel.wad"])
        self.conf = self.put(
            self.data + "/system/batocera.conf",
            'x.password=secret\nwii["%s"].internal_resolution=1\ngamecube["%s"].ratio=4/3\ngamecube["%s"].core=y\n'
            % (ZELDA, DOOR, ODD),
        )
        self.best = self.put(
            self.data + "/system/configs/emulationstation/collections/custom-Best.cfg",
            "%s/%s\n./roms/gamecube/%s\n%s/%s\n" % (self.cube, DOOR, ODD, self.wii, ZELDA),
        )
        self.memory = self.put(
            self.data + "/system/collections/state.json",
            json.dumps(
                {
                    "Party Games": {
                        "wrote": [self.cube + "/" + ODD, self.wii + "/" + ZELDA],
                        "out": [self.cube + "/" + DOOR],
                    },
                    "before": {"Guitar": {"text": "./roms/gamecube/%s\n" % DOOR, "shown": True}},
                },
                indent=1,
            )
            + "\n",
        )

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return path

    def lists(self, folder, names):
        self.put(
            folder + "/gamelist.xml",
            '<?xml version="1.0"?>\n<gameList>\n'
            + "".join(
                '\t<game id="1">\n\t\t<path>./%s</path>\n\t\t<image>./images/%s.png</image>\n\t\t<playcount>%d</playcount>\n\t\t<hidden>true</hidden>\n\t</game>\n'
                % (n.replace("&", "&amp;").replace("'", "&apos;"), n[:3], 7 + i)
                for i, n in enumerate(names)
            )
            + "</gameList>\n",
        )

    def command(self, system, what, before=""):
        run = "import sys,os,runpy;sys.argv=%r;sys.path.insert(0,%r)\n%s\nrunpy.run_path(%r,run_name='__main__')" % (
            ["rvz.py", system, *what],
            self.tool,
            before,
            self.tool + "/rvz.py",
        )
        return [sys.executable, "-c", run]

    def run_it(self, *what, system="gamecube", before="", code=0):
        done = subprocess.run(self.command(system, what, before), capture_output=True, text=True, timeout=90)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        self.assertNotIn("secret", done.stdout + done.stderr)
        return done.stdout

    def everything(self):
        return {
            os.path.join(d, f)[len(self.data) :]: read(os.path.join(d, f), None)
            for d, _, fs in os.walk(self.data)
            for f in fs
        }

    def whole(self, done, system="gamecube", all_discs=CUBES):
        folder = self.data + "/roms/" + system
        new = lambda n: os.path.splitext(n)[0] + ".rvz"
        want = {new(n) if n in done else n for n in all_discs}
        named = [g.findtext("path")[2:] for g in ET.parse(folder + "/gamelist.xml").getroot()]
        self.assertEqual({n for n in named if not n.endswith((".m3u", ".wad"))}, want)
        self.assertEqual(len(named), len(set(named)))
        if system == "gamecube":
            self.assertEqual(
                read(folder + "/Tales.m3u").split("\n"), [new(n) if n in done else n for n in (ONE, TWO)] + [""]
            )
        for n in named:
            self.assertTrue(os.path.exists(folder + "/" + n), n)
        for text in (
            read(self.best),
            read(self.conf),
            json.dumps(json.loads(read(self.memory)), ensure_ascii=False).replace('\\"', '"'),
        ):
            for n in all_discs & {DOOR, ODD, ZELDA}:
                self.assertIn(new(n) if n in done else n, text)
                self.assertNotIn(n if n in done else new(n), text)

    def originals(self, ends=(".gcz", ".iso", ".ciso", ".wbfs")):
        return sorted(f for d, _, fs in os.walk(self.data) for f in fs if f.endswith(ends))

    def unpacked(self, path):
        return zlib.decompress(read(path, None)[4:])

    def left(self):
        self.assertEqual(os.listdir(self.exe + "/tmp"), [])
        self.assertEqual(subprocess.run(["pgrep", "-f", "^sleep 300"], capture_output=True).stdout, b"")

    # ---- scenarios

    def test_there_and_back_and_there(self):
        first = self.everything()
        self.run_it("convert")
        start = self.everything()
        self.left()
        self.assertEqual({k: v for k, v in start.items() if not k.endswith(".rvz.ok")}, first)
        self.run_it("switch")
        self.whole(CUBES)
        self.run_it("switch")
        self.whole(CUBES)
        self.assertEqual(len(self.originals()), 6)
        self.run_it("undo")
        self.assertEqual(self.everything(), start)
        self.whole(set())
        self.assertIn("nothing to do", self.run_it("undo"))
        self.run_it("switch")
        self.run_it("delete")
        self.whole(CUBES)
        self.assertEqual(self.originals(), [ZELDA])
        self.left()
        self.assertIn("nothing to do", self.run_it("undo"))
        self.assertEqual(self.unpacked(self.cube + "/Cube.rvz"), disc(100))
        self.assertEqual(self.unpacked(self.cube + "/" + ODD[:-4] + ".rvz"), disc(90))

    def test_wii(self):
        self.run_it("convert", system="wii")
        self.assertEqual(self.unpacked(self.wii + "/" + ZELDA[:-5] + ".rvz.ok"), disc(5, 20, True))
        self.run_it("switch", system="wii")
        self.whole({ZELDA}, "wii", {ZELDA})
        self.whole(set())
        self.run_it("delete", system="wii")
        self.assertNotIn(ZELDA, self.originals())
        self.assertEqual(len(self.originals()), 5)
        self.assertTrue(os.path.exists(self.wii + "/Channel.wad"))

    def test_only_the_path_changes_in_the_game_list(self):
        old = read(self.cube + "/gamelist.xml")
        self.run_it("convert")
        self.run_it("switch")
        self.assertEqual(read(self.cube + "/gamelist.xml"), re.sub(r"\.(gcz|iso|ciso)</path>", ".rvz</path>", old))

    def test_rounds(self):
        self.run_it("convert", "2")
        self.run_it("switch")
        done = {EMPTY, ODD}
        self.whole(done)
        self.run_it("delete")
        self.run_it("convert", ONE, "nothing.gcz")
        self.run_it("switch")
        self.whole(done | {ONE})
        self.run_it("convert")
        self.run_it("switch")
        self.whole(CUBES)

    def test_all(self):
        self.run_it("convert", DOOR)
        self.run_it("all", "2")
        self.whole({DOOR, EMPTY})
        self.assertEqual(len(self.originals()), 4)
        # done already: not a reason to take all the others
        self.run_it("all", DOOR)
        self.whole({DOOR, EMPTY})
        self.assertEqual(len(self.originals()), 4)
        self.run_it("all", TWO)
        self.whole({DOOR, EMPTY, TWO})
        self.run_it("all", "0")
        self.assertEqual(len(self.originals()), 3)
        self.run_it("all")
        self.whole(CUBES)
        self.assertEqual(self.originals(), [ZELDA])
        self.left()
        self.run_it("all")
        self.whole(CUBES)

    def test_all_stops_when_the_menu_does_not_answer(self):
        Menu.fails = True
        self.assertIn("STOP: the menu", self.run_it("all"))
        self.whole(set())
        self.assertEqual(len(self.originals()), 6)

    def test_power_cut_anywhere(self):
        """after a cut at any rename or removal, the same command again finishes the job"""
        for n in (0, 1, 3, 6, 10, 15, 21, 28):
            cut = (
                "n=[0]\ndef w(f):\n    def g(*a,**k):\n        n[0]+=1\n        if n[0]>%d: os._exit(9)\n        return f(*a,**k)\n    return g\nfor k in ('rename','replace','remove'): setattr(os,k,w(getattr(os,k)))"
                % n
            )
            with self.subTest(n=n):
                self.run_it("all", before=cut, code=9)
                # each disc is there in full, whatever the moment
                for d, seed in ((DOOR, 1), (ONE, 21), (TWO, 41), (ODD, 90), (EMPTY, 100)):
                    if not any(
                        os.path.exists(p + d) for p in (self.cube + "/", self.data + "/rvz-originals/gamecube/")
                    ):
                        self.assertEqual(self.unpacked(self.cube + "/" + os.path.splitext(d)[0] + ".rvz"), disc(seed))
        self.run_it("all")
        self.whole(CUBES)
        self.assertEqual(self.originals(), [ZELDA])
        self.left()

    def test_undo_after_a_cut_switch(self):
        self.run_it("convert")
        start = self.everything()
        for n in (0, 2, 5, 9):
            self.run_it(
                "switch",
                before="n=[0];_r=os.rename\ndef f(a,b):\n    n[0]+=1\n    if n[0]>%d: os._exit(9)\n    _r(a,b)\nos.rename=f"
                % n,
                code=9,
            )
            self.run_it("undo")
            self.assertEqual(self.everything(), start, n)

    def test_small_blocks_that_mix_up_the_filler(self):
        self.put(self.exe + "/mixup", b"")
        self.assertNotIn("FAIL", self.run_it("convert"))
        self.assertIn("5 of 5 converted", self.run_it("status"))
        self.left()

    def test_a_disc_that_comes_out_wrong(self):
        def broken(trouble, word):
            self.put(self.exe + "/" + trouble, b"")
            said = self.run_it("convert")
            self.assertIn(word, said)
            self.assertIn("three discs in a row", said)
            self.assertEqual(self.originals((".rvz", ".ok")), [])
            self.left()
            os.remove(self.exe + "/" + trouble)

        broken("problem", "Errors were found.")
        broken("lie", "the bytes differ")
        os.remove(self.tool + "/gamecube/failed.json")
        broken("lie", "the bytes differ")
        # the three that failed come last
        said = self.run_it("convert", "2")
        self.assertIn(ONE, said)
        self.assertNotIn(EMPTY, said)
        self.run_it("convert")
        self.assertIn("5 of 5 converted", self.run_it("status"))

    def test_a_program_that_hangs(self):
        self.put(self.exe + "/hang", b"")
        self.assertIn("did not end in 2 s", self.run_it("convert", DOOR))
        self.left()
        p = subprocess.Popen(self.command("gamecube", ["convert", DOOR]), stdout=subprocess.PIPE)
        time.sleep(1)
        p.terminate()
        p.communicate(timeout=20)
        self.left()

    def test_a_damaged_rvz_keeps_the_original(self):
        self.run_it("convert")
        self.run_it("switch")
        path = self.cube + "/" + DOOR[:-4] + ".rvz"
        with open(path, "r+b") as f:
            f.seek(-1, 2)
            f.write(b"?")
        self.assertIn("KEPT " + DOOR, self.run_it("delete"))
        self.assertEqual(self.originals(), sorted([DOOR, ZELDA]))

    def test_a_name_that_is_still_in_use_keeps_the_original(self):
        """the menu can write an old entry back when a game starts just after the switch"""
        self.run_it("convert")
        self.run_it("switch")
        path = self.cube + "/gamelist.xml"
        good = read(path)
        for file, text in (
            (path, good.replace(DOOR[:-4] + ".rvz", DOOR)),
            (self.best, "./roms/gamecube/%s\n" % DOOR),
            (self.conf, 'gamecube["%s"].ratio=4/3\n' % DOOR),
        ):
            keep = read(file)
            self.put(file, text)
            self.assertIn("KEPT " + DOOR, self.run_it("delete"))
            self.assertIn(DOOR, self.originals())
            self.put(file, keep)
        self.run_it("delete")
        self.assertEqual(self.originals(), [ZELDA])

    def test_a_box_that_started_in_kodi(self):
        """the menu does not answer then: go on when Kodi says that nothing plays, wait when something does or nobody
        answers"""
        said = [b'{"id":1,"result":[]}']
        kodi = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(kodi.close)

        def answer():
            while True:
                try:
                    c, _ = kodi.accept()
                except OSError:
                    return
                with c:
                    c.recv(999)
                    c.sendall(said[0])

        threading.Thread(target=answer, daemon=True).start()
        ask = (
            "import sys; sys.argv = ['x', 'gamecube', 'status']; sys.path.insert(0, %r); import chd2; print(chd2.idle())"
            % self.tool
        )
        text = read(self.tool + "/chd2.py")
        self.put(
            self.tool + "/chd2.py",
            text.replace("127.0.0.1:%d/runningGame" % self.server.server_port, "127.0.0.1:1/runningGame"),
        )
        idle = lambda port: subprocess.run(
            [sys.executable, "-c", ask], capture_output=True, text=True, env={**os.environ, "KODI": str(port)}
        ).stdout.strip()
        port = kodi.getsockname()[1]
        self.assertEqual(idle(port), "True")
        said[0] = b'{"id":1,"result":[{"playerid":1}]}'
        self.assertEqual(idle(port), "False")
        self.assertEqual(idle(1), "False")

    def test_a_game_list_that_is_cut_is_not_touched(self):
        self.run_it("convert")
        path = self.cube + "/gamelist.xml"
        whole = read(path)
        self.put(path, whole[: len(whole) // 2])
        self.assertIn("half there", self.run_it("switch", code=1))
        self.assertEqual(read(path), whole[: len(whole) // 2])
        self.assertEqual(len(self.originals()), 6)
        self.put(path, whole)
        self.run_it("switch")
        self.whole(CUBES)

    def test_a_games_own_buttons_go_along(self):
        keys, pad = self.put(self.cube + "/" + DOOR + ".keys", "k"), self.put(self.wii + "/" + ZELDA + ".cfg", "p")
        start = self.everything()
        self.run_it("convert")
        self.run_it("switch")
        self.assertEqual(read(self.cube + "/" + DOOR[:-4] + ".rvz.keys"), "k")
        self.assertFalse(os.path.exists(keys))
        self.run_it("convert", system="wii")
        self.run_it("switch", system="wii")
        self.assertEqual(read(self.wii + "/" + ZELDA[:-5] + ".rvz.cfg"), "p")
        self.assertFalse(os.path.exists(pad))
        self.run_it("undo", system="wii")
        self.run_it("undo")
        self.assertEqual({k: v for k, v in self.everything().items() if k in start}, start)

    def test_switch_says_when_the_menu_did_not_reload(self):
        self.run_it("convert")
        Menu.fails = True
        self.run_it("switch", code=1)

    def test_a_changed_original_is_kept(self):
        self.run_it("convert")
        self.run_it("switch")
        self.put(self.data + "/rvz-originals/gamecube/" + DOOR, b"patched")
        self.assertIn("KEPT " + DOOR, self.run_it("delete"))
        self.assertIn(DOOR, self.originals())

    def test_a_new_file_in_the_place_of_an_original(self):
        self.run_it("convert")
        self.run_it("switch")
        self.put(self.cube + "/" + ONE, b"new")
        self.assertIn("LEFT ALONE " + ONE, self.run_it("undo"))
        self.assertIn("KEPT " + ONE, self.run_it("delete"))
        self.assertEqual(read(self.cube + "/" + ONE), "new")

    def test_an_original_that_changes_meanwhile(self):
        change = (
            "import hashlib,chd2;_s=chd2.sha\ndef f(p,e=None):\n    open(%r,'ab').write(b'x'); return _s(p,e)\nchd2.sha=f"
            % (self.cube + "/" + DOOR)
        )
        self.assertIn("changed meanwhile", self.run_it("convert", DOOR, before=change))
        self.assertEqual(self.originals((".ok",)), [])

    def test_converted_once_and_gone(self):
        """what was made of a disc is gone: it is done again, and not passed over for ever"""
        ok = self.cube + "/" + DOOR[:-4] + ".rvz.ok"
        self.run_it("convert", DOOR)
        self.assertNotIn("AGAIN", self.run_it("convert", DOOR))
        os.remove(ok)
        self.assertIn("AGAIN " + DOOR, self.run_it("convert", DOOR))
        self.assertTrue(os.path.exists(ok))
        os.remove(ok)
        self.assertIn("AGAIN " + DOOR, self.run_it("all", DOOR))
        self.assertTrue(os.path.exists(ok[:-3]) and not os.path.exists(self.cube + "/" + DOOR))

    def test_two_discs_of_one_name(self):
        self.put(self.cube + "/" + DOOR[:-4] + ".iso", disc(120))
        self.put(self.cube + "/Cube.rvz", b"mine")
        said = self.run_it("all")
        self.assertEqual(said.count("another disc has the same name"), 2)
        self.assertIn("already there", said)
        self.assertEqual(self.originals(), sorted([DOOR, DOOR[:-4] + ".iso", EMPTY, ZELDA]))
        self.assertEqual(read(self.cube + "/Cube.rvz"), "mine")

    def test_the_list_of_discs_to_keep(self):
        """names of the first list, another way to write them, and one that only looks like them"""
        stay = {
            "Super Smash Bros. Melee (USA) (Rev 2).iso",
            "20XX.iso",
            "sub/SLIPPI.iso",
            "melee slippi v3.iso",
            "Kart [patched].gcz",
            "super smash bros. brawl.iso",
        }
        other = "Godzilla - Destroy All Monsters Melee.iso"
        for i, n in enumerate(sorted(stay) + [other]):
            self.put(
                self.cube + "/" + n, (b"FGCZ" + zlib.compress(disc(130 + i))) if n.endswith("gcz") else disc(130 + i)
            )
        self.lists(self.cube, [*CUBES, *stay, other, "Tales.m3u"])
        old = {n: read(self.cube + "/" + n, None) for n in stay}
        for n in stay:
            self.assertIn(n + " kept on purpose", self.run_it("status"))
        self.run_it("convert", "20XX.iso")
        self.assertEqual(self.originals((".ok",)), [])
        said = self.run_it("all")
        self.assertIn("20XX.iso kept on purpose", said)
        self.whole(CUBES | {other}, all_discs=CUBES | {other} | stay)
        self.assertEqual({n: read(self.cube + "/" + n, None) for n in stay}, old)
        self.assertEqual(self.originals(), sorted([ZELDA, *map(os.path.basename, stay)]))

    def test_put_on_the_list_late(self):
        self.run_it("convert")
        start = self.everything()
        self.run_it("switch")
        path = self.tool + "/keep.txt"
        first = read(path)
        # a name with [ ], without its ending
        self.put(path, "\ufeff# mine\r\n\r\n" + ODD[:-4].upper() + "\r\n" + first)
        for step in ("delete", "all"):
            self.assertIn(ODD + " kept on purpose", self.run_it(step))
            self.assertEqual(self.originals(), sorted([ODD, ZELDA]))
            self.whole(CUBES)
        self.run_it("undo")
        self.whole(CUBES - {ODD})
        self.assertEqual(read(self.cube + "/" + ODD, None), start["/roms/gamecube/" + ODD])
        for step in ("switch", "all", "delete"):
            self.assertIn(ODD + " kept on purpose", self.run_it(step)) if step != "delete" else self.run_it(step)
            self.whole(CUBES - {ODD})
            self.assertIn(ODD, self.originals())
        self.put(path, "# nothing\n")
        self.run_it("all")
        self.whole(CUBES)
        self.assertEqual(self.originals(), [ZELDA])

    def test_ways_to_write_a_name_on_the_list(self):
        self.run_it("status")
        path = self.tool + "/keep.txt"
        mine = "Go! [v1] Pok  é.iso"
        self.put(self.cube + "/" + mine, disc(140))
        for rule, disc_, system in (
            (ZELDA[:-6], ZELDA, "wii"),
            (ZELDA[:-5] + ".rvz", ZELDA, "wii"),
            (self.wii + "/" + ZELDA, ZELDA, "wii"),
            ("./" + ONE, ONE, "gamecube"),
            ("go! [v1] pok*", mine, "gamecube"),
            ("GO! [V1] POK  É", mine, "gamecube"),
        ):
            self.put(path, rule + "\n")
            said = self.run_it("status", system=system)
            self.assertIn(disc_ + " kept on purpose", said, rule)
            self.assertNotIn("disc for:", said)
        self.put(path, "Gone.iso\n")
        for step, code in (("status", 0), ("convert", 0), ("switch", 0), ("delete", 1), ("all", 1)):
            self.assertIn("no disc for: Gone.iso", self.run_it(step, code=code))
            self.assertEqual(len(self.originals()), 7)
        # not made anew once there is work to lose
        os.remove(path)
        self.run_it("all", code=1, before="import time;time.sleep=lambda s:None")
        self.assertFalse(os.path.exists(path))

    def test_a_list_that_cannot_be_read_stops_everything(self):
        self.run_it("convert", DOOR)
        self.run_it("switch")
        start = self.originals()
        for data in (b"", "Paper Mario*\n".encode("utf-16"), "Pok\u00e9mon*\n".encode("cp1252")):
            for step in ("convert", "switch", "delete", "all"):
                self.put(self.tool + "/keep.txt", data)
                self.run_it(step, code=1, before="import time;time.sleep=lambda s:None")
                self.assertEqual(self.originals(), start)
                self.assertEqual(read(self.tool + "/keep.txt", None), data)

    def test_put_on_the_list_while_delete_reads_the_disc(self):
        self.run_it("convert")
        self.run_it("switch")
        late = (
            "import chd2;_s=chd2.sha\ndef f(p,e=None):\n    open(%r,'a').write('Paper Mario*\\n'); return _s(p,e)\nchd2.sha=f"
            % (self.tool + "/keep.txt")
        )
        self.run_it("delete", before=late)
        self.assertEqual(self.originals(), sorted([DOOR, ZELDA]))
        self.whole(CUBES)
        self.run_it("undo")
        self.whole({ODD, ONE, TWO, EMPTY})

    def test_a_plain_image_put_back_by_hand_stays(self):
        self.run_it("all", ODD)
        new = self.cube + "/" + ODD[:-4] + ".rvz"
        self.put(self.cube + "/" + ODD, self.unpacked(new))
        os.remove(new)
        self.put(self.cube + "/gamelist.xml", read(self.cube + "/gamelist.xml").replace("Pokémon.rvz", "Pokémon.iso"))
        self.run_it("all", DOOR)
        self.assertIn("Pokémon.iso</path>", read(self.cube + "/gamelist.xml"))

    def test_a_damaged_ciso_does_not_end_the_run(self):
        self.put(self.cube + "/Aaa.ciso", b"CISO\0")
        self.assertIn("FAIL Aaa.ciso", self.run_it("convert"))
        self.assertIn("5 of 6 converted", self.run_it("status"))

    def test_links(self):
        os.symlink("/nowhere", self.cube + "/AAA.iso")
        os.symlink(self.cube + "/" + DOOR, self.cube + "/20XX.gcz")
        said = self.run_it("all")
        self.assertIn("a link points to it", said)
        self.assertIn("FAIL AAA.iso", said)
        self.assertTrue(os.path.exists(self.cube + "/20XX.gcz"))
        self.assertEqual(self.originals(), sorted(["20XX.gcz", "AAA.iso", DOOR, ZELDA]))

    def test_too_little_space(self):
        self.put(self.tool + "/rvz.py", read(self.tool + "/rvz.py").replace("KEEP_FREE = 0 ", "KEEP_FREE = 9e9 "))
        self.assertIn("STOP: less than", self.run_it("all"))
        self.whole(set())
        self.assertEqual(len(self.originals()), 6)

    def test_a_link_and_one_at_a_time(self):
        import fcntl

        os.symlink(self.cube + "/" + DOOR, self.cube + "/Link.gcz")
        self.assertIn("it is a link", self.run_it("convert", "Link.gcz"))
        with open(self.tool + "/lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.run_it("switch", system="wii", code=1)
        for wrong in (("delete", "5"), ("switch", DOOR), ("both",)):
            self.run_it(*wrong, code=1)


if __name__ == "__main__":
    unittest.main()
