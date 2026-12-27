"""What can be said of a year in games, and nothing that cannot. Knows no windows. Where it comes from, best first:

  the play log (playlog.py)     every play with its time, from the day it was installed
  before.json                   what the menu's lists said before that, and in old copies of them. The menu counts, for each game, how often and how long
                                in all, and says when last. Two copies with a play between them give that play its time

A total cannot be split into years. So a play counts for a year only when it must have been in it: there was one play only and it ended then; or an older
copy of the list, or the day on which the game came to a box that was there before, is of the same year. The rest of such a game stays open: it was played that year, how
long nobody knows, and the number that is shown is "at least".

Two more rules. A start under SHORT was a look or a test and is no play; totals go by the average of their starts. And nobody plays for longer than LONG
without a break: such a game was left on, so its time is left out, not its starts.

A day ends at 6 in the morning, and a year too: what is played in the night of New Year's Eve belongs to that evening."""

import collections
import datetime
import glob
import importlib.util
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from typing import NamedTuple

for up in ("..", "."):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), up))
import genres  # noqa: E402
import playlog  # noqa: E402
from forest.menu import setting  # noqa: E402

SHORT, LONG = 300, 6 * 3600  # seconds
# a line of the log tells whether somebody held the controller: there a short play is one too
BRIEF = 120
# their games count, but they are no console to play on
NOT_CONSOLES = {
    "ports",
    "steam",
    "moonlight",
    "flatpak",
    "kodi",
    "pygame",
    "mrboom",
    "prboom",
    "sdlpop",
    "odcommander",
    "cannonball",
    "devilutionx",
    "xash3d_fwgs",
}
# start something, and are no game
PROGRAMS = {"steam/Steam", "ports/Surprise Me", "ports/Your Year in Games"}
SYSTEMS = "/usr/share/emulationstation/es_systems.cfg"
# made anew when a disc is packed: how old the file is says nothing of the game
PACKED = re.compile(r"\.(rvz|chd|m3u|wbfs|cso)$", re.I)
EXTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extras")  # games that say more of themselves
# five frets, by the beginning of the name
GUITAR = "clonehero", "guitarhero", "rockband"
# to play in the hand
POCKET = set(
    "gb gbc gba nds 3ds psp psvita gamegear lynx ngp ngpc wswan wswanc gamecom gp32 gmaster megaduck pokemini".split()
)
LATE, EARLY = 22, 6  # hours between which it is night
# with fewer games than this whose time is sure, the show is not about the year but about all of it, if that is more
FEW = 3
# seconds that a console's folder has to be older than a game in it, or both may have come with a copied drive: Batocera
# makes the folders at its first start
LIVED = 30 * 86400
BESIDE = 2 * 86400  # its pictures came with it, or later
AWAY = 45  # days without a game until coming back to it is worth a word


class Play(NamedTuple):
    game: str  # "gamecube/Kart"
    seconds: object  # None: nobody knows
    start: object = None  # struct_time, or None
    end: object = None
    pads: int = 0
    left: bool = False  # it was on till then, but perhaps nobody was there


class Game(NamedTuple):
    key: str
    name: str
    seconds: int = 0  # that are sure
    times: int = 0  # it was started, that are sure
    open: bool = False  # there may be more
    image: str = ""
    logo: str = ""
    born: int = 0  # the year it came out
    family: str = ""  # one of genres.py, or ""
    makers: tuple = ()  # who made it and who sold it, in small letters
    maker: str = ""  # who made it, as the list says it
    box: str = ""  # the full name of its console; "" for what is none
    more: int = 0  # seconds that nobody saw or knows the year of: it can be so much longer, and not more

    @property
    def console(self):
        return self.key.split("/")[0]


class Year(NamedTuple):
    number: int
    whole: bool = False  # all that the box knows, not one year
    games: tuple = ()  # Game, the most played first
    plays: tuple = ()  # Play, those with a date
    consoles: tuple = ()  # ((name, seconds, games), ...), the most played first, as far as each place is sure
    tried: int = 0  # different consoles
    seconds: int = 0
    more: int = 0  # it can be so much longer. What is said of most of the time has to be true with all of it, too
    day: object = None  # (struct_time, [names], seconds): the busiest
    days: tuple = ()  # (day of the year, seconds) of every day that is known
    night: object = None  # (struct_time, name): the latest end
    longest: object = None  # Play, without a pause
    pads: int = 0  # the most at once
    families: tuple = ()  # ((family, seconds, games), ...), the most played first; without those that nobody knows
    series: object = None  # Series
    only: frozenset = frozenset()  # keys of the games that were played in no other year
    new: frozenset = frozenset()  # of those that were never played before this one
    old: frozenset = frozenset()  # and of those that were
    months: tuple = ()  # the seconds of each month, when most of them are known
    streak: object = None  # (struct_time, struct_time, days): the most days one after the other
    comeback: object = None  # (key, days, struct_time): the game that was away the longest
    company: object = None  # Company
    unsure: frozenset = frozenset()  # keys of games of which not every day is known, not even the last one
    missing: int = 0  # games that can have been played in this year, too: nobody knows
    away: tuple = ()  # (seconds, games, seconds with games of a console for the hand) on a mobile device
    extras: dict = {}  # what the files in extras/ have found: {NAME: anything}
    kind: object = None  # Kind

    @property
    def open(self):
        """is it "at least"?"""
        return self.more >= 60


class Series(NamedTuple):
    name: str  # that these games have in common: "Mario Kart"
    games: tuple  # Game
    seconds: int


class Company(NamedTuple):
    rounds: int  # plays with two controllers or more
    known: int  # of so many; 0: nobody knows
    seconds: int
    key: str  # what was played most together


def when(text, form="%Y%m%dT%H%M%S"):
    try:
        return time.localtime(time.mktime(time.strptime(text, form)[:8] + (-1,)))
    except (ValueError, OverflowError, TypeError):
        return None


def its_year(t):
    """the year that a moment belongs to"""
    return time.localtime(time.mktime(t) - EARLY * 3600).tm_year


# ---- from totals to plays


def births(paths):
    """{path: when the file came to this box}"""
    if not paths or os.name != "posix":
        return {}
    try:
        said = subprocess.run(
            ["stat", "-c", "%W %n", "--", *paths], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5
        ).stdout.decode("utf-8", "surrogateescape")
    except (OSError, subprocess.SubprocessError):
        return {}
    out = {}
    for row in said.splitlines():
        sec, _, path = row.partition(" ")
        if sec.isdigit() and int(sec) > 0:
            out[path] = time.strftime("%Y%m%dT%H%M%S", time.localtime(int(sec)))
    return out


def came(card, born):
    """when a game came to the box, or "" when that is not sure. Its file alone says little: a drive may have been
    copied, with all the games and what the list says of them, or an old game got a better file. So the console's folder
    has to be there for a month before it, and its pictures must not be older"""
    path, folder = card["path"], os.path.dirname(card["path"])
    art = [born[p] for f in ("image", "marquee") if (p := card[f]) and p in born]
    if not path or PACKED.search(path) or path not in born or folder not in born or not art:
        return ""
    file, older, *art = (time.mktime(when(b)) for b in (born[path], born[folder], *art))
    return born[path] if file - older >= LIVED and all(a >= file - BESIDE for a in art) else ""


def only_then(said, year, born=""):
    """were all plays in this year, for sure?"""
    before = (0, 0, "", born)
    for one in said:
        times, end, since = one[0] - before[0], when(one[2]), when(max(before[2], before[3]))
        before = one
        if times > 0 and not (end and its_year(end) == year and (times == 1 or since and its_year(since) == year)):
            return False
    return True


def from_totals(key, said, year, born=""):
    """[(Play, starts, is there more)] of one game in this year; None as the year: all of it. said: [(times, seconds,
    when last, when seen)], oldest first. born: when the game's file came to the box, if that is known"""
    out, before = [], (0, 0, "", born)
    for one in said:
        times, seconds = one[0] - before[0], one[1] - before[1]
        since = when(max(before[2], before[3]))
        before = one
        if times <= 0 or seconds < 0:
            continue
        end = when(one[2])
        average = seconds / times
        # started and left at once, or a test
        if end is None or average < SHORT:
            continue
        known = seconds if average <= LONG else None  # it was left on
        start = time.localtime(time.mktime(end) - seconds) if times == 1 and known is not None else None
        if year is not None and its_year(start or end) != year:
            continue
        if year is None or times == 1 or since and its_year(since) == year:
            out.append((Play(key, known, start, end, left=known is None), times, known is None))
        else:
            out.append((Play(key, None, None, end), 1, True))  # the last of them was in it. The others, who knows
    return out


def most_in(said, year, born=""):
    """how many seconds of a game's starts can lie in this year, at most, beside those that from_totals() is sure of"""
    most, before = 0, (0, 0, "", born)
    for one in said:
        times, seconds, last = one[0] - before[0], one[1] - before[1], when(one[2])
        since = when(max(before[2], before[3]))
        before = one
        if times <= 0 or last is None or seconds < SHORT * times:  # those are no plays
            continue
        left = seconds > LONG * times  # it was left on, so nobody knows how long it was played
        seconds = min(seconds, LONG * times)
        if year is None:
            most += seconds * left
            continue
        its = its_year(last)
        if its < year or times == 1 and (its != year or not left):
            continue
        if not left and since and its_year(since) == its:
            continue
        begin, end = (time.mktime((y, 1, 1, EARLY, 0, 0, 0, 0, -1)) for y in (year, year + 1))
        begin, end = max(begin, time.mktime(since) if since else 0), min(end, time.mktime(last))
        most += int(max(0, min(seconds, end - begin)))
    return most


def from_log(said, year):
    """Play for a line of the log, or None"""
    start, end = (when(said.get(k), playlog.FORM) for k in ("start", "end"))
    game = said.get("game")
    minutes = said.get("minutes")
    if (
        not start
        or not end
        or not isinstance(game, str)
        or "/" not in game
        or year is not None
        and its_year(start) != year
    ):
        return None
    # it was on, and nobody knows whether somebody played
    if minutes is None:
        seconds = None if time.mktime(end) - time.mktime(start) >= SHORT else 0
    else:
        seconds = minutes * 60 if isinstance(minutes, (int, float)) and 0 <= minutes < 24 * 60 else 0
    if seconds is not None and seconds < BRIEF:
        return None
    console, _, file = game.partition("/")
    pads = said.get("pads")
    return Play(
        console + "/" + playlog.stem(file), seconds, start, end, pads if isinstance(pads, int) else 0, seconds is None
    )


# ---- what the menu says of a game

FIELDS = "name image marquee releasedate genre hidden path developer publisher".split()


def cards(keys):
    """{key: what the menu's list says of it}. Only these are read closely: a list can have thousands"""
    out = {}
    for console, path in playlog.lists().items():
        files = {k.split("/", 1)[1] for k in keys if k.startswith(console + "/")}
        if not files:
            continue
        for block in playlog.BLOCK.findall(playlog.read(path)):
            m = playlog.PART["path"].search(block)
            file = playlog.stem(playlog.text(m.group(1).strip())) if m else ""
            if file not in files:
                continue
            try:
                g = ET.fromstring(block.decode("utf-8", "replace"))
            except ET.ParseError:
                continue
            its = {f: (g.findtext(f) or "").strip("\t\r\n ") for f in FIELDS}
            its["name"] = " ".join(its["name"].split())
            folder = os.path.dirname(path)
            for f in ("image", "marquee", "path"):
                its[f] = os.path.normpath(os.path.join(folder, its[f])) if its[f] else ""
            if console + "/" + file not in out or its["hidden"] != "true":
                out[console + "/" + file] = its
    return out


TAG = re.compile(r"\s*[(\[][^)\]]*[)\]]")


def title(name):
    """as one says it: "Last Story, The (USA)" is The Last Story"""
    clean = re.sub(r"\s+: ", ": ", TAG.sub("", name).strip() or name)
    return re.sub(r"^(.+?), (The|A|An)(?= - |: |$)", r"\2 \1", clean)


def full_names(path=SYSTEMS):
    """{"gbc": "Game Boy Color"}"""
    found = {}
    for block in re.findall(rb"<system>.*?</system>", playlog.read(playlog.real(path)), re.S):
        a, b = re.search(rb"<name>([^<]*)</name>", block), re.search(rb"<fullname>([^<]*)</fullname>", block)
        if a and b:
            name = playlog.text(b.group(1).strip())
            found[playlog.text(a.group(1).strip())] = (
                "NES"
                if name == "Nintendo Entertainment System"
                else name.replace("Nintendo Entertainment System", "Nintendo")
            )
    return found


# ---- all of it


def of_devices(year):
    """([(play, name)], [Game], {key: the years of its totals}) that mobile devices have left here"""
    plays, totals, years = [], [], collections.defaultdict(set)
    for path in glob.glob(glob.escape(playlog.real(playlog.DEVICES)) + "/*.json"):
        # a second file of the same device, which Syncthing keeps when both sides have changed it
        if ".sync-conflict-" in os.path.basename(path):
            continue
        said = playlog.load(path[len(playlog.accent.ROOT) :])
        if not isinstance(said, dict):
            continue
        rows = lambda key: said[key] if isinstance(said.get(key), list) else ()
        for x in rows("plays"):
            if isinstance(x, dict) and (p := from_log(x, year)):
                plays.append((p, str(x.get("name") or "")))
        for t in rows("totals"):
            try:
                key = "%s/%s" % (t["game"].split("/")[0], playlog.stem(t["game"].split("/", 1)[1]))
                name, seconds = str(t["name"] or ""), max(0, int(t["minutes"])) * 60
                if seconds < SHORT:
                    continue
                years[key].add(int(t.get("year", 0)))
                if year is None or int(t["year"]) == year:
                    # how often it was started nobody has said
                    totals.append(Game(key, name, seconds, 0))
            except (KeyError, TypeError, ValueError, OverflowError, IndexError, AttributeError):
                pass
    return plays, totals, years


class Known(NamedTuple):
    """all that is known of the games of a year, before it is put together"""

    games: dict  # {key: [seconds, starts, is there more, name, how many seconds more at most]}
    plays: list  # Play with a date
    only: set  # keys of games that were played in no other year
    new: set  # that were never played before this one
    old: set  # that were
    moments: dict  # {key: [(start, end)]}: when it was played last before the log, and then every play in it
    unseen: set  # keys of which the menu has counted plays in this year that nobody saw: the log was off for a while
    missing: dict  # {key: seconds at most} of games that can have been played in this year, too
    devices: list  # Play or Game, of a mobile device
    unsure: set  # keys of which some plays have no date: a device said only how long, or the clock was wrong
    logged: int  # how many plays of this year the log has


def set_right(t):
    """not of a time in which the box did not know what day it is"""
    return t is not None and t.tm_year >= int(playlog.SET)


def long_at_most(play):
    """seconds. When nobody could see whether somebody played, it was on for so long"""
    return play.seconds if play.seconds is not None else min(LONG, int(time.mktime(play.end) - time.mktime(play.start)))


def collect(year, born=births):
    """Known"""
    log = playlog.plays()
    before = playlog.load(playlog.BEFORE)
    if not isinstance(before, dict):
        before = snapshot(playlog.began())
    games, plays = {}, []

    def put(play, times=1, more=False, name="", most=0):
        """times: how often it was started. The time of several starts belongs to no one day. most: how much longer it
        can have been, at most"""
        its = games.setdefault(play.game, [0, 0, False, "", 0])
        its[0] += play.seconds or 0
        its[1] += times
        its[2] |= more or play.seconds is None
        its[3] = name or its[3]
        its[4] += most
        if play.end:
            plays.append(play if times == 1 else play._replace(seconds=None))

    before = {
        k: [tuple(s) for s in v.get("said") or ()] + [v.get("name", "")]
        for k, v in before.items()
        if isinstance(v, dict)
    }
    # a game that came this year has no plays of an earlier one. Only asked where it matters, and never believed when it
    # was played before it came
    doubts = [
        k
        for k, (*said, _) in before.items()
        if year is not None and any(more for _, _, more in from_totals(k, said, year))
    ]
    its = cards(doubts) if doubts else {}
    asks = {p for c in its.values() for p in (c["path"], os.path.dirname(c["path"]), c["image"], c["marquee"]) if p}
    dates = born(sorted(asks)) if asks else {}
    only, old, moments = set(), set(), collections.defaultdict(list)
    counted = collections.defaultdict(lambda: [0, 0, 0])  # {key: [starts, seconds, how many of the log]}
    missing = {}
    tested, lost = set(), collections.Counter()  # {key: seconds of plays that have a wrong date}
    for key, (*said, name) in before.items():
        b = came(its[key], dates) if key in its else ""
        b = b if said and b <= said[0][2] else ""
        for play, times, more in from_totals(key, said, year, b):
            put(play, times, more, name)
        if most := most_in(said, year, b):
            if key in games:
                games[key][2], games[key][4] = True, most
            else:
                missing[key] = most
        if year is not None and only_then(said, year, b):
            only.add(key)
        if not said:
            continue
        counted[key] = [*said[-1][:2], 0]
        # started and left at once, or a test: that was no play. Two that were hardly one are neither this nor that
        if said[-1][1] < SHORT:
            tested.add(key)
        if said[-1][1] < SHORT * max(1, said[-1][0]):
            continue
        some = [last for times, _, last, _ in said if times]
        ends = [end for last in some if set_right(end := when(last))]
        if len(ends) < len(some):
            lost[key] += 0
        if ends:
            moments[key].append((ends[-1], ends[-1]))
        if year is not None and any(its_year(end) < year for end in ends):
            old.add(key)
    others, totals, years = of_devices(year)
    if year is not None:
        old |= {key for key, its in years.items() if any(0 < y < year for y in its)}
    for play, _ in of_devices(None)[0]:
        if set_right(play.start):
            moments[play.game].append((play.start, play.end))
            if year is not None and its_year(play.start) < year:
                old.add(play.game)
    logged, first = [], {}  # (play, is it of this year?); {key: the year in which it stands there first}
    for line in log:
        if isinstance(line.get("game"), str) and "/" in line["game"]:
            console, _, file = line["game"].partition("/")
            its = counted[console + "/" + playlog.stem(file)]
            its[0] += 1
            a, b = (when(line.get(k), playlog.FORM) for k in ("start", "end"))
            its[1] += time.mktime(b) - time.mktime(a) if a and b else 0
            its[2] += 1
        if not (play := from_log(line, None)):
            continue
        logged.append((play, year is None or its_year(play.start) == year))
        if set_right(play.start):
            moments[play.game].append((play.start, play.end))
            first[play.game] = min(first.get(play.game, 9999), its_year(play.start))
            if year is not None and its_year(play.start) < year:
                old.add(play.game)
        else:
            lost[play.game] += long_at_most(play) if year is not None else 0
        if logged[-1][1]:
            put(play, name=str(line.get("name") or ""), most=long_at_most(play) - (play.seconds or 0))
    new = set()
    if year is not None:
        nowhere = lambda key: key not in before or key in tested
        new = (only | {key for key, y in first.items() if y == year and nowhere(key)}) - old - set(years) - set(lost)
        only = (only | {p.game for p, _ in logged if p.game not in before}) - {p.game for p, mine in logged if not mine}
        only -= old
    for play, name in others:
        put(play, name=name, most=long_at_most(play) - (play.seconds or 0))
    for t in totals:
        put(Play(t.key, t.seconds), 0, True, t.name)
    for key, seconds in lost.items():
        if key in games and seconds:
            games[key][2] = True
            games[key][4] += seconds
    unseen = set()
    for key, (starts, seconds) in not_seen(counted, year).items():
        if key in games:
            unseen.add(key)
            games[key][2] = True
            games[key][4] += seconds
        else:
            missing[key] = missing.get(key, 0) + seconds
    missing = {key: s for key, s in missing.items() if key not in games}
    devices, mine = [p for p, _ in others] + totals, sum(mine for _, mine in logged)
    return Known(games, plays, only, new, old, moments, unseen, missing, devices, set(years) | set(lost), mine)


def not_seen(counted, year):
    """{key: (starts, seconds at most)} that the menu has counted since the log began, and the log does not have: it was
    off for a while. The menu counts a start that was over at once, too, and the time that a game needs to come and go"""
    out, began = {}, when(playlog.began())
    if began is None or year is not None and its_year(began) > year:
        return out
    for console, path in playlog.lists().items():
        if console in playlog.NOT_GAMES:
            continue
        for file, _, times, seconds, last in playlog.rows(playlog.read(path)):
            key = "%s/%s" % (console, file)
            starts, known, logged = counted[key] if key in counted else (0, 0, 0)
            more, longer = times - starts, seconds - known
            if more <= 0 or seconds and longer <= BRIEF + 15 * logged + playlog.LEAST * more:
                continue
            if year is None or (last := when(last)) and its_year(last) >= year:
                out[key] = more, int(min(more * LONG, longer) if seconds else more * LONG)
    return out


def snapshot(first):
    """the lists as they are, when nobody has written down yet what they said before the log. first: when that begins"""
    out = {}
    for console, path in playlog.lists().items():
        if console in playlog.NOT_GAMES:
            continue
        for file, name, times, seconds, last in playlog.rows(playlog.read(path)):
            if times and last and last < first:
                out["%s/%s" % (console, file)] = {"name": name, "said": [(times, seconds, last, last)]}
    return out


def night_of(plays):
    """the play that ended latest, by the clock: 4 in the morning is later than 11 in the evening"""
    late = [
        (p.end.tm_hour + 24 * (p.end.tm_hour < EARLY), p.end.tm_min, p)
        for p in plays
        if not p.left and (p.end.tm_hour >= LATE or p.end.tm_hour < EARLY)
    ]
    return max(late, key=lambda r: r[:2])[2] if late else None


def evening(play):
    """the day a play belongs to: what begins or ends before 6 in the morning is still the evening before"""
    t = play.start or play.end
    return time.localtime(time.mktime(t) - EARLY * 3600)


def without_pause(play):
    return time.mktime(play.end) - time.mktime(play.start) - play.seconds <= 120


def day_of(play):
    """the same as one moment for all plays of a day"""
    t = evening(play)
    return time.localtime(time.mktime((*t[:3], 12, 0, 0, 0, 0, -1)))


def ranked(rows, unknown=(0, 0)):
    """(1: by time or 2: by number, [(name, seconds, games)]): the first, the second and so on, as far as each place is
    sure. rows: [(name, seconds, games, how many seconds more it can be)]. unknown: seconds and games that can belong to
    any of them. By number only when the time does not say something else"""
    for at in (1, 2):
        by, sure = sorted(rows, key=lambda r: (-r[at], -r[3 - at], r[0])), []
        for i, r in enumerate(by):
            rest = max((o[at] + (o[3] if at == 1 else 0) for o in by[i + 1 :]), default=0) + unknown[at - 1]
            if r[at] <= rest or at == 2 and any(o[1] > r[1] for o in by[i + 1 :]):
                break
            sure.append(tuple(r[:3]))
        if sure:
            return at, tuple(sure)
    return 0, ()


def year_of(now=None):
    """the year that is shown: in January still the last one"""
    return time.localtime((time.time() if now is None else now) - 31 * 86400).tm_year


def in_a_row(days):
    """(first, last, how many) of the longest run of days, of struct_times; None without two"""
    best, run = None, []
    for t in sorted(days, key=time.mktime):
        n = datetime.date(*t[:3]).toordinal()
        run = [*run, (n, t)] if run and n - run[-1][0] == 1 else [(n, t)]
        if len(run) > 1 and (best is None or len(run) > best[2]):
            best = run[0][1], run[-1][1], len(run)
    return best


def back_again(times, year):
    """(key, days, when) of the game that was away the longest and was played again in this year. Between two that are
    known there was none: the menu says when a game was played last, and from then on the log knows each"""
    best = None
    for key, all_ in times.items():
        all_ = sorted(all_, key=lambda t: time.mktime(t[0]))
        for (_, end), (start, _) in zip(all_, all_[1:]):
            days = int((time.mktime(start) - time.mktime(end)) / 86400)
            if days >= AWAY and (year is None or its_year(start) == year) and (best is None or days > best[1]):
                best = key, days, start
    return best


# words that say nothing of a series when they stand alone: many games have them
COMMON = set(
    "adventure adventures another arcade attack back ball battle best black blue boy bros brother brothers championship city classic classics club "
    "collection cup dark dash day deluxe disc double dragon dream dreams edition episode evil extreme fighter fighters final fire football force "
    "forever fun game games gold golden golf grand great hero heroes hunter international island journey jump junior king kings knight land last "
    "league legend legends life light little live lost love magic man master masters mega mini minigames monster moon mystery new night "
    "ninja one online open pack part party pinball planet plus power pro puzzle quest race racer racing red remix returns revenge rising "
    "road robot rock run rush saga secret shadow silver simulator skate soccer soul space special speed star stars story street strike "
    "super team tennis time tour tournament trilogy turbo two ultimate ultra uncut universe version volume war warrior warriors wars "
    "way white wild wing wings world worlds year zero zone".split()
)
SMALL = set(
    "a an and at by for from in it of on or the to vs with de der die du el la le und et y i ii iii iv v vi vii viii ix x dx hd jr mr dr".split()
)


def series(games):
    """the name that most of these games share, when it is that of a series: found in their names, not in a list of
    ours. One word alone could be chance ("Dragon"), and so could two that many games have: then most of those games have
    to be of the same makers too"""
    by = collections.defaultdict(dict)
    for g in games:
        said = re.findall(r"[^\W_]+(?:['\u2019][^\W\d_]+)?", g.name)
        plain = [genres.plain(w) for w in said]
        for a in range(len(said)):
            for b in range(a + 1, min(a + 5, len(said)) + 1):
                some = plain[a:b]
                edge = some[0], some[-1]
                if any(w in SMALL or w.isdigit() for w in edge) or some[0] in ("super", "new"):
                    continue
                if b - a > 1 or len(some[0]) > 2 and some[0] not in COMMON:
                    by[" ".join(some)].setdefault(g.key, (g, " ".join(said[a:b])))
    best = None
    for name, its in by.items():
        # three discs of one game are one game
        discs = collections.defaultdict(list)
        for g, _ in its.values():
            discs[genres.plain(g.name)].append(g)
        them = [
            max(gs, key=lambda g: g.seconds)._replace(seconds=sum(g.seconds for g in gs), more=sum(g.more for g in gs))
            for gs in discs.values()
        ]
        if len(them) < 3:
            continue
        made = [m for g in them if (m := maker(g))]
        share = max(collections.Counter(w for m in made for w in m).values(), default=0) / len(them)
        chance = " " not in name or all(w in COMMON or w in SMALL or w.isdigit() for w in name.split())
        # a series has gone from one house to the next now and then
        if share < 0.6 if chance else len(made) >= 3 and share < 0.4:
            continue
        rank = len(them), sum(g.seconds for g in them) > 0, len(name)
        if best is None or rank > best[0]:
            spelled = collections.Counter(s for _, s in its.values()).most_common(1)[0][0]
            best = rank, Series(spelled, tuple(sorted(them, key=lambda g: -g.seconds)), sum(g.seconds for g in them))
    return best[1] if best else None


def maker(game):
    """who made it and who sold it, by the first letters of their names: "Squaresoft" and "Square Enix" are of one house"""
    no = "enter softw games inter studi corpo compa limit produ japan ameri europ digit creat the ltd inc llc plc gmbh corp pte pty spa srl and team group media works labs".split()
    return {
        w[:5]
        for m in game.makers
        for w in re.findall(r"[a-z0-9]{3,}", genres.plain(m))
        if w[:5] not in no and w not in no
    }


def company(plays, known):
    """how often somebody played along; only the log knows that. known: of how many plays, when it knows all"""
    together = [p for p in plays if p.pads > 1]
    if not together:
        return None
    by = collections.Counter()
    for p in together:
        by[p.game] += p.seconds or 1
    return Company(len(together), known, sum(p.seconds or 0 for p in together), by.most_common(1)[0][0])


def load(folder=EXTRAS):
    """{NAME: module} of the files in extras/. One that is broken is left out: the show goes on without it"""
    found = {}
    for path in sorted(glob.glob(glob.escape(folder) + "/*.py")):
        try:
            spec = importlib.util.spec_from_file_location("extra_" + os.path.basename(path)[:-3], path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            found[module.NAME] = module
        except Exception as e:
            print("extras: %s: %r" % (os.path.basename(path), e), file=sys.stderr)
    return found


_extras = None


def extras():
    global _extras
    _extras = load() if _extras is None else _extras
    return _extras


def ask(name, what, *a):
    """what a file in extras/ says to this, or None"""
    try:
        return getattr(extras()[name], what)(*a)
    except AttributeError as e:
        if hasattr(extras()[name], what):
            print("extras: %s: %r" % (name, e), file=sys.stderr)
    except Exception as e:
        print("extras: %s: %r" % (name, e), file=sys.stderr)
    return None


def two(name, what, y):
    """the same, when it is what it should be: two words or lines"""
    said = ask(name, what, y)
    good = isinstance(said, (tuple, list)) and len(said) == 2 and all(isinstance(s, str) and s for s in said)
    return tuple(said) if good else None


def begin(year):
    """what takes long begins before the show is made: {NAME: what it gave}"""
    return {name: ask(name, "begin", year) for name in extras()}


def work_out(year, begun=None, born=births, whole=None):
    """the Year. whole: None decides by itself whether there is enough for a year. begun: what begin() gave"""
    known = collect(year if not whole else None, born)
    games, plays = known.games, known.plays
    its = cards({*games, *known.missing})
    shut = set(
        re.split(
            r"[;,]", setting("HiddenSystems", playlog.real("/userdata/system/configs/emulationstation/es_settings.cfg"))
        )
    )
    names = {**{key: "" for key in known.missing}, **{key: g[3] for key, g in games.items()}}
    for key, name in names.items():
        if (
            key in PROGRAMS
            or key.split("/")[0] in shut | playlog.NOT_GAMES
            or its.get(key, {}).get("hidden") == "true"
            or (its.get(key, {}).get("name") or name).startswith("ZZZ(notgame)")
        ):
            games.pop(key, None)
            known.missing.pop(key, None)
    sure = sum(g[0] > 0 for g in games.values())
    if whole is None and sure < FEW:
        every = work_out(year, begun, born, True)
        if sum(g.seconds > 0 for g in every.games) > sure:
            return every
    out, full = [], full_names()
    for key, (seconds, times, open_, name, more) in games.items():
        card = its.get(key, {})
        born_ = card.get("releasedate", "")[:4]
        said = title(card.get("name") or name or key.split("/")[1])
        there = lambda p: p if p and os.path.exists(p) else ""
        out.append(
            Game(
                key,
                playlog.clean(said),
                int(seconds),
                times,
                open_,
                there(card.get("image", "")),
                there(card.get("marquee", "")),
                int(born_) if born_.isdigit() and born_ > "1950" else 0,
                genres.family(card.get("genre", "")) or "music" * is_guitar(said),
                tuple(w.lower() for w in (card.get("developer"), card.get("publisher")) if w),
                " ".join(card.get("developer", "").split()),
                full.get(key.split("/")[0], key.split("/")[0]) if key.split("/")[0] not in NOT_CONSOLES else "",
                int(more),
            )
        )
    out.sort(key=lambda g: (-g.seconds, -g.times, g.name))
    plays = sorted((p for p in plays if p.game in games), key=lambda p: time.mktime(p.end))
    names = {g.key: g.name for g in out}
    boxes = {}
    for g in out:
        if g.console not in NOT_CONSOLES:
            b = boxes.setdefault(g.console, [0, 0, 0])
            b[0] += g.seconds
            b[1] += 1
            b[2] += g.more
    days = {}
    for p in plays:
        d = days.setdefault(time.strftime("%Y%m%d", evening(p)), [evening(p), [], 0, 0])
        d[1] += [names[p.game]] * (names[p.game] not in d[1])
        d[2] += p.seconds or 0
        d[3] += long_at_most(p) if p.seconds is None and p.start else 0
    day = max(
        days.values(),
        key=lambda d: (d[2] >= 3600, len(d[1]), d[2]) if len(days) < 20 else (d[2], len(d[1])),
        default=None,
    )
    # an evening of which nobody knows how long it was played can have been longer
    if (
        day
        and (len(days) >= 20 or len(day[1]) < 2)
        and any(d is not day and d[2] + d[3] > day[2] for d in days.values())
    ):
        day = None
    late = night_of(plays)
    # in one go: only the log knows that
    long = max(
        (p for p in plays if p.pads and p.seconds and without_pause(p)),
        key=lambda p: p.seconds,
        default=None,
    )
    kinds, months = {}, [0] * 12
    for g in out:
        if g.family:
            k = kinds.setdefault(g.family, [0, 0])
            k[0] += g.seconds
            k[1] += 1
    seconds = sum(g.seconds for g in out)
    for d in days.values():
        months[d[0].tm_mon - 1] += d[2]
    key_of = lambda o: o.game if isinstance(o, Play) else o.key
    away = [o for o in known.devices if key_of(o) in games]
    pocket = [o for o in away if key_of(o).split("/")[0] in POCKET]
    more = sum(g.more for g in out) + sum(known.missing.values())
    # when it is not known of all of the time, the first month has to be ahead by more than that
    a, b = sorted(months)[:-3:-1]
    monthly = not whole and a - b > seconds - sum(months) + more and sum(months) >= 0.6 * (seconds + more)
    began = when(playlog.began()) if not whole else None
    since = began is not None and its_year(began) == year  # then all that was not seen was in this year
    unsure = known.unseen | known.unsure
    found = Year(
        year,
        bool(whole),
        tuple(out),
        tuple(plays),
        ranked([(full.get(c, c), *b) for c, b in boxes.items()], (sum(known.missing.values()), len(known.missing)))[1],
        len(boxes),
        seconds,
        more,
        tuple(day[:3]) if day and (len(day[1]) > 1 or day[2] >= 1800) else None,
        tuple(sorted((d[0].tm_yday, d[2]) for d in days.values())),
        (late.end, names[late.game]) if late else None,
        long,
        max((p.pads for p in plays), default=0),
        tuple(sorted(((k, s, n) for k, (s, n) in kinds.items()), key=lambda k: (-k[1], -k[2], k[0]))),
        series(out),
        frozenset(known.only & set(games)),
        frozenset(k for k in known.new if k in games and (since or k not in known.unseen)),
        frozenset(known.old & set(games)),
        tuple(months) if monthly else (),
        in_a_row({time.mktime(d): d for p in plays if not p.left for d in [day_of(p)]}.values()),
        back_again({k: v for k, v in known.moments.items() if k in games and k not in unsure}, None if whole else year),
        company(plays, known.logged if not away and not more and known.logged == sum(g.times for g in out) else 0),
        away=(sum(o.seconds or 0 for o in away), len({key_of(o) for o in away}), sum(o.seconds or 0 for o in pocket))
        if away
        else (),
        unsure=frozenset(unsure & set(games)),
        missing=len(known.missing),
    )
    said = {name: ask(name, "facts", found, (begun or {}).get(name)) for name in extras()}
    found = found._replace(extras={name: what for name, what in said.items() if what})
    return found._replace(kind=kind_of(found))


# ---- what kind of player


class Kind(NamedTuple):
    name: str
    line: str
    bars: tuple  # ((what, 0 to 10), ...)


def clock(t):
    from forest import settings

    return settings.clock(t)


# {family: (who that is, what is said to most of the time)}: when more than half of it went there
BY_FAMILY = {
    "racing": ("The Racer", "%s of your time on the road"),
    "sports": ("Team Captain", "%s of your time on the field"),
    "fighting": ("The Challenger", "%s of your time in the ring"),
    "platform": ("The Jumper", "%s of your time in the air"),
    "shooter": ("Sharpshooter", "%s of your time on target"),
    "role": ("The Hero", "%s of your time saving worlds"),
    "quest": ("The Explorer", "%s of your time off the map"),
    "music": ("Rock Star", "%s of your time on stage"),
    "party": ("Party Animal", "%s of your time at the party"),
    "puzzle": ("The Thinker", "%s of your time lost in thought"),
    "strategy": ("The Strategist", "%s of your time making plans"),
    "sim": ("The Mayor", "%s of your time in another life"),
    "arcade": ("Arcade Kid", "%s of your time, and no coins"),
    "action": ("Action Star", "%s of your time in the thick of it"),
}
KINDS = (
    "The Host",
    "Trophy Hunter",
    "Night Owl",
    "Early Bird",
    "Marathon Runner",
    "One True Love",
    *(name for name, _ in BY_FAMILY.values()),
    "Pocket Player",
    "Weekend Hero",
    "The Regular",
    "The Taster",
    "Time Traveler",
    "The Collector",
    "All-Rounder",
    "Player One",
)


def long(seconds):
    """2 h 11 min, or 48 min; to the nearest one, so that the parts add up"""
    h, m = divmod(round(seconds / 60), 60)
    return (
        "%s h" % format(h, ",") * (h > 0)
        + " " * (h > 0 and m > 0 and h < 100)
        + "%d min" % m * (h == 0 or m > 0 and h < 100)
    )


def percent(part_, whole):
    """as a word: not 100 when it is a little less"""
    n = 100 if part_ >= whole else min(99, round(100 * part_ / whole))
    return "%d%%" % n if n else "under 1%"


def part_of(some, whole, more):
    """the same when there may be more; None when that would change the number"""
    said = percent(some, whole)
    return said if percent(some, whole + more) == said == percent(some + more, whole + more) else None


def is_guitar(name):
    return re.sub(r"\W", "", name).lower().startswith(GUITAR)


def kind_of(y):
    """the first that is true. The line under it is short, and true too"""
    if not y.games:
        return None
    top = y.games[0]
    dated = [p for p in y.plays if not p.left]
    late = sum(p.end.tm_hour < EARLY for p in dated) / len(dated) if dated else 0  # after midnight
    early = sum(bool(p.start) and 5 <= p.start.tm_hour < 9 for p in dated) / len(dated) if dated else 0
    free = sum(evening(p).tm_wday >= 5 for p in dated) / len(dated) if dated else 0
    full = [p for p in y.plays if p.pads >= 3]
    logged = [p for p in y.plays if p.pads]
    ages = [g.born for g in y.games if g.born]
    middle = sorted(ages)[len(ages) // 2] if ages else 0
    starts = sum(g.times for g in y.games)
    each = (y.seconds + y.more) / len(y.games)
    most = y.families[0] if y.families else ("", 0, 0)
    pocket = sum(g.seconds for g in y.games if g.console in POCKET) + (y.away[0] - y.away[2] if y.away else 0)
    special = next((k for name in y.extras if name in extras() and (k := two(name, "kind", y))), None)
    # with all the time that nobody knows of: it has to be true then, too
    most_time, others = y.seconds + y.more, y.more - sum(g.more for g in y.games if g.family == most[0])
    if len(logged) >= 5 and len(full) >= 0.3 * len(logged):
        name, line = "The Host", "There is always one more controller"
    elif special:
        name, line = special
    elif len(dated) >= 5 and late >= 0.4:
        name, line = "Night Owl", "One more level, at %s" % clock(y.night[0])
    elif len(dated) >= 5 and early >= 0.4:
        name, line = "Early Bird", "Pressed Start before breakfast"
    elif y.longest and y.longest.seconds >= 4 * 3600:
        name, line = "Marathon Runner", "%d hours in one go" % (y.longest.seconds // 3600)
    elif len(y.games) >= 3 and y.seconds and top.seconds >= 0.6 * (most_time - top.more):
        name, line = "One True Love", "The other games: just friends"
    elif most[2] >= 2 and most[1] > 0.5 * (y.seconds + others):
        name, line = BY_FAMILY[most[0]]
        line %= part_of(most[1], y.seconds, y.more) or "Most"
    elif top.family and len(y.games) >= 2 and y.seconds and top.seconds >= 0.4 * y.seconds:
        name, line = BY_FAMILY[top.family][0], "%s and friends" % top.name
    elif y.seconds and len(y.games) >= 3 and pocket >= 0.6 * most_time:
        name, line = "Pocket Player", "Small screens, big games"
    elif len(y.games) >= 8 and each < 1800:
        name, line = "The Taster", "%s games, a bite of each" % format(len(y.games), ",")
    elif len(ages) >= 3 and middle <= 1996:
        name, line = "Time Traveler", "Stuck in %d, on purpose" % middle
    elif len(dated) >= 8 and free >= 0.7:
        name, line = "Weekend Hero", "Saturday, Sunday, and again"
    elif y.streak and y.streak[2] >= 7:
        name, line = "The Regular", "%d days in a row" % y.streak[2]
    elif len(y.games) >= 30:
        name, line = "The Collector", "Gotta play them all, one day"
    elif len(y.families) >= 3:
        name, line = "All-Rounder", "A bit of everything, please"
    else:
        name, line = "Player One", "Always ready for one more round"
    level = lambda v, most: max(1, min(10, round(10 * (v / most) ** 0.5)))
    bars = [("Curiosity", level(len(y.games), 60))]
    if y.seconds:
        bars.append(("Devotion", level(top.seconds, 100 * 3600)))
    if starts and y.seconds:
        bars.append(("Patience", level(sum(g.seconds for g in y.games if g.times) / starts, 2 * 3600)))
    if len(dated) >= 3:
        bars.append(("Sleep", max(1, 10 - round(late * 9))))
    if len(logged) >= 3:
        bars.append(("Company", level(sum(p.pads for p in logged) / len(logged) - 0.8, 3.2)))
    return Kind(name, line, tuple(bars[:4]))
