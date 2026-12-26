#!/usr/bin/env python3
"""What you have chosen, in one file for all of Forest: /userdata/system/forest.json, where the colour is too (accent.py). On the box:

  settings.py                    all settings, what they are set to, and what they can be
  settings.py <setting> <value>  change one;  "default" as the value takes it back

  {"accent": "blue", "clock": "24", "games": {"lists": ["party", "surprise"]}}

The keys at the top are shared: every project of Forest on this machine reads them. What is under "games" is ours, and the others have a
part of their own. Only what differs from the default is in the file. A value that is missing or makes no sense counts as the default, and
is never an error; a key that nobody here knows stays as it is."""

import json
import os
import re
import sys
import time
from typing import NamedTuple

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, families, menu

OURS = "games"


class Setting(NamedTuple):
    default: object
    about: str
    # the values there are; for a list: what may be in it; none: any word, or on and off
    of: tuple = ()
    shared: bool = False  # at the top of the file, for all projects
    like: str = ""  # any word that looks so
    then: str = ""  # what has to run on the box for it to show; "forest" does that by itself


LISTS, THEME = "/userdata/system/collections/lists.py on", "/userdata/system/menu-theme/setup_es.py on"
ALL = {
    "clock": Setting("auto", "12 or 24 hours. auto: as the games menu has it", ("auto", "12", "24"), True),
    "date": Setting(
        "auto",
        "month first (December 24) or day first (24 December). auto: by the language of Batocera",
        ("auto", "month first", "day first"),
        True,
    ),
    "temperature": Setting("auto", "F or C, where there is weather. auto: as it comes", ("auto", "F", "C"), True),
    "language": Setting("auto", "such as en or de. Forest speaks only English so far", (), True),
    "motion": Setting("full", "less: nothing slides, bounces or goes on for ever", ("full", "less"), True, then=THEME),
    "text": Setting(
        "normal",
        "large: the panel, the notices, the screensaver, and in the menu the descriptions and the menus a fifth larger",
        ("normal", "large"),
        True,
        then=THEME,
    ),
    "sounds": Setting(
        "off",
        "the menu's sounds. off: those that it has by itself. For Kodi too, with its Forest theme",
        ("off", "mist", "wood", "dew", "felt", "reed", "chip"),
        True,
    ),
    "controls_button": Setting(
        "auto",
        "home + RB shows the controls. auto: not when Batocera's translation of games is on, which has that button",
        ("auto", "on", "off"),
    ),
    "controller_off": Setting(
        "pause",
        "a controller goes off while somebody plays with it, or the last one: pause the game, or play on",
        ("pause", "play on"),
    ),
    "sleep_then": Setting(
        "stay", "what the box does when the sleep timer ends: stay on, in the menu, or turn off", ("stay", "off")
    ),
    "night": Setting(
        "23-7",
        "hours in which the screensaver's pictures are darker, or none",
        like=r"([01]?\d|2[0-4])-([01]?\d|2[0-4])|none",
    ),
    "screensaver_rest": Setting(
        "4",
        "hours without a press until the screensaver shows only the time, no videos. never: only while the TV is known to be off",
        ("1", "2", "3", "4", "6", "8", "12", "never"),
    ),
    "menu_pads": Setting(True, "a mark in the menu's corner for each controller; only with menu-theme", then=THEME),
    "rvz_free": Setting(15, "GB that have to stay free while discs are converted to .rvz", (1, 2000)),
    "pad": Setting(
        "auto",
        "the controller that is drawn, and the letters of the hints. auto: the one of player 1",
        ("auto", *families.CHOICES),
        then=THEME,
    ),
    "letters": Setting(
        "random",
        "how Starting and Closing are written. random: another one each time",
        ("random", "neon", "hop", "reels", "snake", "fill"),
    ),
    "starting": Setting(
        2, "seconds for which the page with Starting is seen at least when a game starts; 0: no such page", (0, 5)
    ),
    "season_letters": Setting(True, "snow, fireworks or a pumpkin among the random letters on some days of the year"),
    "lists": Setting(
        ("party", "guitar", "surprise", "online"),
        "the lists in the games menu; one without a game does not show",
        ("party", "guitar", "surprise", "online"),
        then=LISTS,
    ),
    "continue_playing": Setting(
        "shown",
        "the menu's list of your last games: start (the menu opens on it), shown, or no (as it is)",
        ("start", "shown", "no"),
        then=LISTS,
    ),
    "surprise_from": Setting(
        "auto",
        'where Surprise Me picks from. auto: the lists named "Best of ...", else your favourites, else what is rated well, else all',
        ("auto", "best of", "favorites", "rated", "all"),
        then=LISTS,
    ),
}


# ---- the file


def sense(name, value):
    """the value as it is meant, or None when it makes none"""
    s = ALL[name]
    if isinstance(s.default, bool):
        return value if isinstance(value, bool) else None
    if isinstance(s.default, tuple):
        if not isinstance(value, (list, tuple)) or not all(isinstance(v, str) for v in value):
            return None
        found = [next((o for o in s.of if o.lower() == v.strip().lower()), None) for v in value]
        return tuple(dict.fromkeys(found)) if None not in found else None
    if isinstance(s.default, int):
        return (
            value
            if isinstance(value, int) and not isinstance(value, bool) and (not s.of or s.of[0] <= value <= s.of[1])
            else None
        )
    # 24 is meant as "24"
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not value.strip() or s.like and not re.fullmatch(s.like, value.strip()):
        return None
    return next((o for o in s.of if o.lower() == value.strip().lower()), None) if s.of else value.strip()


def told(said, name):
    """what a file says of a setting, or None. said: the file, read"""
    part = said if ALL[name].shared else said.get(OURS) if isinstance(said, dict) else None
    return sense(name, part[name]) if isinstance(part, dict) and name in part else None


_seen = [None, None]


def file():
    """the file as it is now; read anew when it has changed"""
    now = accent.ROOT, accent.stamp()
    if _seen[0] != now:
        _seen[:] = now, accent.load(accent.FILE)
    return _seen[1]


def get(name):
    """what counts"""
    found = told(file(), name)
    return ALL[name].default if found is None else found


def set_(name):
    return told(file(), name) is not None


def meant(name, text):
    """a value from the command line, or None"""
    s = ALL[name]
    low = text.strip().lower()
    if isinstance(s.default, bool):
        return {"on": True, "yes": True, "off": False, "no": False}.get(low)
    if isinstance(s.default, tuple):
        return (
            ()
            if low in ("none", "")
            else sense(name, s.of)
            if low == "all"
            else sense(name, [t for t in re.split(r"[,\s]+", text) if t])
        )
    if isinstance(s.default, int):
        return sense(name, int(low)) if low.lstrip("-").isdigit() else None
    return sense(name, text)


def put(name, value):
    """write one down, and leave all others as they are. The default is not written: a better one of a later version
    then counts"""
    s = ALL[name]

    def do(said):
        part = said if s.shared else said.get(OURS) if isinstance(said.get(OURS), dict) else {}
        if value == s.default:
            part.pop(name, None)
        else:
            part[name] = list(value) if isinstance(value, tuple) else value
        if not s.shared:
            if part:
                said[OURS] = part
            else:
                said.pop(OURS, None)

    accent.change(do)


# ---- what they mean


def twelve():
    """does the clock go to 12? The menu's own choice counts unless there is another"""
    said = get("clock")
    return said == "12" if said != "auto" else menu.setting("ClockMode12", accent.ROOT + menu.SETTINGS) == "true"


def long(minutes):
    """how long something took: 51 min, 1 h 19 min, and without the minutes from 10 hours on"""
    if minutes < 60:
        return "%d min" % minutes
    return "%d h" % (minutes // 60) + (" %d min" % (minutes % 60) if minutes % 60 and minutes < 600 else "")


def clock(when=None, twelve_=None):
    """the time as it is to be shown: 9:05 PM, or 21:05"""
    when = when or time.localtime()
    return (
        time.strftime("%I:%M %p", when).lstrip("0")
        if (twelve() if twelve_ is None else twelve_)
        else time.strftime("%H:%M", when)
    )


def date(when, conf=menu.CONF):
    """Thursday, December 24, or Thursday, 24 December. The words are English"""
    said = get("date")
    first = (
        said == "day first"
        or said == "auto"
        and (menu.conf("system.language", accent.ROOT + conf) or "en_US") != "en_US"
    )
    return time.strftime("%A, ", when) + ("%d %s" if first else "%s %d") % (
        (when.tm_mday, time.strftime("%B", when)) if first else (time.strftime("%B", when), when.tm_mday)
    )


def warmth(text):
    """65\u00b0F as it is, or in the other degrees"""
    found = re.fullmatch(r"(-?\d+)\s*\u00b0\s*([FC])", text.strip())
    said = get("temperature")
    if not found or said in ("auto", found[2]):
        return text
    number = int(found[1])
    return "%d\u00b0%s" % (round((number - 32) / 1.8) if said == "C" else round(number * 1.8 + 32), said)


def calm():
    return get("motion") == "less"


def larger():
    """how much larger all is drawn that has words on it"""
    return 1.2 if get("text") == "large" else 1.0


def at_night(hour):
    said = get("night")
    if said == "none":
        return False
    start, end = (int(x) for x in said.split("-"))
    return start <= hour < end if start <= end else hour >= start or hour < end


# ---- the command


def shown(value):
    return (
        {True: "on", False: "off"}[value]
        if isinstance(value, bool)
        else (", ".join(value) or "none")
        if isinstance(value, tuple)
        else str(value)
    )


def choices(s):
    if isinstance(s.default, bool):
        return "on, off"
    if isinstance(s.default, int):
        return "%d to %d" % s.of if s.of else "a number"
    return ("any of: " if isinstance(s.default, tuple) else "") + ", ".join(s.of) if s.of else ""


def main(argv, quiet=False):
    """quiet: without what is left to do, for a program that does it"""
    if not argv:
        colour = accent.read()[0]
        print(
            "%-12s %-20s %s"
            % (
                "accent",
                accent.name(colour) or colour,
                "the one colour of everything: accent.py beside this program, or  forest colour",
            )
        )
        for name, s in ALL.items():
            now = get(name)
            print(
                "%-12s %-20s %s%s%s"
                % (
                    name,
                    shown(now) + ("" if now == s.default else " *"),
                    s.about,
                    " (%s)" % choices(s) if choices(s) else "",
                    "" if now == s.default else "; default: " + shown(s.default),
                )
            )
        return 0
    if len(argv) != 2 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    name, text = argv
    if name not in ALL:
        print("no setting %r. There are: %s" % (name, ", ".join(ALL)), file=sys.stderr)
        return 1
    value = ALL[name].default if text == "default" else meant(name, text)
    if value is None:
        print(
            "%s cannot be %r%s" % (name, text, ": " + choices(ALL[name]) if choices(ALL[name]) else ""), file=sys.stderr
        )
        return 1
    try:
        put(name, value)
    except OSError as e:
        print("not saved: %s" % e, file=sys.stderr)
        return 1
    print(
        "%s: %s" % (name, shown(value))
        + (". To see it, run on the box:  python3 %s" % ALL[name].then) * bool(ALL[name].then and not quiet)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
