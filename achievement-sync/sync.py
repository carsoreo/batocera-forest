#!/usr/bin/env python3
"""How many achievements you have in each game, from RetroAchievements itself, for the screensaver. The menu's own card reads what an
emulator writes down, and only RetroArch writes down how many there are; this also covers GameCube, Wii, PS2, PSP and DS.

  sync.py now      ask now
  sync.py last     after a game (game-end.sh); at most every 10 minutes
  sync.py check    is the key right, and how many games are found; writes nothing

It uses the site's public API (api-docs.retroachievements.org), which wants a key of your own: "Web API Key" in the settings at
retroachievements.org. Put it into KEY, one line. Without it nothing is asked. The key and your name are never printed. Which game is which:
by the fingerprint that the menu's scraper has put into gamelist.xml, or by its name on the consoles whose discs are packed here."""

import http.client, json, os, re, sys, time, unicodedata, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import counts, process

SITE, WHO = (
    "https://retroachievements.org/API/API_%s.php?",
    "batocera-forest/0.5 (screensaver; github.com/carsoreo/batocera-forest)",
)
CONF, ROMS = "/userdata/system/batocera.conf", "/userdata/roms"
# KEEP: the site's lists of games, asked for again after a month
HERE = "/userdata/system/achievement-sync"
KEY, KEEP = HERE + "/key", HERE + "/games.json"
LOCK, MONTH, PAUSE = "/var/run/achievement-sync.lock", 30 * 86400, 600
CONSOLES = {
    "megadrive": 1,
    "n64": 2,
    "snes": 3,
    "gb": 4,
    "gba": 5,
    "gbc": 6,
    "nes": 7,
    "pcengine": 8,
    "megacd": 9,
    "segacd": 9,
    "sega32x": 10,
    "mastersystem": 11,
    "psx": 12,
    "lynx": 13,
    "gamegear": 15,
    "gamecube": 16,
    "jaguar": 17,
    "nds": 18,
    "wii": 19,
    "ps2": 21,
    "atari2600": 25,
    "saturn": 39,
    "dreamcast": 40,
    "psp": 41,
    "atari7800": 51,
    "ngp": 14,
    "ngpc": 14,
    "o2em": 23,
    "pokemini": 24,
    "virtualboy": 28,
    "msx1": 29,
    "msx2": 29,
    "sg1000": 33,
    "amstradcpc": 37,
    "apple2": 38,
    "3do": 43,
    "colecovision": 44,
    "intellivision": 45,
    "vectrex": 46,
    "pc88": 47,
    "pcfx": 49,
    "wswan": 53,
    "wswanc": 53,
    "neogeocd": 56,
    "channelf": 57,
    "supervision": 63,
    "megaduck": 69,
    "arduboy": 71,
    "wasm4": 72,
    "arcadia": 73,
    "vc4000": 74,
    # the numbers are in rc_consoles.h of rcheevos. Not the arcade: its games are known by the names of their files
    "pcenginecd": 76,
    "jaguarcd": 77,
    "uzebox": 80,
    "fds": 81,
}
# their fingerprint may be of the packed file, not of the disc
PACKED = {
    "megacd",
    "segacd",
    "psx",
    "gamecube",
    "wii",
    "ps2",
    "saturn",
    "dreamcast",
    "psp",
    "3do",
    "pcenginecd",
    "pcfx",
    "neogeocd",
    "jaguarcd",
}


class Refused(Exception):
    pass


def account(conf=CONF, key=KEY):
    """(name, key), or None when one of them is not there"""
    try:
        with open(conf, encoding="utf-8", errors="replace") as f:
            name = re.search(r"^global\.retroachievements\.username=(.+?)\s*$", f.read(), re.M)
        with open(key, encoding="utf-8") as f:
            word = f.read().strip()
    except OSError:
        return None
    return (name.group(1), word) if name and re.fullmatch(r"[A-Za-z0-9]{8,}", word) else None


def ask(what, key, **more):
    """the site's answer. Refused when there is none: then nothing else is asked this time. Its reason holds no address,
    because the key is in that"""
    try:
        with urllib.request.urlopen(
            urllib.request.Request(
                SITE % what + urllib.parse.urlencode({"y": key, **more}), headers={"User-Agent": WHO}
            ),
            timeout=30,
        ) as r:
            return json.load(r)
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise Refused("RetroAchievements said %s" % getattr(e, "code", "nothing")) from None
    finally:
        time.sleep(1)  # one question a second: it is a free site


def key(name):
    """a name to compare by: no case, accents, signs, articles or (USA) [!]"""
    name = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", unicodedata.normalize("NFKD", name)).casefold().replace("&", " and ")
    return "".join(
        w for w in re.findall(r"[a-z0-9]+", name.replace("'", "").replace("\u2019", "")) if w not in ("the", "a", "an")
    )


def known(said):
    """the site's list of a console as {"prints": {fingerprint: number}, "names": {key: number}, "every": {number: how
    many achievements}}. "~Hack~ X" and "X [Subset - Y]" are other things than X; "X | Y" has two names; a name that two
    games share says nothing"""
    prints, names, every, twice = {}, {}, {}, set()
    for g in said:
        number, title = str(g["ID"]), g.get("Title") or ""
        every[number] = int(g.get("NumAchievements") or 0)
        prints.update({p.lower(): number for p in g.get("Hashes") or []})
        if "~" in title or "[Subset" in title:
            continue
        for k in {key(t) for t in title.split("|")} - {""}:
            if names.setdefault(k, number) != number:
                twice.add(k)
    return {"prints": prints, "names": {k: v for k, v in names.items() if k not in twice}, "every": every}


def games(console, roms=ROMS):
    """{"snes/Game.sfc": (fingerprint, key of the name)} of the games in the menu's list"""
    found = {}
    try:
        rows = ET.parse("%s/%s/gamelist.xml" % (roms, console)).getroot().iter("game")
    except (OSError, ET.ParseError):
        return found
    for g in rows:
        if g.findtext("path"):
            found[console + "/" + os.path.basename(g.findtext("path"))] = (
                (g.findtext("cheevosHash") or "").strip().lower(),
                key(g.findtext("name") or ""),
            )
    return found


def counted(console, mine, site, had):
    """{"snes/Game.sfc": [3, 35]} of the games that have achievements, also [0, 35]. had: {number: how many you have}"""
    found = {}
    for game, (print_, name) in mine.items():
        number = site["prints"].get(print_) or console in PACKED and site["names"].get(name)
        every = site["every"].get(number, 0)
        if every:
            found[game] = [min(had.get(number, 0), every), every]
    return found


def progress(name, key):
    """{number: how many you have} of every game in which you have at least one"""
    found, at = {}, 0
    while True:
        said = ask("GetUserCompletionProgress", key, u=name, c=500, o=at)
        rows = said.get("Results") or []
        for r in rows:
            found[str(r["GameID"])] = int(r.get("NumAwarded") or 0)
        at += len(rows)
        if not rows or at >= int(said.get("Total") or 0):
            return found


def stored(path=None):
    try:
        with open(path or KEEP, encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def store(data, path=None):
    path = path or KEEP
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(path + ".new", path)


def main(argv):
    if argv not in (["now"], ["last"], ["check"]):
        print(__doc__)
        return 2
    if process.off("achievement-sync"):
        return 0
    lock = process.only_copy(LOCK)
    if not lock:
        return 0
    who = account()
    keep = stored()
    if not who:
        if argv != ["last"]:
            print("no key in %s, or no RetroAchievements account in batocera.conf" % KEY)
        return 1
    if argv == ["last"]:
        # less than 0: the clock was wrong then
        if 0 <= time.time() - keep.get("asked", 0) < PAUSE:
            return 0
        time.sleep(15)  # the emulator may still be telling the site
    keep["asked"] = int(time.time())
    # noted first: a site that says no is not asked again at once
    if argv != ["check"]:
        store(keep)
    try:
        had = progress(*who)
        new = {}
        for console, number in CONSOLES.items():
            mine = games(console)
            if not mine:
                continue
            site = keep.get(str(number))
            if not site or not 0 <= time.time() - site.get("at", 0) <= MONTH:
                said = ask("GetGameList", who[1], i=number, f=1, h=1)
                # nothing to remember: the next time again
                if not isinstance(said, list) or not said:
                    continue
                site = keep[str(number)] = {"at": int(time.time()), **known(said)}
                if argv != ["check"]:
                    store(keep)
            found = counted(console, mine, site, had)
            new.update(found)
            if argv != ["last"]:
                print(
                    console,
                    len(found),
                    "games have achievements, you have some in",
                    sum(1 for n, _ in found.values() if n),
                )
            if argv == ["check"]:
                return 0
    except (Refused, KeyError, TypeError, ValueError, AttributeError) as e:
        print(e if isinstance(e, Refused) else "RetroAchievements answered something new: %s" % type(e).__name__)
        return 1
    counts.change(new)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
