"""The keys that quit a game, the mouse, and the controller as a mouse, read from the kernel beside the programs that have them."""

import ctypes
import glob
import math
import os
import re
import signal
import struct
import subprocess
import sys
import time

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import pads  # noqa: E402

FORCE = getattr(signal, "SIGKILL", 9)


EVENT = struct.Struct("llHHi")
KEY, MOVE, AXIS = 1, 2, 3  # the kernel's kinds of events
CROSS = 16, 17  # its axes


def listen(device):
    return os.open("/dev/input/" + device, os.O_RDONLY | os.O_NONBLOCK)


def events(fd):
    """[(kind, code, value)] since the last time. OSError when the device has gone"""
    found = []
    try:
        while data := os.read(fd, EVENT.size * 64):
            found += [e[2:] for e in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size])]
    except BlockingIOError:
        pass
    return found


class Touch:
    """is a controller used, in another way than to quit?"""

    def __init__(self):
        self.files = []
        for pad in pads.awake():
            its = pads.codes(pad.device)
            try:
                self.files.append((listen(pad.device), {its.minus, its.start, its.hotkey}))
            except OSError:
                pass

    def used(self):
        hit = False
        for fd, quits in self.files[:]:
            try:
                hit |= any(
                    kind == KEY and value == 1 and code not in quits or kind == AXIS and code in CROSS and value
                    for kind, code, value in events(fd)
                )
            except OSError:
                os.close(fd)
                self.files.remove((fd, quits))
        return bool(hit)

    def close(self):
        for fd, _ in self.files:
            os.close(fd)
        self.files = []


class Quit:
    """The keys that quit a game, as the controller, the quick panel and the phone press them. Some games do not hear
    them: after WAIT seconds the game, and only it, is told to end, and after as long again it is ended. Steam stays: it
    still has the saves to send. A game whose window has gone has heard, and gets HEARD seconds to save. One that asks
    "really quit?" is left alone as soon as the controller answers it"""

    # left Alt and F4, what Batocera sends to Steam's games
    KEYBOARD, KEYS, WAIT, HEARD = "batocera hotkeys", {56, 62}, 6, 20

    def __init__(self):
        self.fd, self.down, self.sought = None, set(), None
        self.at = self.told = self.touch = None
        self.find(time.monotonic())

    def find(self, now):
        self.sought = now
        try:
            with open("/proc/bus/input/devices") as f:
                block = next(b for b in f.read().split("\n\n") if 'Name="%s"' % self.KEYBOARD in b)
            self.fd = listen(re.search(r"event\d+", block)[0])
        except (OSError, StopIteration, TypeError):
            pass

    def press(self, code, value):
        """True when all of the keys are down with this one, and no other"""
        (self.down.add if value else self.down.discard)(code)
        return value == 1 and self.down == self.KEYS

    def read(self, now):
        """were they pressed since the last time? To be asked all the time: what nobody reads is kept, and would end a
        game that comes later"""
        if self.fd is None and now - self.sought > 5:
            self.find(now)
        try:
            return self.fd is not None and any(
                [self.press(code, value) for kind, code, value in events(self.fd) if kind == KEY]
            )
        except OSError:
            os.close(self.fd)
            self.fd = None
            self.down = set()
            return False

    def begin(self, now, window):
        """they were pressed in a game; window: it has one"""
        if self.at is None:
            self.at, self.told, self.window, self.touch = now, None, window, Touch()

    def stop(self):
        if self.touch:
            self.touch.close()
        self.at = self.told = self.touch = None

    def due(self, now, runs, window):
        """the signal that it is time for, or None"""
        if self.at is None:
            return None
        if not runs:
            self.stop()
            return None
        if self.told:
            if now - self.told < self.WAIT:
                return None
            self.stop()
            return FORCE
        used = self.touch.used()
        # the hand that pressed them has let go by then
        if used and window and now - self.at > 1:
            self.stop()
            return None
        if now - self.at < (self.HEARD if self.window and not window else self.WAIT):
            return None
        self.told = now
        return signal.SIGTERM


class Mouse:
    """The pointer: Batocera shows it for Steam, and a game on the couch has no use for one. It comes back when a real
    mouse is moved"""

    def __init__(self):
        self.files, self.shown, self.listed = {}, None, 0.0
        self.find()

    def find(self):
        """the mice that are there; one with Bluetooth comes and goes"""
        self.listed = time.monotonic()
        for path in glob.glob("/run/udev/data/c13:*"):
            if path in self.files:
                continue
            try:
                with open(path) as f:
                    mouse = "ID_INPUT_MOUSE=1" in f.read()
                minor = path.rsplit(":", 1)[1]
                real = "/virtual/" not in os.path.realpath("/sys/dev/char/13:" + minor)
                if mouse and real and int(minor) >= 64:
                    self.files[path] = listen(os.path.basename(os.path.realpath("/sys/dev/char/13:" + minor)))
            except (OSError, ValueError):
                pass

    def moved(self):
        far = 0
        if time.monotonic() - self.listed > 5:
            self.find()
        for path, fd in list(self.files.items()):
            try:
                far += sum(abs(v) for kind, _, v in events(fd) if kind == MOVE)
            except OSError:
                os.close(fd)
                del self.files[path]
        return far > 40

    def show(self, on):
        if on != self.shown:
            self.shown = on
            subprocess.Popen(
                ["batocera-mouse", "show" if on else "hide"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )


def reach(value, low, high):
    """how far a stick is pushed, -1 to 1: nothing near the middle, slow at first"""
    x = (value - (low + high) / 2) / ((high - low) / 2 or 1)
    far = max(0.0, abs(x) - 0.2) / 0.8
    return math.copysign(min(1.0, far) ** 2, x)


class Still:
    """No controller is heard while Steam is ended and started again: the menu is there for some seconds, under the
    page. An A that was meant to hurry things would start a game of the menu's, and Start would open its own menu, with
    which it keeps our request and serves it at some later time"""

    def __init__(self):
        self.presses = pads.Presses()

    def hold(self):
        self.presses.watch([p.device for p in pads.awake()])
        self.presses.keep()

    def let_go(self):
        for name in list(self.presses.files):
            self.presses.drop(name)


def ranges(fd):
    """{axis: (lowest, highest)} of the sticks and the cross that move the pointer"""
    import fcntl

    found = {}
    for axis in Hand.AXES:
        try:
            _, low, high, *_ = struct.unpack("6i", fcntl.ioctl(fd, 0x80184540 + axis, bytes(24)))
        except OSError:
            continue
        if high > low:
            found[axis] = low, high
    return found


class Hand:
    """Steam's questions know only a mouse. While one is there the left stick, or the cross, moves the pointer and A
    clicks"""

    # the axes of the kernel: left stick and cross; px a second at 1080p
    AXES, SPEED = {0: 0, 1: 1, 16: 0, 17: 1}, 1100

    def __init__(self, screen, at):
        self.t, self.d, self.x = ctypes.CDLL("libXtst.so.6"), screen.display, screen.x
        ptr = ctypes.c_void_p
        self.files, self.pushed, self.rest, self.held, self.now = {}, {}, [0.0, 0.0], None, time.monotonic()
        self.t.XTestFakeMotionEvent.argtypes = [ptr, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        self.t.XTestFakeRelativeMotionEvent.argtypes = [ptr, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
        self.t.XTestFakeButtonEvent.argtypes = [ptr, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
        self.t.XTestFakeMotionEvent(self.d, -1, *at, 0)
        self.x.XSync(self.d, 0)
        self.find()

    def find(self):
        """the controllers that are awake; one that is asleep when the question comes wakes up for it"""
        self.listed = time.monotonic()
        for pad in pads.awake():
            if pad.device in self.files:
                continue
            try:
                fd = listen(pad.device)
            except OSError:
                continue
            self.files[pad.device] = fd, ranges(fd), pads.codes(pad.device).ok

    def drop(self, device):
        """it has gone, and holds nothing any more"""
        os.close(self.files.pop(device)[0])
        self.pushed = {k: v for k, v in self.pushed.items() if k[0] != device}
        if self.held == device:
            self.click(None)

    def click(self, device):
        """the controller whose A is down, or None"""
        if (device is None) != (self.held is None):
            self.t.XTestFakeButtonEvent(self.d, 1, int(device is not None), 0)
        self.held = device

    def step(self, unit):
        if time.monotonic() - self.listed > 2:
            self.find()
        for device, (fd, wide, ok) in list(self.files.items()):
            try:
                for kind, code, value in events(fd):
                    if kind == AXIS and code in wide:
                        self.pushed[device, code] = reach(value, *wide[code])
                    elif kind == KEY and code == ok and value < 2:
                        self.click(device if value else None)
            except OSError:
                self.drop(device)
        now = time.monotonic()
        far = min(0.05, now - self.now) * self.SPEED * unit
        self.now = now
        for way in (0, 1):
            self.rest[way] += far * max(
                -1.0, min(1.0, sum(v for (_, code), v in self.pushed.items() if self.AXES[code] == way))
            )
        x, y = int(self.rest[0]), int(self.rest[1])
        self.rest = [self.rest[0] - x, self.rest[1] - y]
        if x or y:
            self.t.XTestFakeRelativeMotionEvent(self.d, x, y, 0)
        self.x.XSync(self.d, 0)

    def close(self):
        for device in list(self.files):
            self.drop(device)
        self.x.XSync(self.d, 0)
