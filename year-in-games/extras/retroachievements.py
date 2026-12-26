"""Achievements of the year from RetroAchievements. It is asked only where achievement-sync has a key; what the site said is kept beside the play log."""

import calendar
import json
import os
import threading
import time

import facts as year
import playlog
from forest import process

NAME = "retroachievements"
# seconds that the site gets to answer, the first time and later
SITE, AGAIN, SYNC = 4.0, 1.0, "/achievement-sync/sync.py"


def won(said, number):
    """achievements out of the answer of RetroAchievements. What has no points is a notice of the site's, such as
    "Unknown Emulator" """
    out = []
    for r in said if isinstance(said, list) else ():
        try:
            # the site's clock is that of Greenwich
            at = time.localtime(calendar.timegm(time.strptime(str(r["Date"]), "%Y-%m-%d %H:%M:%S")))
            if int(r["Points"]) > 0 and year.its_year(at) == number:
                out.append((str(r["Title"]), year.title(str(r["GameTitle"])), int(r["Points"]), str(r["Date"])))
        except (KeyError, TypeError, ValueError):
            pass
    return tuple(out)


class Won:
    """asked in the background, while the show is made; what came too late is there the next time"""

    def __init__(self, number):
        self.year, self.keep, self.thread = (
            number,
            playlog.FOLDER + "/won-%s.json" % number,
            threading.Thread(target=self.ask, daemon=True),
        )
        self.thread.start()

    def ask(self):
        path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + SYNC
        if not os.path.exists(path) or process.off("achievement-sync"):
            return
        try:
            import importlib.util

            spec = importlib.util.spec_from_file_location("sync", path)
            sync = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(sync)
            who = sync.account()
            if who:
                a, b = (int(time.mktime((self.year + n, 1, 1, year.EARLY, 0, 0, 0, 0, -1))) for n in (0, 1))
                playlog.write(playlog.real(self.keep), json.dumps(self.between(sync, who, a, min(b, int(time.time())))))
        except Exception:
            pass  # no net, no key, an answer that is none: then the page is not there

    def between(self, sync, who, a, b):
        """the site gives 500 at a time"""
        rows = sync.ask("GetAchievementsEarnedBetween", who[1], u=who[0], f=a, t=b)
        if not isinstance(rows, list):
            raise ValueError
        rows = [{k: r.get(k) for k in ("Title", "GameTitle", "Points", "Date")} for r in rows]
        return (
            rows
            if len(rows) < 500 or b - a < 86400
            else self.between(sync, who, a, (a + b) // 2) + self.between(sync, who, (a + b) // 2 + 1, b)
        )

    def get(self):
        """the first time the show waits for the site; later it takes what was said before when there is no quick
        answer"""
        self.thread.join(SITE if playlog.load(self.keep) is None else AGAIN)
        return playlog.load(self.keep) or ()


begin = Won


def facts(y, begun):
    """not among the games of all years: they are those of one"""
    return won(begun.get(), y.number) or None if begun and not y.whole else None


def kind(y):
    n = len(y.extras[NAME])
    return ("Trophy Hunter", "%s down, never enough" % format(n, ",")) if n >= 50 else None


def tile(y):
    return format(len(y.extras[NAME]), ","), "achievements"


def words(y):
    return "achievements: %d" % len(y.extras[NAME])


def pages():
    import math

    from forest import look
    from kit import C, Qt, R, coin, ease, part, pip, say, scaled, small, tint, word
    from pages import CREAM, INK, YELLOW, Page

    class Achievements(Page):
        """achievements: a block, and somebody who jumps against it"""

        ground, long = "#5B21B6", 7.4

        @staticmethod
        def fits(y):
            return NAME in y.extras

        def make(self):
            self.won = self.y.extras[NAME]
            self.n = len(self.won)
            self.points = sum(w[2] for w in self.won)
            self.hits = [0.7 + i * 0.5 for i in range(min(6, self.n))]
            self.best = sorted(self.won, key=lambda w: -w[2])[:3]

        def draw(self, p, t):
            p.fillRect(self.area, C(self.ground))
            p.setPen(Qt.NoPen)
            p.setBrush(C("#6A2BCB"))
            a = self.area
            for i in range(int(a.width() // 160) + 2):
                for j in range(int(a.height() // 160) + 2):
                    x, y = a.left() + i * 160 + 80 * (j % 2), a.top() + j * 160
                    p.drawRect(R(x, y, 60, 60))
            p.fillRect(R(a.left(), 980, a.width(), a.bottom() - 980), C("#3B0F85"))
            x, top = 470, 470
            since = min((t - h for h in self.hits if t >= h), default=9)
            push = 34 * math.sin(part(since / 0.18) * math.pi)
            p.setPen(Qt.NoPen)
            p.setBrush(C("#C98A00"))
            p.drawRoundedRect(R(x - 130, top - push + 12, 260, 260), 26, 26)
            p.setBrush(C(YELLOW))
            p.drawRoundedRect(R(x - 130, top - push, 260, 250), 26, 26)
            say(
                p, word("?" if t < self.hits[-1] + 0.2 or self.n > 6 else "!", 210), x, top - push + 200, INK, align=0.5
            )
            for i, h in enumerate(self.hits):
                s = t - h
                if s > 0 and s < 1.0:
                    coin(p, x + (i % 3 - 1) * 60 * s, top - 90 - 900 * s + 950 * s * s, 58, s * 1.6)
            near = min(self.hits, key=lambda h: abs(t - h))
            s = t - near + 0.25
            j = 4 * 140 * (s / 0.5) * (1 - s / 0.5) if 0 < s < 0.5 else 0
            pip(p, x, 980 - j - 0, 175, t, 1.08 if j else 1.0, (0, -1), "open", look.SAVER)
            shown = (
                self.n
                if t > self.hits[-1] + 0.3
                else min(self.n, round(self.n * sum(t > h for h in self.hits) / len(self.hits)))
            )
            if shown:
                p.save()
                scaled(p, 1 + 0.12 * math.exp(-since * 9), 1300, 330)
                say(p, word(format(shown, ","), 360, 1000, True), 1300, 420, CREAM, shade=INK, align=0.5)
                p.restore()
            say(
                p,
                word("ACHIEVEMENT" if self.n == 1 else "ACHIEVEMENTS", 140, 1050),
                1300,
                630,
                YELLOW,
                t - 0.4,
                0.03,
                align=0.5,
            )
            for i, (name, game, points, _) in enumerate(self.best):
                s = t - self.hits[-1] - 0.6 - i * 0.25
                if s > 0:
                    k = ease(s / 0.3)
                    y = 740 + i * 92
                    small(p, name, 830 + 80 * (1 - k), y, 46, tint(CREAM, 255 * k), room=640)
                    small(p, "%d" % points, 1790, y, 46, tint(YELLOW, 255 * k), 1)
                    small(p, game, 830 + 80 * (1 - k), y + 38, 32, tint(CREAM, 200 * k), room=800, bold=False)

    return [Achievements]
