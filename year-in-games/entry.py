#!/usr/bin/env python3
"""The entry "Your Year in Games" in Ports, with its name and pictures. Run on the box:

entry.py on       show it; closes the menu for some seconds if there is a change
entry.py remove   take it out of the menu's list: before the files go"""

import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest.menu_files import Job, as_text, read, together, write  # noqa: E402

PORTS, FILE = "/userdata/roms/ports", "Your Year in Games.sh"
CARD = {
    "name": "Your Year in Games",
    "desc": "What you played, how long, and what that says about you.",
    "image": "./images/year-tile.png",
    "marquee": "./images/year-marquee.svg",
    "thumbnail": "./images/year-tile.png",
}


def row(text, show):
    """the ports' gamelist.xml with this entry or without it. What the owner has changed there stays"""
    try:
        return in_order(text, show)
    except (ET.ParseError, UnicodeError):
        return as_letters(text, show)


def as_letters(text, show):
    """the same for a list that is not quite XML, with a bare & or a letter of another time. The menu reads those, and
    all but our row stays as it is"""
    mine = next(
        (
            m
            for m in re.finditer(r"[ \t]*<game\b[^>]*>.*?</game>(?:[ \t]*\r?\n)?", text, re.S)
            if "<path>./%s</path>" % FILE in m.group()
        ),
        None,
    )
    end = text.rfind("</gameList>")
    # should a row before ours have no end, the find begins there: ours is only the last one in it
    if not show and mine:
        at = [m.start() for m in re.finditer(r"[ \t]*<game\b(?!List)", text[mine.start() : mine.end()])][-1]
        return text[: mine.start() + at] + text[mine.end() :]
    if not show:
        return text
    if mine or end < 0:
        return text
    return (
        text[:end]
        + "\t<game>\n\t\t<path>./%s</path>\n%s\t</game>\n"
        % (FILE, "".join("\t\t<%s>%s</%s>\n" % (k, v, k) for k, v in CARD.items()))
        + text[end:]
    )


def in_order(text, show):
    root = ET.fromstring(text) if text and text.strip() else ET.Element("gameList")
    game = next((g for g in root.findall("game") if g.findtext("path") == "./" + FILE), None)
    changed = False
    if not show:
        if game is None:
            return text
        root.remove(game)
        return as_text(root)
    if game is None:
        game = ET.SubElement(root, "game")
        ET.SubElement(game, "path").text = "./" + FILE
        changed = True
    for tag, value in CARD.items():
        one = game.find(tag)
        if one is None:
            one = ET.SubElement(game, tag)
        if not one.text or tag == "name" and one.text == FILE[:-3] and one.text != value:
            one.text = value
            changed = True
    return as_text(root) if changed else text


def job(word):
    path = PORTS + "/gamelist.xml"
    change = lambda: row(read(path), word == "on")
    return Job(lambda: write(path, change())) if change() != read(path) else Job()


if __name__ == "__main__":
    together([lambda: job(sys.argv[1])]) if sys.argv[1:] in (["on"], ["remove"]) else sys.exit(__doc__)
