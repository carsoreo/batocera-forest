"""Which controllers are awake, as the kernel tells it: no program is asked, and none is kept from a controller but by keep().
Knows nothing of windows."""

import glob
import os
import re
import struct
import time
import xml.etree.ElementTree as ET
from typing import NamedTuple

from forest import families, process

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows, where only the tests run

INPUT, UDEV, DEV = "/sys/class/input", "/run/udev/data", "/dev/input"
# Batocera's own tables of controllers: first what was set in its menu, then what it comes with
TABLES = "/userdata/system/configs/emulationstation/es_input.cfg", "/usr/share/emulationstation/es_input.cfg"
EVENT = struct.Struct("llHHi")
GRAB = 0x40044590


class Pad(NamedTuple):
    device: str  # event7
    name: str
    battery: object = None  # 0 to 100, or None when the kernel does not know
    kind: str = "plain"  # in families.KINDS, or "guitar"
    # the place of Batocera's hotkey: a button of its own, or on many a controller "select"
    home: str = "home"
    has: object = None  # its places, or None when Batocera does not know the controller


class Codes(NamedTuple):
    """which button is which, as the kernel numbers them: not the same on every kind of controller. These are the usual
    ones; None: it has none"""

    start: object = 315
    ok: object = 304  # below
    back: object = 305  # on the right
    minus: object = 314  # Select
    r1: object = 311
    hotkey: object = 316  # with it a button is a command to Batocera. On many a controller it is Select
    ways: tuple = ()  # ((544, "up"), ...): a d-pad that is made of buttons
    known: bool = False  # in Batocera's tables
    # every control: {"west": (KEY, 307, 1), "lx": (ABS, 0, -1), ...}; the last is the way it goes, for a stick to the
    # left and up
    at: object = None


KEY, ABS = 1, 3
# Batocera's names, which are those of a Super Nintendo's buttons, and ours, which are places
PLACES = {
    "b": "south",
    "a": "east",
    "y": "west",
    "x": "north",
    "pageup": "l1",
    "pagedown": "r1",
    "joystick1left": "lx",
    "joystick1up": "ly",
    "joystick2left": "rx",
    "joystick2up": "ry",
    **{n: n for n in ("l2", "r2", "l3", "r3", "select", "start", "hotkey", "up", "down", "left", "right")},
}
CODES = {"start": "start", "ok": "south", "back": "east", "minus": "select", "r1": "r1", "hotkey": "hotkey"}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def short(name):
    """the maker's name for a controller, without what every one of them says"""
    if "guitar" in name.lower():
        return "Guitar"
    if re.search(r"x-?box 360", name, re.I):
        return "Xbox 360"
    # a DualShock 4 calls itself no more than that
    if re.fullmatch(
        r"(sony (interactive entertainment|computer entertainment) )?wireless controller", name.strip(), re.I
    ):
        return "PlayStation"
    return (
        re.sub(
            r"\s+",
            " ",
            re.sub(
                r"\b(sony interactive entertainment|sony|microsoft|wireless|bluetooth|usb|controller|gamepad|joystick|pad)\b",
                "",
                name,
                flags=re.I,
            ),
        ).strip(" -")
        or "Controller"
    )


def battery(device, sys_input=INPUT):
    """what the kernel says of the battery of /dev/input/eventN"""
    at = os.path.realpath("%s/%s/device" % (sys_input, os.path.basename(device)))
    for _ in range(3):  # the input device, the HID or USB device above it, and one more
        for path in glob.glob(glob.escape(at) + "/power_supply/*/capacity") + glob.glob(
            glob.escape(at) + "/device/power_supply/*/capacity"
        ):
            try:
                return min(max(int(_read(path)), 0), 100)
            except ValueError:
                pass
        at = os.path.dirname(at)
    return None


def has(bits, code):
    """is a button in a list of the kernel's, "7cdb000000000000 0 0 0 0"? The last word holds the lowest 64"""
    words = bits.split()
    word = code // 64
    return word < len(words) and bool(int(words[-1 - word], 16) >> code % 64 & 1)


def kind(found=None, first=None, said=None):
    """what the pictures and the hints are drawn for: the controller of the first player (event7), else the one that is
    most likely in somebody's hands, else the kind that played last. A guitar has a picture of its own, and an adapter
    for GameCube controllers is there also when nobody holds one. When the owner has chosen a kind, that one is drawn;
    the hotkey is still where it is on theirs"""
    from forest import settings

    said = said or settings.get("pad")
    found = [p for p in (awake() if found is None else found) if p.kind != "guitar"]
    one = next((p for p in found if p.device == first and (said == "auto" or p.kind != "gamecube")), None) or next(
        (p for p in found if p.kind != "gamecube"), None
    )
    if one is None and said == "auto" and found and not families.seen():
        one = found[0]
    its = families.KINDS[said if said != "auto" else one.kind if one else families.last()]
    if one is None:
        return its
    has = its.has if said != "auto" or one.has is None else one.has if its.has is None else one.has & its.has
    return its._replace(hot=one.home if one.home in its.printed and one.home != "home" else its.hot, has=has)


def first(proc="/proc"):
    """the controller of player 1 (event7), from the launcher's own command line, or "" """
    pid = process.find(process.GAME, 3, proc)
    words = [w.decode("utf-8", "replace") for w in process.words(pid, proc)] if pid else []
    return next((os.path.basename(path) for name, path in zip(words, words[1:]) if name == "-p1devicepath"), "")


def _number(text):
    try:
        return int(text)
    except (TypeError, ValueError):
        return None


def _control(x):
    """(KEY or ABS, its code, the way it goes) of one line; where the code is missing, "3" for the fourth of its kind"""
    what, n, value, code = x.get("type"), _number(x.get("id")), _number(x.get("value")) or 1, _number(x.get("code"))
    if n is None:
        return None
    if what == "button":
        return KEY, code if code is not None else str(n), 1
    if what == "axis":
        return ABS, code if code is not None else str(n), 1 if value > 0 else -1
    # up and left are less than nothing
    if what == "hat" and value in (1, 2, 4, 8):
        return ABS, 16 + 2 * n + (value in (1, 4)), 1 if value in (2, 4) else -1
    return None


def _table(path):
    """the controllers of one es_input.cfg: [((bus, vendor, product, version), name, {place: control})]"""
    out = []
    try:
        rows = ET.parse(path).getroot().findall("inputConfig")
    except (OSError, ET.ParseError):
        return out
    for row in rows:
        guid = row.get("deviceGUID") or ""
        # 4 to 8 may hold a sum of the name
        try:
            ids = tuple(int(guid[i + 2 : i + 4] + guid[i : i + 2], 16) for i in (0, 8, 16, 24))
        except ValueError:
            continue  # the keyboard
        at = {PLACES[x.get("name")]: _control(x) for x in row.findall("input") if x.get("name") in PLACES}
        out.append((ids, (row.get("deviceName") or "").strip(), {place: c for place, c in at.items() if c}))
    return out


_tables = {}


def _rows(path):
    try:
        stamp = os.stat(path).st_mtime_ns
    except OSError:
        return ()
    if _tables.get(path, (None,))[0] != stamp:
        _tables[path] = stamp, _table(path)
    return _tables[path][1]


def bits(text):
    """the numbers in a list of the kernel's, "7cdb000000000000 0 0 0 0": the last word holds the lowest 64"""
    return [64 * n + b for n, word in enumerate(reversed(text.split())) for b in range(64) if int(word, 16) >> b & 1]


def _found(ids, name, tables):
    """the controls of a controller. As the menu looks for it: the very same one in all tables, then in each one with
    the same numbers, or with the same name"""
    tables = [_rows(path) for path in tables]
    looks = [(rows, lambda r: r[0] == ids and r[1] == name) for rows in tables] + [
        (rows, like) for rows in tables for like in (lambda r: r[0] == ids, lambda r: r[1] == name)
    ]
    return next((r[2] for rows, like in looks for r in rows if like(r)), None)


def codes(device, sys_input=INPUT, tables=TABLES):
    """the buttons of /dev/input/eventN"""
    at = "%s/%s/device" % (sys_input, os.path.basename(device))
    name = _read(at + "/name").strip()
    try:
        ids = tuple(int(_read("%s/id/%s" % (at, x)), 16) for x in ("bustype", "vendor", "product", "version"))
    except ValueError:
        return Codes()
    row = _found(ids, name, tables)
    if row is None:
        return Codes()
    # counted as SDL does: from the first button of a joystick on, then the rest; axes without the d-pad's
    if any(isinstance(c[1], str) for c in row.values()):
        keys = sorted(bits(_read(at + "/capabilities/key")), key=lambda c: (c < 0x120, c))
        axes = [c for c in bits(_read(at + "/capabilities/abs")) if not 16 <= c < 24]
        row = {
            place: (what, code, way)
            if not isinstance(code, str)
            else (what, dict(enumerate(keys if what == KEY else axes)).get(int(code)), way)
            for place, (what, code, way) in row.items()
        }
        row = {place: c for place, c in row.items() if c[1] is not None}
    keys = {place: code for place, (what, code, _) in row.items() if what == KEY}
    if "start" not in keys:
        return Codes()
    return Codes(
        **{ours: keys.get(place) for ours, place in CODES.items()},
        ways=tuple((keys[w], w) for w in ("up", "down", "left", "right") if w in keys),
        known=True,
        at=row,
    )


def places(its):
    """(where the hotkey is, the places there are) of a controller's codes"""
    if not its.known:
        return "home", None
    at = its.at
    home = next(
        (
            p
            for p in ("select", "start", "l1", "r1", "l2", "r2", "l3", "r3", "south", "east", "west", "north")
            if p in at and at.get("hotkey") == at[p]
        ),
        "home",
    )
    more = {"dpad": "up", "lstick": "lx", "rstick": "rx"}
    return home, frozenset({p for p in at if p in families.PLACES} | {p for p, by in more.items() if by in at} | {home})


def awake(sys_input=INPUT, udev=UDEV, tables=TABLES):
    """every controller with a Start button, in the order in which they came"""
    found = []
    for at in sorted(glob.glob(sys_input + "/event*"), key=lambda p: int(re.sub(r"\D", "", os.path.basename(p)) or 0)):
        its = codes(at, sys_input, tables)
        if has(_read(at + "/device/capabilities/key"), its.start) and "ID_INPUT_JOYSTICK=1" in _read(
            "%s/c%s" % (udev, _read(at + "/dev").strip())
        ):
            name = _read(at + "/device/name").strip()
            try:
                ids = [int(_read(at + "/device/id/" + x), 16) for x in ("vendor", "product")]
            except ValueError:
                ids = [0, 0]
            found.append(
                Pad(os.path.basename(at), short(name), battery(at, sys_input), families.of(name, *ids), *places(its))
            )
    return found


def quiet(fd, sticks=True):
    """is nothing held there, no button, no d-pad and no stick? Who takes a controller for himself has to wait for that: the
    others would miss that it is let go, and walk on through their lists"""
    down = bytearray(96)
    fcntl.ioctl(fd, 0x80604518, down)
    if any(down):
        return False
    for code in (16, 17, *((0, 1) if sticks else ())):  # the d-pad, and the left stick
        data = bytearray(24)
        try:
            fcntl.ioctl(fd, 0x80184540 + code, data)
        except OSError:
            continue
        now, low, high, *_ = struct.unpack("6i", data)
        if now if code >= 16 else high > low and abs(2 * now - low - high) > 0.35 * (high - low):
            return False
    return True


class Presses:
    """was Start pressed, and nothing else with it? Reads beside the programs that have the controllers"""

    DRIFTS = 3.0  # seconds after which a stick that never rests is taken all the same

    def __init__(self, dev=DEV, clock=time.monotonic):
        self.dev, self.files, self.down, self.kept, self.starts = dev, {}, {}, set(), {}
        self.clock, self.since = clock, {}

    def watch(self, devices):
        for name in set(self.files) - set(devices):
            self.drop(name)
        for name in set(devices) - set(self.files):
            try:
                self.files[name] = os.open(self.dev + "/" + name, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                self.down[name] = set()
                self.starts[name] = codes(name).start
                self.since[name] = self.clock()
            except OSError:
                pass

    def drop(self, name):
        os.close(self.files.pop(name))
        self.down.pop(name)
        self.kept.discard(name)

    def start(self):
        hit = False
        for name, fd in list(self.files.items()):
            try:
                while data := os.read(fd, EVENT.size * 64):
                    for *_, kind, code, value in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size]):
                        if kind != 1 or value == 2:
                            continue
                        (self.down[name].add if value else self.down[name].discard)(code)
                        hit |= value == 1 and code == self.starts[name] and self.down[name] == {code}
            except BlockingIOError:
                pass
            except OSError:
                self.drop(name)  # it has gone to sleep
        return hit

    def keep(self):
        """for ever again and again, until the program ends: nobody else hears of a button any more, on each controller
        as soon as nothing is held there. The others then know of every button that they saw go down that it came up"""
        self.start()
        for name, fd in self.files.items():
            if name in self.kept or self.down[name]:
                continue
            try:
                if quiet(fd, self.clock() - self.since[name] < self.DRIFTS):
                    fcntl.ioctl(fd, GRAB, 1)
                    self.kept.add(name)
            except OSError:
                pass  # another program has it to itself
