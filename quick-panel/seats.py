"""Who has which controller in the game that runs. The emulators are told at the start, and never again.
- One goes off: the game has to wait when somebody was playing with it, or when nobody is left to play. One that had been lying on the table
  goes to sleep after a while, and that is nobody's business.
- One comes on that was not there at the start: it does nothing in the game until that is started again.
Knows nothing of windows."""

import os
import re
import sys
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import touch  # noqa: E402

EVERY = 20  # seconds from look to look: was anything touched?
# seconds: who has touched a controller since then is playing with it. Controllers go to sleep after 5 to 15 minutes
PLAYS = 240
# seconds a controller may be away: some go and come back with another number when a cable or a switch is moved
BLINK = 1.5
# seconds after the start of a game in which it may take an adapter to itself: for all others the controllers are gone then
STARTS = 20
QUITS = 30  # seconds after the keys that quit: the game is on its way out, and nothing may hold it up
JOINS = 12  # seconds after the start of a game before anybody is told that they are late: it is still loading
TOLD = 6  # seconds for which that is said
MOST = 4  # players, when the menu does not know how many can play a game
# whoever is in the middle of a fight when the panel opens by itself presses on, and a press has switched on a controller that
# comes back: seconds in which it has to be left alone before a press is meant for the panel, and after which all of them are
CALMS, ENOUGH = 1.0, 3.0


class Calm:
    """is a controller's press meant for the panel yet?"""

    def __init__(self, now):
        self.first = self.last = now

    def busy(self, now, acts, holds):
        """acts: a button goes down, or a stick is moved; holds: something is held since before"""
        if now - self.first >= ENOUGH:
            return False
        if holds or now - self.last < CALMS:
            self.last = now if acts else self.last
            return True
        return False


class Hands:
    """what was touched when"""

    def __init__(self, find=touch.devices, make=touch.Pad, now=time.monotonic):
        self.find, self.make, self.now = find, make, now
        self.all, self.last, self.other = {}, {}, None  # other: a keyboard or mouse

    def look(self):
        now, there = self.now(), dict(self.find())
        for path, one in list(self.all.items()):
            try:
                hit = one.touched()
            except OSError:
                self.all.pop(path).close()
                continue
            if hit and one.pad:
                self.last[path] = now
            elif hit:
                self.other = now
        for path in set(there) - set(self.all):
            try:
                self.all[path] = self.make(path, there[path])
            except OSError:
                continue
            # somebody has just switched it on
            if there[path]:
                self.last[path] = now

    def rest(self):
        """no controller is awake: nothing to look for"""
        for one in self.all.values():
            one.close()
        self.all = {}

    def plays(self, path):
        return self.now() - self.last.get(path, -PLAYS) < PLAYS

    def types(self):
        """does somebody play with the keyboard or the mouse?"""
        return self.other is not None and self.now() - self.other < PLAYS


class Seats:
    """which player has which controller. One that comes on again takes its place again, as in the emulators, and so does
    another one of the same name: they know it by that"""

    def __init__(self):
        self.game, self.at, self.free = None, {}, {}  # {path: player}, {player: the name of what was there}

    @property
    def all(self):
        """how many play"""
        return len(self.at) + len(self.free)

    def of(self, game):
        """game: its number and {path: player}"""
        pid, players = game
        if pid != self.game:
            self.game, self.at, self.free = pid, dict(players), {}

    def change(self, gone, new):
        """{path: name} of controllers; gives {player: path} of those who have just lost theirs"""
        lost = {self.at[path]: path for path in gone if path in self.at}
        for number, path in lost.items():
            del self.at[path]
            self.free[number] = gone[path]
        for path, name in new.items():
            fits = sorted(n for n, its in self.free.items() if its == name)
            if fits and path not in self.at:
                self.at[path] = next((n for n in fits if lost.get(n) == path), fits[0])
                del self.free[self.at[path]]
        return lost


def padless(system, many):
    """is it perhaps played without a controller? many: how many can play it, as the menu knows; it does for what somebody
    has put into Ports with care"""
    return system in touch.NO_PAD and not many


def waits(numbers, seats, plays, types, without):
    """the players for whom the game has to wait. numbers: who has just lost the controller; plays: those of them who were
    playing with it; types: is a keyboard in use? without: may it be played with no controller at all?"""
    gone = [n for n in numbers if n in seats.free]
    if gone and not seats.at and not types and not without:
        # nobody is left
        return set(gone)
    return {n for n in gone if n in plays}


def most(said):
    """how many can play, from what the menu knows: "1", "1-4", "8+". None when it does not"""
    numbers = re.findall(r"\d+", said or "")
    return int(numbers[-1]) if numbers else None


def words(numbers, all_):
    """the title. all_: how many players there are"""
    if all_ < 2 or not numbers:
        return "Controller is off"
    *most, last = sorted(numbers)
    return (
        "Controllers %s and %d are off" % (", ".join(map(str, most)), last) if most else "Controller %d is off" % last
    )
