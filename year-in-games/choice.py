"""Which pages the show has this time, and in which order. The opening, the number one, that game up close, the kind of player and the high scores are always there; of all others
those come that say the most of this year, until the show is long enough. So one year looks different from the next, and the same year always the same."""

import sys

from PyQt5 import QtGui

import facts
import favourite
import more
import pages
import worlds
import upclose
from forest import look
from kit import C, WAYS

LONG = 98  # seconds, all in all
ALWAYS = pages.Opening, pages.Stack, pages.Hours, worlds.Boss, pages.Fighter, pages.Scores
# where the most played game stands up close, the one behind it, and what the files in extras/ bring beside them
CLOSE, NEXT, EXTRA = "close", "next", "extra"
# as they follow each other
ORDER = (
    pages.Opening,
    pages.Stack,
    more.Finds,
    more.Taste,
    more.Ages,
    pages.Hours,
    more.Months,
    pages.Level,
    NEXT,
    worlds.Boss,
    CLOSE,
    EXTRA,
    more.Series,
    pages.Console,
    more.Comeback,
    pages.Day,
    more.Streak,
    more.Sitting,
    pages.Night,
    more.Together,
    more.Away,
    pages.Fighter,
    pages.Scores,
)
AGAIN = 0.88  # what the next page on the same theme is worth, compared to the one before


def seconds(page, year):
    """how long it is, before it is made"""
    return page.long_of(year) if hasattr(page, "long_of") else page.long


def pick(year, extras=(), closer=()):
    """the page classes for this year. extras: those of the files in extras/. closer: those of the favourites, of which
    the first is always there"""
    found = {p for p in (*ALWAYS, *closer[:1]) if p.fits(year)}
    left = LONG - sum(seconds(p, year) for p in found)
    others = *(p for p in ORDER if not isinstance(p, str) and p not in ALWAYS), *extras, *closer[1:]
    worth = {p: p.worth(year) for p in others if p.fits(year)}
    said, themes = set(), {p.theme: 1 for p in closer[:1]}
    while worth:
        # the first one of two that are worth the same, so that nothing is left to chance
        best = max(worth, key=lambda p: worth[p] * AGAIN ** themes.get(p.theme, 0))
        del worth[best]
        tells = best.says(year)
        if tells is not None and tells in said or seconds(best, year) > left:
            continue
        found.add(best)
        said.add(tells)
        themes[best.theme] = themes.get(best.theme, 0) + 1
        left -= seconds(best, year)
    groups = {CLOSE: closer[:1], NEXT: closer[1:], EXTRA: extras}
    return [p for one in ORDER for p in (groups[one] if isinstance(one, str) else (one,)) if p in found]


def closeups(year):
    """a page for the most played game, and one for the next when that is not far behind. The same page for every game: a
    file in extras/ that knows more of this one only adds to it"""
    out, used = [], set()
    for g in favourite.games(year):
        rows, picture = [], None
        name = next((name for name in year.extras if facts.ask(name, "game", g)), None)
        # one game that stands in the menu under two names has it once
        if name and name not in used:
            used.add(name)
            said = facts.ask(name, "rows", year)
            rows = [r for r in said if two_words(r)][:2] if isinstance(said, (list, tuple)) else []
            picture = facts.ask(name, "picture", year)
        page = upclose.of(g, [favourite.Row("own", 1.0, *r) for r in rows], picture if callable(picture) else None)
        if page.fits(year):
            out.append(page)
    return out


def two_words(row):
    return isinstance(row, (list, tuple)) and len(row) == 2 and all(isinstance(s, str) and s for s in row)


def of_extras(year):
    """the pages of the files in extras/ that are about no single game"""
    return [p for name in year.extras if not hasattr(facts.extras().get(name), "game") for p in tried(name, year)]


def tried(name, year):
    """the pages of this file, when it has found something. What does not answer as it should is left out"""
    found = []
    its = facts.ask(name, "pages")
    for page in its if isinstance(its, (list, tuple)) else ():
        try:
            hash(page.says(year))
            if page.fits(year) and 0 <= float(page.worth(year)) <= 1 and 1 <= float(seconds(page, year)) <= 15:
                page.name = page.theme = name
                found.append(page)
        except Exception as e:
            print("extras: %s: %r" % (name, e), file=sys.stderr)
    return found


def safe(page):
    """a page of a file in extras/: when it breaks in the middle, its ground is all that is left of it"""
    draw, still = page.draw, page.still

    def stands(t):
        try:
            return float(still(t))
        except Exception:
            return t

    def drawn(p, t):
        if page.broken:
            return
        try:
            draw(p, t)
        except Exception as e:
            page.broken = True
            print("extras: %s: %r" % (page.name, e), file=sys.stderr)

    page.broken, page.draw, page.still = False, drawn, stands
    return page


def told(year, page, some):
    """what the other pages say of this game already, as long as there is enough without it"""
    key = page.g.key
    said = {
        "sitting": more.Sitting in some and year.longest and year.longest.game == key,
        "streak": more.Streak in some,
        "together": more.Together in some and year.company and year.company.key == key,
    }
    said = tuple(what for what, is_ in said.items() if is_)
    rows = favourite.choose(favourite.rows(year, page.g, said), page.own)
    return said if len(rows) >= page.least(year) else ()


def of(year, scale, area):
    out = []
    some = pick(year, of_extras(year), closeups(year))
    for page in some:
        if issubclass(page, upclose.Close):
            page.told = told(year, page, some)
        if not hasattr(page, "name"):
            out.append(page(year, scale, area))
            continue
        try:
            made = page(year, scale, area)
            for colour in (made.ground, made.ink):
                if not C(colour).isValid() or isinstance(colour, str) and not look.rgb(colour):
                    raise ValueError("no colour: %r" % (colour,))
            im = QtGui.QImage(64, 36, QtGui.QImage.Format_RGB32)
            for i in range(9):
                p = QtGui.QPainter(im)
                try:
                    p.scale(64 / area.width(), 36 / area.height())
                    p.translate(-area.left(), -area.top())
                    made.draw(p, float(made.still(0.1 + made.long * i / 8)))
                    made.draw(p, 0.1 + made.long * i / 8)
                finally:
                    p.end()
            out.append(safe(made))
        except Exception as e:
            print("extras: %s: %r" % (page.name, e), file=sys.stderr)
    return out


def between(p, n, old, x, area, page):
    WAYS[n % len(WAYS)](p, old, x, area, page.ink if page.ink != pages.CREAM else pages.YELLOW)
