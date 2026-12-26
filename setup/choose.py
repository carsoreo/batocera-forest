"""A list to tick, for a plain terminal: the keyboard, over ssh too, and on the box itself any controller."""

import os
import re
import select
import struct
import sys

UP, DOWN, TICK, GO, LEAVE = "up", "down", "tick", "go", "leave"
KEYS = {
    "\x1b[A": UP,
    "\x1bOA": UP,
    "k": UP,
    "\x1b[B": DOWN,
    "\x1bOB": DOWN,
    "j": DOWN,
    " ": TICK,
    "x": TICK,
    "\r": GO,
    "\n": GO,
    "q": LEAVE,
    "\x1b": LEAVE,
    "\x03": LEAVE,
    "\x04": LEAVE,
}
KEY, ABS = 1, 3
CROSS = {544: UP, 545: DOWN}  # a cross of four buttons
CROSS_Y = 17  # a cross that says -1, 0, 1


def keys(text):
    """what was pressed; a key that says nothing here is left out"""
    out = []
    for one in re.findall(r"\x1b[\[O][0-9;]*[A-Za-z~]|.", text, re.S):
        one in KEYS and out.append(KEYS[one])
    return out


def buttons(its):
    """{number: what it does here} on this kind of controller: the lower button ticks, the right one leaves"""
    return {
        **CROSS,
        **{code: UP if way == "up" else DOWN for code, way in its.ways if way in ("up", "down")},
        its.back: LEAVE,
        its.ok: TICK,
        its.start: GO,
    }


class Pads:
    """every controller that is awake, for us alone while the list is up: the games menu behind the terminal would move
    along"""

    def __init__(self):
        self.files = {}
        try:
            import fcntl
            from forest import pads

            for pad in pads.awake():
                fd = os.open(pads.DEV + "/" + pad.device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
                self.files[fd] = pads.EVENT, buttons(pads.codes(pad.device))
                try:
                    fcntl.ioctl(fd, pads.GRAB, 1)
                except OSError:
                    pass
        except (ImportError, OSError):
            pass

    def read(self, fd):
        shape, buttons = self.files[fd]
        try:
            data = os.read(fd, shape.size * 64)
        except BlockingIOError:
            return []
        except OSError:
            os.close(fd)
            del self.files[fd]
            return []  # asleep
        out = []
        for *_, kind, code, value in struct.Struct(shape.format).iter_unpack(
            data[: len(data) // shape.size * shape.size]
        ):
            if kind == KEY and value == 1 and code in buttons:
                out.append(buttons[code])
            if kind == ABS and code == CROSS_Y and value in (-1, 1):
                out.append(UP if value < 0 else DOWN)
        return out

    def close(self):
        for fd in self.files:
            os.close(fd)
        self.files = {}


class List:
    """rows: (name, what it is, why it cannot be ticked or ""). needs: {name: names that go along}"""

    def __init__(self, rows, ticked, needs):
        self.rows, self.needs, self.at, self.top = rows, needs, 0, 0
        self.ticked = {n for n in ticked if self.may(n)}

    def may(self, name):
        return any(n == name and not why for n, _, why in self.rows)

    def tick(self, name):
        """what it needs comes along, and what needs it goes with it"""
        if name in self.ticked:
            self.ticked -= {name} | {n for n, needs in self.needs.items() if name in needs}
        elif self.may(name):
            self.ticked |= {name} | {n for n in self.needs.get(name, ()) if self.may(n)}

    def press(self, what):
        if what == UP:
            self.at = (self.at - 1) % len(self.rows)
        if what == DOWN:
            self.at = (self.at + 1) % len(self.rows)
        if what == TICK:
            self.tick(self.rows[self.at][0])

    def lines(self, wide, high):
        """the picture, no line longer than the terminal is wide"""
        room = max(3, high - 6)
        self.top = min(max(self.top, self.at - room + 1), self.at, max(0, len(self.rows) - room))
        name = max(len(n) for n, _, _ in self.rows)
        out = ["Forest: what do you want on this box?", ""]
        for i, (n, about, why) in list(enumerate(self.rows))[self.top : self.top + room]:
            text = "%s [%s] %-*s  %s" % (
                ">" if i == self.at else " ",
                "x" if n in self.ticked else "-" if why else " ",
                name,
                n,
                why or about,
            )
            out.append((i == self.at, text[: wide - 1]))
        more = "" if len(self.rows) <= room else "  (%d of %d)" % (self.at + 1, len(self.rows))
        return out + [
            "",
            ("up, down   Space or A: tick   Enter or Start: install %d   Q or B: leave%s" % (len(self.ticked), more))[
                : wide - 1
            ],
        ]


def pick(rows, ticked, needs, fd=0, out=None):
    """the names that are ticked, in the order of the list; None when it was left"""
    import termios, tty

    # over ssh somebody else may be playing
    out = out or sys.stdout
    page = List(rows, ticked, needs)
    before = termios.tcgetattr(fd)
    pads = None if os.environ.get("SSH_CONNECTION") else Pads()
    try:
        tty.setcbreak(fd)
        out.write("\x1b[?25l")
        while True:
            try:
                size = os.get_terminal_size(fd)
                wide, high = size.columns or 80, size.lines or 24
            except OSError:
                wide, high = 80, 24
            out.write(
                "\x1b[H\x1b[2J"
                + "\r\n".join(
                    "\x1b[7m%s\x1b[0m" % x[1] if isinstance(x, tuple) and x[0] else x[1] if isinstance(x, tuple) else x
                    for x in page.lines(wide, high)
                )
            )
            out.flush()
            for ready in select.select([fd, *(pads.files if pads else ())], [], [])[0]:
                if ready == fd:
                    data = os.read(fd, 64)
                    pressed = keys(data.decode("utf-8", "replace")) if data else [LEAVE]
                else:
                    pressed = pads.read(ready)
                for what in pressed:
                    if what == GO and page.ticked:
                        return [n for n, _, _ in rows if n in page.ticked]
                    if what == LEAVE:
                        return None
                    page.press(what)
    except KeyboardInterrupt:
        return None
    finally:
        if pads:
            pads.close()
        termios.tcsetattr(fd, termios.TCSADRAIN, before)
        out.write("\x1b[0m\x1b[?25h\r\n")
        out.flush()
