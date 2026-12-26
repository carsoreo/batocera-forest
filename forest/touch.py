"""Is somebody at the controls? What a person can touch, looked at now and then: nothing here waits for a press, and nothing is taken away
from the programs that have the devices. Knows nothing of windows."""

import glob
import os
import re
import struct

try:
    import fcntl
except ImportError:
    fcntl = None  # Windows, where only the tests run

EVENT, KEY, ABS = struct.Struct("llHHi"), 1, 3
# a stick has to go through this part of its way: one that trembles on the table does not play
FAR = 6
# volume, power, sleep, wake up, play and skip: not an answer
KEYS_OF_THE_BOX = {113, 114, 115, 116, 142, 143, 163, 164, 165, 166}
FINGERS = range(0x140, 0x150)  # on the touch pad of a controller
# often without one on purpose
NO_PAD = (
    "kodi",
    "flatpak",
    "ports",
    "moonlight",
    "dos",
    "windows",
    "windows_installers",
    "scummvm",
    "vgmplay",
    "library",
)


class Pad:
    """a controller, keyboard or mouse. The kernel keeps its last 64 events for us, and nothing wakes us for them: one
    look now and then is enough"""

    def __init__(self, path, pad=True):
        self.path, self.pad, self.fd, self.span, self.at, self.was = (
            path,
            pad,
            os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC),
            {},
            {},
            None,
        )

    def way(self, code):
        """how far this stick can go at all"""
        if code not in self.span:
            data = bytearray(24)
            try:
                fcntl.ioctl(self.fd, 0x80184540 + code, data)
                _, low, high, *_ = struct.unpack("6i", data)
            except OSError:
                low, high = 0, 0
            self.span[code] = high - low
        return self.span[code]

    def events(self):
        out = []
        while True:
            try:
                data = os.read(self.fd, EVENT.size * 64)
            except BlockingIOError:
                return out
            if not data:
                return out
            out += [e[2:] for e in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size])]

    def state(self):
        """(which buttons are down, {stick: where it is}). The kernel says that also when another program has the
        controller to itself, and we hear none of its events"""
        keys = bytearray(96)
        fcntl.ioctl(self.fd, 0x80604518, keys)
        at = {}
        for code in (0, 1, 2, 3, 4, 5, 16, 17):
            data = bytearray(24)
            try:
                fcntl.ioctl(self.fd, 0x80184540 + code, data)
                at[code] = struct.unpack("6i", data)[0]
            except OSError:
                pass
        return bytes(keys), at

    def moved(self):
        """is it held in another way than at the last look? One that lies on its button all night is not"""
        now, was = self.state(), self.was
        self.was = now
        return was is not None and (
            now[0] != was[0]
            or any(self.way(c) > 0 and abs(v - was[1].get(c, v)) * FAR >= self.way(c) for c, v in now[1].items())
        )

    def touched(self):
        """since the last look. OSError when it is gone"""
        hit, seen = False, {}
        for kind, code, value in self.events():
            # 2: a mouse that is moved
            if kind == KEY or kind == 2:
                hit = True
            elif kind == ABS:
                seen.setdefault(code, []).append(value)
        for code, values in seen.items():
            values = ([self.at[code]] if code in self.at else []) + values
            self.at[code] = values[-1]
            way = self.way(code)
            if way > 0 and (max(values) - min(values)) * FAR >= way:
                hit = True
        return self.moved() or hit

    def close(self):
        os.close(self.fd)


def devices(folder="/dev/input", udev="/run/udev/data", sys_input="/sys/class/input"):
    """[(path, is it a controller)] of what a person can touch. Not the keyboard on which Batocera itself presses the
    hotkeys"""
    found = []
    for path in sorted(glob.glob(folder + "/event*")):
        at = "%s/%s" % (sys_input, os.path.basename(path))
        say = ""
        try:
            with open(at + "/device/name", encoding="utf-8", errors="replace") as f:
                name = f.read()
            with (
                open(at + "/dev") as f,
                open("%s/c%s" % (udev, f.read().strip()), encoding="utf-8", errors="replace") as g,
            ):
                say = g.read()
        except OSError:
            continue
        if "batocera" not in name.lower() and re.search(r"ID_INPUT_(JOYSTICK|KEYBOARD|MOUSE)=1", say):
            found.append((path, "ID_INPUT_JOYSTICK=1" in say))
    return found


class Keys:
    """was a key pressed since this was made? Reads the keyboards and mice beside the programs that have them; takes
    nothing away"""

    def __init__(self, devices="/dev/input/event*"):
        self.files = []
        for path in glob.glob(devices):
            try:
                self.files.append(os.open(path, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:
                pass

    def pressed(self):
        hit = False
        for fd in self.files[:]:
            try:
                while data := os.read(fd, EVENT.size * 64):
                    for *_, kind, code, value in EVENT.iter_unpack(data[: len(data) // EVENT.size * EVENT.size]):
                        hit |= kind == 1 and value == 1 and code not in KEYS_OF_THE_BOX and code not in FINGERS
            except BlockingIOError:
                pass
            except OSError:
                self.files.remove(fd)
                os.close(fd)  # unplugged
        return hit

    def close(self):
        for fd in self.files:
            os.close(fd)
        self.files = []
