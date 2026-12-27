#!/usr/bin/env python3
"""Controls card: shows what the pad's buttons do on a system, for while the game loads.

card.py <system> [emulator [core]]          show it on the screen
card.py <system> [emulator] --png out.png   draw it to a file, no screen needed
card.py <system> [emulator] --check         say whether the system gets a card
card.py <system> --hold                     no controller is awake: ask for one, and keep standard output open until the
                                            start may go on (controls-card.sh waits for that); then show the card
With --png, --players "8BitDo Ultimate 2C,Guitar" draws the players too, and --hold the question.

Every position is on a 1920x1080 sheet and is scaled to the real screen.
"""

import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(HERE))
from forest import motion, pads, process, qt, starting, x11  # noqa: E402
from forest.families import KINDS, remember  # noqa: E402
from forest.pads import kind  # noqa: E402
from forest.look import BG, CREAM, DIM, GREEN, LOW, PANEL, RING, WARN  # noqa: E402

sys.path.insert(0, HERE)
try:
    import players  # noqa: E402  (the feature controller-check; the card works without it)
except ImportError:
    players = None

CONF = os.environ.get("CONTROLS_CARD_CONF", "/userdata/system/batocera.conf")
MAPPING = os.environ.get("CONTROLS_CARD_MAPPING", os.path.join(HERE, "mapping.json"))
AGAIN = os.environ.get("CONTROLS_CARD_PID", "/var/run/controls-card.pid") + ".again"
CHECK_OFF = os.environ.get("CONTROLLER_CHECK_OFF", process.OFF % "controller-check")

SHOW_MS = 4000
AFTER_MS = 2500  # after the page that says Starting: the game has loaded for a while already
# Steam takes 30 to 40 s to start a game, and its own windows fill the screen too: they say nothing
STEAM_MS = 10000
LONGEST_MS = 15000  # no window came: the game did not start, or shows none
GAME_MS = 1500  # from the game's window to the end
HARD_LIMIT_S = 20
AGAIN_S = 15  # a second start takes this much longer

W, H = 1920, 1080
LEADER = "#7E7F79"  # leader lines: between LINE and DIM, thin but visible from a sofa

TITLE_PX, LABEL_PX, NOTE_PX, KEY_PX = 60, 34, 26, 28
MARK_X, MARK_STEP, CHIP = 96, 44, 36  # the players, in the corner above the left column
MAX_HOTKEYS = 4

# mapping.json shortens a few words more than this layout needs
LONGER = {
    "-": "Minus",
    "+": "Plus",
    "Right clk": "Right click",
    "Left diff": "Left difficulty",
    "Right diff": "Right difficulty",
    "Left diff A": "Left difficulty A",
    "Left diff B": "Left difficulty B",
    "Right diffA": "Right difficulty A",
    "Right diffB": "Right difficulty B",
}

LEFT_X, RIGHT_X = 480, 1440  # inner edges of the two label columns
TOP_ROW = 187  # label row above the pad
KEYS_Y = 982  # hotkey row
GAP = 18  # between a leader line and its label


def sx(x):
    return shapes.PAD_X + x * shapes.S


def sy(y):
    return shapes.PAD_Y + y * shapes.S


def in_conf(rom):
    """a game's name in batocera.conf: Batocera leaves these two signs out when it looks for its lines"""
    return re.sub("[=#]", "", os.path.basename(rom))


def variant(rom, conf=None):
    """a Wii game with a pad layout of its own, set for its file in batocera.conf: "wii:side", "wii:nunchuk" or "wii"
    (EmulationStation hands the path over with a backslash before every odd character)"""
    if "\\" in rom:
        rom = re.sub(r"\\(.)", r"\1", rom)
    start = 'wii["%s"].' % in_conf(rom)
    try:
        with open(conf or CONF, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith(start + "controller_mode=side"):
                    return "wii:side"
                if line.startswith(start + "use_pad_profiles=1"):
                    return "wii:nunchuk"
    except OSError:
        pass
    return "wii"


def key(system, rom, conf=None):
    """where this game's controls are in mapping.json: a Steam game has buttons of its own, "steam/Terraria", and a Wii
    game may have a layout of its own. The path may have the menu's backslashes"""
    if system == "wii":
        return variant(rom, conf)
    if system == "steam" and rom:
        return "steam/" + game_name(rom)
    return system


def game_name(rom):
    """/userdata/roms/steam/Don\\'t\\ Starve.steam -> Don't Starve"""
    return os.path.splitext(os.path.basename(re.sub(r"\\(.)", r"\1", rom)))[0]


def mapping(path=None):
    try:
        with open(path or MAPPING, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


DEFAULTS = (
    "/usr/share/batocera/configgen/configgen-defaults-arch.yml",
    "/usr/share/batocera/configgen/configgen-defaults.yml",
    "/usr/share/batocera/launch/defaults/config.yml",
)  # the last from Batocera 44 on


def emulator_of(system, rom="", conf=None, defaults=DEFAULTS):
    """(emulator, core) that Batocera will take: from the game's line in batocera.conf, the console's, or what it comes
    with; "" where none says so"""
    game, own = '%s["%s"].' % (system, in_conf(re.sub(r"\\(.)", r"\1", rom))), "%s." % system
    found = {}
    try:
        with open(conf or CONF, encoding="utf-8", errors="replace") as f:
            for line in f:
                for start in (game, own):
                    for what in ("emulator", "core"):
                        if line.startswith(start + what + "="):
                            found[start, what] = line.split("=", 1)[1].strip()
    except OSError:
        pass
    said = {w: found.get((game, w)) or found.get((own, w)) or "" for w in ("emulator", "core")}
    comes = {}
    for path in defaults:
        try:
            with open(path, encoding="utf-8") as f:
                part = re.search(r"(?ms)^%s:\s*$(.*?)(?=^\S|\Z)" % re.escape(system), f.read())
        except OSError:
            continue
        for what, value in re.findall(r"(?m)^\s+(emulator|core):\s*(\S+)", part.group(1)) if part else ():
            comes.setdefault(what, value)
    said = {w: "" if v == "auto" else v for w, v in said.items()}
    emulator = said["emulator"] or comes.get("emulator", "")
    return emulator, said["core"] or (comes.get("core", "") if emulator == comes.get("emulator") else "")


def load(system, emulator=None, path=None, rom="", core=""):
    """The system's entry, or None when it should get no card. Without an emulator: for the one that Batocera will
    take."""
    if system == "kodi":
        return None
    if not emulator and "/" not in system:
        emulator, core = emulator_of(system.split(":")[0], rom)
    entry = mapping(path).get(system)
    if not isinstance(entry, dict) or entry.get("sure") is not True or not entry.get("buttons"):
        return None
    # The labels were read from one emulator's own pad map; another one may differ.
    if emulator and entry.get("emulator") and emulator != entry["emulator"]:
        also = entry.get("also", {})
        # where the cores of one emulator differ, each has its own
        other = also.get(emulator) or also.get("%s/%s" % (emulator, core))
        return {**entry, **other, "emulator": emulator} if other else None
    # buttons that a file of yours makes
    gone = {b for file, some in entry.get("only with", {}).items() if not os.path.exists(file) for b in some}
    return {**entry, "buttons": {b: does for b, does in entry["buttons"].items() if b not in gone}} if gone else entry


def fit(entry, its):
    """the entry for this very controller. On a console's own one every button is what it is there ("with"); one without
    the second pair of shoulder buttons has them elsewhere, as Batocera does it ("without"); and a button that it has
    not is not named"""
    own = entry.get("with", {}).get(its.shape)
    if own:
        return {**entry, "buttons": own}
    if its.has is None:
        return entry
    buttons = dict(entry["buttons"])
    for place, instead in entry.get("without", {}).items():
        if place not in its.has:
            buttons.update(instead)
    return {**entry, "buttons": {place: does for place, does in buttons.items() if place in its.has}}


# ---------------------------------------------------------------- layout


class Text:
    def __init__(self, text, px, bold, color, x, cy, align="left"):
        """cy is the middle of the capitals, x the edge or middle that align names."""
        self.text, self.px, self.color = text, px, color
        self.font = make_font(px, bold)
        fm = QFontMetricsF(self.font)
        self.width = fm.horizontalAdvance(text)
        self.x = x - {"left": 0, "right": self.width, "center": self.width / 2}[align]
        self.base = cy + fm.capHeight() / 2
        self.rect = QRectF(self.x, self.base - fm.capHeight(), self.width, fm.capHeight() + fm.descent() * 0.8)


class Layout:
    def __init__(self, entry, its=KINDS["8bitdo"]):
        entry = fit(entry, its)
        self.labels, self.leaders, self.its, self.shape = [], [], its, shapes.ALL[its.shape]
        self.used = {k for k, v in entry["buttons"].items() if v}
        b = {k: LONGER.get(v, v) for k, v in entry["buttons"].items() if v}
        self.title = self.add(entry["name"], TITLE_PX, True, CREAM, W / 2, 96, "center")
        if entry.get("under"):
            self.add(entry["under"], NOTE_PX, True, RING, W / 2, 148, "center")

        for place, (where, *points) in self.shape.LEADS.items():
            if place in ("lstick", "rstick"):
                self.stick(where, b.get(place), b.get("l3" if place == "lstick" else "r3"), points)
            else:
                self.side(where, b.get(place), points)

        # Above the pad.
        for place, at, way in (("select", self.shape.SELECT, -1), ("start", self.shape.START, 1)):
            if place in b and at:
                x = sx(at[0])
                self.leaders.append([(x, sy(at[1] - self.shape.TOP)), (x, TOP_ROW), (x + way * 26, TOP_ROW)])
                self.add(
                    b[place], LABEL_PX, True, CREAM, x + way * (26 + GAP - 4), TOP_ROW, "left" if way > 0 else "right"
                )
        if "home" in b and self.shape.HOME:
            x, y = sx(self.shape.HOME[0]), sy(self.shape.HOME[1] - self.shape.HOME_R)
            # not in the middle: its label goes there, or it would run into the next one
            if self.shape.HOME[0]:
                self.leaders.append([(x, y), (x, TOP_ROW), (x - 12, TOP_ROW)])
                self.add(b["home"], LABEL_PX, True, CREAM, x - 12 - GAP + 6, TOP_ROW, "right")
            else:
                t = self.add(b["home"], LABEL_PX, True, CREAM, x, TOP_ROW, "center")
                self.leaders.append([(x, y), (x, t.rect.bottom() + 8)])

        self.keys = Keys(entry.get("hotkeys") or [], its)

    def add(self, *args):
        t = Text(*args)
        self.labels.append(t)
        return t

    def side(self, where, text, points, note=None):
        if not text:
            return
        left = where == "left"
        edge = LEFT_X if left else RIGHT_X
        pts = [(sx(x), sy(y)) for x, y in points]
        row = pts[-1][1]
        self.leaders.append(pts + [(edge + (GAP if left else -GAP), row)])
        self.add(text, LABEL_PX, True, CREAM, edge, row, "right" if left else "left")
        if note:
            self.add(note, NOTE_PX, False, DIM, edge, row + 38, "right" if left else "left")

    def stick(self, where, move, press, points):
        """Moving a stick and pressing it are one control: one line, two rows of text."""
        press = "Press: " + press if press else None
        self.side(where, move or press, points, press if move else None)


class Keys:
    """the row at the bottom, in the middle of the sheet: which buttons together do what. A button looks as it does in the
    picture above and in the menu's own hints: a ring with its sign or letter, or a small cap with a word"""

    R, PAD, PLUS, INNER, BETWEEN = 22, 14, 34, 16, 64  # px; PLUS: from key to key
    WAYS = {"up": (0,), "down": (180,), "left": (270,), "right": (90,), "up/down": (0, 180)}

    def __init__(self, rows, its=None):
        """its: the controller; without one the words stand as they are"""
        self.shape, self.keys, self.texts, x = shapes.ALL[its.shape] if its else None, [], [], 0.0
        for combo, action in rows[:MAX_HOTKEYS]:
            for n, place in enumerate(its.places(combo) if its else combo.split(" + ")):
                if n:
                    self.texts.append(Text("+", KEY_PX, False, DIM, x + self.PLUS / 2, KEYS_Y, "center"))
                    x += self.PLUS
                x += self.key(place, its, x)
            x += self.INNER
            does = Text(LONGER.get(action, action), KEY_PX, True, CREAM, x, KEYS_Y)
            self.texts.append(does)
            x += does.width + self.BETWEEN
        self.left, self.right = 0.0, x - self.BETWEEN
        by = (W - self.right) / 2
        self.keys = [(what, place, box.translated(by, 0)) for what, place, box in self.keys]
        for t in self.texts:
            t.x += by
            t.rect.translate(by, 0)
        self.left, self.right = by, self.right + by

    def key(self, place, its, x):
        """one more key; gives its width"""
        word = its.printed.get(place, place) if its else place
        ring = QRectF(x, KEYS_Y - self.R, 2 * self.R, 2 * self.R)
        if its and place in self.shape.MARKED:
            self.keys.append(("sign", place, ring))
        elif len(word) == 1:
            self.keys.append(("ring", place, ring))
            # the cross of a PlayStation is smaller than the other three
            self.texts.append(
                Text(word, KEY_PX + (10 if word == "\u00d7" else -2), True, CREAM, ring.center().x(), KEYS_Y, "center")
            )
        elif place in self.WAYS:
            ring.setWidth(2 * self.R + 22 * (len(self.WAYS[place]) - 1))
            self.keys.append(("ways", place, ring))
        else:
            t = Text(word[0].upper() + word[1:], KEY_PX - 2, True, CREAM, x + self.PAD, KEYS_Y)
            ring.setWidth(t.width + 2 * self.PAD)
            self.keys.append(("cap", place, ring))
            self.texts.append(t)
        return ring.width()

    def draw(self, q):
        for what, place, box in self.keys:
            q.setPen(shapes.pen(CREAM, 2))
            q.setBrush(QColor(PANEL))
            if what in ("cap", "ways"):
                q.drawRoundedRect(box, 12, 12)
            elif what == "ring":
                q.drawEllipse(box)
            q.save()
            q.translate(box.center())
            if what == "sign":
                self.shape.key(q, place, self.R)
            elif what == "ways":
                q.setPen(Qt.NoPen)
                q.setBrush(QColor(CREAM))
                ways = self.WAYS[place]
                for n, way in enumerate(ways):
                    q.save()
                    q.translate((n - (len(ways) - 1) / 2) * 24, 0)
                    q.rotate(way)
                    q.drawPolygon(QPolygonF([QPointF(0, -8), QPointF(9, 7), QPointF(-9, 7)]))
                    q.restore()
            q.restore()
        for t in self.texts:
            draw_text(q, t)


# ---------------------------------------------------------------- drawing


def make_font(px, bold):
    return qt.font(px, bold, hinting=False)


def draw_text(q, t, color=None):
    q.setFont(t.font)
    q.setPen(QColor(color or t.color))
    q.drawText(QPointF(t.x, t.base), t.text)


def draw_leader(q, pts):
    """A line with softly rounded corners."""
    path, r = QPainterPath(QPointF(*pts[0])), 10
    for (x0, y0), (x1, y1), (x2, y2) in zip(pts, pts[1:], pts[2:]):

        def near(x, y):
            d = max(abs(x - x1), abs(y - y1)) or 1
            return QPointF(x1 + (x - x1) * r / d, y1 + (y - y1) * r / d)

        path.lineTo(near(x0, y0))
        path.quadTo(QPointF(x1, y1), near(x2, y2))
    path.lineTo(QPointF(*pts[-1]))
    q.setPen(shapes.pen(LEADER, 2))
    q.setBrush(Qt.NoBrush)
    q.drawPath(path)


class Marks:
    """who is player 1 to 4: a chip with the number, the controller's name, and its battery if that is known"""

    def __init__(self, who, warn=False, most=players.SHOWN if players else 0):
        rows = players.rows(who[1:] if warn else who)[:most]
        self.chips, self.labels, self.box = [], [], None
        y = 96 if len(rows) + warn < 4 else 78  # level with the title, or higher to fit
        if warn:  # its own line, in a box; the guitar then needs no line of its own
            t = Text("Guitar is player 1", LABEL_PX, True, CREAM, MARK_X + 20, y)
            self.box, y = QRectF(MARK_X, y - 28, t.width + 40, 56), y + 64
            self.labels.append(t)
        for numbers, name, power in rows:
            x = MARK_X
            for n in numbers:
                self.chips.append(QRectF(x, y - CHIP / 2, CHIP, CHIP))
                self.labels.append(Text(str(n), NOTE_PX, True, CREAM, x + CHIP / 2, y, "center"))
                x += CHIP + 8
            colour = DIM if power is None or power > LOW else WARN
            power = "" if power is None else "%d%%" % power
            room = LEFT_X - x - 6 - (Text(power, NOTE_PX, False, DIM, 0, y).width + 14 if power else 0)
            name = qt.short(QFontMetricsF(make_font(NOTE_PX, False)), name, room)
            self.labels.append(Text(name, NOTE_PX, False, CREAM, x + 6, y))
            if power:
                self.labels.append(Text(power, NOTE_PX, False, colour, self.labels[-1].rect.right() + 14, y))
            y += MARK_STEP

    def draw(self, q):
        q.setPen(Qt.NoPen)
        q.setBrush(QColor(GREEN))
        for chip in self.chips:
            q.drawEllipse(chip)
        if self.box:
            q.setPen(shapes.pen(RING, 3))
            q.setBrush(QColor(PANEL))
            q.drawRoundedRect(self.box, 12, 12)
        for t in self.labels:
            draw_text(q, t)


def draw_question(q, its):
    """no controller is awake: the pad with only its home button lit"""
    if not shapes.ALL[its.shape].HOME:
        its = KINDS["plain"]
    q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    draw_pad(q, {"home"}, its, dim=True)
    shape = shapes.ALL[its.shape]
    x, y = shape.HOME
    t = Text("Turn on a controller", TITLE_PX, True, CREAM, W / 2, 96, "center")
    draw_leader(q, [(sx(x), sy(y - shape.HOME_R) - 10), (sx(x), TOP_ROW + 22)])
    draw_text(q, t)
    draw_text(q, Text("Press " + its.printed["home"], LABEL_PX, True, CREAM, sx(x), TOP_ROW, "center"))
    Keys([("Any key", "Play without")]).draw(q)


def draw_pad(q, used, its, dim=False):
    q.save()
    q.translate(shapes.PAD_X, shapes.PAD_Y)
    q.scale(shapes.S, shapes.S)
    letters = shapes.ALL[its.shape].draw(q, used, its, dim)
    q.restore()
    for text, x, y, px, on in letters:
        draw_text(q, Text(text, px, True, shapes.ink(on), sx(x), sy(y), "center"))


def draw_card(q, layout):
    q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    draw_pad(q, layout.used, layout.its)
    for pts in layout.leaders:
        draw_leader(q, pts)
    for t in layout.labels:
        draw_text(q, t)
    layout.keys.draw(q)


def render(entry, w=W, h=H, who=(), rom="", its=None):
    """the picture; who: the players, once they are known. its: the kind of controller, else that of player 1. entry
    "question": ask for one"""
    its = its or kind(first=next((p.device for p in who if p.name != "Guitar"), None))
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(BG))
    q = QPainter(img)
    k = min(w / W, h / H)
    q.translate((w - W * k) / 2, (h - H * k) / 2)
    q.scale(k, k)
    if entry == "question":
        draw_question(q, its)
    elif "guitar game" in entry:
        import guitar

        q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        guitar.draw(q, sys.modules[__name__], entry["guitar game"])
    else:
        draw_card(q, Layout(entry, its))
    if who:
        # the guitar's picture has less room there
        lines = 2 if "guitar game" in entry else players.SHOWN
        Marks(who, players.wrong_guitar(who, rom), lines).draw(q)
    q.end()
    return img


def import_qt():
    """Qt loads only once it is known that there is a card to draw."""
    from PyQt5 import QtCore, QtGui

    for mod, names in (
        (QtCore, "Qt QPointF QRectF QTimer QElapsedTimer"),
        (
            QtGui,
            "QColor QFont QFontDatabase QFontMetricsF QGuiApplication QImage "
            "QPainter QPainterPath QPen QPolygonF QTransform",
        ),
    ):
        for name in names.split():
            globals()[name] = getattr(mod, name)
    global shapes
    import shapes


# ---------------------------------------------------------------- window


def windows():
    """a function that gives the ids of the programs' windows that fill the screen; None if X cannot be asked"""
    try:
        return x11.Screen().windows
    except Exception:
        return None


def covered():
    """has a page of ours the screen?"""
    try:
        return x11.Screen().hidden()
    except Exception:
        return False


class Hold:
    """A start that waits for a controller. step() is asked often and says what is new: "awake", "without" or None."""

    def __init__(self, free):
        self.free, self.keys, self.end = free, players.Keys(), time.monotonic() + players.WAIT_S
        self.next = 0

    def step(self):
        now = time.monotonic()
        if now >= self.next:
            self.next = now + 0.1
            if players.awake():
                return self.over("awake")
        if self.keys.pressed() or now >= self.end:
            return self.over("without")

    def over(self, how):
        self.keys.close()
        process.time_limit(HARD_LIMIT_S + (AGAIN_S if how == "awake" else 0))
        if how == "awake":
            self.mark(True)  # before the start goes on: the hooks then leave this card alone
        self.free()
        return how

    @staticmethod
    def mark(on):
        """for controls-card.sh: this card stays up while the game is started a second time"""
        try:
            if on:
                with open(AGAIN, "w") as f:
                    f.write("%d\n" % os.getpid())
            else:
                os.remove(AGAIN)
        except OSError:
            pass


def show(entry, ask, before, rom="", hold=None, stay=SHOW_MS):
    """entry None: no picture of its own, only the question. stay: how long the controls are there, in ms; ask: longer,
    until the game is"""
    from PyQt5.QtWidgets import QApplication

    app = QApplication(["controls-card"])
    area = app.primaryScreen().geometry()

    def known():
        """(the controller of player 1, the players), from the launcher's own command line; None while it is not
        there"""
        one = pads.first() or None
        if one:
            remember(next((p.kind for p in pads.awake() if p.device == one), ""))
        at = players.launcher() if players and not os.path.exists(CHECK_OFF) else None
        return one, players.order(at[1]) if at else None

    def holds(one, who):
        """the kind of controller that is drawn: player 1's, or the next one's when that is a guitar"""
        return kind(first=next((p.device for p in who or () if p.name != "Guitar"), one))

    def draw(what, its, who=None):
        return render(what, area.width(), area.height(), who or (), rom, its)

    class Card(qt.window()):
        def __init__(self):
            super().__init__()
            self.setCursor(Qt.BlankCursor)
            self.setGeometry(area)
            self.entry, self.under = entry, None
            self.one, self.who = (None, None) if hold else known()
            self.its = holds(self.one, self.who)
            self.picture, self.old, self.turned = draw("question" if hold else entry, self.its, self.who), None, 0
            self.clock, self.last = QElapsedTimer(), None
            self.end = 10**9 if hold else LONGEST_MS if ask else stay
            self.hold, self.before, self.again, self.said = hold, before, None, None
            self.shown = 0  # when the controls came up
            self.frames = QTimer(self, interval=motion.frame(app.primaryScreen().refreshRate()), timeout=self.step)
            self.top, self.looks = QTimer(self, interval=16, timeout=self.look), 0

        def turn(self, picture, cut=False):
            """to another picture, one fading into the other; cut: at once, or two pages of text would lie over each
            other"""
            self.old, self.picture, self.turned = None if cut else self.picture, picture, self.clock.elapsed()
            self.update()

        def look(self):
            """the game's window is there: a moment for its first picture, and no less than `stay` in all"""
            self.raise_()
            self.looks += 1
            if self.hold:
                how = self.hold.step()
                if how:
                    self.go_on(how)
                return
            if self.again:
                return self.look_again()
            if self.looks % 4:
                return
            if self.entry and (self.one is None or self.who is None and players) and self.looks % 12 == 0:
                was = self.its, self.who
                self.one, self.who = known()
                self.its = holds(self.one, self.who) if self.one else self.its
                if (self.its, self.who) != was:
                    self.turn(draw(self.entry, self.its, self.who))
            if self.end - self.shown == LONGEST_MS and self.fresh():
                self.end = max(self.shown + stay, self.clock.elapsed() + GAME_MS)

        def go_on(self, how):
            """the start is no longer held"""
            self.hold, self.shown = None, self.clock.elapsed()
            if entry and "guitar game" in entry and not guitar_there():
                self.entry = None
            self.end = self.shown + (LONGEST_MS if ask else stay)
            if how == "awake":
                self.again = threading.Thread(target=self.start_again, daemon=True)
                self.end += AGAIN_S * 1000
                self.again.start()
            else:
                self.before = ask(0, 0) if ask else set()
            if self.entry:
                self.its = holds(None, None)
                self.turn(draw(self.entry, self.its), cut=True)
            elif how != "awake":
                self.end = self.shown + int(motion.OUT * 1000)

        def start_again(self):
            try:
                self.said = players.start_again(rom)
            except Exception:
                self.said = "failed"

        def look_again(self):
            """until the second start is under way; the hook takes the mark away when it comes"""
            if self.again.is_alive() or (
                self.said == "again" and os.path.exists(AGAIN) and self.clock.elapsed() < self.shown + AGAIN_S * 1000
            ):
                return
            came = self.said == "again" and not os.path.exists(AGAIN)
            self.again = None
            Hold.mark(False)
            now = self.clock.elapsed()
            if self.entry and (came or self.said in ("fine", "failed")):
                self.before = ask(0, 0) if ask else set()
                self.shown, self.end = now, now + (LONGEST_MS if ask else stay)
            else:  # the menu is back, or there is no picture for this system
                self.end = now + int(motion.OUT * 1000)

        def fresh(self):
            """a window that was not there when the game was picked; games may change the resolution"""
            now = app.primaryScreen().geometry()
            return ask(now.width(), now.height()) - self.before

        def strength(self):
            """(content, everything, the way from the old picture to the new), each 0..1"""
            if not self.clock.isValid():
                return 0.0, 1.0, 1.0
            now = self.clock.elapsed()
            return motion.fade(now / 1000, self.end / 1000) + (
                motion.part((now - self.turned) / 1000 / motion.IN) if self.old else 1.0,
            )

        def step(self):
            if self.clock.elapsed() >= self.end:
                Hold.mark(False)
                app.quit()
            elif self.strength() != self.last:  # nothing to repaint while it stands still
                self.update()

        def paintEvent(self, _event):
            if not self.clock.isValid():
                self.clock.start()
                self.frames.start()
                self.top.start()
            self.last = content, whole, way = self.strength()
            q = QPainter(self)
            if self.under and content < 1:
                q.drawPixmap(0, 0, self.under)
            else:
                self.under = None
                q.fillRect(self.rect(), QColor(BG))
            q.setOpacity(content)
            q.drawImage(0, 0, self.old if self.old and way < 1 else self.picture)
            if way < 1:
                q.setOpacity(content * way)
                q.drawImage(0, 0, self.picture)
            else:
                self.old = None
            q.setOpacity(1 - whole)
            q.fillRect(self.rect(), QColor(0, 0, 0))
            q.end()

    card = Card()
    # the page that says Starting has the screen first; this one then lies over it, and that is how it knows that it can go
    end = time.monotonic() + 8
    while not hold and starting.up() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)
    if app.primaryScreen().geometry() != area:  # the game has a video mode of its own, and it is there already
        area = app.primaryScreen().geometry()
        card = Card()
    if covered():
        card.under = app.primaryScreen().grabWindow(0)  # the controls come over the page, without a dark moment between
    card.show()
    app.exec_()


def guitar_there():
    import guitar

    return guitar.connected()


def let_go():
    """the hook waits for the end of our standard output"""
    nothing = os.open(os.devnull, os.O_WRONLY)
    os.dup2(nothing, 1)
    os.close(nothing)


def all_open(system, rom, emulator=None):
    """does this game start with everything unlocked? (the feature unlocked, for the list Party Games)"""
    try:
        sys.path.append(os.path.join(os.path.dirname(HERE), "unlocked"))
        import unlocked

        return unlocked.is_on(system, re.sub(r"\\(.)", r"\1", rom), emulator)
    except Exception:
        return False  # not installed, or anything else: the picture matters more


def main(argv):
    png = names = None
    if "--png" in argv:
        i = argv.index("--png")
        png = argv[i + 1]
        del argv[i : i + 2]
    if "--players" in argv:
        i = argv.index("--players")
        names = argv[i + 1]
        del argv[i : i + 2]
    check, hold = "--check" in argv, "--hold" in argv
    args = [a for a in argv if not a.startswith("--")]
    rom, entry = os.environ.get("CONTROLS_CARD_ROM", ""), None
    # played on the guitar: its own picture, and none without it, not the pad's
    if "guitar" in rom.lower():
        import guitar

        if not guitar.connected() and not png and not hold:
            return 0
        entry = {"guitar game": guitar.title(rom)}
    if hold and not png and not (players and args and players.needs_one(args[0], mapping(), rom)):
        return 0
    steam = args[:1] == ["steam"]
    if args and rom:
        args[0] = key(args[0], rom)
    entry = entry or (load(args[0], *args[1:2], rom=rom, core="".join(args[2:3])) if args else None)
    if (
        entry
        and "buttons" in entry
        and rom
        and (all_open(args[0].split("-")[0], rom, entry.get("emulator")) or "--unlocked" in argv)
    ):
        entry = {**entry, "under": "Everything unlocked"}
    if check:  # is the one that is up, made before the emulator was known, the right one?
        print(
            "card"
            if entry
            and (
                "buttons" not in entry
                or load(args[0], rom=rom) == load(args[0], *args[1:2], rom=rom, core="".join(args[2:3]))
            )
            else "no card"
        )
    if check or not (entry or hold):
        return 0

    if png:
        qt.offscreen()
        import_qt()
        app = QGuiApplication(["controls-card"])  # noqa: F841 (must stay alive)
        who = []
        for n, name in enumerate(names.split(",") if names else (), 1):
            name, _, power = name.partition("=")  # "8BitDo Ultimate 2C=80": with its battery
            who.append(players.Player(n, players.short(name), int(power) if power else None))
        return 0 if render("question" if hold else entry, who=who, rom=rom).save(png) else 1

    process.time_limit(HARD_LIMIT_S)
    short = AFTER_MS if starting.up() else SHOW_MS
    qt.screen()
    ask = None if steam else windows()
    before = ask(0, 0) if ask else set()  # before Qt loads: a quick game may have its window by then
    import_qt()
    show(entry, ask, before, re.sub(r"\\(.)", r"\1", rom), Hold(let_go) if hold else None, STEAM_MS if steam else short)
    process.leave()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
