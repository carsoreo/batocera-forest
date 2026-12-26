"""Which kind of controller somebody holds: how it is drawn, and what is printed on its buttons. A button is named by its place here and in all
of our tables (south is the lowest of the four), because the letters are not in the same places on every controller.
One that nobody here knows for sure is drawn plain, with places in place of letters: a wrong letter is worse than none."""

import json
import os
import re
from typing import NamedTuple

from forest import accent

# the kind that played last: for a picture that is drawn while no controller is awake
SEEN = "/userdata/system/forest-pad"
PLACES = "south east west north l1 r1 l2 r2 l3 r3 select start home dpad lstick rstick".split()

_other = {"l3": "L3", "r3": "R3", "select": "select", "start": "start", "home": "home"}
XBOX = {**_other, "south": "A", "east": "B", "west": "X", "north": "Y", "l1": "LB", "r1": "RB", "l2": "LT", "r2": "RT"}
NINTENDO = {
    **_other,
    "south": "B",
    "east": "A",
    "west": "Y",
    "north": "X",
    "l1": "L",
    "r1": "R",
    "l2": "ZL",
    "r2": "ZR",
    "select": "minus",
    "start": "plus",
}
PLAYSTATION = {
    **_other,
    "south": "\u00d7",
    "east": "\u25cb",
    "west": "\u25a1",
    "north": "\u25b3",
    "l1": "L1",
    "r1": "R1",
    "l2": "L2",
    "r2": "R2",
    "home": "PS",
}
# four dots, one of them full: glyphs of our font, see tools/signs.py
PLAIN = {
    **_other,
    "south": "\u2b19",
    "east": "\u2b17",
    "west": "\u2b16",
    "north": "\u2b18",
    "l1": "L1",
    "r1": "R1",
    "l2": "L2",
    "r2": "R2",
}
SIGNS = PLAIN["south"] + PLAIN["east"] + PLAIN["west"] + PLAIN["north"]


class Kind(NamedTuple):
    shape: str = "plain"  # the drawing, in controls-card/shapes.py
    printed: dict = PLAIN  # {place: what stands there}
    hot: str = "home"  # the place of the button that makes hotkeys
    has: object = None  # the places it has; None: all, as far as anybody knows

    @property
    def home(self):
        """what stands on the button that makes hotkeys"""
        return self.printed.get(self.hot, "home")

    def places(self, combo):
        """ "home + west" as the places of the buttons here: home is where the hotkeys are made"""
        return [self.hot if w == "home" else w for w in combo.split(" + ")]

    def say(self, combo):
        """the same as it is printed on this controller"""
        return " + ".join(self.printed.get(w, w) for w in self.places(combo))


KINDS = {
    "xbox": Kind("xbox", XBOX),
    "playstation": Kind("playstation", PLAYSTATION),
    "nintendo": Kind("nintendo", NINTENDO),
    "8bitdo": Kind("8bitdo", {**XBOX, "select": "minus", "start": "plus"}),
    # Batocera calls A of these two "a", as on a Super Nintendo: on the right. So is the C-button on the left "y", and
    # so on
    "gamecube": Kind(
        "gamecube",
        {**_other, "south": "B", "east": "A", "west": "Y", "north": "X", "l1": "L", "r1": "R", "select": "Z"},
        "select",
        frozenset(PLACES) - {"l2", "r2", "l3", "r3", "home"},
    ),
    "n64": Kind(
        "n64",
        {
            **_other,
            "south": "A",
            "east": "B",
            "west": "C left",
            "north": "C up",
            "l1": "L",
            "r1": "R",
            "l2": "C down",
            "r2": "C right",
            "select": "Z",
        },
        has=frozenset(PLACES) - {"l3", "r3", "home", "rstick"},
    ),
    "plain": Kind(),
}
CHOICES = tuple(KINDS)  # what a person can choose. Those below are told by the name alone
KINDS["8bitdo nintendo"] = Kind("8bitdo", NINTENDO)
KINDS["8bitdo plain"] = Kind("8bitdo", {**PLAIN, "select": "minus", "start": "plus"})
KINDS["steam deck"] = Kind("xbox", {**XBOX, "l1": "L1", "r1": "R1", "l2": "L2", "r2": "R2"})

BITDO, SONY, NINTENDO_, ADAPTER, N64 = 0x2DC8, 0x054C, 0x057E, (0x057E, 0x0337), (0x057E, 0x2019)
# 8BitDo prints the letters as Xbox does on some models and as Nintendo does on others, and sells some names with both
AS_XBOX = re.compile(r"ultimate 2C|fo[rx] xbox", re.I)  # "fox": so the kernel calls one of them
AS_NINTENDO = re.compile(
    r"^(?!.*ultimate).*?(\b(sn|sf|n|f|nes|snes|fc|sfc)30\b|\bzero\b|\blite\b|\bpro 2\b|\bmicro\b)", re.I
)
# other buttons than these four, or other places
NO_LETTERS = re.compile(
    r"\bM30\b|\bMD/Gen|joy-?con \([LR]\)|arcade|modkit|wheel|genesis|mega ?drive|wii remote|fight ?stick|gamecube|\bN64\b|drum|dance|dual psx",
    re.I,
)
BY_NAME = (
    (re.compile(r"\bswitch pro\b|nintendo switch|joy-?con|\b(s?nes|sfc)\b", re.I), "nintendo"),
    (re.compile(r"dual ?(shock|sense)|playstation|sixaxis|\bPS[345]\b", re.I), "playstation"),
    (re.compile(r"x-?box", re.I), "xbox"),
)

_table = {}


def table():
    if not _table:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "families.json"), encoding="utf-8") as f:
                said = json.load(f)
        except (OSError, ValueError):
            said = {}
        _table.update({i: name for name in ("xbox", "playstation", "nintendo") for i in said.get(name, "").split()})
    return _table


def of(name, maker=0, product=0):
    """the name of its Kind in KINDS, or "guitar". By the numbers first: a clone may call itself what it likes"""
    if "guitar" in name.lower():
        return "guitar"
    if (maker, product) == ADAPTER:
        return "gamecube"
    ours = maker == BITDO or "8bitdo" in name.lower()
    if (maker, product) == N64 or ours and re.search(r"8bitdo (N?64)\b", name, re.I):
        return "n64"
    if ours:
        return (
            "8bitdo plain"
            if re.search(r"\bM30\b|arcade", name, re.I)
            else "8bitdo"
            if AS_XBOX.search(name)
            else "8bitdo nintendo"
            if AS_NINTENDO.search(name)
            else "8bitdo plain"
        )
    # that of a Wii says "Remote" too
    if maker == NINTENDO_ and re.search(r"pro controller|classic", name, re.I):
        return "nintendo"
    if NO_LETTERS.search(name):
        return "plain"
    if re.fullmatch(r"(valve )?steam deck( controller)?", name.strip(), re.I):
        return "steam deck"
    return table().get("%04x:%04x" % (maker, product)) or (
        "playstation" if maker == SONY else next((kind for like, kind in BY_NAME if like.search(name)), "plain")
    )


def seen():
    """the kind that played last, or "" """
    try:
        with open(accent.ROOT + SEEN, encoding="utf-8") as f:
            said = f.read(40).strip()
    except (OSError, ValueError):
        said = ""
    return said if said in KINDS else ""


def last():
    return seen() or "plain"


def remember(kind):
    if kind not in KINDS or kind == seen():
        return
    try:
        with open(accent.ROOT + SEEN + ".new", "w", encoding="utf-8") as f:
            f.write(kind + "\n")
        os.replace(accent.ROOT + SEEN + ".new", accent.ROOT + SEEN)
    except OSError:
        pass
