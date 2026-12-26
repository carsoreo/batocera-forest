"""Who plays: which controllers are awake, who is player 1 to 4, and a second start for a game picked with all of them asleep.

The games menu writes the players into the command line of the launcher (-p1index, -p1name ...) BEFORE it starts the
game-start scripts (it does not wait for them), and closes its controllers. The emulators' settings are made from that line alone, in that order. So:
- the marks on the picture are read from the line itself; nothing here guesses an order;
- a controller that comes on later is not in the line. Then the launcher is stopped, before it has changed anything, and the
  menu is asked to start the game again. By then it knows the controller.
Nothing here loads Qt, and nothing here writes a controller's settings."""

import glob
import os
import signal
import struct
import time
from typing import NamedTuple

from forest import menu, process
from forest.pads import INPUT, battery, short

# one file for each input device; the menu and the emulators go by the same mark
UDEV = "/run/udev/data/c13:*"
SHOWN = 4
# often without one on purpose
NO_PAD = (
    "kodi",
    "flatpak",
    "ports",
    "moonlight",
    "dos",
    "windows",
    "windows_installers",
    "scummvm",
    "vgmplay",
    "library",
)
# how long a start is held, from when the window is there. The hook lets go by itself after 20
WAIT_S = 17
EVENT = struct.Struct("llHHi")
# volume, power, sleep, wake up, play and skip: not an answer
KEYS_OF_THE_BOX = {113, 114, 115, 116, 142, 143, 163, 164, 165, 166}


def awake(files=None):
    """is any controller there?"""
    for path in glob.glob(files or UDEV):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                if "ID_INPUT_JOYSTICK=1" in f.read():
                    return True
        except OSError:
            pass
    return False


# ---- the players


class Player(NamedTuple):
    number: int
    name: str
    battery: object = None  # 0 to 100, or None when the kernel does not know
    device: str = ""  # event7


def launcher(proc="/proc"):
    """(pid, its words) of the launcher that starts a game, or None"""
    pid = process.find(process.GAME, 3, proc)
    words = [w.decode("utf-8", "replace") for w in process.words(pid, proc)] if pid else []
    return (int(pid), words) if "-rom" in words else None


def after(words, name):
    """the word that follows a name, or None"""
    return words[words.index(name) + 1] if name in words[:-1] else None


def order(words, sys_input=INPUT):
    """the players in a launcher's command line, player 1 first"""
    found = []
    for n in range(1, SHOWN + 1):
        if after(words, "-p%dindex" % n) is None:
            continue
        path = after(words, "-p%ddevicepath" % n) or ""
        found.append(
            Player(n, short(after(words, "-p%dname" % n) or ""), battery(path, sys_input), os.path.basename(path))
        )
    return found


def wrong_guitar(players, rom):
    """is a guitar player 1 in a game that is not played on one?"""
    return bool(players) and players[0].number == 1 and players[0].name == "Guitar" and "guitar" not in rom.lower()


def rows(players):
    """[(numbers, name, battery)]: the same controller four times is one line, unless each has a battery to show"""
    out = []
    for p in players:
        if out and p.battery is None and out[-1][1:] == (p.name, None):
            out[-1][0].append(p.number)
        else:
            out.append(([p.number], p.name, p.battery))
    return out


# ---- while a start is held


class Keys:
    """was a key pressed since this was made? Reads the keyboards and mice beside the programs that have them; takes
    nothing away"""

    def __init__(self, devices="/dev/input/event*"):
        self.files = []
        for path in glob.glob(devices):
            try:
                self.files.append(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:
                pass

    def pressed(self):
        hit = False
        for fd in self.files[:]:
            try:
                while data := os.read(fd, EVENT.size * 64):
                    for *_, kind, code, value in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size]):
                        hit |= kind == 1 and value == 1 and code not in KEYS_OF_THE_BOX
            except BlockingIOError:
                pass
            except OSError:
                self.files.remove(fd)
                os.close(fd)  # unplugged
        return hit

    def close(self):
        for fd in self.files:
            os.close(fd)
        self.files = []


def needs_one(system, mapping, rom=""):
    """is it worth asking for a controller? For every console, known in mapping.json or not, but not for what is there
    without buttons. A Steam game always; Steam itself (Steam.steam) not"""
    if system == "steam":
        return os.path.basename(rom) not in ("", "Steam.steam")
    entry = mapping.get(system)
    return (
        bool(system)
        and system not in NO_PAD
        and (entry is None or isinstance(entry, dict) and bool(entry.get("buttons")))
    )


# ---- the second start


def gone(pid):
    return not os.path.exists("/proc/%d" % pid)


def until(true, seconds, step=0.05):
    """wait for something, but not for ever; was it so in the end?"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(step)
    return bool(true())


def stop(pid):
    """end the launcher. It is a few hundredths of a second old: no resolution, no setting and no emulator yet"""
    for how, seconds in ((signal.SIGTERM, 2), (signal.SIGKILL, 1)):
        try:
            os.kill(pid, how)
        except OSError:
            return True
        if until(lambda: gone(pid), seconds):
            return True
    return False


def menu_free():
    """is the menu back, with no game?"""
    try:
        return menu.running() is None
    except OSError:
        return False


def start_again(rom, find=None, stop=stop, free=menu_free, launch=lambda rom: menu.ask("/launch", rom), settle=0.7):
    """after a controller came on: "again" when the menu was asked to start the game once more, "fine" when the game has
    its controllers, "stopped" when only the player can start it again, "failed" when it goes on as it is"""
    seen, find = [], find or launcher
    if not until(lambda: seen.append(find()) or seen[-1], 5):
        return "failed"
    pid, words = seen[-1]
    if "-p1index" in words:
        return "fine"
    if not stop(pid):
        return "failed"
    try:
        return _launch(rom, words, free, launch, settle)
    except Exception:
        return "stopped"  # no game runs any more, whatever went wrong


def plain(words):
    """would picking the game in the menu start it the same way? Not when a saved state was chosen, "New game"
    (-autosave 0), or a game online. An ordinary start names the state it saved by itself: -autosave 1 -state_slot 3
    -state_file x.state.auto"""
    state = after(words, "-state_file") or after(words, "-state_filename")
    return (
        "-netplaymode" not in words and after(words, "-autosave") != "0" and (state is None or state.endswith(".auto"))
    )


def _launch(rom, words, free, launch, settle):
    if not until(free, 10):
        return "stopped"
    if not plain(words):
        return "stopped"
    time.sleep(settle)  # the menu opens the controllers
    # the player was quicker
    if not free():
        return "stopped"
    launch(rom)
    return "again"
