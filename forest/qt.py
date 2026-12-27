"""Qt windows that lie over the games menu or a game and never take the focus: a window that takes it stops the menu's
music, and the pad goes to the wrong program. Call screen() or offscreen() first, then import PyQt5."""

import os
import re

from . import look, x11

_families = {}


def screen():
    """draw on the TV"""
    os.environ.setdefault("DISPLAY", ":0")
    x11.key()
    os.environ.update(QT_QPA_PLATFORM="xcb", QT_XCB_GL_INTEGRATION="none", QT_AUTO_SCREEN_SCALE_FACTOR="0")
    os.environ.pop("QT_SCALE_FACTOR", None)


def offscreen():
    """draw to a picture; no screen needed"""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"


def font(px, bold=False, hinting=True):
    """ForestInter, px high. hinting=False for text that is drawn scaled. Needs a running application."""
    from PyQt5 import QtGui

    kind = "Bold" if bold else "Regular"
    if kind not in _families:
        names = QtGui.QFontDatabase.applicationFontFamilies(
            QtGui.QFontDatabase.addApplicationFont(look.font_file(kind))
        )
        _families[kind] = names[0] if names else "sans-serif"
    f = QtGui.QFont(_families[kind])
    f.setPixelSize(px)
    f.setBold(bold)
    if not hinting:
        f.setHintingPreference(QtGui.QFont.PreferNoHinting)
    return f


def short(metrics, words, room):
    """words, cut where the room ends. The dots stand at the last letter, not after a gap or a comma"""
    from PyQt5.QtCore import Qt

    said = metrics.elidedText(words, Qt.ElideRight, room)
    return said if said == words else re.sub(r"[\s,:;.\u00b7-]*\u2026$", "\u2026", said)


# scripts that put no spaces between words: Thai and Lao, Japanese and Chinese
NO_SPACES = re.compile("[\u0e00-\u0eff\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]")


def wrap(text, fits):
    """its lines, broken between words. fits(line): is there room for it? A single word that is too long stays whole, and is cut where it is
    drawn; but what is written without spaces goes on in the next line, at any letter"""
    lines = [""]
    for word in text.split():
        longer = (lines[-1] + " " + word).strip()
        if fits(longer):
            lines[-1] = longer
            continue
        if lines[-1]:
            lines.append("")
        while len(word) > 1 and not fits(word) and NO_SPACES.search(word):
            some, more = 1, len(word)
            while more - some > 1:
                half = (some + more) // 2
                some, more = (half, more) if fits(word[:half]) else (some, half)
            lines[-1:] = [word[:some], ""]
            word = word[some:]
        lines[-1] = word
    return lines


def window(click_through=False):
    """a QWidget class to build on: above all others, no frame, no focus, opaque (paint all of it; the box has no
    compositor). click_through: the mouse goes to what is below"""
    from PyQt5 import QtWidgets
    from PyQt5.QtCore import Qt

    flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.BypassWindowManagerHint | Qt.WindowDoesNotAcceptFocus
    if click_through:
        flags |= Qt.WindowTransparentForInput

    class Window(QtWidgets.QWidget):
        def __init__(self):
            super().__init__(None, flags)
            for a in (Qt.WA_OpaquePaintEvent, Qt.WA_ShowWithoutActivating, Qt.WA_NoSystemBackground):
                self.setAttribute(a)
            self.setFocusPolicy(Qt.NoFocus)

    return Window
