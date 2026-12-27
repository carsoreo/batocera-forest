"""The pictures of the loading screen: the game's artwork with its logo, dark and lit, and the word under them."""

import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import look, motion, qt, settings  # noqa: E402

# that one is to be read, and has no style
IMAGES, OFFLINE = "/userdata/roms/steam/images/", "Steam is offline"


def tube(x):
    """(width, height) of a picture that powers up, 0 to 1 each, x: 0 dark, 1 on. First a point that becomes a line,
    then the line opens"""
    return motion.ease(x / 0.4), max(0.004, motion.ease((x - 0.4) / 0.6))


class Scene:
    """the pictures, made once: the artwork with the logo, dark and lit"""

    def __init__(self, QtCore, QtGui, w, h, entry, style="neon"):
        self.Core, self.Gui, self.w, self.h = QtCore, QtGui, w, h
        self.unit = h / 1080
        self.name = os.path.splitext(os.path.basename(entry))[0]
        self.art = QtGui.QPixmap(IMAGES + self.name + "-scene.jpg")
        self.logo = QtGui.QPixmap(IMAGES + self.name + "-marquee.png")
        self.dark, self.lit = self._make(False), self._make(True)
        self.style, self.words, self.places, self.offline = (
            style,
            {},
            {},
            QtCore.QRect(int(w * 0.3), int(h * 0.9 - 60 * self.unit), int(w * 0.4), int(90 * self.unit)),
        )

    def _make(self, lit):
        Qt, R, u, w, h, Gui = self.Core.Qt, self.Core.QRectF, self.unit, self.w, self.h, self.Gui
        out = Gui.QPixmap(w, h)
        out.fill(Gui.QColor(look.BG))
        p = Gui.QPainter(out)
        p.setRenderHints(Gui.QPainter.Antialiasing | Gui.QPainter.TextAntialiasing | Gui.QPainter.SmoothPixmapTransform)
        # all of the screen, and the artwork keeps its shape: what is too much goes at the sides, or above and below
        if not self.art.isNull():
            size = self.Core.QSizeF(w, h).scaled(self.Core.QSizeF(self.art.size()), Qt.KeepAspectRatio)
            p.drawPixmap(
                R(0, 0, w, h),
                self.art,
                R(
                    (self.art.width() - size.width()) / 2,
                    (self.art.height() - size.height()) / 2,
                    size.width(),
                    size.height(),
                ),
            )
        p.fillRect(0, 0, w, h, Gui.QColor(8, 10, 9, 70 if lit else 222))
        # so that the logo stands out
        g = Gui.QRadialGradient(w / 2, h * 0.46, h * 0.75)
        g.setColorAt(0, Gui.QColor(8, 10, 9, 165 if lit else 60))
        g.setColorAt(1, Gui.QColor(8, 10, 9, 0))
        p.fillRect(0, 0, w, h, g)
        g = Gui.QLinearGradient(0, h * 0.7, 0, h)
        g.setColorAt(0, Gui.QColor(8, 10, 9, 0))
        g.setColorAt(1, Gui.QColor(8, 10, 9, 220))
        p.fillRect(0, int(h * 0.7), w, h, g)
        p.setOpacity(1 if lit else 0.38)
        if self.logo.isNull():
            p.setFont(qt.font(int(96 * u), bold=True))
            p.setPen(Gui.QColor(look.CREAM))
            name = qt.short(p.fontMetrics(), self.name, int(w * 0.9))
            p.drawText(R(0, h * 0.36, w, 160 * u), int(Qt.AlignCenter), name)
        else:
            size = self.logo.size().scaled(int(1000 * u), int(430 * u), Qt.KeepAspectRatio)
            p.drawPixmap(
                R((w - size.width()) / 2, h * 0.46 - size.height() / 2, size.width(), size.height()),
                self.logo,
                R(self.logo.rect()),
            )
        p.end()
        return out

    def _word(self, word):
        """the word in the style of this start, made when it is first needed"""
        from forest import letters_in, letters_out

        # the game may have been played for hours
        if word not in self.words:
            look.refresh()
        if word not in self.words:
            self.words[word] = (
                letters_out.make(self.style, self.w, self.h)
                if word == "Closing"
                else letters_in.make(self.style, word, self.w, self.h)
            )
        return self.words[word]

    def word(self, p, word, t, light=0.0):
        """t: seconds since it began; light: how far the game has loaded"""
        if word != OFFLINE:
            self._word(word).draw(p, t, light)
            return
        p.setRenderHint(self.Gui.QPainter.TextAntialiasing)
        p.setFont(qt.font(int(look.WORD * self.unit * settings.larger())))
        p.setPen(self.Gui.QColor(look.CREAM))
        p.drawText(self.offline, int(self.Core.Qt.AlignCenter), word)

    def sign(self, word):
        """where the word is, and where the one before it was: Updating takes the place of Starting"""
        self.places[word] = self.offline if word == OFFLINE else self._word(word).area
        area = self.Core.QRect()
        for place in self.places.values():
            area = area.united(place)
        return area

    def loading(self, p, light):
        """dark, and lit up to where the light is"""
        x = int(self.w * light)
        R = self.Core.QRect
        p.drawPixmap(R(x, 0, self.w - x, self.h), self.dark, R(x, 0, self.w - x, self.h))
        p.drawPixmap(R(0, 0, x, self.h), self.lit, R(0, 0, x, self.h))
        if 0 < light < 1:
            wide = self.glow
            g = self.Gui.QLinearGradient(x - wide, 0, x, 0)
            g.setColorAt(0, self.Gui.QColor(*look.rgb(look.RING, 0)))
            g.setColorAt(1, self.Gui.QColor(*look.rgb(look.GLOW, 70)))
            p.fillRect(x - wide, 0, wide, self.h, g)
            p.fillRect(x - 1, 0, 3, self.h, self.Gui.QColor(look.LIGHT))

    @property
    def glow(self):
        return int(170 * self.unit)

    def squeezed(self, p, picture, x, dark=0.0):
        """a picture that powers up (x from 0 to 1) or down, as dark as closing() has left it"""
        if settings.calm():
            p.drawPixmap(0, 0, picture)
            p.fillRect(
                0,
                0,
                self.w,
                self.h,
                self.Gui.QColor(0, 0, 0, int(255 * (1 - (1 - 0.75 * motion.part(dark)) * motion.part(x * 2)))),
            )
            return
        a, b = tube(x)
        R = self.Core.QRectF
        p.fillRect(0, 0, self.w, self.h, self.Gui.QColor(0, 0, 0))
        box = R(self.w * (1 - a) / 2, self.h * (1 - b) / 2, self.w * a, self.h * b)
        if b > 0.02:
            p.drawPixmap(box, picture, R(picture.rect()))
            p.fillRect(box, self.Gui.QColor(8, 10, 9, int(190 * motion.part(dark))))
        # bright only where it is thin: the room is dark
        p.fillRect(box, self.Gui.QColor(*look.rgb(look.FLASH, int(255 * (1 - b) ** 2))))

    def closing(self, p, dark):
        p.drawPixmap(0, 0, self.lit)
        p.fillRect(0, 0, self.w, self.h, self.Gui.QColor(8, 10, 9, int(190 * motion.part(dark))))


def png(target, entry, what, x, style="neon"):
    qt.offscreen()
    from PyQt5 import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication(sys.argv[:1])
    s = Scene(QtCore, QtGui, 1920, 1080, entry, style)
    out = QtGui.QImage(1920, 1080, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(out)
    {
        "loading": s.loading,
        "closing": s.closing,
        "on": lambda p, x: s.squeezed(p, s.dark, x),
        "off": lambda p, x: s.squeezed(p, s.lit, 1 - x, 1),
    }[what](p, x)
    if what in ("loading", "closing"):
        s.word(p, "Starting" if what == "loading" else "Closing", 1.0 + 20 * x if what == "loading" else x * 5, x)
    p.end()
    out.save(target)
    del app
