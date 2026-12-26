"""What is on the screen when, while a Steam game starts, runs and ends. Knows no windows and no clock, so it can be tested. All times in seconds."""

import math
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import motion, settings  # noqa: E402

# for the game to come; its window has to be there; for Steam to end; for a second start
PATIENCE, STAYS, LONGEST, REDO = 75, 1.2, 60, 40
STEPS = 8  # with less motion the light goes on in so many
# how fast the light goes: two thirds of the way by then; the menu's window is there just before its picture
USUAL, SETTLE = 13.0, 0.3
# powering up; the rest of the light, once the game is there; powering down
ON, FULL, OFF = 0.45, 0.5, 0.5


class Way:
    """phase: loading, playing, closing, off, gone"""

    def __init__(self, now):
        self.phase, self.at, self.there, self.again = "loading", now, None, None
        # Steam wanted an answer; since when the game is started a second time; the first start is over
        self.asked, self.redo, self.ended = False, None, False
        # patience counts from here; the game's program has begun
        self.waits, self.ran = now, False
        # this start, or what comes after an answer; the owner has called it off
        self.begun, self.off = now, False
        # the launcher has ended: one that runs after that belongs to the next game
        self.over = False

    def restart(self, now):
        """the game is started a second time"""
        if self.phase != "loading":
            self.at = now
        self.phase, self.redo, self.ended, self.asked, self.there = "loading", now, False, False, None

    def call_off(self, now):
        """the owner has quit before there was a game"""
        self.phase, self.at, self.redo, self.asked, self.there, self.again, self.off = (
            "closing",
            now,
            None,
            False,
            None,
            None,
            True,
        )

    def look(self, now, runs, window, started, menu, asks=False):
        """asks: Steam wants an answer; runs: the game; window: a window of its own; started: the launcher; menu: its
        window is back"""
        if self.redo is not None:
            self.ended = self.ended or not started  # the first start
            # its game has come after all: no second one
            if runs and window and not self.ended:
                self.redo = None
                self.waits = now
        if self.redo is not None:
            if not (started and self.ended) and now - self.redo < REDO:
                return self.phase
            self.redo, self.ended, self.waits, self.begun, self.ran = None, False, now, now, False
        self.over = self.over or not started and now - self.at > 3
        started = started and not self.over
        if not started and now - self.at > 3 and self.phase not in ("closing", "off", "gone"):
            self.phase, self.at, self.there = "closing", now, None
        # Proton gets a Windows game ready before it shows anything, the first time for a minute
        if runs and not self.ran:
            self.ran, self.waits = True, now
        if self.phase == "loading":
            # a window without a game is a helper of Steam's
            if window and runs:
                self.there = self.there or now
            else:
                self.there = None
            if self.there and now - self.there >= STAYS or now - max(self.at, self.waits) > PATIENCE or asks:
                self.phase, self.asked, self.at, self.there = "playing", asks, now, bool(self.there)
        elif self.phase == "playing":
            # what runs without a window of its own is an update or an install step
            self.there = self.there or runs and window
            # with a game on the screen the controller is its own again
            self.asked = not self.there and (self.asked or asks)
            # answered
            if self.asked and not asks:
                self.phase, self.asked, self.at, self.begun = "loading", False, now, now
            elif self.there and not runs:
                self.phase, self.at, self.there = "closing", now, None
        elif self.phase == "closing":
            self.again = (self.again or now) if runs and started and not self.off else None
            # that was only its launcher, or an update before it
            if self.again and now - self.again >= STAYS:
                self.phase, self.at, self.there, self.again = "playing", now, True, None
                return self.phase
            if not started and menu:
                self.there = self.there or now
            if self.there and now - self.there >= SETTLE or now - self.at > LONGEST:
                self.phase, self.at = "off", now
        elif self.phase == "off" and now - self.at >= OFF:
            self.phase = "gone"
        return self.phase

    def light(self, now):
        """how far the light has come, 0 to 1: never quite there until the game is"""
        t = 0.94 * (1 - math.exp(-max(0, now - self.at - ON) / USUAL))
        if settings.calm():
            return 1.0 if self.there else int(t * STEPS) / STEPS
        return t if not self.there else t + (1 - t) * motion.ease((now - self.there) / FULL)
