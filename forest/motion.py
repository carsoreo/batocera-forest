"""One timing: how things come and go. Knows nothing of windows, so it can be tested. All times in seconds. With the setting "motion" on
"less" a card is there at once, and gone at once."""

IN, OUT = 0.2, 0.15  # the way in and the way out


def calm():
    """does the owner want less of it? The settings are loaded only when something is about to move: hooks need this
    file too, and have no time"""
    from . import settings

    return settings.calm()


def frame(rate):
    """ms between two pictures while something moves, for a screen that shows `rate` pictures a second: never slower
    than the screen, or some pictures stand twice as long as others"""
    return max(4, int(1000 / rate)) if rate and rate > 0 else 16


def part(x):
    return min(max(x, 0.0), 1.0)


def ease(x):
    """0..1 -> 0..1, fast first: for the way in"""
    return 1 - (1 - part(x)) ** 3


def leave(x):
    """0..1 -> 1..0, fast first: for the way out"""
    return (1 - part(x)) ** 3


def tube(x):
    """(width, height), 0 to 1 each, of the picture of an old TV that is switched on, x from 0 to 1, or off, x from 1 to
    0: a point that becomes a line, and a line that opens"""
    return ease(x / 0.4), ease((x - 0.4) / 0.6)


def fade(t, end):
    """for a whole page: (content, page), each 0..1, t seconds after it came when it is to be gone at `end`. No
    compositor runs on the box, so the content fades in over the page's own colour and the page fades out to black."""
    return part(t / IN), part((end - t) / OUT)


class Slide:
    """a card that comes in, stays for `stay` seconds and goes. phase: "off", "in", "stay" or "out"."""

    def __init__(self, stay):
        self.stay, self.phase, self.at = stay, "off", 0

    def start(self, now):
        """come in, from where it is when it was on its way out"""
        self.phase, self.at = "in", now - IN * (1 - (1 - (self.part(now) if self.phase == "out" else 0)) ** (1 / 3))
        if calm():
            self.phase, self.at = "stay", now

    def go(self, now):
        """leave now, from where it is: turned round on the way in, it does not jump"""
        if self.phase in ("in", "stay"):
            self.phase, self.at = "out", now - OUT * (1 if calm() else 1 - self.part(now) ** (1 / 3))

    def drop(self):
        self.phase = "off"

    @property
    def moves(self):
        return self.phase in ("in", "out")

    def part(self, now):
        """how far it is out, 0 to 1; changes the phase when a phase is over"""
        t = now - self.at
        if self.phase == "in":
            if t < IN:
                return ease(t / IN)
            self.phase, self.at, t = "stay", self.at + IN, t - IN
        if self.phase == "stay":
            if t < self.stay:
                return 1.0
            self.phase, self.at, t = "out", now, OUT if calm() else 0
        if self.phase == "out":
            if t < OUT:
                return leave(t / OUT)
            self.phase = "off"
        return 0.0
