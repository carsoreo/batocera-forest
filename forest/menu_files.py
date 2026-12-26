#!/usr/bin/env python3
"""The files of the games menu, and changing them while it is closed: it reads them when it starts, and writes its own copy over them when it ends.

  menu_files.py <program> <word> [<program> <word> ...]     what these programs would do, one after the other, with the menu closed only once

Such a program has job(word), which gives a Job."""

import contextlib
import functools
import importlib.util
import os
import signal
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from typing import NamedTuple

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, menu, process

SERVICE, WAITS = "/etc/init.d/S31emulationstation", "/tmp/suspend.please"
TURN = "/var/run/forest-lists.lock"  # chd.py, chd2.py and rvz.py take it too
# seconds that a menu with many games may need until it answers
STARTS = int(os.environ.get("FOREST_MENU_STARTS", 90))


def read(path):
    """the text, or None when there is no file"""
    try:
        with open(accent.ROOT + path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(path, text):
    """whole, then moved over the old one: a power cut leaves the old file or the new one"""
    path = accent.ROOT + path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = 0o644
    with open(path + ".new", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)


def as_text(root):
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def busy():
    """does a game or Kodi run, or start? While the controls card asks for a controller, the menu holds a start back: no
    launcher runs yet, and what the menu is asked for then comes after that game"""
    return process.busy() or process.find((b"card.py",), 3) is not None


def held():
    """is the menu's file manager (F1) open, maybe with a terminal in it? The menu waits for that, and cannot close"""
    return process.find((b"filemanagerlauncher",), 3) is not None


def answers():
    try:
        menu.running()
        return True
    except OSError:
        return False


def turn():
    """one program at a time changes the menu's files. Waits for the others; the lock goes with what this gives"""
    try:
        import fcntl
    except ImportError:
        return None  # a PC
    os.makedirs(os.path.dirname(accent.ROOT + TURN), exist_ok=True)
    f = open(accent.ROOT + TURN, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("waiting: another program changes the menu's lists", flush=True)
        fcntl.flock(f, fcntl.LOCK_EX)
    return f


# this program may be killed while the menu is closed, and the TV would stay black: then this starts the menu. It sleeps
# until a word comes, or none can come.
# KILL: nobody may listen to "resume" yet, it does not hear TERM here, and a word that is left over would start the menu
# over Kodi
GUARD = 'read -r word && exit; for i in 1 2 3 4; do sleep "$1"; pidof emulationstation > /dev/null || timeout -s KILL "$1" "$0" resume; done'


def guard(pause=5):
    """gives what ends it"""
    try:
        other = subprocess.Popen(
            ["sh", "-c", GUARD, SERVICE, str(pause)],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return lambda: None

    def enough():
        try:
            other.stdin.write(b"well\n")
            other.stdin.close()
            other.wait(5)
        except (OSError, subprocess.SubprocessError):
            pass

    return enough


NOTHING = 4  # the exit code when the menu could not be closed: then nothing was changed


def not_now(why):
    print(why, file=sys.stderr)
    sys.exit(NOTHING)


def closed(work, wait=30, sleep=time.sleep):
    """Do the work while the menu is closed: it reads these files when it starts, and may write its own copy over them
    when it ends. Batocera's own way to make room for Kodi: the menu saves its play data and ends, and waits to be
    started again."""
    mine, late = turn(), False  # noqa: F841 (until the end)
    if busy():
        not_now("a game or Kodi is open; try again on the games menu")
    if held():
        not_now("the file manager is open, and the menu waits for it: close it first")
    pid = process.menu()
    if pid is None:
        work()
        return
    # a lost connection must not leave the TV without its menu
    for s in ("SIGHUP", "SIGINT", "SIGTERM"):
        if hasattr(signal, s):
            signal.signal(getattr(signal, s), signal.SIG_IGN)
    # one that has just started is there and does not hear yet: the word to close would be lost
    for _ in range(STARTS):
        if answers() or process.menu() is None:
            break
        sleep(1)
    enough = guard()
    try:
        subprocess.run([SERVICE, "suspend"], stdout=subprocess.DEVNULL, timeout=15)
    except subprocess.TimeoutExpired:
        pass
    for _ in range(wait * 5):
        if process.menu() is None:
            break
        sleep(0.2)
    else:
        # without this file it starts again by itself
        try:
            os.remove(WAITS)
            enough()
            not_now("the menu did not close; nothing changed")
        except FileNotFoundError:
            late = True  # it has ended this moment, and waits for us
    try:
        if not late:
            work()
    finally:
        for _ in range(6):
            try:
                subprocess.run([SERVICE, "resume"], stdout=subprocess.DEVNULL, timeout=15)
            except subprocess.TimeoutExpired:
                pass
            for _ in range(50):
                if process.menu():
                    break
                sleep(0.2)
            else:
                continue
            break
        else:
            print("the menu did not start again: run  %s resume" % SERVICE)
        enough()
    if late:
        not_now("the menu closed late; nothing changed, try again")


class Job(NamedTuple):
    work: object = None  # what is to be done; None: nothing
    closes: bool = True  # does the menu have to be closed for it?
    said: str = "done"


@contextlib.contextmanager
def first():
    """what goes wrong in here does so before anything is changed, and the exit code says so"""
    try:
        yield
    except SystemExit as e:
        not_now(e.code)
    except Exception:
        traceback.print_exc()
        sys.exit(NOTHING)


def together(asks):
    """asks: functions that give a Job. Each is asked once more when it is its turn: the one before may have changed
    what there is to do"""
    said = []

    def all_():
        for ask in asks:
            job = ask()
            if job.work:
                job.work()
                said.append(job.said)

    with first():
        jobs = [ask() for ask in asks]
    if any(j.work and j.closes for j in jobs):
        closed(all_)
    else:
        all_()
    print("; ".join(said) or "nothing to do")


def main(argv):
    if not argv or len(argv) % 2:
        sys.exit(__doc__)
    asks = []
    with first():
        for path, word in zip(argv[::2], argv[1::2]):
            spec = importlib.util.spec_from_file_location("job_%d" % len(asks), path)
            program = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(program)
            asks.append(functools.partial(program.job, word))
    together(asks)


if __name__ == "__main__":
    main(sys.argv[1:])
