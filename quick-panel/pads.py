"""The pads, straight from the kernel: which combination is held, who gets the presses, and what the others are owed when
they get the pad back. The kernel hands a grabbed pad's events to the one program that grabbed it, and gives the pad free
when that program ends, however it ends.

The home button alone grabs its pad for a moment (ARMED), so the button that makes the combination reaches nobody else.
When it turns out to be another combination, the others are told what they missed, a few milliseconds late. Where Batocera's hotkey
is Select, which is a button of the games too, nothing is taken: Select + R1 opens the panel, and the game hears it as well."""

import ctypes
import glob
import os
import struct
import sys

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows, where only the tests run
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest.look import LOW  # noqa: E402
from forest.pads import TABLES, Codes, codes  # noqa: E402

HOME, MINUS, RB, A, B, START = 316, 314, 311, 304, 305, 315
SYN, KEY, ABS = 0, 1, 3
DROPPED = 3  # the kernel's word, of the kind SYN, that we were too slow and it threw presses away
HAT = {16: ("left", "right"), 17: ("up", "down")}
STICK = {0: ("left", "right"), 1: ("up", "down")}
ALONE = 1.0  # seconds home may be held alone before its pad goes back to the others
EVENT = struct.Struct("llHHi")
GRAB, MASK, KEYS, ID = 0x40044590, 0x40104593, 0x80604518, 0x80084502
INPUT = "/dev/input"


def homes(its, has_home=False, played=False):
    """{button: (is it one of its own, {button: what the two do})}: what makes a combination on this kind of pad"""
    both = {b: what for b, what in ((its.minus, "panel"), (its.r1, "card"), (its.start, "quit")) if b is not None}
    if its.hotkey is not None and its.hotkey not in (its.minus, its.start):
        return {its.hotkey: (True, both)}
    # the kernel knows one that the table does not name
    out = {HOME: (True, both)} if has_home and HOME not in (its.minus, its.start, its.ok, its.back, its.r1) else {}
    # not where both are played with together: Select is a guitar's star power and R1 a fret, or Z and R of a GameCube
    if its.hotkey == its.minus and None not in (its.minus, its.r1) and not played:
        out[its.minus] = False, {its.r1: "panel"}
    return out


def opens(homes, kind):
    """what opens the panel, as it is printed on this controller: "Home + Minus". kind: one of families.KINDS"""
    own = next((code for code, (its_own, _) in homes.items() if its_own), None)
    first = kind.printed["select"] if own is None else kind.printed["home"] if own == HOME else kind.home
    return " + ".join(w[:1].upper() + w[1:] for w in (first, kind.printed["r1" if own is None else "select"]))


class Combo:
    """home with minus opens the panel, home with RB the controls. feed() and tick() say what to do with the pad: "arm"
    take it, "watch" only hear all its buttons, "pass" give it back with all that was missed, "panel" or "card" open,
    "quit" end the game: only where Batocera cannot any more"""

    def __init__(self, homes=None):
        self.phase, self.at, self.homes, self.home = (
            "idle",
            0,
            homes or {HOME: (True, {MINUS: "panel", RB: "card", START: "quit"})},
            None,
        )

    def feed(self, code, down, now, wanted=("panel", "card")):
        """a button; any other control moved far counts as one with code 0"""
        own = self.homes.get(code, (False,))[0]
        if (
            down
            and code in self.homes
            and (self.phase == "idle" or self.phase == "passed" and own and code != self.home)
        ):
            self.home, self.at, self.phase = code, now, "armed" if own else "passed"
            return "arm" if own else "watch"
        if code == self.home:
            if not down:
                was, self.phase, self.home = self.phase, "idle", None
                return "pass" if was == "armed" else None
        elif down and self.phase in ("armed", "passed"):
            what = self.homes[self.home][1].get(code)
            if what in wanted:
                self.phase = "open"
                return what
            if self.phase == "armed":
                self.phase = "passed"
                return "pass"
        return None

    def tick(self, now):
        if self.phase == "armed" and now - self.at >= ALONE:
            self.phase = "passed"
            return "pass"
        return None

    # held: the home button that is down since before; its release counts
    def reset(self, held=None):
        self.home = held
        self.phase = "idle" if held is None else "open"


class Buttons:
    """one pad's events as presses of the panel: up down left right ok back home. What is held since before the panel
    came counts only after a release"""

    def __init__(self, held=(), its=Codes(), homes=(HOME,)):
        self.held, self.old = {}, set(held)
        self.names = {
            **({} if its.known else {A: "ok", B: "back"}),
            its.back: "back",
            its.ok: "ok",
            **dict(its.ways),
            **dict.fromkeys(homes, "home"),
        }

    def feed(self, kind, code, value, low=-32768, high=32767):
        """(name, down) when something changes, else None"""
        if kind == KEY:
            if code in self.old:
                if not value:
                    self.old.discard(code)
                return None
            return (self.names[code], bool(value)) if code in self.names and value != 2 else None
        ways = HAT.get(code) or STICK.get(code) if kind == ABS else None
        if not ways:
            return None
        part = value if code in HAT else (value - (low + high) / 2) / ((high - low) / 2 or 1)
        # let go later than it is taken, or it would flutter
        was = self.held.get(code, 0)
        far = 0.35 if was else 0.6
        now = (part > far) - (part < -far)
        if now == was:
            return None
        self.held[code] = now
        return (ways[now > 0], True) if now else (ways[was > 0], False)


def owed(before, after, now, presses=True, homes=(HOME,)):
    """What to send to the programs that did not have the pad, as (kind, code, value). before and after: the pad's state
    just before and just after it was grabbed; they saw one of the two. The kernel sends only changes, so a value they
    know wrong is sent once more and then the right one. Home comes last: RetroArch ignores the rest while it is down.
    presses=False keeps back what is still held: it was meant for us"""
    out = []
    for thing in sorted(set(before) | set(after) | set(now), key=lambda t: (t[1] in homes, t)):
        is_ = now.get(thing, 0)
        seen = next((v for v in (after.get(thing, 0), before.get(thing, 0)) if v != is_), is_)
        if seen == is_ or (thing[0] == KEY and is_ and not presses):
            continue
        out += [(*thing, seen), (*thing, is_)]
    return out


def rest(value, low, high):
    """where a stick or a trigger is when nobody touches it: in the middle, or at its end. value: where it is as the
    controller comes on. A stick may count from 0, as those of a PlayStation do"""
    middle = (low + high) / 2
    return middle if low < 0 or abs(value - middle) < abs(value - low) else low


class Pad:
    """one pad; OSError when it has gone to sleep"""

    def __init__(self, path):
        self.path, self.fd = path, os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            its = self.codes = codes(path)
            if not self.has(KEY, its.start) or not its.known and not (self.has(KEY, its.ok) and self.has(ABS, 0)):
                raise ValueError(path)
            self.name = self._name()
            self.ranges, self.rests = {}, {}
            for code in range(18):
                # low, high, noise
                if self.has(ABS, code):
                    value, low, high, noise = self._abs(code)[:4]
                    self.ranges[code], self.rests[code] = (low, high, noise), rest(value, low, high)
        except BaseException:
            os.close(self.fd)
            raise
        self.homes = homes(its, self.has(KEY, HOME), any(w in self.name.lower() for w in ("guitar", "gamecube")))
        self.grabbed, self.combo, self.buttons = False, Combo(self.homes), Buttons()
        self.listen("home")

    def close(self):
        os.close(self.fd)

    def has(self, kind, code):
        bits = bytearray(96)
        fcntl.ioctl(self.fd, 0x80604520 + kind, bits)
        return bool(bits[code // 8] >> code % 8 & 1)

    def _name(self):
        text = bytearray(128)
        fcntl.ioctl(self.fd, 0x80804506, text)
        return text.split(b"\0")[0].decode("utf-8", "replace")

    def _abs(self, code):
        data = bytearray(24)
        fcntl.ioctl(self.fd, 0x80184540 + code, data)
        return struct.unpack("6i", data)

    def _mask(self, kind, bits):
        """which events of a kind reach us; what does not does not wake us either"""
        data = ctypes.create_string_buffer(bits, len(bits))
        fcntl.ioctl(self.fd, MASK, struct.pack("IIQ", kind, len(bits), ctypes.addressof(data)))

    def listen(self, what):
        """ "home": only that button, so a game that is played costs us nothing. "keys": all buttons. "all": sticks too.
        "none" """
        kinds = {"none": 0, "home": 1 << KEY, "keys": 1 << KEY, "all": 0xFFFFFFFF}[what]
        keys = sum(1 << home for home in self.homes).to_bytes(96, "little") if what == "home" else b"\xff" * 96
        try:
            self._mask(SYN, kinds.to_bytes(8, "little"))
            self._mask(KEY, keys)
        except OSError as e:
            # gone; an old kernel without masks only costs more
            if e.errno == 19:
                raise

    def read(self):
        out, lost, data = [], False, None
        while data is None or len(data) == 64 * EVENT.size:
            try:
                data = os.read(self.fd, 64 * EVENT.size)
            except BlockingIOError:
                break
            for _, _, kind, code, value in EVENT.iter_unpack(data):
                if kind != SYN:
                    out.append((kind, code, value))
                elif code == DROPPED:
                    lost = True
        if lost:  # what was let go among them would count as held for ever
            now = self.state()
            out += [(KEY, c, 0) for c in sorted({*self.buttons.names, *self.buttons.old}) if (KEY, c) not in now] + [
                (*t, v) for t, v in now.items() if t[0] == ABS
            ]
        return out

    def state(self):
        """what is pressed and where the sticks are. Asking throws away the presses that wait in read(): the answer
        holds them"""
        keys = bytearray(96)
        fcntl.ioctl(self.fd, KEYS, keys)
        found = {(KEY, c): 1 for c in range(1, 0x300) if keys[c // 8] >> c % 8 & 1}
        found.update({(ABS, c): self._abs(c)[0] for c in self.ranges})
        return found

    def down(self):
        return {c for kind, c in self.state() if kind == KEY}

    def quiet(self):
        """nothing is pressed"""
        s = self.state()
        return not any(kind == KEY or (c in HAT and v) for (kind, c), v in s.items())

    def grab(self):
        if self.grabbed:
            return
        self.before = self.state()
        fcntl.ioctl(self.fd, GRAB, 1)
        self.grabbed = True
        self.after = self.state()
        self.listen("all")

    def give_back(self, presses, mask="home"):
        """to the others again, with what they missed. Our own copy of it is kept out"""
        if self.grabbed:
            fcntl.ioctl(self.fd, GRAB, 0)
            self.grabbed = False
            self.listen("none")
            self.read()
            tell = [
                t
                for t in owed(self.before, self.after, self.state(), presses, self.homes)
                if t[0] == KEY or t[1] in HAT or self.far(t[1])
            ]
            self.write(tell)
        self.listen(mask)

    def far(self, code):
        """did a stick or trigger move more than its noise while we had the pad?"""
        now, noise = self._abs(code)[0], self.ranges[code][2]
        return max(abs(now - s.get((ABS, code), now)) for s in (self.before, self.after)) > 2 * noise

    def write(self, events):
        for e in events:
            os.write(self.fd, EVENT.pack(0, 0, *e) + EVENT.pack(0, 0, SYN, 0, 0))

    def moved(self, code, value):
        """is a stick, trigger or the d-pad away from its rest? It makes a combination with home as a button does"""
        if code in HAT:
            return value != 0
        low, high, _ = self.ranges.get(code, (-1, 1, 0))
        at = self.rests.get(code, (low + high) / 2)
        return abs(value - at) > (high - at) / 2

    def ways(self):
        """{code: where it is} of the d-pad and the left stick"""
        return {code: self._abs(code)[0] for code in (*HAT, *STICK) if code in self.ranges}

    def battery(self):
        return battery(os.path.basename(self.path))


def battery(event, sys="/sys/class/input"):
    """ "80%", or "" when the kernel does not tell (the 2.4G receivers do not)"""
    for folder in glob.glob("%s/%s/device/device/power_supply/*" % (sys, event)):
        for name, form in (("capacity", "%s%%"), ("capacity_level", "%s")):
            try:
                with open(folder + "/" + name) as f:
                    text = f.read().strip()
            except OSError:
                continue
            if text and text != "Unknown":
                return form % text
    return ""


def low(battery):
    """is it time to charge it? battery: as battery() says it"""
    return battery in ("Low", "Critical") or battery[:-1].isdigit() and int(battery[:-1]) <= LOW


def number(path):
    return int("".join(filter(str.isdigit, os.path.basename(path))) or 0)


def short(name):
    """ "8BitDo Ultimate 2C Wireless Controller" -> "8BitDo Ultimate 2C" """
    for word in (
        "Sony Interactive Entertainment ",
        "Sony Computer Entertainment ",
        " Controller",
        " Wireless",
        " controller",
        " pad",
        " Gamepad",
    ):
        name = name.replace(word, "")
    # a DualShock 4 calls itself "Wireless Controller"
    return "PlayStation" if name.strip() == "Wireless" else name.strip() or "Controller"


class Pads:
    """all pads that are awake"""

    def __init__(self, folder=INPUT, open_=Pad):
        self.folder, self.open, self.all, self.no, self.set = folder, open_, {}, {}, None

    def scan(self):
        """(new, gone)"""
        try:
            there = {self.folder + "/" + n for n in os.listdir(self.folder) if n.startswith("event")}
        except OSError:
            there = set()
        try:
            now = os.stat(TABLES[0]).st_mtime_ns
        except OSError:
            now = 0
        # a controller was set up in the menu: all of them anew
        if self.set not in (None, now):
            self.no, there_ = {}, set()
        else:
            there_ = there
        self.set = now
        gone = [self.all.pop(p) for p in list(self.all) if p not in there_]
        self.no = {p: i for p, i in self.no.items() if p in there}
        new = []
        for path in sorted(there - set(self.all), key=number):
            try:
                inode = os.stat(path).st_ctime_ns
                # seen before: a keyboard, or the like
                if self.no.get(path) == inode:
                    continue
                pad = self.open(path)
            except ValueError:
                self.no[path] = inode
                continue
            except OSError:
                continue  # asleep again, or not ready yet: the next look
            self.all[path] = pad
            new.append(pad)
        return new, gone

    def __iter__(self):
        return iter(sorted(self.all.values(), key=lambda p: number(p.path)))

    def __len__(self):
        return len(self.all)
