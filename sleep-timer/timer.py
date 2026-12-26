"""The sleep timer for games: when it ends the game quits, with its state saved where that writes over nothing. The box stays
on, as after the sleep timer of Kodi, which only stops the film. The quick panel sets it and shows its notice. Knows the time and nothing else, so it can be tested."""

CHOICES = (15, 30, 60)  # minutes
WARN, MORE = 60, 15  # the notice comes this many seconds before; a button then adds these minutes
# what the box does then: "stay" on, in the games menu, or turn "off". The quick panel sets it from forest.json
THEN = "stay"


def words(saves):
    """the notice; it speaks of saving only when that is going to happen"""
    return (
        "Turns off" if THEN == "off" else "Saves and quits" if saves else "Quits"
    ) + " in 1 min", "Any button: %d more" % MORE


def ends(clock):
    return ("Off at " if THEN == "off" else "Quits at ") + clock


class Timer:
    """times are seconds of any clock that does not jump"""

    def __init__(self):
        self.at, self.chosen, self.warned = None, 0, False

    def set(self, minutes, now):
        self.at, self.chosen, self.warned = (now + minutes * 60 if minutes else None), minutes, False

    def more(self):
        self.at += MORE * 60
        self.warned = False

    def left(self, now):
        """whole minutes, the one that runs counts; 0 when it is off"""
        return 0 if self.at is None else max(1, int(-(-(self.at - now) // 60)))

    def look(self, now):
        """ "warn" once, a minute before the end, and "end" once"""
        if self.at is None:
            return None
        if now >= self.at:
            self.set(0, now)
            return "end"
        if now >= self.at - WARN and not self.warned:
            self.warned = True
            return "warn"
        return None

    def wait(self, now):
        """seconds until look() has something to say, or None"""
        return None if self.at is None else max(0.0, self.at - (0 if self.warned else WARN) - now)
