"""How many achievements you have in each game: {"snes/Game.sfc": [3, 35]}. achievement-card and achievement-sync write it, game-saver reads it."""

import json
import os
import tempfile

PATH = "/userdata/system/achievement-counts.json"


def read(path=PATH):
    try:
        with open(path, encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def change(new, path=PATH):
    """put these in; the rest stays. One at a time: a game may end while the other one writes"""
    try:
        import fcntl

        lock = open(path + ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
    except (ImportError, OSError):
        lock = None
    try:
        now = read(path)
        after = {**now, **new}
        if after == now:
            return
        handle, part = tempfile.mkstemp(prefix=".counts-", dir=os.path.dirname(path) or ".")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as f:
                json.dump(after, f)
            os.replace(part, path)
        except OSError:
            os.remove(part)  # a full disk
    except OSError:
        pass
    finally:
        if lock:
            lock.close()
