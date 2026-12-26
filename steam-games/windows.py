"""The windows on the screen while a Steam game starts and runs: whose they are, and which is in front."""

import ctypes

STEAMS = {"steam", "steamwebhelper"}
OTHERS, NAMELESS = {"emulationstation", "openbox", ""}, "?"


class Windows:
    """whose windows fill the screen"""

    class Hint(ctypes.Structure):
        _fields_ = [("name", ctypes.c_char_p), ("cls", ctypes.c_char_p)]

    class Message(ctypes.Structure):
        _fields_ = [
            ("type", ctypes.c_int),
            ("serial", ctypes.c_ulong),
            ("sent", ctypes.c_int),
            ("display", ctypes.c_void_p),
            ("window", ctypes.c_ulong),
            ("kind", ctypes.c_ulong),
            ("format", ctypes.c_int),
            ("data", ctypes.c_long * 5),
            ("room", ctypes.c_long * 12),
        ]

    def __init__(self):
        from forest.x11 import Screen

        self.s = Screen()
        x = self.s.x
        ptr, win = ctypes.c_void_p, ctypes.c_ulong
        x.XGetClassHint.argtypes = [ptr, win, ctypes.POINTER(self.Hint)]
        x.XInternAtom.restype = win
        x.XInternAtom.argtypes = [ptr, ctypes.c_char_p, ctypes.c_int]
        x.XSendEvent.argtypes = [ptr, win, ctypes.c_int, ctypes.c_long, ctypes.POINTER(self.Message)]
        x.XLowerWindow.argtypes = [ptr, win]
        x.XSync.argtypes = [ptr, ctypes.c_int]
        x.XGrabKeyboard.argtypes = [ptr, win] + [ctypes.c_int] * 3 + [ctypes.c_ulong]
        x.XUngrabKeyboard.argtypes = [ptr, ctypes.c_ulong]
        self.held = False
        x.XGetWindowProperty.argtypes = [ptr, win, win, ctypes.c_long, ctypes.c_long, ctypes.c_int, win] + [
            ctypes.c_void_p
        ] * 5

    def look(self):
        """[(window, its size and place)] of all that is shown, the topmost first. One question to the screen for each
        window: for all() and small()"""
        found = []
        # the keys that came to us: nobody wants them
        if self.held:
            self.s.x.XSync(self.s.display, 1)
        for f in reversed(self.s._tree(self.s.root)):
            a = self.s.Attributes()
            if self.s.x.XGetWindowAttributes(self.s.display, f, a) and a.state == 2:
                found.append((f, a))
        return found

    def cls(self, window):
        h = self.Hint()
        return (
            (h.cls or b"").decode("utf-8", "replace").lower()
            if self.s.x.XGetClassHint(self.s.display, window, h)
            else ""
        )

    def all(self, seen, w, h):
        """[(the program's window, its class)] of those that fill the screen, the topmost first; NAMELESS for one that
        says none, as some old games do"""
        found = []
        for frame in (f for f, a in seen if not a.override and a.width >= w * 0.9 and a.height >= h * 0.9):
            for each in [frame] + self.s._tree(frame):
                if c := self.cls(each):
                    found.append((each, c))
                    break
            else:
                found.append((frame, NAMELESS))
        return found

    def ask(self, window, what, *data):
        """the window manager, as a task bar would"""
        x, d = self.s.x, self.s.display
        m = self.Message(type=33, window=window, kind=x.XInternAtom(d, what, 0), format=32)
        for i, n in enumerate(data):
            m.data[i] = n
        x.XSendEvent(d, self.s.root, 0, 1 << 19 | 1 << 20, m)
        x.XSync(d, 0)

    def front(self, window):
        """to the front, with the keys and the pad"""
        self.ask(window, b"_NET_ACTIVE_WINDOW", 2)

    def hold(self, on):
        """The keyboard is ours while the page is there: the page has no focus, so the keys that quit would go to the
        menu below, which does not answer while a game is on, and the window manager would offer to end it. Controllers,
        and who reads the keyboard at the kernel, are not touched. The screen lets go when we end. It says no for a
        moment when somebody else holds it: then once more"""
        x, d = self.s.x, self.s.display
        if on and not self.held:
            self.held = x.XGrabKeyboard(d, self.s.root, 0, 1, 1, 0) == 0
        elif self.held and not on:
            x.XUngrabKeyboard(d, 0)
            self.held = False
            x.XSync(d, 1)

    def values(self, window, name):
        """the windows in a property of a window"""
        x, d = self.s.x, self.s.display
        kind, size, n, more, data = (
            ctypes.c_ulong(),
            ctypes.c_int(),
            ctypes.c_ulong(),
            ctypes.c_ulong(),
            ctypes.POINTER(ctypes.c_ulong)(),
        )
        if (
            x.XGetWindowProperty(
                d,
                window,
                x.XInternAtom(d, name, 0),
                0,
                1024,
                0,
                0,
                *(ctypes.byref(v) for v in (kind, size, n, more, data)),
            )
            or not data
        ):
            return []
        found = [data[i] for i in range(n.value)] if size.value == 32 else []
        x.XFree(data)
        return found

    def cancel(self):
        """Openbox asks whether a window that does not answer is to be ended: no. Its question is the only window among
        the programs' that is its own (the first bits of the number say whose a window is), and closing that is the same
        as Cancel"""
        own = [w >> 20 for w in self.values(self.s.root, b"_NET_SUPPORTING_WM_CHECK")]
        boxes = [w for w in self.values(self.s.root, b"_NET_CLIENT_LIST") if w >> 20 in own]
        for w in boxes:
            self.ask(w, b"_NET_CLOSE_WINDOW", 0, 2)
        return bool(boxes)

    def lower(self):
        """Steam's little notices put themselves over everything: under it with them, or they flicker through"""
        a, x, d = self.s.Attributes(), self.s.x, self.s.display
        found = False
        for f in reversed(self.s._tree(self.s.root)):  # the topmost first
            if not x.XGetWindowAttributes(d, f, a) or a.state != 2 or a.width < 2:
                continue
            # the page
            if a.override and a.width >= 1000:
                break
            if a.override and self.cls(f) in STEAMS:
                x.XLowerWindow(d, f)
                found = True
        x.XSync(d, 0)
        return found

    def away(self, w, h):
        """the pointer into the corner: some games draw one of their own where it is"""
        x, d = self.s.x, self.s.display
        x.XWarpPointer.argtypes = [ctypes.c_void_p] + [ctypes.c_ulong] * 2 + [ctypes.c_int] * 6
        x.XWarpPointer(d, 0, self.s.root, 0, 0, 0, 0, w - 1, h - 1)
        x.XSync(d, 0)

    def small(self, seen, w, h, but=()):
        """(middle, class, window) of the topmost window of a program's that does not fill the screen: a question of
        Steam's, or the little window that some games show before they start. but: classes that do not count. None when
        there is none"""
        for f, a in seen:
            if a.override or not 100 < a.width < w * 0.9 or a.height <= 100:
                continue
            window, c = next(
                (
                    (k, c)
                    for g in [f] + self.s._tree(f)
                    for k in ([g] if g == f else [g] + self.s._tree(g))
                    if (c := self.cls(k))
                ),
                (f, ""),
            )
            if c not in but:
                return (a.x + a.width // 2, a.y + a.height // 2), c, window
        return None

    def another_cover(self, w, h, mine):
        """is a page of the menu's own over everything, such as the closing one?"""
        a = self.s.Attributes()
        return any(
            f != mine
            and self.s.x.XGetWindowAttributes(self.s.display, f, a)
            and a.state == 2
            and a.override
            and a.width >= w * 0.9
            and a.height >= h * 0.9
            for f in self.s._tree(self.s.root)
        )
