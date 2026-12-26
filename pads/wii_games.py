#!/usr/bin/env python3
"""Sets how a Wii game is held, for its file alone, in batocera.conf. Run on the box:
wii_games.py side <file> ...      Remote held sideways
wii_games.py nunchuk <file> ...   Remote and Nunchuk: a pad profile for each controller that is awake, made from Batocera's table of its buttons
A game that has a line of either kind already is left alone. Undo: delete the lines."""

import glob
import os
import re
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import pads  # noqa: E402

CONF, ROMS = "/userdata/system/batocera.conf", "/userdata/roms/wii"
PROFILES, INPUT = "/userdata/system/configs/dolphin-emu/Profiles/Wiimote", "/sys/class/input"
# comes along, for the 8BitDo Ultimate 2C: the same as is made here for it
OURS = "8BitDo Nunchuk.ini"
# what the Remote and the Nunchuk have, and the place of the button that does it. Two or four ways: up and down, left
# and right
BUTTONS = (
    ("Buttons/A", "south"),
    ("Buttons/B", "east"),
    ("Buttons/1", "west"),
    ("Buttons/2", "north"),
    ("Buttons/-", "select"),
    ("Buttons/+", "start"),
    ("Buttons/Home", "l3"),
)
LAST = (("Nunchuk/Buttons/C", "l2"), ("Nunchuk/Buttons/Z", "r2"))
LINES = {"side": ("controller_mode", "side"), "nunchuk": ("use_pad_profiles", "1")}


def add(text, how, files):
    """(the new text, the files that had a line already)"""
    key, value = LINES[how]
    had = []
    for name in files:
        # Batocera leaves these out of a name when it looks for its lines
        game = 'wii["%s"].' % re.sub("[=#]", "", name)
        if any(line.startswith(game + k + "=") for line in text.splitlines() for k, _ in LINES.values()):
            had.append(name)
        else:
            text = text.rstrip("\n") + "\n%s%s=%s\n" % (game, key, value)
    return text, had


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def profile(name, at, keys, axes):
    """Dolphin's lines for a controller, or None when it has too few buttons for a Remote and a Nunchuk. at: its
    controls, as in forest/pads.py; keys, axes: all that the kernel has of it. Dolphin counts them, and its own names
    for them are not always right"""

    def one(place, way=1):
        what, code, goes = at[place]
        there = keys if what == pads.KEY else axes
        return (
            "`Button %d`" % there.index(code)
            if what == pads.KEY
            else "`Axis %d%s`" % (there.index(code), "+" if goes * way > 0 else "-")
        )

    def ways(start, up, down, left, right):
        """up and left are in the table, down and right too for a d-pad, but not for a stick"""
        return [
            "%s/%s = %s" % (start, word, one(*p))
            for word, p in (("Up", up), ("Down", down), ("Left", left), ("Right", right))
        ]

    stick = lambda x, y: ((y,), (y, -1), (x,), (x, -1))
    try:
        return (
            "\n".join(
                [
                    "[Profile]",
                    "Device = evdev/0/" + name,
                    "Source = 1",
                    "Extension = Nunchuk",
                    *(
                        "%s = %s" % (what, one(place))
                        for what, place in BUTTONS
                        if place in at or place not in ("select", "l3")
                    ),
                    *ways("D-Pad", ("up",), ("down",), ("left",), ("right",)),
                    *ways("IR", *stick("rx", "ry")),
                    *("Shake/%s = %s" % (axis, one("r1")) for axis in "XYZ"),
                    *ways("Nunchuk/Stick", *stick("lx", "ly")),
                    "Nunchuk/Stick/Dead Zone = 10.",
                    *("%s = %s" % (what, one(place)) for what, place in LAST),
                ]
            )
            + "\n"
        )
    except (KeyError, ValueError):
        return None


def profiles(folder=PROFILES, inputs=INPUT, tables=pads.TABLES):
    """Dolphin finds a profile by the controller's name: one for each that is awake. Gives [(name, did it work)] of
    those without one"""
    out = []
    if not os.path.isdir(folder):
        return out
    have = "".join(read(p) for p in glob.glob(glob.escape(folder) + "/*.ini"))
    for at in sorted(glob.glob(inputs + "/event*/device")):
        name = read(at + "/name").strip()
        its = pads.codes(os.path.basename(os.path.dirname(at)), inputs, tables)
        keys = pads.bits(read(at + "/capabilities/key"))
        if its.start not in keys or not (its.known or 304 in keys) or "/%s\n" % name in have or name in dict(out):
            continue
        text = profile(name, its.at, keys, pads.bits(read(at + "/capabilities/abs"))) if its.known else None
        out.append((name, bool(text)))
        if text:
            with open(
                "%s/%s Nunchuk.ini" % (folder, re.sub(r"[^\w .()+-]", "", name)), "w", encoding="utf-8", newline=""
            ) as f:
                f.write(text)
    return out


def main(argv, conf=CONF, roms=ROMS, folder=PROFILES, inputs=INPUT):
    if len(argv) < 2 or argv[0] not in LINES:
        sys.exit(__doc__)
    there = [n for n in argv[1:] if os.path.exists(os.path.join(roms, n))]
    for n in argv[1:]:
        if n not in there:
            print("no such file:", n)
    with open(conf, encoding="utf-8", errors="surrogateescape", newline="") as f:
        old = f.read()
    new, had = add(old, argv[0], there)
    for n in had:
        print("has a line already:", n)
    if new != old:  # whole, then moved over the old one: a power cut leaves the old file or the new one
        with open(conf + ".new", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(conf + ".new", os.stat(conf).st_mode & 0o777)
        os.replace(conf + ".new", conf)
    print("added:", len(there) - len(had))
    for name, fits in profiles(folder, inputs) if argv[0] == "nunchuk" else ():
        print(
            "profile made for" if fits else "no profile yet for",
            name + ("" if fits else ": it has too few buttons, or was never set up in the menu. See docs/pads.md"),
        )


if __name__ == "__main__":
    main(sys.argv[1:])
