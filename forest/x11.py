"""Questions to the X server, through its own library: no Qt, so they can be asked before Qt loads."""

import ctypes
import os
import time


# from Batocera 44 on the screen lets in only who has the key. What the menu starts is told where it is, a service is
# not
KEY = "/var/lib/.Xauthority"


def key():
    if os.path.exists(KEY):
        os.environ.setdefault("XAUTHORITY", KEY)


def wait():
    """until the screen is up: Batocera starts the services before it"""
    path = "/tmp/.X11-unix/X" + os.environ.get("DISPLAY", ":0").lstrip(":").split(".")[0]
    while not os.path.exists(path):
        time.sleep(2)
    key()


# for as long as the program runs: the library keeps it
QUIET = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)(lambda *_: 0)


def composited():
    """does a compositor draw the screen? From Batocera 44 on: picom. It leaves a game that fills the screen alone,
    until a window lies over it: from then on it shows only what the game draws anew, and one that stands still is
    black"""
    try:
        s = Screen()
    except OSError:
        return False
    x = s.x
    ptr, win = ctypes.c_void_p, ctypes.c_ulong
    x.XInternAtom.restype = x.XGetSelectionOwner.restype = win
    x.XInternAtom.argtypes = [ptr, ctypes.c_char_p, ctypes.c_int]
    x.XGetSelectionOwner.argtypes = [ptr, win]
    x.XCloseDisplay.argtypes = [ptr]
    there = bool(x.XGetSelectionOwner(s.display, x.XInternAtom(s.display, b"_NET_WM_CM_S0", 0)))
    x.XCloseDisplay(s.display)
    return there


class Screen:
    """which programs' windows fill the screen? OSError without a display."""

    class Attributes(ctypes.Structure):
        _fields_ = (
            [(n, ctypes.c_int) for n in ("x", "y", "width", "height", "border", "depth")]
            + [("visual", ctypes.c_void_p), ("root", ctypes.c_ulong)]
            + [(n, ctypes.c_int) for n in ("cls", "bit", "win", "store")]
            + [
                ("planes", ctypes.c_ulong),
                ("pixel", ctypes.c_ulong),
                ("under", ctypes.c_int),
                ("colormap", ctypes.c_ulong),
                ("installed", ctypes.c_int),
                ("state", ctypes.c_int),
                ("all", ctypes.c_long),
                ("your", ctypes.c_long),
                ("not_", ctypes.c_long),
                ("override", ctypes.c_int),
                ("screen", ctypes.c_void_p),
            ]
        )

    class Wanted(ctypes.Structure):  # XSetWindowAttributes
        _fields_ = (
            [(n, ctypes.c_ulong) for n in ("ground", "colour", "edge", "edge_colour")]
            + [(n, ctypes.c_int) for n in ("bit", "win", "store")]
            + [
                ("planes", ctypes.c_ulong),
                ("pixel", ctypes.c_ulong),
                ("under", ctypes.c_int),
                ("events", ctypes.c_long),
                ("not_", ctypes.c_long),
                ("override", ctypes.c_int),
                ("colormap", ctypes.c_ulong),
                ("cursor", ctypes.c_ulong),
            ]
        )

    def __init__(self):
        key()
        x = self.x = ctypes.CDLL("libX11.so.6")
        ptr, win = ctypes.c_void_p, ctypes.c_ulong
        x.XOpenDisplay.restype, x.XDefaultRootWindow.restype = ptr, win
        x.XDefaultRootWindow.argtypes = [ptr]
        x.XFree.argtypes = [ptr]
        x.XFetchName.argtypes = [ptr, win, ctypes.POINTER(ctypes.c_char_p)]
        x.XQueryTree.argtypes = (
            [ptr, win]
            + [ctypes.POINTER(win)] * 2
            + [ctypes.POINTER(ctypes.POINTER(win)), ctypes.POINTER(ctypes.c_uint)]
        )
        x.XGetWindowAttributes.argtypes = [ptr, win, ctypes.POINTER(self.Attributes)]
        x.XSetErrorHandler(QUIET)  # a window may close while it is asked
        self.display = x.XOpenDisplay(None)
        if not self.display:
            raise OSError("no display")
        self.root = x.XDefaultRootWindow(self.display)

    def size(self):
        """(width, height) of the screen"""
        a = self.Attributes()
        self.x.XGetWindowAttributes(self.display, self.root, a)
        return a.width, a.height

    def cover(self, colour):
        """the id of a new window over everything, "#0B0D0C" all over, past the window manager, without the focus and
        without an arrow for the mouse. For another
        program to draw in; it is gone when this program ends"""
        x, ptr, win, whole = self.x, ctypes.c_void_p, ctypes.c_ulong, self.size()
        of = ctypes.POINTER(self.Wanted)
        many = ctypes.c_uint
        x.XCreateWindow.restype = win
        x.XCreateWindow.argtypes = [ptr, win] + [ctypes.c_int] * 2 + [many] * 3 + [ctypes.c_int, many, ptr, win, of]
        x.XCreateBitmapFromData.restype = x.XCreatePixmapCursor.restype = win
        x.XCreateBitmapFromData.argtypes = [ptr, win, ctypes.c_char_p, many, many]
        x.XCreatePixmapCursor.argtypes = [ptr, win, win, ptr, ptr, many, many]
        x.XMapRaised.argtypes = [ptr, win]
        x.XSync.argtypes = [ptr, ctypes.c_int]
        dot = x.XCreateBitmapFromData(self.display, self.root, b"\0", 1, 1)
        black = ctypes.create_string_buffer(16)
        none = x.XCreatePixmapCursor(self.display, dot, dot, black, black, 0, 0)
        window = x.XCreateWindow(
            self.display,
            self.root,
            0,
            0,
            *whole,
            0,
            0,
            1,
            None,
            1 << 1 | 1 << 9,
            self.Wanted(colour=int(colour[1:], 16), override=1),
        )
        # a program that draws in it brings an arrow of its own: a second window over it, which shows nothing, is where
        # the mouse is
        glass = x.XCreateWindow(
            self.display, self.root, 0, 0, *whole, 0, 0, 2, None, 1 << 9 | 1 << 14, self.Wanted(override=1, cursor=none)
        )
        for each in (window, glass):
            x.XMapRaised(self.display, each)
        x.XSync(self.display, 0)
        return window

    def blank(self, window):
        """a window of cover() in its own colour again. What is on the screen when a window goes stays there until
        something else draws"""
        self.x.XClearWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.x.XClearWindow(self.display, window)
        self.x.XSync(self.display, 0)

    def hidden(self, window=None):
        """does another window that puts itself above all others, a page of ours, fill the screen over this one? Without
        one: is there such a page at all?"""
        a, (wide, high), over = self.Attributes(), self.size(), window is None
        for w in self._tree(self.root):  # the lowest first
            if w == window:
                over = True
            elif (
                over
                and self.x.XGetWindowAttributes(self.display, w, a)
                and a.state == 2
                and a.override
                and a.cls == 1
                and a.width >= wide * 0.9
                and a.height >= high * 0.9
            ):
                return True
        return False

    def _tree(self, window):
        one, two, kids, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
        if not self.x.XQueryTree(self.display, window, one, two, kids, n):
            return []
        found = [kids[i] for i in range(n.value)]
        if n.value:
            self.x.XFree(kids)
        return found

    def windows(self, width, height):
        """the ids of the programs' windows that fill the screen, as a set. What puts itself above all others, as the
        windows of qt.py do, is not one. windows(0, 0): every program's window that is shown"""
        a, found = self.Attributes(), set()
        for w in self._tree(self.root):
            if (
                self.x.XGetWindowAttributes(self.display, w, a)
                and a.state == 2
                and not a.override
                and a.width >= width * 0.9
                and a.height >= height * 0.9
            ):
                found.add(w)
        return found

    def names(self, window):
        """the names of a window and of those right inside it (a program's window is inside the frame of the window
        manager)"""
        names = []
        for each in [window] + self._tree(window):
            text = ctypes.c_char_p()
            if self.x.XFetchName(self.display, each, text) and text.value:
                names.append(text.value.decode("utf-8", "replace"))
                self.x.XFree(text)
        return names
