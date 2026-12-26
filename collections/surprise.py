"""A random game that is worth it (lists.good()), but none of the last 20 played.

  surprise           start one; says which. Not while a game or Kodi runs
  surprise else      something else: ends the game that runs, as home + plus does, and starts another
  surprise --dry     only say which

Ends with 0 when the menu took the game, 1 when not. The entry in the menu calls it with --after: once that has ended."""

import json
import os
import random
import subprocess
import sys
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import menu, menu_files, process
import lists

LAST = 20
LOCK = "/var/run/forest-surprise.lock"


def picks():
    """what this program started, newest first: a game counts as played only once it has ended"""
    try:
        found = json.loads(lists.read(lists.PICKS) or "[]")
    except ValueError:
        found = []
    return [p for p in found if isinstance(p, str)] if isinstance(found, list) else []


def played():
    """the last games played, newest first; the menu knows, its files are behind"""
    try:
        rows = json.loads(menu.ask("/systems/recent/games"))
    except (OSError, ValueError):
        rows = None
    if isinstance(rows, list):
        times = [(str(g.get("lastplayed") or ""), str(g.get("path") or "")) for g in rows if isinstance(g, dict)]
    else:
        times = [
            (last, path)
            for s in {p.split("/")[3] for p in lists.good() if p.startswith(lists.ROMS + "/")}
            for path, (*_, last) in lists.games(s).items()
        ]
    return [path for last, path in sorted(times, reverse=True) if last and path != lists.ENTRY][:LAST]


def hidden(system):
    """the games hidden since the menu last wrote its files"""
    try:
        rows = json.loads(menu.ask("/systems/%s/games" % system))
    except (OSError, ValueError):
        return set()
    return (
        {g.get("path") for g in rows if isinstance(g, dict) and str(g.get("hidden")) == "true"}
        if isinstance(rows, list)
        else set()
    )


def pick(pool, avoid, rng=random):
    """(path, name) of a game that is there, that the menu shows and that is not in avoid; None when there is none"""
    pool, shown = [p for p in pool if p not in avoid], {}
    while pool:
        path = pool.pop(rng.randrange(len(pool)))
        if not path.startswith(lists.ROMS + "/") or not lists.there(path):
            continue
        system = path.split("/")[3]
        if system not in shown:
            now = hidden(system)
            shown[system] = {p: g for p, g in lists.games(system).items() if p not in now}
        if path in shown[system]:
            return path, shown[system][path][0]
    return None


def free(seconds, entry=False, sleep=time.sleep, clock=time.monotonic):
    """wait until no game runs and the menu answers. entry: only our own entry may be what runs"""
    end = clock() + seconds
    while clock() < end:
        if process.find(process.KODI, 3):
            return False
        try:
            now = menu.running()
        except OSError:
            now = {}
        if (
            entry
            and now
            and now.get("path")
            and os.path.basename(now["path"].replace("\\", "")) != os.path.basename(lists.ENTRY)
        ):
            return False
        if now is None and not menu_files.busy():
            return True
        sleep(0.25)
    return False


def started(seconds=25, sleep=time.sleep):
    """The menu says yes to any path; has a game started? It says so only after its game-start scripts, and those may
    wait some 20 seconds for a controller."""
    for _ in range(seconds * 4):
        try:
            if menu.running() is not None:
                return True
        except OSError:
            pass
        sleep(0.25)
    return False


def main(argv):
    if argv not in ([], ["else"], ["--dry"], ["--after"]):
        sys.exit(__doc__)
    how = argv[0] if argv else ""
    if how != "--dry":
        lock = process.only_copy(LOCK)
        if not lock:
            sys.exit("one is on its way")
    if process.find(process.KODI, 3):
        sys.exit("Kodi is open")
    if how == "" and menu_files.busy():
        sys.exit("a game is running; surprise else  takes another")
    # nothing to end yet
    if how == "else" and menu_files.busy() and not process.busy():
        sys.exit("a game is starting")
    earlier = picks()
    pool, avoid = lists.good(), set(played()) | set(earlier[:LAST])
    game = pick(pool, avoid) or pick(pool, earlier[:1])  # few games: rather a recent one than none
    if not game:
        sys.exit("no game found in the Best of lists")
    if how != "--dry":
        if how == "else" and process.busy():
            subprocess.run(["batocera-es-swissknife", "--emukill", "10"], stdout=subprocess.DEVNULL, timeout=60)
        if not free(30, how == "--after"):
            sys.exit("the menu is not free")
        try:
            menu.ask("/launch", game[0])
        except OSError:
            sys.exit("the menu does not answer")
        if not started():
            sys.exit("the menu did not start %s" % game[0])
        lists.write(
            lists.PICKS, json.dumps([game[0]] + [p for p in earlier if p != game[0]][: LAST - 1], indent=1) + "\n"
        )
    print(game[1])


if __name__ == "__main__":
    main(sys.argv[1:])
