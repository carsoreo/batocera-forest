"""One line to Kodi for all questions: with a Kodi that says what the test wants."""

import itertools, json, os, socket, sys, threading, time, unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP)
from forest.kodi import Line


class OneLine(unittest.TestCase):
    def kodi(self, talk, **k):
        """a line to it, and for each one that comes talk(line, which one)"""
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen()
        self.addCleanup(s.close)
        # wakes who waits in accept(): close() does not, and Linux keeps a number for the line that never comes
        self.addCleanup(lambda: sys.platform == "linux" and s.shutdown(socket.SHUT_RDWR))
        self.came = []

        def lines():
            for n in itertools.count(1):
                try:
                    c, _ = s.accept()
                except OSError:
                    return
                self.came.append(n)

                def one(c=c, n=n):
                    with c:
                        try:
                            talk(c, n)
                        except OSError:
                            pass

                threading.Thread(target=one, daemon=True).start()

        threading.Thread(target=lines, daemon=True).start()
        line = Line(s.getsockname()[1], **k)
        self.addCleanup(lambda: (line.timer and line.timer.cancel(), line.close()))
        return line

    def test_all_questions_on_one(self):
        got = []

        def answer(c, n):
            rest = b""
            while data := c.recv(4096):
                got.append(json.loads(data))
                # the end of the notice before, a whole one, an answer to somebody else, and ours in two halves
                c.sendall(rest + b'{"method":"GUI.On"}{"id":99,"result":1}{"id":%d,"res' % got[-1]["id"])
                time.sleep(0.02)
                c.sendall('ult":{"title":"é%d"}}\n{"method":"Playé'.encode()[:-1] % len(got))
                rest = "é".encode()[1:] + b'r.OnPlay"}'

        line = self.kodi(answer)
        for n in range(1, 5):
            self.assertEqual(line.ask("A.B", {"x": n}), {"title": "é%d" % n})
        self.assertEqual(line.ask("A.C"), {"title": "é5"})
        self.assertEqual(self.came, [1])
        self.assertEqual(
            [(g["method"], g["params"]) for g in got], [("A.B", {"x": n}) for n in range(1, 5)] + [("A.C", {})]
        )
        self.assertEqual(len({g["id"] for g in got}), 5)

    def test_it_is_closed_after_a_while(self):
        ended = threading.Event()

        def answer(c, n):
            while data := c.recv(4096):
                c.sendall(b'{"id":%d,"result":true}' % json.loads(data)["id"])
            ended.set()

        line = self.kodi(answer, keeps=0.3)
        self.assertTrue(line.ask("A.B"))
        self.assertTrue(ended.wait(10))
        with line.lock:
            self.assertIsNone(line.line)

    def test_not_while_there_are_questions(self):
        """the old clock may run out just as something is asked"""
        line = self.kodi(
            lambda c, n: [c.sendall(b'{"id":%d,"result":1}' % json.loads(c.recv(999))["id"]) for _ in "ab"]
        )
        line.ask("A.B")
        first = line.timer
        line.ask("A.B")
        self.assertTrue(first.finished.is_set())  # cancelled
        line.hang_up()
        self.assertIsNotNone(line.line)
        line.used -= line.keeps
        line.hang_up()
        self.assertIsNone(line.line)

    def test_the_clock_waits_for_the_answer(self):
        asked, go = threading.Event(), threading.Event()

        def slow(c, n):
            number = json.loads(c.recv(999))["id"]
            asked.set()
            go.wait(10)
            c.sendall(b'{"id":%d,"result":1}' % number)

        line, said = self.kodi(slow), []
        asks = threading.Thread(target=lambda: said.append(line.ask("A.B", wait=9)))
        asks.start()
        self.assertTrue(asked.wait(10))
        line.used = 0
        ends = threading.Thread(target=line.hang_up)
        ends.start()
        ends.join(0.1)
        self.assertTrue(ends.is_alive())
        go.set()
        asks.join(10)
        ends.join(10)
        self.assertEqual(said, [1])

    def test_kodi_ended_since(self):
        """with half a notice as its last word; then it is there again"""
        ended = threading.Event()

        def answer(c, n):
            c.sendall(b'{"id":%d,"result":%d}{"method":"System.OnQ' % (json.loads(c.recv(4096))["id"], n))
            c.close()
            ended.set()

        line = self.kodi(answer)
        for n in 1, 2, 3:
            self.assertEqual(line.ask("A.B"), n)
            self.assertTrue(ended.wait(10))
            ended.clear()
        self.assertEqual(self.came, [1, 2, 3])

    def test_no_kodi(self):
        line = Line(1)
        for _ in "ab":
            self.assertIsNone(line.ask("A.B"))
        self.assertIsNone(line.timer)

    def test_no_answer(self):
        """asked once, on a line that was new"""
        line = self.kodi(lambda c, n: c.recv(4096))
        self.assertIsNone(line.ask("A.B"))
        self.assertIsNone(line.line)
        self.assertEqual(self.came, [1])

    def test_slow_but_in_time(self):
        def slow(c, n):
            number = json.loads(c.recv(999))["id"]
            time.sleep(1.3)
            c.sendall(b'{"id":%d,"result":1}' % number)

        self.assertEqual(self.kodi(slow).ask("A.B", wait=9), 1)

    def test_too_late_is_not_asked_again(self):
        """or Kodi would be told twice to end"""
        got = []

        def answer(c, n):
            while data := c.recv(4096):
                got.append(json.loads(data)["method"])
                if len(got) == 1:
                    c.sendall(b'{"id":%d,"result":1}' % json.loads(data)["id"])

        line = self.kodi(answer)
        self.assertEqual(line.ask("A.B"), 1)
        self.assertIsNone(line.ask("Application.Quit", wait=0.3))
        time.sleep(0.2)
        self.assertEqual((got, self.came, line.line), (["A.B", "Application.Quit"], [1], None))

    def test_only_notices(self):
        """something that talks on and on and never answers must not hold the pads"""

        def talk(c, n):
            c.recv(4096)
            while True:
                c.sendall(b'{"method":"GUI.On"}')
                time.sleep(0.05)

        line = self.kodi(talk)
        t = time.monotonic()
        self.assertIsNone(line.ask("A.B", wait=0.5))
        self.assertLess(time.monotonic() - t, 5)
        self.assertIsNone(line.line)  # or a late answer would be on it


if __name__ == "__main__":
    unittest.main()
