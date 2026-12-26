"""A game's logo (the "marquee" of the menu's lists) for a dark page. Qt has to be loaded first: qt.screen() or qt.offscreen()."""

# px wide: so large it is looked at. Reading every point of a large one would take seconds
SMALL = 200
MOST = 40e6  # points: a small file can hold a picture that takes gigabytes of memory, and seconds
# brighter than this (0 to 1, as light adds up) can be read on the darkest pages and on the screensaver's
STANDS_OUT = 0.085


def _bright(r, g, b):
    return sum(
        k * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
        for k, v in ((0.2126, r / 255), (0.7152, g / 255), (0.0722, b / 255))
    )


def judge(rows):
    """what is seen of a logo: ((left, top, right, bottom) as parts of its size, can it be read on a dark page). None
    when it is empty or a full rectangle, which is a picture and no logo. rows: lists of (r, g, b, alpha), 0 to 255"""
    high, wide = len(rows), len(rows[0])
    there = [[p[3] > 127 for p in row] for row in rows]
    seen = [(x, y) for y in range(high) for x in range(wide) if rows[y][x][3] > 24]
    solid = sum(map(sum, there))
    if solid < 20 or solid > 0.97 * wide * high:
        return None
    out = lambda x, y: not (0 <= x < wide and 0 <= y < high) or not there[y][x]
    clear = edge = edge_clear = 0
    for y in range(high):
        for x in range(wide):
            if not there[y][x]:
                continue
            stands = _bright(*rows[y][x][:3]) > STANDS_OUT
            clear += stands
            if out(x - 1, y) or out(x + 1, y) or out(x, y - 1) or out(x, y + 1):
                edge += 1
                edge_clear += stands
    xs, ys = [x for x, _ in seen], [y for _, y in seen]
    # dark letters with a light edge can be read, a dark blot with one bright spot cannot. Nor can a dark name beside a
    # bright sign
    across = [
        any(there[y][x] and _bright(*rows[y][x][:3]) > STANDS_OUT for y in range(high))
        for x in range(wide)
        if any(there[y][x] for y in range(high))
    ]
    return (min(xs) / wide, min(ys) / high, (max(xs) + 1) / wide, (max(ys) + 1) / high), sum(across) >= 0.6 * len(
        across
    ) and (clear >= 0.33 * solid or clear >= 0.12 * solid and edge_clear >= 0.3 * edge)


def fit(size, wide, high, area=0.62):
    """the size of a logo in a room of wide x high. A square one as high as the room would look much larger than a long
    one: no logo gets more than `area` of the room"""
    by = min(wide / size[0], high / size[1])
    by = min(by, (area * wide * high / (size[0] * size[1])) ** 0.5)
    return max(1, round(size[0] * by)), max(1, round(size[1] * by))


def load(source, wide, high):
    """the logo as a picture that fits wide x high, without the empty room around it; None when there is none, or none
    that can be read on a dark page. source: a path, or what a file holds"""
    from PyQt5 import QtCore, QtGui

    if not source:
        return None
    if isinstance(source, bytes):
        held = QtCore.QBuffer()
        held.setData(source)
        held.open(QtCore.QIODevice.ReadOnly)
        reader = QtGui.QImageReader(held)
    else:
        reader = QtGui.QImageReader(source)
    size = reader.size()
    # drawn as large as it is wanted
    if size.isValid() and bytes(reader.format()).startswith(b"svg"):
        reader.setScaledSize(size.scaled(int(wide * 2), int(high * 2), QtCore.Qt.KeepAspectRatio))
    elif size.isValid() and size.width() * size.height() > MOST:
        return None
    whole = reader.read()
    if whole.isNull():
        return None
    small = (
        whole.convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied)
        .scaled(SMALL, SMALL, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        .convertToFormat(QtGui.QImage.Format_RGBA8888)
    )
    bits = small.constBits()
    bits.setsize(small.sizeInBytes())
    data, line = bytes(bits), small.bytesPerLine()
    found = judge(
        [
            [tuple(data[y * line + x * 4 : y * line + x * 4 + 4]) for x in range(small.width())]
            for y in range(small.height())
        ]
    )
    if not found or not found[1]:
        return None
    w, h = whole.width(), whole.height()
    l, t, r, b = found[0]
    box = QtCore.QRect(int(l * w), int(t * h), 0, 0)
    box.setRight(min(w, int(r * w + 1)) - 1)
    box.setBottom(min(h, int(b * h + 1)) - 1)
    whole = whole.copy(box).convertToFormat(QtGui.QImage.Format_ARGB32_Premultiplied)
    return whole.scaled(
        QtCore.QSize(*fit((whole.width(), whole.height()), wide, high)),
        QtCore.Qt.IgnoreAspectRatio,
        QtCore.Qt.SmoothTransformation,
    )
