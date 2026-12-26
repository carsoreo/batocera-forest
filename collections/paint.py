#!/usr/bin/env python3
"""The lists' pictures, logos and theme files in the colour that was chosen (forest/accent.py runs this). Always made from the green ones
in art/ beside this program, never from what was coloured before, so a second choice is as clean as the first. Green is a plain copy.
A picture that the owner has changed by hand is copied to /userdata/system/forest-yours first; what this program wrote is in painted.json."""

import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(HERE))
from forest import accent, look, qt  # noqa: E402

ART = os.path.join(HERE, "art")
PLACES = {"theme": "/userdata/themes/es-theme-retrofix", "ports": "/userdata/roms/ports"}
# how many of the greens are ours, from the first on: the others are a fret and a player
OTHERS = {"theme/Guitar/_inc/mainlogo.svg": 1, "theme/Party Games/_inc/mainlogo.svg": 0}


def text(name, data):
    """a logo or a theme.xml"""
    data = data.decode("utf-8")
    old = accent.ROLES
    return (
        re.sub(old["logo"], look.LOGO, data, count=OTHERS.get(name, 1000), flags=re.I).encode()
        if name.endswith(".svg") and OTHERS.get(name) != 0
        else data.replace(old["area"][1:], look.GREEN[1:]).replace(old["ring"][1:], look.RING[1:]).encode()
    )


class Painter:
    """pictures: a tile (PNG with a palette) by its palette, a background (JPG) through Qt, since the box's Pillow knows
    no JPEG"""

    def __init__(self):
        self.move, self.table, self.app = accent.mover(look.GREEN), None, None

    def tile(self, path, to):
        from PIL import Image

        im = Image.open(path)
        im.load()
        old = im.getpalette()
        new = []
        for i in range(0, len(old), 3):
            new += [round(255 * min(max(v, 0), 1)) for v in self.move(*(v / 255 for v in old[i : i + 3]))]
        im.putpalette(new)
        im.save(to, "PNG", optimize=True)

    def background(self, path, to):
        from PIL import Image, ImageFilter

        if not self.app:
            qt.offscreen()
            from PyQt5 import QtGui

            self.app, self.table = QtGui.QGuiApplication([""]), ImageFilter.Color3DLUT.generate(33, self.move)
        from PyQt5 import QtGui

        im = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB888)
        w, h, line = im.width(), im.height(), im.bytesPerLine()
        bits = im.constBits()
        bits.setsize(line * h)
        data = Image.frombuffer("RGB", (w, h), bytes(bits), "raw", "RGB", line, 1).filter(self.table).tobytes()
        if not QtGui.QImage(data, w, h, 3 * w, QtGui.QImage.Format_RGB888).save(to, "JPG", 90):
            raise OSError("cannot write " + to)


MADE, YOURS = "/userdata/system/collections/painted.json", "/userdata/system/forest-yours"


def sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def pictures(art=ART):
    """[(the green one, where it goes)], but for those that are not installed"""
    out = []
    for kind, place in PLACES.items():
        for folder, _, names in os.walk(os.path.join(art, kind)):
            for file in sorted(names):
                path = os.path.join(folder, file)
                to = place + os.path.relpath(path, art).replace(os.sep, "/")[len(kind) :]
                if os.path.exists(accent.ROOT + to):
                    out.append((path, to))
    return out


def made():
    said = accent.load(MADE)
    return said if isinstance(said, dict) else {}


def keep():
    """what is neither green nor as we wrote it"""
    import shutil

    was = made()
    for green, to in pictures():
        now = sha(accent.ROOT + to)
        if now in (sha(green), was.get(to)):
            continue
        first = copy = accent.ROOT + YOURS + to[len("/userdata") :]
        n = 1
        while sha(copy) not in (None, now):
            n += 1
            copy = "%s.%d" % (first, n)
        os.makedirs(os.path.dirname(copy), exist_ok=True)
        shutil.copyfile(accent.ROOT + to, copy + ".new")
        os.replace(copy + ".new", copy)


def paint(art=ART):
    """gives the number of files; one that is not installed stays away"""
    done, painter = 0, None
    for kind, place in PLACES.items():
        for folder, _, names in os.walk(os.path.join(art, kind)):
            for file in sorted(names):
                path = os.path.join(folder, file)
                name = os.path.relpath(path, art).replace(os.sep, "/")
                to = accent.ROOT + place + name[len(kind) :]
                if not os.path.exists(to):
                    continue
                if look.GREEN != accent.DEFAULT and file.endswith((".png", ".jpg")):
                    painter = painter or Painter()
                    (painter.tile if file.endswith(".png") else painter.background)(path, to + ".new")
                else:
                    with open(path, "rb") as f:
                        data = f.read()
                    with open(to + ".new", "wb") as f:
                        f.write(data if look.GREEN == accent.DEFAULT else text(name, data))
                os.replace(to + ".new", to)
                done += 1
    return done


if __name__ == "__main__":
    keep()
    done = paint()
    accent.write(MADE, {to: sha(accent.ROOT + to) for _, to in pictures()})
    print(done, "files")
