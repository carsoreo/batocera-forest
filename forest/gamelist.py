"""Reads the menu's list of the games of a console, gamelist.xml. One sign that does not belong there makes all of it unreadable for a strict
reader, and a console of 900 games would be gone from our lists because of one description. Here only that sign goes, or, if that is not
enough, that game."""

import re
import xml.etree.ElementTree as ET

BLOCK = re.compile(rb"<game\b.*?</game>", re.S)
# signs that XML does not know, also written as a number, and an "&" that stands for itself
WRONG = re.compile(
    rb"[\x00-\x08\x0b\x0c\x0e-\x1f]|&#(?:0*(?:[0-8]|1[124-9]|2\d|3[01])|[xX]0*(?:[0-8bBcCeEfF]|1[0-9a-fA-F]));"
)
AND = re.compile(rb"&(?!#\d+;|#[xX][0-9a-fA-F]+;|\w+;)")


def games(path):
    """its <game> elements; none when there is no list"""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return []
    try:
        return list(ET.fromstring(data).iter("game"))
    except (ET.ParseError, ValueError):
        pass
    found = []
    for block in BLOCK.findall(data):
        try:
            found.append(ET.fromstring(AND.sub(b"&amp;", WRONG.sub(b"", block)).decode("utf-8", "replace")))
        except ET.ParseError:
            pass
    return found
