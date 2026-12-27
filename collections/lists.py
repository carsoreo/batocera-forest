#!/usr/bin/env python3
"""Four entries for the system list of the games menu: Party Games, Guitar, Surprise Me and Online. Run on the box:

  lists.py check    what is in each list, and what "on" would change; changes nothing
  lists.py on       make or renew the lists and show them; closes the menu for some seconds if there is a change
  lists.py off      take the entries out of the menu; the lists stay, and the online games stay in Ports
  lists.py remove   the same, and delete the lists; one that you made, or added games to, stays with your games

Games you add to or take out of a list in the menu stay that way."""

import functools
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import gamelist, online as games_online, settings as chosen
from forest.menu_files import Job, as_text, read, together, write

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("FOREST_ROOT", "")  # goes before every path; the tests use a folder
ROMS, SYS = "/userdata/roms", "/userdata/system"
ES = SYS + "/configs/emulationstation"
LISTS, SETTINGS, CONF = ES + "/collections/custom-%s.cfg", ES + "/es_settings.cfg", SYS + "/batocera.conf"
# what we wrote; what "surprise" started
STATE, PICKS = SYS + "/collections/state.json", SYS + "/collections/picks.json"
TAKEN = SYS + "/collections/taken-out.json"  # stays when all of it is removed: "What you take out stays that way"
# what the menu shows of its own when its settings do not say: it leaves out what is as it comes
AUTO = "all,favorites"
RECENT = "recent"  # the menu's name for its list of the last games
PARTY, GUITAR, SURPRISE, ONLINE = NAMES = ("Party Games", "Guitar", "Surprise Me", "Online")
SHORT = dict(zip(NAMES, chosen.ALL["lists"].default))  # what a list is called in forest.json
# the menu's number for "rating, best first"; the others go by name
SORT = {PARTY: 3}
ENTRY = ROMS + "/ports/Surprise Me.sh"


def card(name, desc, art, **more):
    """what the ports' gamelist.xml says of an entry; art: how its pictures' names start"""
    return {
        "name": name,
        "desc": desc,
        "image": "./images/%s-tile.png" % art,
        "marquee": "./images/%s-marquee.svg" % art,
        "thumbnail": "./images/%s-tile.png" % art,
        **more,
    }


CARDS = {ENTRY: card(SURPRISE, "Starts a random game that is worth it.", "surprise")}
NEEDS = {}  # the online games: what has to be on the box for each
for file, *words in (
    (games_online.SLIPPI, "Slippi", "Melee with rollback, online and offline."),
    (games_online.BRAWL_ONLINE, "Project+ (Brawl Online)", "Project+ with rollback: ranked, unranked and rooms."),
    (games_online.BRAWLBACK, "Project+ (Brawlback)", "Project+ with rollback and automatic matchmaking."),
    (games_online.PACK, "20XX 5.0.2", "The Melee training pack."),
):
    path = "%s/ports/%s" % (ROMS, file)
    NEEDS[path] = games_online.PROGRAMS[file]
    # newer menus sort by this and do not show it; the one of Batocera 42 does not know it and goes by the name
    CARDS[path] = card(*words, games_online.ART[file], sortname="Online %d" % len(NEEDS))
# the same game without the network: an entry of its own, and the first of the party games
COUCH = ROMS + "/ports/" + games_online.COUCH
# best rating first, as Party Games is sorted
NEEDS[COUCH] = games_online.PROGRAMS[games_online.COUCH]
CARDS[COUCH] = card(
    "Project+",
    "Super Smash Bros. Brawl, faster. Up to 4 players, without the internet.",
    "projectplus",
    players="1-4",
    rating="1",
)


# ---- games


def key(name):
    """a name to compare by: no case, accents, signs or (USA) [!]"""
    name = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", unicodedata.normalize("NFKD", name)).casefold().replace("&", " and ")
    return "".join(c for c in name if c.isalnum())


def games(system):
    """the games of a system that the menu shows: {path: (name, most players, rating, last played)}"""
    return {path: said for path, said, _, hidden in rows(system) if not hidden}


_rows = {}  # {file: (its time and size, what is in it)}: one plan asks for the same lists up to 37 times


def rows(system):
    """[(path, (name, most players, rating, last played), favourite, hidden)] of all games of a system"""
    folder = "%s/%s" % (ROMS, system)
    file, found = ROOT + folder + "/gamelist.xml", []
    try:
        at = os.stat(file)
    except OSError:
        return found
    if file in _rows and _rows[file][0] == (at.st_mtime_ns, at.st_size, at.st_ino):
        return _rows[file][1]
    for g in gamelist.games(file):
        path = (g.findtext("path") or "").strip()
        if not path:
            continue
        path = os.path.normpath(os.path.join(folder, path)).replace(os.sep, "/")
        players = [int(n) for n in re.findall(r"\d+", g.findtext("players") or "")]
        try:
            rating = float(g.findtext("rating") or 0)
        except ValueError:
            rating = 0.0
        name = g.findtext("name") or os.path.splitext(os.path.basename(path))[0]
        said = (name, max(players, default=0), rating, g.findtext("lastplayed") or "")
        found.append((path, said, *((g.findtext(w) or "").strip() == "true" for w in ("favorite", "hidden"))))
    _rows[file] = (at.st_mtime_ns, at.st_size, at.st_ino), found
    return found


def favorites(system):
    """the games of a system that are favourites in the menu"""
    return [path for path, _, favorite, _ in rows(system) if favorite]


def systems():
    """the consoles that have a list of games. Not ports and Steam: what is there is a program as often as a game"""
    folder = ROOT + ROMS
    return (
        sorted(
            n
            for n in os.listdir(folder)
            if n not in ("ports", "steam", "flatpak", "moonlight")
            and os.path.isfile("%s/%s/gamelist.xml" % (folder, n))
        )
        if os.path.isdir(folder)
        else []
    )


def there(path):
    return os.path.exists(ROOT + path)


def lines(text):
    """the games in a list. The menu writes ./roms/... , from /userdata, and skips lines that start with # or 0"""
    found = [line.strip() for line in (text or "").splitlines()]
    return list(
        dict.fromkeys(
            os.path.normpath(os.path.join("/userdata", x)).replace(os.sep, "/") for x in found if x and x[0] not in "#0"
        )
    )


def best_of():
    """every game in the owner's "Best of" lists, once"""
    folder = ROOT + os.path.dirname(LISTS)
    names = (
        sorted(n for n in os.listdir(folder) if n.startswith("custom-Best of ") and n.endswith(".cfg"))
        if os.path.isdir(folder)
        else []
    )
    return list(dict.fromkeys(p for n in names for p in lines(read(os.path.dirname(LISTS) + "/" + n))))


GOOD, ENOUGH = 0.75, 10  # a rating of 0 to 1; fewer favourites than this are no choice


def good():
    """the games that are worth it, for Surprise Me and Party Games, as surprise_from in forest.json has it"""
    how = chosen.get("surprise_from")
    best = best_of() if how in ("auto", "best of") else []
    if best or how == "best of":
        return best
    if how in ("auto", "favorites"):
        found = [p for s in systems() for p in favorites(s) if p not in NEEDS]
        if how == "favorites" or len(found) >= ENOUGH:
            return found
    every = {p: g for s in systems() for p, g in games(s).items()}
    return [p for p, g in every.items() if g[2] >= GOOD] or list(every) if how in ("auto", "rated") else list(every)


def wishes():
    """what makes a party game: party.json beside this program, a choice made by hand. Your own party-own.json there has
    the same form, and each part of it (systems, most, always, never) counts in place of ours. No update touches it"""
    with open(os.path.join(HERE, "party.json"), encoding="utf-8") as f:
        wish = json.load(f)
    try:
        own = json.loads(read(SYS + "/collections/party-own.json") or "{}")
    except ValueError:
        own = {}
        print("party-own.json cannot be read: it is left out", file=sys.stderr)
    return {k: own[k] if isinstance(own, dict) and type(own.get(k)) is type(v) else v for k, v in wish.items()}


def wii_layouts():
    """the Wii games that are set up for a pad: without a line in batocera.conf the pad is a bare Remote, without shake
    or stick. None: real Remotes are used, and every game will do"""
    if re.search(r"(?m)^wii\.emulatedwiimotes=0\s*$", read(CONF) or ""):
        return None
    return set(re.findall(r'^wii\["(.+)"\]\.(?:controller_mode=side|use_pad_profiles=1)\s*$', read(CONF) or "", re.M))


def party(without=()):
    """Best first. A game that is worth it and has 3 or more players, or one of the short list in party.json, on a
    system where four pads work."""
    wish = wishes()
    best, layouts, found = set(good()), wii_layouts(), []
    for system in wish["systems"]:
        always, never = ({key(n) for n in wish[k].get(system, ())} for k in ("always", "never"))
        for path, (name, players, rating, _) in games(system).items():
            keys = {key(name), key(os.path.splitext(os.path.basename(path))[0])}
            if path in without or keys & never:
                continue
            if not keys & always and not (players >= 3 and path in best):
                continue
            if (
                system == "wii"
                and layouts is not None
                and re.sub("[=#]", "", os.path.basename(path)) not in layouts
                or not there(path)
            ):
                continue
            found.append((not keys & always, -rating, path not in best, name.casefold(), path, key(name)))
    one = {}
    # a game that is there twice: the better one
    for row in sorted(found, key=lambda r: (r[1], r[0], *r[2:])):
        one.setdefault(row[5], row)
    # the short list first, so that the limit does not cut it
    keep = sorted(one.values())[: wish["most"]]
    return [COUCH] * (ready(COUCH) and COUCH not in without) + [
        r[4] for r in sorted(keep, key=lambda r: (r[1], *r[3:]))
    ]


def guitar(without=()):
    found = [
        (name.casefold(), path)
        for system in ("ports", "ps2", "wii", "ps3", "xbox360", "psx", "nds")
        for path, (name, *_) in games(system).items()
        if key(name).startswith(("clonehero", "guitarhero")) and path not in without and there(path)
    ]
    return [path for _, path in sorted(found)]


def surprise(without=()):
    return [ENTRY] if ready(ENTRY) and ENTRY not in without else []


def ours(path):
    """is it our entry? Somebody may have a Slippi.sh of their own"""
    return "/".join(NEEDS[path].split("/")[:4]) in (read(path) or "") if path in NEEDS else there(path)


def ready(path):
    """does it start something? An entry of ours with its program, and Surprise Me with games to pick from"""
    return ours(path) and (there(NEEDS[path]) if path in NEEDS else bool(good()))


def online(without=()):
    return [p for p in NEEDS if ready(p) and p not in without and p != COUCH]


# ---- the lists


def merge(make, text, last):
    """(the new list, what to remember). text: the list as it is, or None. last: what was remembered. A line that we did
    not write was added by hand; one that is gone was taken out by hand, if its game is still there."""
    old, wrote, out = lines(text), last.get("wrote", []), set(last.get("out", []))
    if text is not None:
        out |= {p for p in wrote if p not in old and there(p)}
    out -= set(old)
    mine = [p for p in old if (p not in wrote or p in last.get("mine", [])) and not (make is online and p in NEEDS)]
    fresh = make(out)
    # the games' drive is not there: keep what we have
    if old and not set(fresh) - {COUCH}:
        fresh += [p for p in old if p not in mine and p not in NEEDS]
    new = fresh + [p for p in mine if p not in fresh]
    return new, {"wrote": new, "out": sorted(out), "mine": mine}


def state():
    try:
        found = json.loads(read(STATE) or "{}")
    except ValueError:
        found = {}
    return found if isinstance(found, dict) else {}


def taken():
    """what the owner had taken out of the lists, and which star of an online game, before all of it was removed"""
    try:
        found = json.loads(read(TAKEN) or "{}")
        names = lambda some: [p for p in some if isinstance(p, str)]
        return {"out": {n: names(o) for n, o in found["out"].items()}, "unmarked": names(found["unmarked"])}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {}


def waits(files, out, unmarked):
    """write that down, or take the file away when there is nothing"""
    found = {"out": {n: o for n, o in out.items() if o}, "unmarked": unmarked}
    text = json.dumps(found, indent=1) + "\n" if any(found.values()) else None
    if text != read(TAKEN):
        files[TAKEN] = text


def names_in(text):
    """the lists that es_settings.cfg shows"""
    root = ET.fromstring(text) if text and text.strip() else ET.Element("config")
    return next(
        (x.get("value", "") for x in root.iter("string") if x.get("name") == "CollectionSystemsCustom"), ""
    ).split(",")


def settings(text, show, keep=(), sort=None, empty=()):
    """es_settings.cfg with our names in it, or without them, but for those in keep. empty: lists with
    no game, which are not shown. sort: True sets the order of a list that has none, False takes it out"""
    root = ET.fromstring(text) if text and text.strip() else ET.Element("config")
    row = next((x for x in root.iter("string") if x.get("name") == "CollectionSystemsCustom"), None)
    now = [n for n in (row.get("value", "") if row is not None else "").split(",") if n]
    new = [n for n in now if n not in (empty if show else NAMES) or n in keep] + [
        n for n in NAMES if show and n not in now and n not in empty
    ]
    changed = new != now
    if changed:
        if row is None:
            row = ET.SubElement(root, "string", name="CollectionSystemsCustom")
        row.set("value", ",".join(new))
    for name, order in SORT.items():
        had = next((x for x in root.iter("int") if x.get("name") == name + ".sort"), None)
        if sort and had is None:
            ET.SubElement(root, "int", name=name + ".sort", value=str(order))
            changed = True
        if sort is False and had is not None:
            root.remove(had)
            changed = True
    return as_text(root) if changed else text


def last_games(text, was, to):
    """the menu's own list of what was played last, "Continue Playing" in our theme. to: "no" as it was before us,
    "shown", or "start", where the menu opens on it. was: {"as": one of these, "added": have we put the list there,
    "opens": where the menu opened before}. Gives (the settings, the same as it is now)"""
    root = ET.fromstring(text) if text and text.strip() else ET.Element("config")
    now = {**was, "as": to}
    row = lambda name: next((x for x in root.iter("string") if x.get("name") == name), None)
    auto, opens = row("CollectionSystemsAuto"), row("StartupSystem")
    names = [n for n in (auto.get("value", "") if auto is not None else AUTO).split(",") if n]
    if was["as"] == "start" != to:
        # else it was changed in the menu since: that stays
        if opens is not None and opens.get("value") == RECENT:
            if was.get("opens") is None:
                root.remove(opens)
                opens = None
            else:
                opens.set("value", was["opens"])
        now.pop("opens", None)
    if to == "no" and was.get("added"):
        now.pop("added")
        names = [n for n in names if n != RECENT]
        if auto is not None and names == AUTO.split(","):
            root.remove(auto)
        elif auto is not None:
            auto.set("value", ",".join(names))
    if to != "no" == was["as"] and RECENT not in names:
        if auto is None:
            auto = ET.SubElement(root, "string", name="CollectionSystemsAuto")
        auto.set("value", ",".join(names + [RECENT]))
        now["added"] = True
    if to == "start" != was["as"]:
        now["opens"] = opens.get("value") if opens is not None else None
        if opens is None:
            ET.SubElement(root, "string", name="StartupSystem", value=RECENT)
        else:
            opens.set("value", RECENT)
    return as_text(root), now


def last_state(was):
    """what is remembered of it, also by the versions before this one"""
    old = {True: "start", "ours": "start", "menu": "shown", "shown": "shown"}.get(was.get("playing"), "no")
    return was.get("last") or {"as": old, **({"added": True} if was.get("added") else {})}


def entry(text, show, delete=False, path=ENTRY, favourite=False, unhide=True):
    """the ports' gamelist.xml with the name and pictures of this entry; hidden when it is not to be shown"""
    root = ET.fromstring(text) if text and text.strip() else ET.Element("gameList")
    file, words = os.path.basename(path), CARDS[path]
    stem = os.path.splitext(file)[0]
    game = next((g for g in root.findall("game") if g.findtext("path") == "./" + file), None)
    art = words["image"][: -len("tile.png")]
    changed = False
    # one whose program is not there gets a row too: the menu would show the bare file
    if show or path in NEEDS and not delete:
        if game is None:
            game = ET.SubElement(root, "game")
            ET.SubElement(game, "path").text = "./" + file
            changed = True
        for tag, value in words.items():
            one = game.find(tag)
            if one is None:
                one = ET.SubElement(game, tag)
            if one.text != value and (
                not one.text or one.text.startswith(art) or tag == "name" and one.text in (file, stem)
            ):
                one.text = value
                changed = True
        if favourite:
            one = game.find("favorite")
            if one is None:
                one = ET.SubElement(game, "favorite")
            if one.text != "true":
                one.text = "true"
                changed = True
    if show:
        off = game.find("hidden")
        if off is not None and unhide:
            game.remove(off)
            changed = True
    elif game is not None and delete:
        # the owner may have had this row before us: only what we wrote goes
        if path in NEEDS:
            for tag, value in (
                *words.items(),
                *([("favorite", "true")] if favourite else []),
                *([("hidden", "true")] if unhide else []),
            ):
                one = game.find(tag)
                if one is not None and one.text == value:
                    game.remove(one)
        if path not in NEEDS or all(x.tag == "path" for x in game):
            root.remove(game)
        changed = True
    elif game is not None and game.findtext("hidden") != "true":
        for off in game.findall("hidden"):
            game.remove(off)
        ET.SubElement(game, "hidden").text = "true"
        changed = True
    return as_text(root) if changed else text


def left(was, before):
    """what "remove" leaves of our lists: {name: text}, None for a list that goes. Only lists that we wrote are in it;
    the owner's own games stay, those from before us and those added since"""
    kept = {}
    for name in NAMES:
        text = read(LISTS % name)
        if name not in was or text is None:
            continue
        old = before[name]["text"] if name in before else None
        added = merge(lambda out: [], text, was[name])[1]["mine"]
        mine = [p for p in lines(text) if p != ENTRY and (p in added or p in lines(old))]
        kept[name] = (
            old
            if old is not None and lines(old) == mine
            else "".join(p + "\n" for p in mine)
            if mine or old is not None
            else None
        )
    return kept


def wanted(path):
    """is the list of an entry in Ports among those that were chosen? Project+ for the couch is one of the party
    games"""
    lists = chosen.get("lists")
    return "surprise" in lists if path == ENTRY else "online" in lists or path == COUCH and "party" in lists


@functools.lru_cache(None)
# once: the plan is made more than once
def warn(words):
    print(words, file=sys.stderr)


def plan(show, delete=False):
    """({path: new text, None: delete it}, {list: its games}): the files that would change"""
    files, found, was = {}, {}, state()
    mine = [n for n in NAMES if show and SHORT[n] in chosen.get("lists")]
    gone = [n for n in NAMES if show and n in was and n not in mine]
    # a list of the owner's with one of our names: "remove" gives it back
    before = {
        **{
            n: {"text": read(LISTS % n), "shown": n in names_in(read(SETTINGS))}
            for n in (mine if show else NAMES)
            if n not in was and read(LISTS % n) is not None
        },
        **was.get("before", {}),
    }
    # the online games that were made favourites: only once, so that the owner can take the mark away
    before_us = taken()
    waiting = before_us.get("unmarked", [])
    marked = [*was.get("marked", []), *(p for p in waiting if p not in was.get("marked", []))]
    stay = {n for n in before if before[n]["shown"]}
    if delete and was or gone:  # all of them, or those that are no longer chosen
        kept = {n: text for n, text in left(was, before).items() if not show or n in gone}
        files.update({LISTS % n: text for n, text in kept.items() if text != read(LISTS % n)})
        # with games added since
        stay |= {n for n, text in kept.items() if text and (n not in before or text != before[n]["text"])}
    if delete and was:
        files.update({path: None for path in (STATE, PICKS) if there(path)})
        out = {n: merge(lambda _: [], read(LISTS % n), was[n])[1]["out"] for n in NAMES if n in was}
        stars = favorites("ports")
        waits(
            files,
            {**before_us.get("out", {}), **out},
            [p for p in marked if p not in stars and (there(p) or p in waiting)],
        )
    menu = read(SETTINGS)
    before_last = last_state(was)
    to = chosen.get("continue_playing") if show else "no" if delete else before_last["as"]
    # once: what you change in the menu stays
    with_last, last = last_games(menu, before_last, to) if to != before_last["as"] else (menu, before_last)
    if show:
        # the menu does not write down the order by name, so ours is set only once
        now = {
            "before": {n: b for n, b in before.items() if n not in gone},
            "sorted": True,
            "last": last,
            "marked": [p for p in marked if there(p)]
            + [p for p in NEEDS if ready(p) and wanted(p) and p not in marked],
            "missing": [p for p in NEEDS if ours(p) and not ready(p)],
        }
        for name, make in zip(NAMES, (party, guitar, surprise, online)):
            if name not in mine:
                continue
            text = read(LISTS % name)
            found[name], now[name] = merge(make, text, was.get(name) or {"out": before_us.get("out", {}).get(name, [])})
            if found[name] != lines(text):
                files[LISTS % name] = "".join(p + "\n" for p in found[name])
        if now != was:
            files[STATE] = json.dumps(now, indent=1) + "\n"
        # a list that is not chosen now: what was taken out of it waits
        out = {n: o for n, o in before_us.get("out", {}).items() if n not in mine}
        waits(
            files,
            {**out, **{n: merge(lambda _: [], read(LISTS % n), was[n])[1]["out"] for n in gone}},
            [p for p in waiting if not there(p)],
        )
    CARDS[ENTRY]["desc"] = (
        "Starts a random game from the Best of lists."
        if chosen.get("surprise_from") in ("auto", "best of") and best_of()
        else "Starts a random game that is worth it."
    )
    ports = ROMS + "/ports/gamelist.xml"
    sort = (
        True
        if show and PARTY in mine and not (was.get("sorted") and PARTY in was)
        else False
        if delete and was.get("sorted") or PARTY in gone
        else None
    )
    files[SETTINGS] = settings(
        with_last,
        show,
        stay,
        sort,
        [n for n in found if not found[n]]
        + [n for n in NAMES if show and n not in mine and (n in gone or n not in names_in(menu))],
    )
    if files[SETTINGS] == menu:
        del files[SETTINGS]
    text = new = read(ports)
    try:
        for path in CARDS:
            # somebody else's, with the same name
            if there(path) and not ours(path):
                continue
            # the feature online has been taken out
            if show and path in marked and not there(path):
                new = entry(new, False, True, path, True)
                continue
            # "off" leaves the online games in Ports
            if path in NEEDS and not (show and ours(path) and wanted(path) or delete):
                continue
            # an online game that the owner has hidden stays so: only what was missing the last time comes back
            if there(path) or new:
                new = entry(
                    new,
                    show and ready(path) and wanted(path),
                    delete,
                    path,
                    path in marked if delete else path in NEEDS and ready(path) and path not in marked,
                    path not in NEEDS or path in was.get("missing", []),
                )
    except (
        ET.ParseError,
        UnicodeError,
    ):  # a bare "&", or a byte that is no UTF-8. Our entries go from the menu with their files all the same
        new = text
        warn("the list of Ports cannot be read, and stays as it is: " + ports)
    if new != text:
        files[ports] = new
    return files, found


def job(word):
    show, delete = word == "on", word == "remove"
    # a version that did not ask had it so
    if show and "playing" in state() and last_state(state())["as"] == "start" and not chosen.set_("continue_playing"):
        chosen.put("continue_playing", "start")

    def work():
        for path, text in plan(show, delete)[0].items():  # anew: the menu has saved its own part by now
            if text is None:
                os.remove(ROOT + path)
            else:
                write(path, text)

    return Job(work) if plan(show, delete)[0] else Job()


def main(argv):
    if len(argv) != 1 or argv[0] not in ("check", "on", "off", "remove"):
        sys.exit(__doc__)
    if argv[0] != "check":
        return together([lambda: job(argv[0])])
    files, found = plan(True)
    for name, paths in found.items():
        print("%s: %d" % (name, len(paths)), *paths, sep="\n    ")
    print("would change:", *(files or ["nothing"]), sep="\n    ")


if __name__ == "__main__":
    main(sys.argv[1:])
