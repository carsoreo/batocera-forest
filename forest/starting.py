"""The page that says Starting (feature game-start) and the controls picture share one moment: the game loads. The page has
the screen first, for as long as `starting` in the settings says, and the picture waits for that. Knows no Qt."""

import os

from . import process, settings

# written by game-start.sh: the page's process; "over" is added when it has been seen, "leads" when it outlives the entry
# of the menu that it was started for
PID = "/var/run/forest-start.pid"


def up(path=PID, proc="/proc"):
    """has the page the screen, or will it have it in a moment?"""
    if not settings.get("starting"):
        return False
    try:
        with open(path) as f:
            said = f.read().split()
    except OSError:
        return False
    return len(said) == 1 and any(w.endswith(b"/game-start/start.py") for w in process.words(said[0], proc)[:4])


def over(path=PID, said="over"):
    """it has been seen: whoever waits may come"""
    try:
        with open(path + ".new", "w") as f:
            f.write("%d %s\n" % (os.getpid(), said))
        os.replace(path + ".new", path)
    except OSError:
        pass
