#!/usr/bin/env python3
"""The games menu's own settings that a feature of ours needs. Run on the box:

  menu_set.py check          what each feature needs, and what is set now; changes nothing
  menu_set.py on             set them for the features that are here, once each: what you change in the menu later stays
  menu_set.py off=<feature>  as it was before; more than one with commas

It closes the menu for some seconds when there is something to change, since the menu writes its settings when it ends."""

import json
import os
import sys
import xml.etree.ElementTree as ET
from typing import NamedTuple

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, menu, menu_files

SYS = "/userdata/system"
STATE = SYS + "/forest-menu.json"  # {feature: what was set before; null: nothing}
# in the same file: features whose setting was being changed when the power went
HALF = "half done"
# the same for menu-theme, from the program before this one
OLD = SYS + "/menu-theme/launch-before.json"


class Need(NamedTuple):
    program: str  # this file is there: so is the feature
    kind: str  # of the setting, as the menu writes it
    name: str
    value: str
    fine: tuple = ()  # other values that do as well: these are left
    why: str = ""


NEEDS = {
    "menu-theme": Need(
        SYS + "/menu-theme/forest_es.py",
        "string",
        "GameTransitionStyle",
        "instant",
        why="a game starts without the menu's zoom",
    ),
    "game-saver": Need(
        SYS + "/game-saver/saver.py",
        "string",
        "ScreenSaverBehavior",
        "black",
        ("random video", "slideshow"),
        "the menu's own screensaver stays out of the way",
    ),
    "song-card": Need(
        SYS + "/bin/songcard.py", "bool", "audio.display_titles", "false", why="no second notice for each song"
    ),
}


def state():
    found = accent.load(STATE)
    found = dict(found) if isinstance(found, dict) else {}
    if "menu-theme" not in found and os.path.exists(accent.ROOT + OLD):
        found["menu-theme"] = accent.load(OLD)
    return found


def value(root, need):
    row = next((x for x in root if x.tag == need.kind and x.get("name") == need.name), None)
    return row, None if row is None else row.get("value")


def here(name):
    return os.path.exists(accent.ROOT + NEEDS[name].program) and not os.path.exists(
        accent.ROOT + "%s/%s.off" % (SYS, name)
    )


def put(root, need, new):
    """new: a value, or None: no line, which is the menu's own choice"""
    row, now = value(root, need)
    if new == now:
        return
    if new is None:
        root.remove(row)
    elif row is None:
        ET.SubElement(root, need.kind, name=need.name, value=new)
    else:
        row.set("value", new)


def plan(on, off=()):
    """({path: new text}, the features that change)"""
    text = menu_files.read(menu.SETTINGS)
    root = ET.fromstring(text) if text and text.strip() else ET.Element("config")
    was = state()
    half = was.pop(HALF, [])
    now = dict(was)
    done = []
    for name, need in NEEDS.items():
        seen = value(root, need)[1]
        if name in off and name in was:
            # else it was changed in the menu since: that stays
            if seen == need.value and was[name] != seen or name in half:
                put(root, need, was[name])
                done.append(name)
            del now[name]
        elif on and (name not in was or name in half) and here(name):
            now.setdefault(name, seen)
            if seen not in (need.value, *need.fine):
                put(root, need, need.value)
                done.append(name)
    changes = now != was or half or os.path.exists(accent.ROOT + OLD) and off
    return (
        {menu.SETTINGS: menu_files.as_text(root)} if done else {},
        {STATE: json.dumps(now) + "\n" if now else None} if changes else {},
        done,
        {**was, **now},
    )


def job(word):
    on, off = word == "on", word[4:].split(",") if word.startswith("off=") else ()

    def work():  # read anew: the menu has saved its own part by now
        settings, mine, done, both = plan(on, off)
        # what was there first, and that it is half done: a cut between the two is made good the next time
        if done:
            menu_files.write(STATE, json.dumps({**both, HALF: done}) + "\n")
        for path, text in {**settings, **mine}.items():
            if text is None:
                os.path.exists(accent.ROOT + path) and os.remove(accent.ROOT + path)
            else:
                menu_files.write(path, text)
        if "menu-theme" in off and os.path.exists(accent.ROOT + OLD):
            os.remove(accent.ROOT + OLD)

    settings, mine, done, _ = plan(on, off)
    return (
        menu_files.Job(work, True, "done: " + ", ".join(done))
        if settings
        else menu_files.Job(work, False, "nothing to change")
        if mine
        else menu_files.Job()
    )


def main(argv):
    if argv == ["on"] or len(argv) == 1 and argv[0].startswith("off=") and set(argv[0][4:].split(",")) <= set(NEEDS):
        return menu_files.together([lambda: job(argv[0])])
    if argv != ["check"]:
        sys.exit(__doc__)
    text = menu_files.read(menu.SETTINGS)
    root = ET.fromstring(text) if text and text.strip() else ET.Element("config")
    for name, need in NEEDS.items():
        print(
            "%-11s %s = %s: %s. Now: %s%s"
            % (
                name,
                need.name,
                need.value,
                need.why,
                value(root, need)[1] or "the menu's own choice",
                "" if here(name) else " (not installed, or off)",
            )
        )


if __name__ == "__main__":
    main(sys.argv[1:])
