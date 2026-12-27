"""One game, up close: what the box knows of it, whatever game it is. Each thing is a Row: a few large words, a line under them, and a small sign.
Nothing is said that another play, of which nobody knows, could make false. A file in extras/ can add rows of its own for a game that writes down more."""

import collections
import datetime
import re
import time
from typing import NamedTuple

import facts
import genres

MOST = 4  # rows on one page
LEAST = 3  # with fewer there is no second page; the first game has its own with two
OFTEN = 5  # days before a day of the week or an hour is a habit
# as they stand under each other. Of one sort there is only one, as long as there are others
SORTS = "own", "dates", "when", "long", "who", "share", "kind", "box", "age"


class Row(NamedTuple):
    sort: str  # one of SORTS: it says which sign stands beside it
    worth: float  # 0 to 1
    big: str
    small: str
    part: float = 0.0  # 0 to 1: how much of the pie


def day(t, form="%B"):
    return "%s %d" % (time.strftime(form, t), t.tm_mday)


def clean(maker):
    """ "Nintendo Co., Ltd." is Nintendo"""
    words = maker.replace(",", " ").split()
    while len(words) > 1 and words[-1].lower().strip(".") in (
        "co",
        "ltd",
        "inc",
        "corp",
        "corporation",
        "gmbh",
        "llc",
        "kk",
        "plc",
    ):
        words.pop()
    return " ".join(words)


def hour(h):
    """9 PM, or 21:00"""
    said = facts.clock(time.struct_time((2031, 1, 1, h, 0, 0, 0, 1, 0)))
    return said.replace(":00", "") if said[-1:] in "Mm" else said


def short(name):
    """The Legend of Zelda: The Wind Waker is The Wind Waker, where there is little room"""
    return name.split(": ")[-1] if len(name) > 20 and len(name.split(": ")[-1]) > 3 else name


def same(a, b):
    """the same game: another disc of it, or on another console"""
    return a.key == b.key or genres.plain(a.name) == genres.plain(b.name)


def rows(y, g, told=()):
    """all that can be said of this game in this year. told: what other pages of the same show say already"""
    out = []
    add = lambda *a: out.append(Row(*a))
    all_ = [p for p in y.plays if p.game == g.key]
    mine = [p for p in all_ if not p.left]
    dated = [p for p in mine if p.start and p.seconds]
    logged = [p for p in mine if p.pads]
    # every start of it has its day and its time
    every = bool(dated) and not g.open and len(dated) == g.times == len(all_) and g.key not in y.unsure
    year = "you played" if y.whole else "this year"
    # ---- when. Different days count: five starts on one Saturday are no habit
    evenings = [facts.evening(p) for p in dated]
    days = {e[:3]: e for e in evenings}
    if every and len(days) >= OFTEN:
        names = collections.Counter(e.tm_wday for e in days.values()).most_common()
        name, n = names[0]
        if n >= 3 and n >= 0.35 * len(days) and (len(names) == 1 or n > names[1][1]):
            t = next(e for e in days.values() if e.tm_wday == name)
            add("when", 0.85, time.strftime("%A", t).upper() + "S", "%d of %d days" % (n, len(days)))
        at = [(e[:3], p.start.tm_hour + p.start.tm_min / 60) for e, p in zip(evenings, dated)]
        near = lambda h: [(e, far) for e, a in at if (far := abs((a - h + 12) % 24 - 12)) <= 1]
        best = max(range(24), key=lambda h: (len({e for e, _ in near(h)}), -sum(far for _, far in near(h))))
        if len({e for e, _ in near(best)}) >= 0.5 * len(days):
            add("when", 0.72, hour(best), "the usual time")
    if every and not y.whole:
        a, b = min(evenings, key=time.mktime), max(evenings, key=time.mktime)
        span = (datetime.date(*b[:3]) - datetime.date(*a[:3])).days
        if span >= 14:
            add("dates", 0.7, "%d DAYS" % len(days), "%s to %s" % (day(a, "%b"), day(b, "%b")))
        elif span == 0 and g.times > 1:
            add("dates", 0.6, day(a).upper(), "and on no other day")
    if all_ and not y.whole and g.key not in y.unsure:
        last = max(all_, key=lambda p: (time.mktime(facts.day_of(p)), not p.left))
        # of one that was left on nobody knows for how long it was played, or whether at all
        words = (
            "the last day it was on" if last.left else "the last time" if g.times != 1 or g.open else "the only time"
        )
        add("dates", 0.36, day(facts.evening(last)).upper(), words + " in %d" % y.number * (not last.left))
    if every and not y.whole:
        months = collections.Counter()
        for t, p in zip(evenings, dated):
            months[t.tm_mon] += p.seconds
        (month, sec), *rest = months.most_common()
        if len(months) >= 3 and sec >= 0.4 * g.seconds and sec > rest[0][1]:
            t = next(t for t in evenings if t.tm_mon == month)
            add("dates", 0.55, time.strftime("%B", t).upper(), "%s of it" % facts.long(sec))
    row = facts.in_a_row({time.mktime(d): d for p in mine for d in [facts.day_of(p)]}.values())
    if row and row[2] >= 3 and "streak" not in told:
        add("dates", 0.4 + min(0.4, 0.06 * row[2]), "%d DAYS" % row[2], "in a row")
    # ---- how long
    whole = [p for p in logged if p.seconds and facts.without_pause(p)]
    if whole and "sitting" not in told:
        p = max(whole, key=lambda p: p.seconds)
        if p.seconds >= 2400:
            # one with a break in it was longer, all in all
            known = every and len(logged) == g.times and all(o.seconds <= p.seconds for o in logged)
            worth = 0.6 + min(0.3, p.seconds / 36000)
            add("long", worth, facts.long(p.seconds), "the longest sitting" if known and g.times > 1 else "in one go")
    if g.times >= 3 and not g.open and not g.more:
        add("long", 0.5, facts.long(g.seconds / g.times), "each time, on average")
    # ---- with whom
    rounds = [p for p in logged if p.pads > 1]
    if len(rounds) >= 2 and "together" not in told:
        many = "with friends" if max(p.pads for p in rounds) > 2 else "with a friend"
        if len(rounds) == g.times and not g.open:
            add("who", 0.85, "EVERY TIME", many)
        else:
            known = every and len(logged) == g.times
            add("who", 0.7, "%d TIMES" % len(rounds), many + "" if known else many + ", at least")
    # ---- beside the others
    elsewhere = y.more - sum(o.more for o in y.games)  # of games that can have been played too
    for worth, some, words in (
        (
            0.66,
            y.series.games if y.series and g.key in {o.key for o in y.series.games} else (),
            y.series and y.series.name,
        ),
        (0.62, [o for o in y.games if o.console == g.console] if g.box else (), g.box),
        (0.58, y.games, ""),
    ):
        # all of them on one console: then it is the same as of all the time
        if len(some) < 2 or not g.seconds or words and len(some) == len(y.games):
            continue
        all_, rest = sum(o.seconds for o in some), sum(o.more for o in some) + elsewhere
        said = facts.part_of(g.seconds, all_, rest)
        if said and 0.15 <= g.seconds / all_ <= 0.95:
            # "of your Legend of Zelda time"
            line = "of your %s time" % re.sub(r"(?i)^the (?=.)", "", words) if words else "of all your time"
            add("share", worth + 0.1 * g.seconds / all_, said, line, g.seconds / all_)
    second = next((o for o in y.games if not same(o, g)), None)
    if second and y.games[0].key == g.key and not elsewhere and second.seconds and not g.more:
        if all(not o.more for o in y.games) and g.seconds - second.seconds >= 1800:
            add("share", 0.52, facts.long(g.seconds - second.seconds), "ahead of %s" % short(second.name))
    # the most played one that it leaves far behind
    for o in y.games:
        if not same(o, g) and o.seconds >= 600 and g.seconds >= 2 * (o.seconds + o.more):
            times = int(2 * g.seconds / (o.seconds + o.more)) / 2
            big = "TWICE" if times == 2 else "%d TIMES" % times if times == int(times) else "%.1f TIMES" % times
            part = g.seconds / (g.seconds + o.seconds)
            add("share", 0.46, big, "as long as %s" % short(o.name), part)
            break
    if g.family in genres.LABELS and len(y.games) > 1:
        n = sum(o.family == g.family for o in y.games)
        sure = all(o.family for o in y.games) and not y.missing
        line = "the only one %s" % year if n == 1 else "one of %s %s" % (format(n, ","), year)
        if n > 1 or sure:
            add("kind", 0.38 if n > 1 else 0.44, genres.LABELS[g.family].upper(), line + ", or more" * (not sure))
    # for the box alone, where nothing else is known
    if g.box:
        n = sum(o.box == g.box for o in y.games)
        line = "one of %s games on it" % format(n, ",") if n > 1 else "where you played it"
        add("box", 0.3 if n > 1 else 0.2, g.box.upper(), line)
    # ---- how old, and whose
    old = (y.number if not y.whole else facts.year_of()) - g.born
    if g.born and old >= 3:
        add("age", 0.42 + min(0.2, old / 150), "%d YEARS" % old, "old, from %d" % g.born)
    if g.maker:
        n = sum(o.maker.lower() == g.maker.lower() for o in y.games)
        line = "made %s of your games" % format(n, ",") if n > 1 else "made it"
        add("age", 0.34 + min(0.24, 0.06 * (n - 1)), clean(g.maker).upper(), line)
    return out


def choose(all_, own=()):
    """the best of them, as they stand on the page: of each sort one, and more only when there is room"""
    left, some = list(all_), list(own)[:MOST]
    used = collections.Counter()
    while left and len(some) < MOST:
        best = max(left, key=lambda r: r.worth * 0.5 ** used[r.sort])
        left.remove(best)
        # another one of the same sort would say nearly the same
        if used[best.sort] == 2 or best.sort in ("dates", "age") and used[best.sort] and len(some) >= LEAST:
            continue
        used[best.sort] += 1
        some.append(best)
    return sorted(some, key=lambda r: SORTS.index(r.sort))


def games(y):
    """those that a page can be about: the most played one, and one more that is not far behind"""
    out = []
    for g in y.games[:4]:
        first = not out
        far = g.seconds < 600 if first else g.seconds < max(3600, 0.15 * y.seconds) or same(g, out[0])
        out += [] if far else [g]
        if first and far:
            break
    return out[:2]
