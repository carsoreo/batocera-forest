import configparser, contextlib, io, os, sys, tempfile, unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP + "/pads")
import wii_games as w


def put(path, text):
    with open(path, "w", newline="") as f:
        f.write(text)


class Lines(unittest.TestCase):
    def test_each_game_once(self):
        with tempfile.TemporaryDirectory() as d:
            conf = d + "/batocera.conf"
            put(conf, 'wii.tv_mode=1\nwii["Old.wbfs"].controller_mode=side')
            for n in ("Old.wbfs", "Kirby's [K].wbfs", "Galaxy.wbfs"):
                put(d + "/" + n, "")
            for _ in range(2):
                with contextlib.redirect_stdout(io.StringIO()):
                    w.main(["side", "Kirby's [K].wbfs", "Gone.wbfs"], conf, d)
                    w.main(["nunchuk", "Galaxy.wbfs", "Old.wbfs"], conf, d)
            with open(conf) as f:
                text = f.read()
            self.assertEqual(
                text,
                'wii.tv_mode=1\nwii["Old.wbfs"].controller_mode=side\nwii["Kirby\'s [K].wbfs"].controller_mode=side\nwii["Galaxy.wbfs"].use_pad_profiles=1\n',
            )
            self.assertEqual([n for n in os.listdir(d) if n.endswith(".new")], [])

    def test_a_name_as_batocera_looks_for_it(self):
        self.assertEqual(
            w.add("", "side", ["No. #1 = Fun.wbfs"]), ('\nwii["No. 1  Fun.wbfs"].controller_mode=side\n', [])
        )


class Profiles(unittest.TestCase):
    def test_can_be_read(self):
        for f, want in (("dolphin/8BitDo Nunchuk.ini", "Nunchuk"), ("dolphin/Guitar.ini", "Guitar")):
            c = configparser.ConfigParser(delimiters="=", interpolation=None)
            c.read(TOP + "/pads/" + f)
            self.assertEqual(c["Profile"]["Extension"], want)
        c = configparser.ConfigParser(delimiters="=")
        c.read(TOP + "/pads/pcsx2/Guitar.ini")
        self.assertEqual(c["Pad1"]["Type"], "Guitar")
        c = configparser.ConfigParser(delimiters="=")
        c.read(TOP + "/pads/pcsx2/SLUS-21447_2A6C845B.ini")
        self.assertEqual(c["EmuCore"]["InputProfileName"], "Guitar")


if __name__ == "__main__":
    unittest.main()
