"""Melee over the network with Slippi: how many matches, how many were won, and who fought whom most. Read from the replays that Slippi keeps."""

import glob
import json
import os
import struct
import time
from typing import NamedTuple

import facts as year
import playlog

NAME = "slippi"
FOLDER = "/userdata/system/slippi"
TIME, MOST = 1.5, 4000  # seconds, and files: some have thousands
FIGHTERS = (
    "Mario,Fox,Captain Falcon,Donkey Kong,Kirby,Bowser,Link,Sheik,Ness,Peach,Ice Climbers,Ice Climbers,Pikachu,Samus,Yoshi,Jigglypuff,Mewtwo,Luigi,Marth,Zelda,Young Link,Dr. Mario,"
    "Falco,Pichu,Game & Watch,Ganondorf,Roy"
).split(",")


class Matches(NamedTuple):
    number: int
    won: object  # None when the files do not say
    me: str
    them: str
    more: bool = False  # there are more of them


def ubjson(data, at=0):
    """the little that Slippi writes at the end of a match: (value, where it ends)"""
    kind, at = data[at : at + 1], at + 1
    if kind == b"{":
        out = {}
        while data[at : at + 1] != b"}":
            if not data[at : at + 1]:
                raise ValueError
            key, at = _word(data, at)
            out[key], at = ubjson(data, at)
        return out, at + 1
    if kind == b"S":
        return _word(data, at)
    for mark, form in ((b"U", ">B"), (b"i", ">b"), (b"I", ">h"), (b"l", ">i"), (b"L", ">q")):
        if kind == mark:
            n = struct.calcsize(form)
            return struct.unpack(form, data[at : at + n])[0], at + n
    raise ValueError(kind)


def _word(data, at):
    n, at = ubjson(data, at)
    return data[at : at + n].decode("utf-8", "replace"), at + n


def match(path):
    """({code: (port, fighter)}, places by port or None) of a file of Slippi's"""
    with open(path, "rb") as f:
        head = f.read(2048)
        size = f.seek(0, 2)
        f.seek(max(0, size - 4096))
        tail = f.read()
    at = tail.rfind(b"U\x08metadata{")
    said, _ = ubjson(tail, at + 10)
    players = {}
    for port, its in said["players"].items():
        fighters = its.get("characters") or {}
        players[(its.get("names") or {}).get("code") or port] = (
            int(port),
            max(fighters, key=fighters.get) if fighters else "",
        )
    sizes = (
        {head[i]: struct.unpack(">H", head[i + 1 : i + 3])[0] for i in range(17, 16 + head[16], 3)}
        if head[15:16] == b"\x35"
        else {}
    )
    long = sizes.get(0x39, 0)
    end = tail[at - long - 1 : at]
    return players, struct.unpack("4b", end[3:7]) if long >= 6 and end[:1] == b"\x39" else None


def matches(number, folder=FOLDER):
    """number: the year, or None for all"""
    files = sorted(
        (
            p
            for p in glob.glob(
                glob.escape(os.path.join(playlog.real(folder), "home", "Slippi")) + "/**/Game_*.slp", recursive=True
            )
            if number is None or (t := year.when(os.path.basename(p)[5:20])) and year.its_year(t) == number
        ),
        key=os.path.basename,
        reverse=True,
    )
    mine = None
    for path in glob.glob(glob.escape(playlog.real(folder)) + "/**/user.json", recursive=True) if files else ():
        try:
            # nothing else of it is kept
            with open(path, encoding="utf-8") as f:
                mine = json.load(f).get("connectCode") or mine
        except (OSError, ValueError, AttributeError):
            pass
    me, them, won, known, number, more, end = {}, {}, 0, 0, 0, len(files) > MOST, time.monotonic() + TIME
    for path in files[:MOST]:
        if time.monotonic() > end:
            more = True
            break
        try:
            players, places = match(path)
        except (OSError, ValueError, KeyError, IndexError, struct.error, RecursionError, AttributeError):
            continue
        if len(players) != 2 or mine not in players:
            continue
        port, fighter = players.pop(mine)
        ((_, other),) = players.values()
        number += 1
        if fighter:
            me[fighter] = me.get(fighter, 0) + 1
        if other:
            them[other] = them.get(other, 0) + 1
        if places and max(places) > 0:
            known += 1
            won += places[port] == 0
    name = lambda said: (
        FIGHTERS[int(max(said, key=said.get))]
        if said and max(said, key=said.get).isdigit() and int(max(said, key=said.get)) < len(FIGHTERS)
        else ""
    )
    return (
        Matches(number, won if known == number and not more else None, name(me), name(them), more)
        if number and name(me) and name(them)
        else None
    )


def facts(y, begun):
    return matches(None if y.whole else y.number)


def game(g):
    """is it this one? The same game stands in the menu under more than one name"""
    return "smash bros. melee" in g.name.lower() or g.key.split("/")[1] in ("Slippi", "20XX")


def words(y):
    m = y.extras[NAME]
    return "matches online: %s%d, won: %s" % ("at least " * m.more, m.number, "?" if m.won is None else m.won)


def rows(y):
    m = y.extras[NAME]
    if m.won is None:
        return [("%s MATCHES" % format(m.number, ","), "online" + ", at least" * m.more)]
    return [("1 WIN" if m.won == 1 else "%s WINS" % format(m.won, ","), "of %s online" % format(m.number, ","))]


def picture(y):
    """who against whom. Drawn where the cover would be: 0 to 880 of 1920"""
    from PyQt5 import QtGui

    from kit import C, P, Qt, back, part, say, shake, small, star, word
    from pages import CREAM, INK, ORANGE, RED, YELLOW

    m = y.extras[NAME]
    me, them, vs = word(m.me.upper(), 170, 700), word(m.them.upper(), 170, 700), word("VS", 186)

    def half(p, colour, *points):
        p.setPen(QtGui.QPen(C(INK), 14, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(C(colour))
        p.drawPolygon(QtGui.QPolygonF([P(*q) for q in points]))
        p.setPen(Qt.NoPen)

    def draw(p, t):
        e = back(t / 0.4, 1.1)
        dx, dy = shake(t - 0.75, 26)
        p.save()
        p.translate(dx, dy)
        p.translate(-1000 * (1 - e), 0)
        half(p, ORANGE, (50, 80), (860, 80), (860, 390), (50, 650))
        say(p, me, 96, 262, CREAM, shade=INK)
        small(p, "you", 100, 336, 54, INK)
        p.translate(1000 * (1 - e), 1100 * (1 - e))
        half(p, "#2447E8", (50, 690), (860, 430), (860, 940), (50, 940))
        say(p, them, 814, 810, CREAM, shade=INK, align=1)
        small(p, "them", 810, 884, 54, CREAM, 1)
        p.restore()
        if t > 0.55:
            k = 1 + 3 * (1 - part((t - 0.55) / 0.2))
            p.save()
            p.translate(470 + dx, 508 + dy)
            p.rotate(-8)
            p.scale(k, k)
            for size, colour in ((176, INK), (158, YELLOW)):
                p.save()
                p.rotate(t * 10)
                p.setBrush(C(colour))
                p.drawPath(star(size, 12, 0.8))
                p.restore()
            say(p, vs, 0, vs.cap / 2, RED, shade=INK, align=0.5)
            p.restore()

    return draw
