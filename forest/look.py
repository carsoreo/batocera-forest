"""One look: colours and fonts. The accent is the owner's choice (accent.py); GREEN is its name here, whatever its hue."""

import os

from . import accent

BG, PANEL, LINE = accent.PAGE, accent.CARD, "#2A2D2B"  # page, card, thin edge
CREAM, DIM = accent.CREAM, "#B9B7AF"  # text, quieter text

# percent of a battery, and its colour from there on: amber on every page, whatever the accent is
LOW, WARN = 20, "#E0A458"

# px at 1080p: the one word of a page of its own, such as Starting and Closing
WORD = 40
# and the smallest text: what says more about a title, and what a button does. Less cannot be read from a sofa
SMALL = 26

FONTS = os.environ.get("FOREST_FONTS") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_seen = 0


def refresh():
    """the accent as it is set now; True when that was set since the last look. A program that runs for days asks before
    it draws, and uses look.GREEN, not a copy of it"""
    global GREEN, RING, PRESSED, LOGO, SAVER, GLOW, LIGHT, FLASH, _seen
    now = accent.stamp()
    if now == _seen:
        return False
    # as an area; as a thin line or focus ring; an area under the finger; drawn logos; the screensaver's words; a soft
    # light, its bright edge, and brighter still
    _seen, p = now, accent.palette(accent.read()[0])
    GREEN, RING, PRESSED, LOGO, SAVER, GLOW, LIGHT, FLASH = (
        p[r] for r in ("area", "ring", "pressed", "logo", "saver", "glow", "light", "flash")
    )
    return True


refresh()


def font_file(kind="Regular"):
    """the path of ForestInter "Light", "Regular" or "Bold", for Qt or for Pillow"""
    return os.path.join(FONTS, "ForestInter-%s.ttf" % kind)


def rgb(colour, *alpha):
    """ "#187542" -> (24, 117, 66), as Pillow wants it; rgb(GREEN, 255) adds the alpha"""
    return tuple(int(colour[i : i + 2], 16) for i in (1, 3, 5)) + alpha
