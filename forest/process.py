"""What runs on the box, and rules for our own programs."""

import json
import os
import signal
import sys
import threading
import time

# what starts a game up to Batocera 43, and from 44 on
GAME, KODI = (b"emulatorlauncher", b"batocera-launch"), (b"kodi.bin", b"batocera-kodi")
HOTKEYS = "/var/run/hotkeygen.context", "/var/run/hotkeygen.state"  # the same two
OFF = "/userdata/system/%s.off"
STOOD = "/var/run/forest-stood"


def words(pid, proc="/proc"):
    """the command line of a process, [] when it is gone"""
    try:
        with open("%s/%s/cmdline" % (proc, pid), "rb") as f:
            return f.read().split(b"\0")
    except OSError:
        return []


def find(names, first, proc="/proc"):
    """the pid (text) of a process with one of the names among the first words of its command line, or None"""
    for pid in filter(str.isdigit, os.listdir(proc)):
        if any(os.path.basename(w) in names for w in words(pid, proc)[:first]):
            return pid
    return None


def busy(proc="/proc"):
    """does a game or Kodi run, or start? (Batocera starts Kodi with the launcher of the games too)"""
    return find(GAME + KODI, 3, proc) is not None


def is_game(pid, proc="/proc"):
    """is it the launcher of a game? A number that belongs to another program by now is not"""
    return any(os.path.basename(w) in GAME for w in words(pid, proc)[:3])


def hotkeys(paths=HOTKEYS):
    """what the hotkeys do in the game that runs, as its launcher wrote it: {"name": "retroarch", "keys": {"exit":
    ["KEY_LEFTSHIFT", "KEY_ESC"]}}, or the same without anything in it"""
    for path in paths:
        try:
            with open(path) as f:
                said = json.load(f)
            said = said.get("context", said)
            return {"name": str(said.get("name", "")), "keys": dict(said["keys"])}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return {"name": "", "keys": {}}


def since_boot():
    """seconds, with those for which the box slept; as the kernel counts the age of a program"""
    return time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time, "CLOCK_BOOTTIME") else time.monotonic()


def age(pid, proc="/proc"):
    """seconds since a process was started; 0 when it is gone"""
    try:
        with open("%s/%s/stat" % (proc, pid)) as f, open(proc + "/uptime") as up:
            return float(up.read().split()[0]) - int(f.read().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return 0


def stood(pid, more=0, path=STOOD):
    """seconds for which a game was held so far, by the number of its launcher; more: and these. The panel holds it, the page
    at the end says how long it was played"""
    try:
        with open(path) as f:
            its, seconds = f.read().split()
        seconds = float(seconds) if its == str(pid) else 0.0
    except (OSError, ValueError):
        seconds = 0.0
    if more:
        seconds += more
        try:
            with open(path, "w") as f:
                f.write("%s %.1f" % (pid, seconds))
        except OSError:
            pass
    return seconds


def is_menu(pid, proc="/proc"):
    # not the script that starts it
    return os.path.basename((words(pid, proc) or [b""])[0]) == b"emulationstation"


def menu(proc="/proc"):
    """the pid (text) of the games menu, or None"""
    return find((b"emulationstation",), 1, proc)


def off(feature, path=OFF):
    """is the feature switched off? (install.py --off makes the file)"""
    return os.path.exists(path % feature)


def only_copy(path):
    """a lock to keep for as long as the program runs, or None when another copy has it. The kernel frees it, also after
    a crash"""
    import fcntl

    f = open(path, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def leave():
    """end now, whatever Qt is doing"""
    os._exit(0)


_timer = None


def time_limit(seconds):
    """A window over the TV must never stay. Two ways out that need nothing from Qt: a timer, and one second later the
    kernel's own alarm, which works even if Python itself is stuck in a call to the X server. An error ends it too.
    Called again, it counts from there."""
    global _timer
    if _timer:
        _timer.cancel()
    _timer = threading.Timer(seconds, leave)
    _timer.daemon = True
    _timer.start()
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(seconds + 1)
    sys.excepthook = lambda *_: leave()


def no_time_limit():
    """the window is gone, the program goes on"""
    global _timer
    if _timer:
        _timer.cancel()
    _timer = None
    signal.alarm(0)
