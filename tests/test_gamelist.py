"""The reader of the menu's lists: one sign that does not belong there costs nothing but itself."""

import os, shutil, sys, tempfile, time, unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest import gamelist


class Reader(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def games(self, data):
        with open(self.dir + "/gamelist.xml", "wb") as f:
            f.write(data)
        return [(g.findtext("path"), g.findtext("name")) for g in gamelist.games(f.name)]

    def test_as_it_should_be(self):
        text = '<?xml version="1.0" encoding="utf-8"?>\n<gameList><game id="1"><path>./a</path><name>Pok\u00e9mon &amp; &#233; &lt;3</name></game></gameList>'
        self.assertEqual(self.games(text.encode()), [("./a", "Pok\u00e9mon & \u00e9 <3")])

    def test_signs_that_do_not_belong_there(self):
        for bad, want in (
            (b"x&#11;y", "xy"),
            (b"x&#x0B;y", "xy"),
            (b"x\x01y", "xy"),
            (b"Tom & Jerry", "Tom & Jerry"),
            (b"Tom & Jerry &amp; &#233; &lt;", "Tom & Jerry & \u00e9 <"),
            (b"Pok\xe9mon", "Pok\ufffdmon"),
            (b"a&#10;b", "a\nb"),
        ):
            data = b"<gameList><game><path>./a</path><name>A</name></game><game><path>./b</path><name>%s</name></game><game><path>./c</path><name>C</name></game></gameList>"
            self.assertEqual(self.games(data % bad), [("./a", "A"), ("./b", want), ("./c", "C")], bad)

    def test_what_cannot_be_saved(self):
        """a tag that is never closed, and a list that ends in the middle: the others are there"""
        self.assertEqual(
            self.games(
                b"<gameList><game><path>./a</path></game><game><path>./b</path><x></game><game><path>./c</path></game><game><pa"
            ),
            [("./a", None), ("./c", None)],
        )
        for nothing in b"", b" ", b"<gameList/>", b"\0\0\0":
            self.assertEqual(self.games(nothing), [])
        self.assertEqual(gamelist.games(self.dir + "/none.xml"), [])

    def test_five_thousand(self):
        data = b"".join(
            b"<game><path>./%d.zip</path><name>G%d</name><desc>%s</desc></game>" % (i, i, b"words " * 80)
            for i in range(5000)
        )
        start = time.monotonic()
        self.assertEqual(len(self.games(b"<gameList>" + data.replace(b"G77<", b"G&77<") + b"</gameList>")), 5000)
        self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
