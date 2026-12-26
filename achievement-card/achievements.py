#!/usr/bin/env python3
"""The RetroAchievements of the game that just ended: a card at the right edge, over the games menu, for 3 seconds.
It comes when something was unlocked, and once a day for each game after its first run. Not for a game without achievements.

achievements.py                        after a game (game-end.sh)
achievements.py --png out.png ...      draw it: name, unlocked, all, new today

It reads what the emulator said while it ran, and nothing else: no login, no file with one, no web. What each one writes:
  RetroArch  "You have 3 of 35 achievements unlocked" when the game loads, "Awarding achievement 123: Name" at each new one.
             Batocera keeps it in es_launch_stderr.log until the next game
  PCSX2      only the new ones, in emulog.txt. How many there are is on the screen alone, so the card has no bar
  Dolphin    its log is off, and PPSSPP's never reaches a file: no card"""

import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import counts, look, motion, process, qt, settings, x11
from forest.look import CREAM, DIM, GREEN, LINE, PANEL, RING

LOGS = "/userdata/system/logs"
LAUNCH, RETROARCH, PCSX2 = LOGS + "/es_launch_stdout.log", LOGS + "/es_launch_stderr.log", LOGS + "/emulog.txt"
PLAYED = "/var/run/forest-played"  # written by played.sh
GAME = "/tmp/game.xml"  # what the menu knows of the game it started last
STATE = "/userdata/system/achievement-card.json"
LOCK = "/var/run/achievement-card.lock"
STAY, WAIT, LIMIT = 3.0, 1.0, 12  # seconds: shown; for the menu to be back; for all of it
FRESH = 120  # a log older than this is not of the game that just ended
MOST = 8 << 20  # bytes of a log that are read
MARGIN, HIGH, PAD, WIDEST = 48, 128, 28, 860  # px at 1080p
# above the place of the song card, which comes at the same time from below; this one comes from the right
OVER = 112 + 16

# rcheevos numbers its own notices from here on ("Unknown Emulator"): not achievements
NOTICES = 101000000


# ---- what the emulators wrote


def text(path, now=None):
    """a log, or "" when it is missing or old"""
    try:
        if abs((now or time.time()) - os.path.getmtime(path)) > FRESH:
            return ""
        with open(path, "rb") as f:
            return f.read(MOST).decode("utf-8", "replace")
    except OSError:
        return ""


def launched(log):
    """(system, file name, emulator) from the launcher's own log, up to Batocera 43"""
    words = [
        re.search(p, log)
        for p in (r"start_rom Running system: (\S+)", r"game settings name: (.+)", r"start_rom emulator: ([^\s,]+)")
    ]
    return tuple(m.group(1).strip() if m else "" for m in words)


def played(note, game=GAME):
    """the same from what played.sh has written. A packed game is opened first, and the launcher then gives the place
    where it lies open: the name is the one that the menu knows"""
    system, emulator, rom = (note.split("\n") + [""] * 3)[:3]
    if rom and not rom.startswith("/userdata/roms/"):
        try:
            rom = ET.parse(game).getroot().findtext(".//path") or rom
        except (OSError, ET.ParseError):
            pass
    return system, os.path.basename(rom), emulator


def new_ones(log):
    """the numbers of the achievements that were unlocked, each once"""
    found = (int(n) for n in re.findall(r"\bAwarding achievement (\d+): ", log))
    return list(dict.fromkeys(n for n in found if n < NOTICES))


def retroarch(log):
    """(game, unlocked, all, new) of a RetroArch log, or None: not known to RetroAchievements, or without
    achievements"""
    log = "\n".join(line for line in log.splitlines() if "[RCHEEVOS]" in line)
    game, counts = (
        re.findall(r"Identified game: (\d+)", log),
        list(re.finditer(r"You have (\d+) of (\d+) achievements unlocked", log)),
    )
    if not game or game[-1] == "0" or not counts or int(counts[-1].group(2)) == 0:
        return None
    had, every = map(int, counts[-1].groups())  # a second disc, or a reset, counts again
    late = len(new_ones(log[counts[-1].end() :]))
    return int(game[-1]), min(had + late, every), every, new_ones(log)


def pcsx2(log):
    """the same of a PCSX2 log; unlocked and all are None"""
    log = "\n".join(line for line in log.splitlines() if "Achievements: " in line)
    game, new = re.findall(r"Identified game: (\d+)", log), new_ones(log)
    return (int(game[-1]), None, None, new) if game and game[-1] != "0" and new else None


def last_game(now=None, launch=LAUNCH, logs=(("libretro", RETROARCH, retroarch), ("pcsx2", PCSX2, pcsx2)), note=PLAYED):
    """(system, file name, (game, unlocked, all, new)) of the game that just ended, or None"""
    system, name, emulator = said if all(said := launched(text(launch, now))) else played(text(note, now))
    for which, path, read in logs:
        if emulator == which and name:
            found = read(text(path, now))
            return (system, name, found) if found else None
    return None


def title(name, game=GAME):
    """the name in the menu, else the file's name without what stands in brackets"""
    try:
        for g in ET.parse(game).getroot().iter("game"):
            if os.path.basename(g.findtext("path") or "") == name and (g.findtext("name") or "").strip():
                return g.findtext("name").strip()
    except (OSError, ET.ParseError):
        pass
    return re.sub(r"\s*[(\[][^)\]]*[)\]]", "", os.path.splitext(name)[0]).strip() or name


# ---- which card, if any


def today(now=None):
    return time.strftime("%Y-%m-%d", time.localtime(now))


def count(found, day, path=STATE):
    """(how many new ones today, is this the first run of this game today?), and remember it. Only today is kept"""
    game, _, _, new = found
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        games = state["games"] if state["day"] == day else {}
        before = games.get(str(game))
        known = [n for n in before or [] if isinstance(n, int)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        games, before, known = {}, None, []
    games[str(game)] = list(dict.fromkeys(known + new))
    try:
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump({"day": day, "games": games}, f)
        os.replace(path + ".new", path)
    except OSError:
        pass
    return len(games[str(game)]), before is None


def keep(system, name, found, path=counts.PATH):
    """remember how many of a game's achievements there are, for the screensaver. Nothing for a log that does not say
    it"""
    if system and found[2]:
        counts.change({system + "/" + name: list(found[1:3])}, path)


def words(found, fresh):
    """("3 of 35, 1 new today", how full the bar is or None)"""
    _, had, every, _ = found
    parts = (["%d of %d" % (had, every)] if every else []) + (["%d new today" % fresh] if fresh else [])
    return ", ".join(parts), had / every if every else None


# ---- the window


def draw(QtCore, QtGui, name, line, full, unit):
    """the card as a picture, and its shape"""
    Qt = QtCore.Qt
    q = lambda v: int(round(v * unit))
    F = QtCore.QRectF
    big, small = qt.font(q(30), bold=True), qt.font(q(look.SMALL))
    a, b = QtGui.QFontMetrics(big), QtGui.QFontMetrics(small)
    left = q(PAD + 52 + 22)
    name = qt.short(a, name, q(WIDEST) - left - q(PAD))
    wide = left + max(a.horizontalAdvance(name), b.horizontalAdvance(line), q(300)) + q(PAD)
    high = q(HIGH if full is not None else HIGH - 16)
    box, r = F(0, 0, wide, high), 14 * unit
    shape = QtGui.QBitmap(wide, high)
    shape.fill(Qt.color0)
    p = QtGui.QPainter(shape)
    p.setBrush(Qt.color1)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(box, r, r)
    p.end()
    picture = QtGui.QPixmap(wide, high)
    picture.fill(QtGui.QColor(LINE))
    p = QtGui.QPainter(picture)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)
    e = max(1.5 * unit, 1)
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(PANEL))
    p.drawRoundedRect(box.adjusted(e, e, -e, -e), r - e, r - e)
    # the cup: a disc with a bowl, two handles, a stem and a foot
    p.translate(PAD * unit, high / 2 - 26 * unit)
    p.scale(unit, unit)
    p.setBrush(QtGui.QColor(GREEN))
    p.drawEllipse(F(0, 0, 52, 52))
    p.setBrush(Qt.NoBrush)
    p.setPen(QtGui.QPen(QtGui.QColor(CREAM), 2.5))
    p.drawEllipse(F(13.5, 16, 10, 10))
    p.drawEllipse(F(28.5, 16, 10, 10))
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(CREAM))
    bowl = QtGui.QPainterPath(QtCore.QPointF(18, 13))
    bowl.lineTo(34, 13)
    bowl.lineTo(34, 21)
    bowl.cubicTo(34, 32, 18, 32, 18, 21)
    bowl.closeSubpath()
    p.drawPath(bowl)
    p.drawRect(F(24.5, 28, 3, 7))
    p.drawRoundedRect(F(18.5, 34.5, 15, 4), 1.5, 1.5)
    p.resetTransform()
    bar, gap = (q(6), q(12)) if full is not None else (0, 0)
    top = (high - a.height() - b.height() - bar - gap) // 2
    p.setFont(big)
    p.setPen(QtGui.QColor(CREAM))
    p.drawText(left, top + a.ascent(), name)
    top += a.height()
    p.setFont(small)
    p.setPen(QtGui.QColor(DIM))
    p.drawText(left, top + b.ascent(), line)
    top += b.height() + gap
    if bar:
        room = wide - left - q(PAD)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(LINE))
        p.drawRoundedRect(F(left, top, room, bar), bar / 2, bar / 2)
        if full:
            p.setBrush(QtGui.QColor(RING))
            p.drawRoundedRect(F(left, top, max(room * full, bar), bar), bar / 2, bar / 2)
    p.end()
    return picture, shape


def next_game():
    """has another game, or its controls picture, taken the screen?"""
    return process.busy() or process.find((b"card.py",), 3) is not None


def show(name, line, full):
    qt.screen()
    from PyQt5 import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication(sys.argv[:1])

    class Window(qt.window(click_through=True)):
        def __init__(self):
            super().__init__()
            size = app.primaryScreen().geometry()
            unit = size.height() / 1080 * settings.larger()
            self.picture, shape = draw(QtCore, QtGui, name, line, full, unit)
            w, h = self.picture.width(), self.picture.height()
            self.beside, self.way = size.x() + size.width(), int(round(MARGIN * unit)) + w
            self.resize(w, h)
            self.setMask(shape)
            self.move(self.beside, size.y() + size.height() - int(round((MARGIN + OVER) * unit)) - h)
            self.slide, self.looked = motion.Slide(STAY), 0.0
            self.slide.start(time.monotonic())
            self.clock = QtCore.QTimer(self)
            self.clock.setTimerType(QtCore.Qt.PreciseTimer)
            self.clock.timeout.connect(self.tick)
            self.clock.start(motion.frame(app.primaryScreen().refreshRate()))

        def paintEvent(self, _):
            QtGui.QPainter(self).drawPixmap(0, 0, self.picture)

        def tick(self):
            now = time.monotonic()
            # not while it moves: a look costs time
            if self.slide.phase == "stay" and now - self.looked >= 0.1:
                self.looked = now
                # at once: the screen is not ours any more
                if next_game():
                    process.leave()
            x = self.beside - int(round(self.way * self.slide.part(now)))
            if self.slide.phase == "off":
                return app.quit()
            if x != self.x():
                self.move(x, self.y())
            if not self.isVisible():
                self.show()

    window = Window()
    app.exec_()


def main(argv):
    if argv[:1] == ["--png"]:
        path, name, *numbers = argv[1:]
        had, every, fresh = map(int, numbers)
        qt.offscreen()
        from PyQt5 import QtCore, QtGui

        app = QtGui.QGuiApplication(sys.argv[:1])  # noqa: F841 (must stay alive)
        return 0 if draw(QtCore, QtGui, name, *words((0, had, every, []), fresh), 1.0)[0].save(path) else 1
    if process.off("achievement-card"):
        return 0
    lock = process.only_copy(LOCK)
    if not lock:
        return 0
    process.time_limit(LIMIT)
    since = time.monotonic()
    found = last_game()
    if not found:
        return 0
    system, name, found = found
    keep(system, name, found)
    fresh, first = count(found, today())
    if not (found[3] or first):
        return 0
    line, full = words(found, fresh)
    x11.Screen()  # no screen: end here, before Qt complains
    time.sleep(max(WAIT - (time.monotonic() - since), 0))
    if not next_game():
        show(title(name), line, full)
    process.leave()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
