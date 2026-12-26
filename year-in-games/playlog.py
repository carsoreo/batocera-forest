#!/usr/bin/env python3
"""What was played: one line for each game, from the day this is on the box. The menu keeps only totals, and a game that was left on for a
night counts there like one that was played. Private to the box: nothing here is sent anywhere. Batocera's launcher starts it, see play-log.sh.

  playlog.py                    the last plays
  playlog.py learn [folder ...] what the menu's lists knew before this log began, and what old copies of them say: gamelist.xml with anything
                                behind its name beside the lists, and what lies in these folders. Can be run again

A line of plays.jsonl:  {"game": "gamecube/Kart.rvz", "name": "Kart", "start": "2027-01-09T20:01:10", "end": "2027-01-09T20:43:30", "minutes": 41, "pads": 3}
minutes: with a controller in somebody's hands. A stretch in which nothing was touched for longer than IDLE does not count, and a game that is
left on ends with the last touch. null: nobody can tell, because the game took the controllers away from everybody else. pads: how many were touched.

A mobile device can put plays of its own beside it, as <name>.json in the folder devices:
  {"device": "mobile device", "plays": [lines as above], "totals": [{"game": "steam/Hades", "name": "Hades", "year": 2027, "minutes": 340, "last": "2027-03-02"}]}
plays: when it knows each one. totals: when it knows no more than that. A game is in one of the two."""

import glob
import json
import os
import re
import signal
import struct
import sys
import time
import xml.etree.ElementTree as ET

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows, where only the tests run
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, process  # noqa: E402

FOLDER, ROMS = "/userdata/system/play-log", "/userdata/roms"
PLAYS, BEFORE, NOW, DEVICES = (FOLDER + "/" + n for n in ("plays.jsonl", "before.json", "now.json", "devices"))
GAME = "/tmp/game.xml"  # what the menu knows of the game it started last
# seconds: from look to look; so long nobody plays without touching anything; a power cut loses no more; shorter is no
# play
STEP, IDLE, SAVE, LEAST = 20, 15 * 60, 600, 60
# what the menu starts like a game: films, programs, music, pictures
NOT_GAMES = {"kodi", "flatpak", "library", "vgmplay", "imageviewer", "screenshots", "recordings", "odcommander"}
FORM = "%Y-%m-%dT%H:%M:%S"


def real(path):
    return accent.ROOT + path


def write(path, text):
    """whole, then moved over the old one; nobody else on the network reads it"""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        os.chmod(path + ".new", 0o600)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def load(path):
    try:
        with open(real(path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def plays(path=PLAYS):
    """the lines, those that make sense: a power cut can leave half a one"""
    try:
        with open(real(path), encoding="utf-8", errors="replace") as f:
            rows = f.read().splitlines()
    except OSError:
        return []
    found = []
    for row in rows:
        try:
            said = json.loads(row)
        except ValueError:
            continue
        if isinstance(said, dict):
            found.append(said)
    return found


def add(line):
    os.makedirs(real(FOLDER), mode=0o700, exist_ok=True)
    fd = os.open(real(PLAYS), os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "r+b") as f:
        # after a power cut
        size = f.seek(0, 2)
        half = size and (f.seek(size - 1), f.read(1))[1] != b"\n"
        f.write(b"\n" * bool(half) + json.dumps(line).encode("ascii") + b"\n")
        f.flush()
        os.fsync(f.fileno())


# ---- was anything touched?

EVENT, KEY, ABS = struct.Struct("llHHi"), 1, 3
TAKES = 4  # looks in which a game may take the controllers
# a stick has to go through this part of its way: one that trembles on the table does not play
FAR = 6


class Pad:
    """a controller, keyboard or mouse. The kernel keeps its last 64 events for us, and nothing wakes us for them: one
    look now and then is enough"""

    def __init__(self, path, pad=True):
        self.path, self.pad, self.fd, self.span, self.at, self.was = (
            path,
            pad,
            os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC),
            {},
            {},
            None,
        )

    def way(self, code):
        """how far this stick can go at all"""
        if code not in self.span:
            data = bytearray(24)
            try:
                fcntl.ioctl(self.fd, 0x80184540 + code, data)
                _, low, high, *_ = struct.unpack("6i", data)
            except OSError:
                low, high = 0, 0
            self.span[code] = high - low
        return self.span[code]

    def events(self):
        out = []
        while True:
            try:
                data = os.read(self.fd, EVENT.size * 64)
            except BlockingIOError:
                return out
            if not data:
                return out
            out += [e[2:] for e in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size])]

    def state(self):
        """(which buttons are down, {stick: where it is}). The kernel says that also when another program has the
        controller to itself, and we hear none of its events"""
        keys = bytearray(96)
        fcntl.ioctl(self.fd, 0x80604518, keys)
        at = {}
        for code in (0, 1, 2, 3, 4, 5, 16, 17):
            data = bytearray(24)
            try:
                fcntl.ioctl(self.fd, 0x80184540 + code, data)
                at[code] = struct.unpack("6i", data)[0]
            except OSError:
                pass
        return bytes(keys), at

    def moved(self):
        """is it held in another way than at the last look? One that lies on its button all night is not"""
        now, was = self.state(), self.was
        self.was = now
        return was is not None and (
            now[0] != was[0]
            or any(self.way(c) > 0 and abs(v - was[1].get(c, v)) * FAR >= self.way(c) for c, v in now[1].items())
        )

    def touched(self):
        """since the last look. OSError when it is gone"""
        hit, seen = False, {}
        for kind, code, value in self.events():
            # 2: a mouse that is moved
            if kind == KEY or kind == 2:
                hit = True
            elif kind == ABS:
                seen.setdefault(code, []).append(value)
        for code, values in seen.items():
            values = ([self.at[code]] if code in self.at else []) + values
            self.at[code] = values[-1]
            way = self.way(code)
            if way > 0 and (max(values) - min(values)) * FAR >= way:
                hit = True
        return self.moved() or hit

    def close(self):
        os.close(self.fd)


def devices(folder="/dev/input", udev="/run/udev/data", sys_input="/sys/class/input"):
    """[(path, is it a controller)] of what a person can touch. Not the keyboard on which Batocera itself presses the
    hotkeys"""
    found = []
    for path in sorted(glob.glob(folder + "/event*")):
        at = "%s/%s" % (sys_input, os.path.basename(path))
        say = ""
        try:
            with open(at + "/device/name", encoding="utf-8", errors="replace") as f:
                name = f.read()
            with (
                open(at + "/dev") as f,
                open("%s/c%s" % (udev, f.read().strip()), encoding="utf-8", errors="replace") as g,
            ):
                say = g.read()
        except OSError:
            continue
        if "batocera" not in name.lower() and re.search(r"ID_INPUT_(JOYSTICK|KEYBOARD|MOUSE)=1", say):
            found.append((path, "ID_INPUT_JOYSTICK=1" in say))
    return found


class Hands:
    """everything that can be touched, looked at now and then. had: the system's files for the controllers that were
    awake when the game was started. blind: nobody can tell whether something is touched"""

    def __init__(self, find=devices, make=Pad, had=()):
        self.find, self.make, self.had, self.all, self.used, self.looks, self.blind = (
            find,
            make,
            had,
            {},
            set(),
            0,
            False,
        )

    def look(self):
        """was anything touched since the last time?"""
        there = dict(self.find())
        hit = False
        self.looks += 1
        # a game that takes a controller to itself, as Dolphin does with its adapter, does so at its start, and for all
        # others the controller is gone then.
        # One that goes later has only gone to sleep
        if self.looks == 1 and any(not os.path.exists(p) for p in self.had):
            self.blind = True
        for path in list(self.all):
            try:
                one = self.all[path].touched()
            except OSError:
                gone = self.all.pop(path)
                gone.close()
                self.blind |= gone.pad and self.looks <= TAKES
                continue
            if one:
                hit = True
                self.used |= {path} if self.all[path].pad else set()
        for path in set(there) - set(self.all):
            try:
                self.all[path] = self.make(path, there[path])
            except OSError:
                pass
        return hit


class Session:
    """a game that is on. now: seconds of a clock that never jumps"""

    def __init__(self, now):
        self.start = self.last = now
        self.played, self.any, self.gap = 0.0, False, False

    def touch(self, now):
        self.played += now - self.last if now - self.last <= IDLE else 0
        self.gap |= now - self.last > IDLE
        self.last, self.any = now, True

    def over(self, now, blind):
        """(when it ended, seconds that were played or None)"""
        if not self.any:
            return now, None if blind else 0
        # the game has a controller to itself, and another one was touched now and then: that says nothing of the time
        if blind and (self.gap or now - self.last > IDLE):
            return now, None
        return (now, self.played + now - self.last) if now - self.last <= IDLE else (self.last, self.played)


def clean(name):
    """a name for the eye: that of a file need not be UTF-8, and one out of JSON can hold half a sign. The key keeps it
    as it is, or it would not be found again"""
    name = re.sub("[\ud800-\udc7f\udd00-\udfff]", "\ufffd", name)
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def which(system, rom, game=GAME):
    """("gamecube/Kart.rvz", its name in the menu). A packed game is opened before it starts, and the launcher then
    gives the place where it lies open"""
    path, name = rom, ""
    try:
        said = ET.parse(real(game)).getroot().find(".//game")
    except (OSError, ET.ParseError):
        said = None
    if said is not None:
        its = (said.findtext("path") or "").strip()
        if its and (os.path.basename(its) == os.path.basename(rom) or not rom.startswith(ROMS + "/")):
            path, name = its, (said.findtext("name") or "").strip()
    return system + "/" + os.path.basename(path), clean(
        " ".join(name.split()) or os.path.splitext(os.path.basename(path))[0]
    )


def line(game, name, session, now, clock, hands):
    end, played = session.over(now, hands.blind)
    at = lambda t: time.strftime(FORM, time.localtime(clock - (now - t)))
    return {
        "game": game,
        "name": name,
        "start": at(session.start),
        "end": at(end),
        "minutes": None if played is None else round(played / 60),
        "pads": len(hands.used),
    }


class Over(Exception):
    pass


def rescue():
    """the game before was cut off with the box"""
    said = load(NOW)
    if isinstance(said, dict) and said.get("game"):
        add(said)
    try:
        os.remove(real(NOW))
    except OSError:
        pass


def watch(
    launcher, system, rom, hands=None, sleep=time.sleep, mono=time.monotonic, clock=time.time, runs=process.is_game
):
    if system in NOT_GAMES:
        return

    def stop(*_):
        raise Over

    signal.signal(signal.SIGTERM, stop)
    rescue()
    game, name = which(system, rom)
    hands = hands or Hands(had=os.environ.get("PLAY_LOG_HAD", "").split())
    session = Session(mono())
    hands.look()
    saved = session.start
    try:
        while True:
            sleep(STEP)
            now = mono()
            if hands.look():
                session.touch(now)
            if now - saved >= SAVE and session.any:
                saved = now
                write(real(NOW), json.dumps(line(game, name, session, now, clock(), hands)))
            if not runs(launcher):
                break
    except Over:
        pass
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    now = mono()
    # the press that ends the game
    if hands.look():
        session.touch(now)
    said = line(game, name, session, now, clock(), hands)
    if now - session.start >= LEAST:
        if not os.path.exists(real(BEFORE)) and stamp(said["start"]) > SET:
            learn(first=stamp(said["start"]))
        add(said)
    try:
        os.remove(real(NOW))
    except OSError:
        pass


# ---- the menu's lists

SET = "2024"  # a year before that: the box did not know the time yet
BLOCK = re.compile(rb"<game\b[^>]*>.*?</game>", re.S)
PART = {
    k: re.compile(rb"<%s>([^<]*)</%s>" % (k.encode(), k.encode()))
    for k in ("path", "name", "playcount", "gametime", "lastplayed")
}


def text(raw):
    """what stands in a list, as it is meant"""
    try:
        return ET.fromstring(b"<a>" + raw + b"</a>").text or ""
    except ET.ParseError:
        return raw.decode("utf-8", "surrogateescape")


def stem(path):
    """a game stays the same one when its disc is packed in another way"""
    return re.sub(r"\.[A-Za-z0-9_]{1,8}$", "", os.path.basename(path.replace("\\", "/")))


def rows(data):
    """(game without its ending, name, times, seconds, when last) of every game in a list. Without a real reading of the
    file, which would take seconds"""
    for block in BLOCK.findall(data):
        its = {k: m.group(1).strip() if (m := p.search(block)) else b"" for k, p in PART.items()}
        if not its["path"]:
            continue
        number = lambda k: int(its[k]) if its[k].isdigit() else 0
        last = its["lastplayed"].decode("ascii", "replace")
        yield (
            stem(text(its["path"])),
            text(its["name"]),
            number("playcount"),
            number("gametime"),
            last if re.fullmatch(r"\d{8}T\d{6}", last) else "",
        )


def console_of(path, known):
    """a copy is named in many ways: roms/n64/gamelist.xml.bak, n64.xml, gamelist-n64.xml, n64-gamelist.before.xml"""
    folder = os.path.basename(os.path.dirname(path))
    file = os.path.basename(path)
    if file.startswith("gamelist.xml") and folder in known:
        return folder
    words = re.split(r"[-.]", file)
    return next((w for w in words if w in known), None)


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return b""


def lists():
    """{console: path} of the lists that the menu has now"""
    return {os.path.basename(os.path.dirname(p)): p for p in glob.glob(glob.escape(real(ROMS)) + "/*/gamelist.xml")}


def settle(found):
    """[(times, seconds, when last, when seen)], oldest first, without what was taken back since: a count that later is
    smaller was no play"""
    kept = []
    for one in sorted(set(found), key=lambda o: (o[3], o[0])):
        while kept and (kept[-1][0] > one[0] or kept[-1][1] > one[1]):
            kept.pop()
        if not kept or kept[-1][:3] != one[:3]:
            kept.append(one)
    return kept


def stamp(start):
    """2027-01-09T20:01:10 as the menu's lists write it"""
    return re.sub(r"[-:]", "", str(start))


def began():
    """when the first play of the log was started, as the lists write it; later than all when there is none"""
    return min((s for p in plays() if (s := stamp(p.get("start") or "")) > SET), default="9")


def learn(folders=(), first=None):
    """{"gamecube/Kart": {"name": ..., "said": [[times, seconds, when last, when seen], ...]}} of the games that were
    played before this log. first: when that begins. What a list says of a game that was played since holds plays that
    the log has too: it is left out"""
    first = first or began()
    now, old = lists(), load(BEFORE)
    old = old if isinstance(old, dict) else {}
    games = {}
    files = []
    today = time.strftime("%Y%m%dT%H%M%S")
    # a copy is as old as the last play in it at least; how old it really is nobody says
    for console, path in now.items():
        files += [(console, p) for p in glob.glob(glob.escape(path) + "?*") if not p.endswith(".new")]
    for folder in folders:
        files += [
            (c, p)
            for p in glob.glob(glob.escape(folder) + "/**/*.xml*", recursive=True)
            if os.path.isfile(p) and (c := console_of(p.replace("\\", "/"), now))
        ]
    for console, path in [*files, *(() if old else now.items())]:
        if console in NOT_GAMES:
            continue
        its = list(rows(read(path)))
        seen = today if path == now[console] else max((r[4] for r in its), default="")
        if not seen:
            continue
        one = {}
        # the same game twice in a list: the copy that was played
        for row in its:
            one[row[0]] = max(one.get(row[0], row), row, key=lambda r: r[3])
        for file, name, times, seconds, last in one.values():
            if last < first:
                games.setdefault((console, file), []).append((name, (times, seconds, last, seen)))
    out = {}
    for (console, file), said in games.items():
        had = old.get("%s/%s" % (console, file)) or {}
        if not any(s[1][0] or s[1][2] for s in said):
            continue
        out["%s/%s" % (console, file)] = {
            "name": clean(said[-1][0] or file),
            "said": settle([s[1] for s in said] + [tuple(o) for o in had.get("said", ())]),
        }
    out = {**old, **out}
    write(real(BEFORE), json.dumps(out, separators=(",", ":")))
    return out


def main(argv):
    if len(argv) == 4 and argv[0] == "watch" and argv[1].isdigit():
        watch(argv[1], argv[2], argv[3])
    elif argv[:1] == ["learn"]:
        print("%d games that were played before" % len(learn(argv[1:])))
    elif not argv:
        for p in plays()[-20:]:
            print(
                "%s  %4s min  %s  %s"
                % (
                    str(p.get("start", ""))[:16].replace("T", " "),
                    "?" if p.get("minutes") is None else p["minutes"],
                    p.get("pads", ""),
                    p.get("name", ""),
                )
            )
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
