"""How "Starting" and "Closing" are written: which of the styles, for the whole life of a game. letters_in.py and letters_out.py draw them.

The owner sets one (forest set letters hop) or leaves it at random: then every start gets another one than the start before. More than one page
belongs to a start, each a program of its own: the screensaver, the screen in front of a Steam game, and the page that says Closing, which waits
from the start of the game on. Each asks here once, when it begins, and keeps what it gets. So the style is written down with the game's name,
and the ending belongs to the way in."""

import json
import os
import random
import re
import time

from . import settings

STYLES = settings.ALL["letters"].of[1:]  # the first one is random
# letters_season.py: from which day to which
SEASONS = (("fireworks", "12-31", "01-01"), ("snow", "12-18", "12-30"), ("pumpkin", "10-15", "10-31"))
NOTE = "/var/run/forest-letters"  # gone when the box restarts
# seconds: a page that comes so soon after another one, for the same game, belongs to the same start. The controls card
# may hold one for 40
ONE_START = 60


def key(rom):
    """what a game is called in the note, from the path of its file. A packed one is opened first, and has another path
    then"""
    packed = re.match(r"/var/run/squashfs/([^/]+)", rom or "")
    return packed[1] if packed else os.path.splitext(os.path.basename(rom or ""))[0]


def _read():
    """(style, game, when) of the last start, or ("", "", 0)"""
    try:
        with open(NOTE) as f:
            said = json.load(f)
        return (
            (said["style"], str(said["game"]), float(said["at"]))
            if said["style"] in STYLES + tuple(s[0] for s in SEASONS)
            else ("", "", 0.0)
        )
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return "", "", 0.0


def _write(style, game, now):
    try:
        with open(NOTE + ".new", "w") as f:
            json.dump({"style": style, "game": game, "at": now}, f)
        os.replace(NOTE + ".new", NOTE)
    except OSError:
        pass


def season():
    """the letters of this time of the year, or \"\". A box that does not know the time yet has none"""
    today = time.strftime("%Y-%m-%d")
    day = today[5:]
    if today < "2026":
        return ""
    return (
        next(
            (
                name
                for name, first, last in SEASONS
                if (first <= day <= last if first <= last else day >= first or day <= last)
            ),
            "",
        )
        if settings.get("season_letters")
        else ""
    )


def choose(last):
    """the owner's style, or any but the last. The one of the season comes at every second start or so. With less
    motion: letters that stand still"""
    if settings.calm():
        return "plain"
    said, now = settings.get("letters"), season()
    if said in STYLES:
        return said
    return now if now and now != last and random.random() < 0.6 else random.choice([s for s in STYLES if s != last])


def begin(rom, now=None):
    """the style for this start of a game: that of a page which has shown it already, or another one than the last
    time"""
    now = time.monotonic() if now is None else now
    style, game, at = _read()
    if game and game == key(rom) and 0 <= now - at < ONE_START:
        return style
    style = choose(style)
    _write(style, key(rom), now)
    return style


def since(rom, now=None):
    """for how many seconds this start of a game has been under way: another page may have begun with the word"""
    _, game, at = _read()
    gone = (time.monotonic() if now is None else now) - at
    return gone if game and game == key(rom) and 0 <= gone < ONE_START else 0.0


def over(rom):
    """this start has come to its end, or to nothing: should the same game start again at once, that is a new one"""
    style, game, at = _read()
    if game and game == key(rom):
        _write(style, "", at)
