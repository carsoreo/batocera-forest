"""What Steam does: the programs of its games, and what its log says. Nothing here changes anything of Steam's."""

import os
import re
import sys
from typing import NamedTuple

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forest import process  # noqa: E402
from config import STEAM, libraries  # noqa: E402

LOG = STEAM + "/logs/console_log.txt"


class Running(NamedTuple):
    game: bool = False  # the game's own program; Steam starts each one behind a word of its own
    started: bool = False  # the launcher of Batocera's, with a Steam game
    other: bool = False  # Kodi, or the launcher with a game of another system
    # Batocera's batocera-steam waits for the end of a game with "tail -f" on Steam's log. When Steam ends without one,
    # that
    leftover: object = None
    # stays and holds the launcher for ever. Its number when batocera-steam itself is gone
    serves: bool = False  # batocera-steam, which starts Steam and ends it with the game
    steam: bool = False  # Steam itself: it may still have saves to send


class Programs:
    """What runs, in one look. The box has some 250 programs and a game to load: a program that is no concern of ours is
    read a second time soon, for it may have only begun to be what it will be, and then every few seconds"""

    SOON, LATER = 0.4, 3

    def __init__(self, proc="/proc"):
        self.proc, self.next = proc, {}

    def look(self, now):
        game = started = other = waits = client = False
        tail = None
        there = [p for p in os.listdir(self.proc) if p.isdigit()]
        known = self.next
        self.next = {}
        for p in there:
            if now < known.get(p, now):
                self.next[p] = known[p]
                continue
            said = process.words(p, self.proc)
            first = said[:3]
            # it has ended since the list was made
            if not first:
                continue
            if b"SteamLaunch" in first:
                game = True
            elif any(os.path.basename(w) in process.GAME for w in first):
                if b"-system" in said[:-1] and said[said.index(b"-system") + 1] != b"steam":
                    other = True
                else:
                    started = True
            elif any(os.path.basename(w) in process.KODI for w in first):
                other = True
            elif any(w.endswith(b"/batocera-steam") for w in first[:2]):
                waits = True
            elif os.path.basename(first[0]) == b"steam":
                client = True
            elif first[:2] == [b"tail", b"-f"] and any(b"Steam/logs/console_log" in w for w in said):
                tail = int(p)
            else:
                self.next[p] = now + (self.LATER if p in known else self.SOON)
        return Running(game, started, other, None if waits else tail, waits, client)


BOXES, SHELLS = {b"flatpak-bwrap", b"bwrap"}, {b"sh", b"bash", b"dash", b"python3"}
RUNTIME = b"pressure-vessel", b"steam-runtime"


def of_steam(said):
    """is it a game of Steam's, or a piece of what Steam and its games run in? By the program that runs, not by any file
    that is named: a copy of a game is no game"""
    name = os.path.basename(said[0]) if said else b""
    if name in BOXES:
        return b"steam\0-silent" in b"\0".join(said) or any(r in w for r in RUNTIME for w in said)
    return any(
        r in w.replace(b"\\", b"/")
        for r in (b"steamapps/common/", *RUNTIME)
        for w in said[: 2 if name in SHELLS else 1]
    )


def stat(pid, proc="/proc"):
    """(its parent, when it began), or None"""
    try:
        with open("%s/%s/stat" % (proc, pid)) as f:
            words = f.read().rsplit(")", 1)[1].split()
        return None if words[0] == "Z" else (int(words[1]), int(words[19]))
    except (OSError, IndexError, ValueError):
        return None


def remains(proc="/proc"):
    """{number: when it began} of what Steam has left behind, with all that runs under it. Only to be asked when neither
    Steam nor batocera-steam is there"""
    all_ = {int(p): s for p in os.listdir(proc) if p.isdigit() and (s := stat(p, proc))}
    found = {p for p in all_ if of_steam(process.words(p, proc))}
    while more := {p for p, (up, _) in all_.items() if up in found} - found:
        found |= more
    return {p: all_[p][1] for p in found - {os.getpid()}}


def programs(proc="/proc"):
    """the programs of the game that runs, without Steam and without Steam's own one that waits for them"""
    under, tops = {}, []
    for p in filter(str.isdigit, os.listdir(proc)):
        try:
            with open("%s/%s/stat" % (proc, p)) as f:
                under.setdefault(int(f.read().rsplit(")", 1)[1].split()[1]), []).append(int(p))
        except (OSError, IndexError, ValueError):
            continue
        if b"SteamLaunch" in process.words(p, proc)[:3]:
            tops.append(int(p))
    found, left = [], tops[:]
    while left:
        more = under.get(left.pop(), [])
        found += more
        left += more
    return found


def launcher(proc="/proc"):
    return process.find(process.GAME, 3, proc) is not None


class Questions:
    """does Steam wait for an answer: which version to start, which of two saves to keep, an agreement? Its log says
    so"""

    def __init__(self, path=LOG):
        self.path, self.task, self.what, self.at, self.step = path, None, "", 0.0, ""
        self.rest = b""  # of a line that is not yet written to its end
        try:
            self.end = os.path.getsize(path)
        except OSError:
            self.end = 0

    def look(self, now):
        try:
            with open(self.path, "rb") as f:
                if os.fstat(f.fileno()).st_size < self.end:
                    self.end, self.rest = 0, b""
                f.seek(self.end)
                new = f.read()
                self.end += len(new)
        except OSError:
            return False
        *lines, self.rest = (self.rest + new).split(b"\n")
        for line in (x.decode("utf-8", "replace") for x in lines):
            if m := re.search(r"LaunchApp changed task to (\w+)", line):
                self.step = m[1]
            if m := re.search(r'LaunchApp waiting for user response to (\w+)(?: "([^"]*)")?', line):
                self.task, self.what, self.at = m[1], m[2] or "", now
            elif "LaunchApp continues with user response" in line or "LaunchApp changed task" in line:
                self.task = None
        return self.task is not None and not self.works and now - self.at > 2

    @property
    def works(self):
        """it only offers to skip a wait, or fetches an update of the game"""
        return self.task == "ProcessingShaderCache" or self.updates

    @property
    def updates(self):
        return self.step == "DownloadingDepots"

    @property
    def sync(self):
        """it could not ask its cloud, and says so to nobody. Anything else about the saves, such as which of two to
        keep, is a question for the owner"""
        return self.task == "SynchronizingCloud" and self.what == "syncfailed"


def complete(entry, steam=STEAM):
    """are the game's files all there? After an update Steam now and then forgets that it was to start the game"""
    try:
        with open(entry, encoding="utf-8") as f:
            app = re.search(r"rungameid/(\d+)", f.read(200))
    except OSError:
        return False
    for folder in libraries(steam) if app else ():
        try:
            with open("%s/appmanifest_%s.acf" % (folder, app[1]), encoding="utf-8", errors="replace") as f:
                return bool(re.search(r'^\t"StateFlags"\s+"4"', f.read(), re.M))
        except OSError:
            pass
    return False
