"""The converter on a stand-in box: a small folder of games, a stand-in chdman and a stand-in games menu.
After every scenario each entry of the game list, the playlists and the collection must name a file that exists."""

import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
CHD = os.path.join(os.path.dirname(HERE), "chd")
TONY, RALLY, ONE, TWO = (
    "Tony's & Pal [v1] (USA)",
    "Pokémon Rally (Europe)",
    "Final Quest/Final Quest (Disc 1)",
    "Final Quest/Final Quest (Disc 2)",
)
DISCS = {TONY, RALLY, ONE, TWO}


def read(path, how="utf-8"):
    with open(path, "rb") as f:
        data = f.read()
    return data.decode(how) if how else data


def write(path, data):
    with open(path, "w") as f:
        json.dump(data, f)


class Menu(http.server.BaseHTTPRequestHandler):
    # late: called once, just after a reload was answered, as the real menu saves its lists
    late, fails = None, False

    def log_message(self, *_):
        pass

    def do_GET(self):
        game = "running" in self.path
        self.send_response(500 if Menu.fails and not game else 200)
        self.end_headers()
        if game:
            self.wfile.write(b'{"msg":"NO GAME RUNNING"}')
        elif Menu.late:
            late, Menu.late = Menu.late, None
            threading.Thread(target=late, daemon=True).start()


@unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux")
class ChdTests(unittest.TestCase):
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
        self.psx, self.psp = self.data + "/roms/psx", self.data + "/roms/psp"
        ignore = shutil.ignore_patterns("fonts", "__pycache__")
        shutil.copytree(os.path.dirname(HERE) + "/forest", self.top + "/forest", ignore=ignore)
        chdman = self.put(self.top + "/chdman", read(HERE + "/fakechdman.py", None))
        os.chmod(chdman, stat.S_IRWXU)
        for name in ("chd.py", "chd2.py"):
            text = read(CHD + "/" + name)
            for a, b in (
                ("WAIT = 30", "WAIT = .3"),
                ("KEEP_FREE = 5 ", "KEEP_FREE = 0 "),
                ('"/var/run', '"' + self.top),
                ('"/userdata', '"' + self.data),
                ("/usr/bin/mame/chdman", chdman),
                ("time.sleep(5)", "time.sleep(.02)"),
                ("localhost:1234", "127.0.0.1:%d" % self.server.server_port),
                ('"-n", "19", ', '"-n", "1", '),
            ):
                text = text.replace(a, b)
            self.put(self.tool + "/" + name, text)
        self.cue(TONY, [(TONY + ".bin", "MODE2/2352")], 1)
        self.put(self.psx + "/" + TONY + ".bin.ecm", b"ecm")
        self.cue(RALLY, [(RALLY + " (Track %d).bin" % i, "MODE2/2352" if i == 1 else "AUDIO") for i in (1, 2, 3)], 20)
        self.cue(ONE, [("Final Quest (Disc 1).bin", "MODE2/2352")], 40)
        self.cue(TWO, [("Final Quest (Disc 2).bin", "MODE2/2352")], 80)
        self.put(self.psx + "/Final Quest.m3u", "%s.cue\n%s.cue\n" % (ONE, TWO))
        self.games([TONY + ".cue", RALLY + ".cue", ONE + ".cue", TWO + ".cue", "Final Quest.m3u"])
        self.conf = self.put(
            self.data + "/system/batocera.conf",
            'psx.core=x\npsx["%s.cue"].ratio=4/3\npsx["Final Quest.m3u"].core=y\n' % TONY,
        )
        for n in ("Àlpha & Co (USA)", "Beta [b]"):
            self.put(self.psp + "/%s.iso" % n, n.encode() * 999)
        self.put(
            self.psp + "/gamelist.xml",
            "<gameList>\n\t<game>\n\t\t<path>./Àlpha &amp; Co (USA).iso</path>\n\t\t<playcount>3</playcount>\n\t</game>\n</gameList>\n",
        )

    # ---- the stand-in box

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return path

    def cue(self, name, parts, seed):
        text = ""
        for i, (file, kind) in enumerate(parts, 1):
            self.put(os.path.join(os.path.dirname(self.psx + "/" + name), file), bytes([seed + i]) * (2352 * (5 + i)))
            text += 'FILE "%s" BINARY\n  TRACK %02d %s\n    INDEX 01 00:00:00\n' % (file, i, kind)
        self.put(self.psx + "/" + name + ".cue", text)

    def games(self, names):
        entry = (
            "\t<game>\n\t\t<path>./%s</path>\n\t\t<playcount>%d</playcount>\n\t\t<favorite>true</favorite>\n\t</game>\n"
        )
        self.put(
            self.psx + "/gamelist.xml",
            '<?xml version="1.0"?>\n<gameList>\n'
            + "".join(entry % (n.replace("&", "&amp;"), 7 + i) for i, n in enumerate(names))
            + "</gameList>\n",
        )
        self.best = self.put(
            self.data + "/system/configs/emulationstation/collections/custom-Best.cfg",
            "".join(self.psx + "/" + n + "\n" for n in names),
        )

    def run_it(self, what, system="psx", before="", code=0):
        """before: python that runs in the program first, to cut it at a given step"""
        run = "import sys,os,runpy;sys.argv=%r;sys.path.insert(0,%r)\n%s\nrunpy.run_path(%r,run_name='__main__')" % (
            ["chd2.py", system, what],
            self.tool,
            before,
            self.tool + "/chd2.py",
        )
        done = subprocess.run([sys.executable, "-c", run], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout

    def state(self):
        return json.loads(read(self.tool + "/psx/chd-state.json"))

    def everything(self):
        return {
            os.path.join(d, f)[len(self.data) :]: read(os.path.join(d, f), None)
            for d, _, fs in os.walk(self.data)
            for f in fs
        }

    def plays(self):
        return {g.findtext("path")[2:]: g.findtext("playcount") for g in ET.parse(self.psx + "/gamelist.xml").getroot()}

    def whole(self, chds):
        """these discs are .chd, all others are .cue, wherever they are named, and nothing named is missing"""
        names = list(self.plays())
        self.assertEqual({n[:-4] for n in names if n.endswith(".chd")}, set(chds))
        self.assertEqual(len(names), len(set(names)))
        for f in os.listdir(self.psx):
            if f.endswith(".m3u"):
                names += read(self.psx + "/" + f).replace("\\", "/").splitlines()
        names += [line[len(self.psx) + 1 :] for line in read(self.best).splitlines()]
        for n in names:
            self.assertTrue(os.path.exists(self.psx + "/" + n), n)
        for d in DISCS:
            self.assertIn(d + (".chd" if d in chds else ".cue"), names)
        self.assertIn('psx["%s.%s"].ratio=4/3' % (TONY, "chd" if TONY in chds else "cue"), read(self.conf))

    def originals(self):
        return sorted(f for d, _, fs in os.walk(self.data) for f in fs if re.search(r"\.(cue|bin|iso)$", f))

    # ---- scenarios

    def test_there_and_back_and_there(self):
        self.run_it("convert")
        start = self.everything()
        self.run_it("switch")
        self.whole(DISCS)
        self.run_it("switch")
        self.whole(DISCS)
        self.run_it("undo")
        self.assertEqual(self.everything(), start)
        self.assertIn("nothing to do", self.run_it("undo"))
        self.run_it("switch")
        self.run_it("delete")
        self.whole(DISCS)
        self.assertEqual(self.originals(), sorted(["Àlpha & Co (USA).iso", "Beta [b].iso"]))
        self.assertIn("nothing to do", self.run_it("undo"))
        self.whole(DISCS)

    def test_psp(self):
        self.run_it("convert", "psp")
        start = self.everything()
        self.run_it("switch", "psp")
        self.assertIn("./Àlpha &amp; Co (USA).chd<", read(self.psp + "/gamelist.xml"))
        self.run_it("undo", "psp")
        self.assertEqual(self.everything(), start)
        self.run_it("switch", "psp")
        self.run_it("delete", "psp")
        self.assertEqual([f for f in self.originals() if f.endswith(".iso")], [])

    def test_power_cut_in_switch(self):
        """after any number of renames `switch` finishes the job and `undo` takes it back"""
        self.run_it("convert")
        start = self.everything()
        for word in ("switch", "undo"):
            for n in (0, 2, 5, 9):
                cut = (
                    "n=[0];_r=os.rename\ndef f(a,b):\n    n[0]+=1\n    if n[0]>%d: os._exit(9)\n    _r(a,b)\nos.rename=f"
                    % n
                )
                self.run_it("switch", before=cut, code=9)
                self.run_it(word)
                if word == "switch":
                    self.whole(DISCS)
                    self.run_it("undo")
                self.assertEqual(self.everything(), start, (word, n))

    def test_power_cut_in_delete(self):
        self.run_it("convert")
        self.run_it("switch")
        self.run_it(
            "delete",
            before="n=[0];_r=os.remove\ndef f(a):\n    n[0]+=1\n    if n[0]>3: os._exit(9)\n    _r(a)\nos.remove=f",
            code=9,
        )
        self.assertIn("LEFT ALONE " + ONE, self.run_it("undo"))
        self.whole({ONE})
        self.run_it("switch")
        self.whole(DISCS)
        self.run_it("delete")
        self.whole(DISCS)
        self.assertEqual(len(self.originals()), 2)

    def test_a_bin_that_another_cue_uses_stays(self):
        self.cue("Zed", [("Zed.bin", "MODE2/2352")], 99)
        shutil.copy(self.psx + "/Zed.cue", self.psx + "/Zed (alt).cue")
        self.run_it("convert")
        s = self.state()
        del s["Zed (alt).cue"]
        write(self.tool + "/psx/chd-state.json", s)
        os.remove(self.psx + "/Zed (alt).chd.ok")
        self.run_it("switch")
        self.run_it("delete")
        self.assertTrue(os.path.exists(self.psx + "/Zed (alt).cue"))
        self.assertTrue(os.path.exists(self.psx + "/Zed.bin"))
        self.assertFalse(os.path.exists(self.psx + "/Zed.cue"))

    def test_a_name_that_ends_another_name(self):
        self.cue("Racer", [("Racer.bin", "MODE2/2352")], 70)
        self.cue("Super Racer", [("Super Racer.bin", "MODE2/2352")], 80)
        self.put(self.psx + "/Super.m3u", "Super Racer.cue\n")
        self.games([n + ".cue" for n in (*DISCS, "Racer", "Super Racer")])
        self.run_it("convert")
        s = self.state()
        del s["Super Racer.cue"]
        write(self.tool + "/psx/chd-state.json", s)
        self.run_it("switch")
        self.whole(DISCS | {"Racer"})
        self.assertEqual(read(self.psx + "/Super.m3u"), "Super Racer.cue\n")

    def test_odd_playlists(self):
        self.put(self.psx + "/Final Quest.m3u", ONE.replace("/", "\\") + ".cue\n" + TWO + ".CUE\n")
        self.put(self.psx + "/sub/Other.m3u", "../%s.cue\n" % ONE)
        self.run_it("convert")
        self.run_it("switch")
        self.run_it("delete")
        self.whole(DISCS)
        self.assertEqual(read(self.psx + "/sub/Other.m3u"), "../%s.chd\n" % ONE)

    def test_the_menu_saves_its_list_late(self):
        def late():
            time.sleep(0.1)
            path = self.psx + "/gamelist.xml"
            text = read(path)
            self.put(path, text.replace("<playcount>7<", "<playcount>8<"))

        self.run_it("convert")
        Menu.late = late
        self.run_it("switch")
        self.whole(DISCS)
        self.assertEqual(self.plays()[TONY + ".chd"], "8")

    def test_the_menu_does_not_answer(self):
        self.run_it("convert")
        start = self.everything()
        Menu.fails = True
        self.assertIn("did not answer", self.run_it("switch", code=1))
        self.assertEqual(self.everything(), start)

    def test_a_changed_original_is_kept(self):
        self.run_it("convert")
        self.run_it("switch")
        self.put(self.data + "/chd-originals/psx/" + TONY + ".bin", b"patched")
        self.assertIn("KEPT " + TONY, self.run_it("delete"))
        self.assertEqual(len(self.originals()), 4)

    def test_a_damaged_chd_keeps_the_originals(self):
        self.run_it("convert")
        self.run_it("switch")
        path = self.psx + "/" + TONY + ".chd"
        with open(path, "r+b") as f:
            f.seek(-1, 2)
            f.write(b"?")
        self.assertIn("KEPT " + TONY, self.run_it("delete"))
        self.assertEqual(len(self.originals()), 4)

    def test_what_must_not_end_a_run(self):
        """a .cue that makes no sense, a name that is not UTF-8 in what chdman says, a log that cannot be written: the
        other discs still get done"""
        self.put(self.psx + "/Aaa.cue", 'FILE "Aaa.bin" BINARY\n    INDEX 01 00:00:00\n')
        self.put(self.psx + "/Aaa.bin", b"1" * 2352)
        tool = self.top + "/chdman"
        self.put(tool, read(tool).replace("a=sys.argv;", "a=sys.argv; os.write(1, b'Input file: Pok\\xe9mon\\n');", 1))
        os.makedirs(self.tool + "/psx")
        os.symlink("/dev/full", self.tool + "/psx/chd.log")
        said = self.run_it("convert")
        self.assertIn("FAIL Aaa.cue", said)
        self.assertIn("4 of 5 converted", said)
        self.run_it("switch")
        self.whole(DISCS)

    def test_a_full_disk(self):
        """it stops while there is room for what a game saves"""
        disk = "import shutil;n=[0]\ndef f(p):\n    n[0]+='roms' in p; return type('d',(),{'free':5e9+(10**6 if n[0]<3 or %r in p else 9999)})\nshutil.disk_usage=f"
        none = disk % "nowhere"
        disk %= "/tool"
        self.put(self.tool + "/chd2.py", read(self.tool + "/chd2.py").replace("KEEP_FREE = 0 ", "KEEP_FREE = 5 "))
        said = self.run_it("convert", before=disk)
        self.assertIn("STOP: less than 5 GB", said)
        self.assertIn("2 of 4 converted", said)
        self.assertNotIn("FAIL", said)
        # the games are on another disk, and the one it unpacks on is full
        self.assertIn("2 of 4 converted", self.run_it("convert", before=none.replace("n[0]<3", "'roms' in p")))

    # ---- PS2, with chd.py

    def ps2(self, what, before=""):
        run = "import sys,os,runpy;sys.argv=%r\n%s\nrunpy.run_path(%r,run_name='__main__')" % (
            ["chd.py", what],
            before,
            self.tool + "/chd.py",
        )
        done = subprocess.run([sys.executable, "-c", run], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def two(self):
        text = read(self.tool + "/chd.py")
        self.put(self.tool + "/chd.py", text.replace("20 << 30", "0"))
        games = self.data + "/roms/ps2"
        for n in ("Tony's & Pal", "Other"):
            self.put("%s/%s.iso" % (games, n), n.encode() * 999)
        self.put(
            games + "/gamelist.xml",
            "<gameList>\n\t<game>\n\t\t<path>./Tony&apos;s &amp; Pal.iso</path>\n\t</game>\n\t<game>\n\t\t<path>./Other.iso</path>\n\t</game>\n</gameList>\n",
        )
        self.ps2("convert")
        return games

    def test_ps2(self):
        """an .iso goes only when its .chd is on the disk, not in memory: the power may go the next moment"""
        games = self.two()
        self.ps2(
            "switch",
            "n=[];os.sync=lambda:n.append(1);_r=os.remove\ndef f(a):\n    if not n: os._exit(9)\n    _r(a)\nos.remove=f",
        )
        self.assertEqual(sorted(os.listdir(games)), ["Other.chd", "Tony's & Pal.chd", "gamelist.xml"])
        self.assertIn("./Tony&apos;s &amp; Pal.chd<", read(games + "/gamelist.xml"))

    def test_ps2_in_the_lists_as_the_menu_writes_them(self):
        """a collection has ./roms/ps2/..., batocera.conf a byte that is no UTF-8, and the menu saves its list late"""
        games = self.two()
        best = self.put(
            os.path.dirname(self.best) + "/custom-Best of PS2.cfg",
            "./roms/ps2/Other.iso\n%s/Tony's & Pal.iso\n" % games,
        )
        conf = b'# Pok\xe9mon\nps2["Other.iso"].ratio=16/9\n'
        self.put(self.conf, conf)
        old = read(games + "/gamelist.xml", None)

        def late():
            time.sleep(0.1)
            self.put(games + "/gamelist.xml", old)

        Menu.late = late
        self.ps2("switch")
        self.assertEqual(read(best), "./roms/ps2/Other.chd\n%s/Tony's & Pal.chd\n" % games)
        self.assertEqual(read(self.conf, None), conf.replace(b".iso", b".chd"))
        self.assertEqual(sorted(os.listdir(games)), ["Other.chd", "Tony's & Pal.chd", "gamelist.xml"])
        text = read(games + "/gamelist.xml")
        self.assertNotIn(".iso", text)
        self.assertEqual(text.count("<game>"), old.count(b"<game>"))
        # the menu writes the old names once more, when all is done: the entries keep what they know
        self.put(games + "/gamelist.xml", old)
        self.ps2("tidy")
        self.assertEqual(read(games + "/gamelist.xml"), text)
        self.put(games + "/gamelist.xml", old[: len(old) // 2])
        self.ps2("tidy")
        self.assertEqual(read(games + "/gamelist.xml", None), old[: len(old) // 2], "half of it is there")

    def test_ps2_what_the_menu_knows_better(self):
        """it writes an old entry back with a game that was played since: the larger numbers stay"""
        games = self.two()
        self.ps2("switch")
        one = "\t<game>\n\t\t<path>./Other.%s</path>\n%s\t</game>\n"
        new = one % (
            "chd",
            "\t\t<name>Other &amp; Co</name>\n\t\t<playcount>9</playcount>\n\t\t<gametime>800</gametime>\n",
        )
        old = one % (
            "iso",
            "\t\t<playcount>10</playcount>\n\t\t<gametime>90</gametime>\n\t\t<lastplayed>20261227T090000</lastplayed>\n",
        )
        folder = "\t<folder>\n\t\t<path>./Other.iso</path>\n\t</folder>\n"
        for text in (
            new + old,
            old + new,
            (new + old).replace("\n", "\r\n"),
            new.replace("<playcount>9</playcount>", "<playcount />") + folder + old.replace("<game>", '<game id="3">'),
        ):
            self.put(games + "/gamelist.xml", "<gameList>\n" + text + "</gameList>\n")
            self.assertIn("1 old entries", self.ps2("tidy"))
            (game,) = ET.parse(games + "/gamelist.xml").getroot().iter("game")
            self.assertEqual(
                {e.tag: e.text for e in game},
                {
                    "path": "./Other.chd",
                    "name": "Other & Co",
                    "playcount": "10",
                    "gametime": "800",
                    "lastplayed": "20261227T090000",
                },
            )

    def test_ps2_lists_from_windows(self):
        self.two()
        best = self.put(
            os.path.dirname(self.best) + "/custom-PS2.cfg", "./roms/ps2/Other.iso\r\n./roms/ps2/Tony's & Pal.iso"
        )
        self.ps2("switch")
        self.assertEqual(read(best, None), b"./roms/ps2/Other.chd\r\n./roms/ps2/Tony's & Pal.chd")

    def test_ps2_a_game_begins_meanwhile(self):
        """after the first reload nothing changes; after the second the originals stay, for the game may be one of them"""
        games = self.two()
        text = read(games + "/gamelist.xml")
        begins = (
            "import urllib.request as r;n=[0];_u=r.urlopen\ndef u(q,**k):\n    a=_u(q,**k); n[0]+='reload' in q\n"
            "    if 'running' in q and n[0]>=%d: raise OSError\n    return a\nr.urlopen=u"
        )
        self.assertIn("nothing changed", self.ps2("switch", begins % 1))
        self.assertEqual(read(games + "/gamelist.xml"), text)
        self.assertTrue(os.path.exists(games + "/Other.chd.ok"))
        self.assertIn("the .iso files are kept", self.ps2("switch", begins % 2))
        self.assertTrue(os.path.exists(games + "/Other.iso"))
        # it was one of these, and the menu wrote it down under its old name
        text = read(games + "/gamelist.xml")
        self.put(
            games + "/gamelist.xml",
            text.replace("</gameList>", "<game><path>./Other.iso</path><playcount>5</playcount></game>\n</gameList>"),
        )
        self.ps2("switch")
        self.assertEqual(sorted(os.listdir(games)), ["Other.chd", "Tony's & Pal.chd", "gamelist.xml"])
        found = [(g.findtext("path"), g.findtext("playcount")) for g in ET.parse(games + "/gamelist.xml").getroot()]
        self.assertEqual(found, [("./Tony's & Pal.chd", None), ("./Other.chd", "5")])

    def test_ps2_when_the_list_is_half_written(self):
        games = self.two()
        half = read(games + "/gamelist.xml", None)[:-20]
        self.put(games + "/gamelist.xml", half)
        self.assertIn("nothing changed", self.ps2("switch"))
        self.assertEqual(read(games + "/gamelist.xml", None), half)
        self.assertTrue(os.path.exists(games + "/Other.iso"))

    def test_converted_once_and_gone(self):
        """what was made of a disc is gone, or it is another disc by now: it is done again, and not passed over for ever"""
        ok, src = self.psp + "/Beta [b].chd.ok", self.psp + "/Beta [b].iso"
        self.run_it("convert", "psp")
        self.assertTrue(os.path.exists(ok))
        os.remove(ok)
        self.assertIn("AGAIN Beta [b].iso", self.run_it("convert", "psp"))
        self.assertTrue(os.path.exists(ok))
        self.put(src, b"a patch" * 1234)
        # the checked one stays until there is another
        self.assertIn("AGAIN Beta [b].iso", self.run_it("convert", "psp", "import chd; chd.quiet=lambda c: (1, 'no')"))
        self.assertTrue(os.path.exists(ok + ".old") and not os.path.exists(ok))
        self.run_it("convert", "psp")
        self.assertTrue(os.path.exists(ok) and not os.path.exists(ok + ".old"))
        # as large as before, and from a day that has not come yet: once is enough
        self.put(src, b"a match" * 1234)
        os.utime(src, (time.time() + 99999,) * 2)
        self.assertIn("AGAIN Beta [b].iso", self.run_it("convert", "psp"))
        self.assertNotIn("AGAIN", self.run_it("convert", "psp"))
        # one that broke off is converted without a complaint
        whole = read(src, None)
        os.truncate(src, 99)
        self.assertIn("KEPT Beta [b].chd.ok.old", self.run_it("convert", "psp"))
        self.assertIn("kept, made of an original that was replaced", self.run_it("status", "psp"))
        os.remove(ok + ".old")
        self.put(src, whole)
        self.run_it("convert", "psp")
        self.run_it("switch", "psp")
        self.assertTrue(os.path.exists(self.psp + "/Beta [b].chd"))
        self.assertNotIn("AGAIN", self.run_it("convert", "psp"))
        self.run_it("delete", "psp")
        # a new file with the name of one that was done long ago
        os.remove(self.psp + "/Beta [b].chd")
        self.put(src, b"the same name" * 999)
        self.assertIn("AGAIN Beta [b].iso", self.run_it("convert", "psp"))
        self.assertTrue(os.path.exists(ok))

    def test_a_disc_that_comes_back_in_other_parts(self):
        for step in "convert", "switch", "delete":
            self.run_it(step)
        os.remove(self.psx + "/" + TONY + ".chd")
        self.cue(TONY, [(TONY + " (Track 1).bin", "MODE2/2352")], 7)
        self.assertIn("AGAIN " + TONY, self.run_it("convert"))
        self.assertTrue(os.path.exists(self.psx + "/" + TONY + ".chd.ok"))

    def test_a_ps2_iso_that_was_replaced_is_kept(self):
        """after convert, and in the moment before it would go"""
        games = self.two()
        old = os.stat(games + "/Other.iso")
        self.put(games + "/Other.iso", b"PATCH" * 999)
        os.utime(games + "/Other.iso", ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertIn("KEPT Other.iso", self.ps2("switch"))
        self.assertTrue(os.path.exists(games + "/Other.iso"))
        self.assertIn("./Other.iso<", read(games + "/gamelist.xml"))
        self.assertFalse(os.path.exists(games + "/Tony's & Pal.iso"))
        self.put(games + "/Other.iso", b"Other" * 999)
        self.ps2(
            "switch", "_s=os.sync\ndef f():\n    open(%r,'a').write('x'); _s()\nos.sync=f" % (games + "/Other.iso")
        )
        self.assertTrue(os.path.exists(games + "/Other.iso"))

    def test_both_systems_at_once(self):
        """psx and psp change the same collections and batocera.conf: one after the other"""
        self.put(self.conf, read(self.conf) + 'psp["Beta [b].iso"].ratio=16/9\n')
        self.put(self.best, read(self.best) + self.psp + "/Beta [b].iso\n")
        self.run_it("convert")
        self.run_it("convert", "psp")
        # so that both are at it in the same moment
        slow = "import time,chd;_o=os.replace\ndef f(a,b): time.sleep(.05); _o(a,b)\nos.replace=f"
        said = []
        both = [
            threading.Thread(target=lambda s=s: said.append(self.run_it("switch", s, slow))) for s in ("psx", "psp")
        ]
        [x.start() for x in both]
        [x.join() for x in both]
        self.assertEqual(len(said), 2)
        self.assertIn("waiting: another program", said[0] + said[1])
        for text in (read(self.conf), read(self.best)):
            self.assertNotRegex(text, r"\.(cue|iso)\b")

    def test_a_damaged_ps2_chd(self):
        games = self.two()
        with open(games + "/Other.chd.ok", "r+b") as f:
            f.seek(-1, 2)
            f.write(b"?")
        self.assertIn("KEPT Other.iso its .chd is damaged", self.ps2("switch"))
        self.assertTrue(os.path.exists(games + "/Other.iso"))
        self.assertFalse(os.path.exists(games + "/Tony's & Pal.iso"))

    def test_ps2_waits_for_a_game_without_the_lock(self):
        """or nothing else could change the lists for as long as somebody plays"""
        self.two()
        path = self.top + "/forest-lists.lock"
        look = (
            "import urllib.request as r,time,fcntl;n=[0];_u=r.urlopen;_s=time.sleep\ndef u(q,**k):\n    if sys._getframe(2).f_code.co_name=='switch' and not n[0]: raise OSError\n    return _u(q,**k)\nr.urlopen=u\n"
            "def s(t):\n    if t==60: f=open(%r,'w'); fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB); f.close(); print('NOBODY HAS IT'); n[0]=1\n    _s(min(t,.02))\ntime.sleep=s"
            % path
        )
        said = self.ps2("switch", look)
        self.assertIn("NOBODY HAS IT", said)
        self.assertIn("switch: 2 games", said)
        self.assertTrue(os.path.exists(path))

    def test_one_at_a_time(self):
        import fcntl

        self.run_it("convert")
        with open(self.tool + "/psx/lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.run_it("switch", code=1)


if __name__ == "__main__":
    unittest.main()
