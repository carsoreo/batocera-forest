#!/usr/bin/env python3
"""Draws every page as it is on a screen of a certain size, to look at. Needs PyQt5, but no screen and no box.

  screens.py <folder> [1280x720 ...]        without sizes: all of SIZES
  screens.py --same <folder> <folder>       are the pictures of two folders the same to the pixel?

test_screens.py looks at the same pages and says what is cut off."""

import importlib
import os
import sys

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP] + [
    os.path.join(TOP, f)
    for f in (
        "controls-card",
        "quick-panel",
        "sleep-timer",
        "song-card",
        "achievement-card",
        "game-close",
        "game-saver",
        "steam-games",
        "year-in-games",
    )
]
from forest import qt, settings  # noqa: E402

SIZES = ((1920, 1080), (1280, 720), (1280, 800), (1920, 1200), (2560, 1080), (3840, 2160), (1024, 768))
LONG = "The Legend of the Very Long Name: A Subtitle That Goes On for More Than One Line of Text"
ABOUT = (
    "A game in which there is much to find and even more to say about it, so that its description is longer than the page. "
    * 8
)


def start():
    """an application without a screen; keep what it gives"""
    qt.offscreen()
    from PyQt5 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication(["screens"])


def game(w, h):
    """something that looks like a game: the sky, the ground, and a ring in each corner that shows whether it is
    stretched or cut"""
    from PyQt5 import QtCore, QtGui

    im = QtGui.QPixmap(w, h)
    im.fill(QtGui.QColor("#5C94FC"))
    p = QtGui.QPainter(im)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.fillRect(0, int(h * 0.7), w, h, QtGui.QColor("#3F7A3A"))
    r = min(w, h) // 10
    p.setPen(QtGui.QPen(QtGui.QColor("#FFD84A"), max(2, r // 6)))
    p.setBrush(QtCore.Qt.NoBrush)
    for x in (2 * r, w - 2 * r, w // 2):
        for y in (2 * r, h - 2 * r):
            p.drawEllipse(QtCore.QPoint(x, y), r, r)
    p.end()
    return im


def sign(folder):
    """a logo, as a file"""
    from PyQt5 import QtCore, QtGui

    im = QtGui.QImage(900, 300, QtGui.QImage.Format_ARGB32)
    im.fill(0)
    p = QtGui.QPainter(im)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setPen(QtGui.QPen(QtGui.QColor("#FFD84A"), 16))
    p.setBrush(QtGui.QColor("#C8402A"))
    p.drawRoundedRect(30, 30, 840, 240, 60, 60)
    p.setFont(qt.font(150, bold=True))
    p.setPen(QtGui.QColor("#FFFFFF"))
    p.drawText(QtCore.QRect(0, 0, 900, 300), int(QtCore.Qt.AlignCenter), "LOGO")
    p.end()
    path = os.path.join(folder, "logo.png")
    im.save(path)
    return path


def corner(card, shape, w, h, x, y):
    """a card where it stands on the screen, over a game"""
    from PyQt5 import QtGui

    im = game(w, h).toImage()
    p = QtGui.QPainter(im)
    p.setClipRegion(QtGui.QRegion(shape).translated(x, y))
    p.drawPixmap(x, y, card)
    p.end()
    return im


def screensaver(saver, w, h, shape, name, picture, text):
    """the screensaver's page, put together as Saver.tick() does it, and the video as graph() does"""
    from PyQt5 import QtCore, QtGui
    from forest import logo, pads

    q, on = (QtCore, QtGui), saver.page(w, h)
    u = on.u
    box = saver.card(*shape, on=on)
    room, k = saver.column(box[0])
    room /= k
    im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    im.fill(QtGui.QColor("#1C211E"))
    p = QtGui.QPainter(im)
    put = lambda what, x, y: p.drawImage(int(x * u), int(y * u), what)
    put(*saver.shadow_image(*q, box, u))
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.SmoothPixmapTransform)
    frame = QtCore.QRectF(*(v * u for v in box))
    path = QtGui.QPainterPath()
    path.addRoundedRect(frame, saver.ROUND * u, saver.ROUND * u)
    p.save()
    p.setClipPath(path)
    p.drawPixmap(frame, game(*shape), QtCore.QRectF(0, 0, *shape))
    p.restore()
    sign_ = logo.load(picture, min(room, 500) * u * k, 150 * u * k)
    title, below = saver.title_image(
        *q, name, "GameCube  \u00b7  2003", ("51 min", "last on Dec 21", (12, 126)), room, sign_, u * k, 1
    )
    at = saver.where(on, k=k, below=below * k)
    put(title, *at[saver.TITLE])
    put(
        saver.about_view(*q, saver.about_images(*q, text, room, u * k), 0, saver.seen_of_it(on, below * k), u, 1),
        *at[saver.ABOUT],
    )
    put(saver.clock_image(*q, ("12:44 PM", "Wednesday, September 30", "104\u00b0F"), u, 1), *at[saver.CLOCK])
    put(
        saver.line_image(
            *q,
            ("Tonight", "Movie night", "A line of your own, and it may be longer than there is room for it. " * 3),
            u,
            1,
            on,
        ),
        *at[saver.OWN_LINE],
    )
    put(
        saver.top_image(*q, [pads.Pad("a", "8BitDo", 80), pads.Pad("b", "Guitar", 12), pads.Pad("c", "x")], u, 1, on),
        *at[saver.ROW],
    )
    p.end()
    return im


def years(folder):
    """three made-up years for the year in games: a small one, one with everything, and one in which every name is
    long"""
    import time
    import facts
    import genres

    os.makedirs(folder + "/art", exist_ok=True)
    matches = facts.extras()["slippi"].Matches
    kinds = [f.key for f in genres.ALL]
    day = lambda *d: time.localtime(time.mktime((2031, *d, 0, 0, 0, 0, -1)))
    art = []
    for i, size in enumerate(((489, 680), (640, 480), (480, 670), (1440, 750), (300, 300))):
        path = "%s/art/%d.png" % (folder, i)
        os.path.exists(path) or game(*size).save(path)
        art.append(path)
    logo = sign(folder + "/art")
    names = (
        "Tobu Tobu Girl",
        "\u00b5City",
        "Blue Hill",
        "Night Train",
        "Stone & Leaf",
        "Paper Boats",
        "Harbour 9",
        "Little Robots: The Second Summer",
    )

    def make(names, hours, **more):
        games = tuple(
            facts.Game(
                "snes/g%d" % i,
                n,
                int(hours * 3600 / (i + 1) ** 1.3),
                3 + i,
                i % 4 == 1,
                art[i % 5] if i % 6 != 5 else "",
                logo if i % 3 == 0 else "",
                1990 + i % 30,
                kinds[i % len(kinds)],
            )
            for i, n in enumerate(names)
        )
        months = more.pop("months", (0,) * 12)
        seconds = sum(g.seconds for g in games)
        y = facts.Year(
            2031,
            games=games,
            plays=(facts.Play("snes/g0", 9000, day(3, 8, 20), day(3, 8, 23), 2),),
            seconds=seconds,
            families=tuple((k, seconds >> i + 1, max(1, len(games) >> i + 1)) for i, k in enumerate(kinds[:5])),
            months=tuple(seconds * m // max(1, sum(months)) for m in months) if any(months) else (),
            **more,
        )
        if len(games) > 9:  # there is enough for all pages
            y = y._replace(
                series=facts.Series(names[0], games[:7], seconds // 2),
                only=frozenset(g.key for g in games[:-9]),
                new=frozenset(g.key for g in games[:-9]),
                old=frozenset(g.key for g in games[-9:]),
                streak=(day(9, 28, 12), day(12, 31, 12), 95),
                comeback=("snes/g1", 1234, day(9, 30, 4)),
                company=facts.Company(1234, 2345, 90000, "snes/g0"),
                away=(seconds // 3, 77, 0),
                longest=facts.Play("snes/g0", 86000, day(3, 8, 0), day(3, 8, 23), 1),
            )
        return y._replace(kind=facts.kind_of(y))

    few = make(
        names[:5],
        2.2,
        consoles=(("Game Boy Color", 9000, 5),),
        tried=1,
        day=(day(3, 8, 20), [names[0], names[1]], 5400),
        days=((67, 5400), (120, 0)),
    )
    much = dict(
        consoles=(("Super Nintendo", 900000, 80), ("Game Boy Advance", 50000, 30), ("PlayStation Portable", 40000, 9)),
        tried=14,
        more=40000,
        days=tuple((d, d * 40 % 9000) for d in range(3, 360, 3)),
        pads=4,
        months=(3, 0, 5, 9, 1, 2, 7, 0, 60, 4, 8, 3),
        night=(day(9, 30, 4), names[2]),
        extras={
            "clone_hero": (1204, 88),
            "slippi": matches(1312, 640, "Falco", "Luigi"),
            "retroachievements": tuple(
                ("Achievement %d" % i, names[i % 8], i % 25 + 1, "2031-03-03") for i in range(1234)
            ),
        },
    )
    full = make(
        [names[i % 8] + " %d" % (i // 8) * (i > 7) for i in range(400)],
        210,
        day=(day(9, 30, 20), [names[i] for i in range(6)], 40000),
        **much,
    )
    wide = {
        **much,
        "consoles": tuple(("Nintendo Entertainment System With A Long Name %d" % i, 90000, 80) for i in range(3)),
        "night": (day(12, 28, 23), LONG),
        "extras": {
            "clone_hero": (12345, 12345),
            "slippi": matches(12345, 11111, "Captain Falcon", "Game & Watch", True),
            "retroachievements": tuple((LONG, LONG, 100, "2031-03-03") for _ in range(4)),
        },
    }
    return (
        few,
        full,
        make([LONG, LONG.replace(" ", ""), *names] * 230, 9000, day=(day(9, 30, 20), [LONG], 80000), **wide),
    )


def every(s):
    """a show with all pages that there is enough for, not only with the best of them"""
    import choice, facts, favourite, upclose

    y = s.year
    near = choice.closeups(y)
    # what the files in extras/ have for a game of their own, on the page of the first one
    for name in y.extras if y.games else ():
        if hasattr(facts.extras()[name], "game"):
            rows = [favourite.Row("own", 1.0, *r) for r in facts.ask(name, "rows", y)]
            near.append(upclose.of(y.games[0], rows, facts.ask(name, "picture", y)))
    groups = {choice.CLOSE: near, choice.NEXT: (), choice.EXTRA: choice.of_extras(y)}
    some = [p for one in choice.ORDER for p in (groups[one] if isinstance(one, str) else (one,)) if p.fits(y)]
    s.pages = [p(s.year, s.u, s.area) for p in some]
    s.run = type(s.run)([p.long for p in s.pages])
    return s


def pages(w, h, folder):
    """(name, picture) of each page on a screen of w x h. folder: where a logo and an artwork may be put for it"""
    from PyQt5 import QtCore, QtGui

    logo = sign(folder)
    # the controls
    card = importlib.import_module("card")
    players = importlib.import_module("players")
    card.import_qt()
    who = [players.Player(n, "8BitDo Ultimate 2C", b) for n, b in ((1, 80), (2, 12), (3, None), (4, None))]
    for name, entry, them in (
        ("controls", card.load("n64"), who),
        ("controls-question", "question", ()),
        ("controls-guitar", {"guitar game": "Guitar Hero II"}, who[:1]),
    ):
        yield name, card.render(entry, w, h, them, its=card.KINDS["8bitdo"])
    for kind, its in card.KINDS.items():
        if kind != "8bitdo":
            yield (
                "controls-" + kind.replace(" ", "-"),
                card.render(
                    card.load("n64" if kind == "n64" else "gamecube" if kind == "gamecube" else "ps2"),
                    w,
                    h,
                    who[:1],
                    its=its,
                ),
            )
    # the panel over a game, the controls beside nothing, the notice
    draw, panel, timer = (importlib.import_module(n) for n in ("draw", "panel", "timer"))
    unit = h / 1080
    states = {n: (p, f) for n, p, f in panel.states()}
    for name in ("game", "controllers", "game-controller-off", "game-all-off", "game-late", "join"):
        if name not in states:
            name = next(iter(states))
        im = game(w, h).toImage()
        p = QtGui.QPainter(im)
        k = unit * draw.larger(states[name][0])
        p.translate(w - draw.WIDE * k, 0)
        p.scale(k, k)
        draw.panel(p, *states[name], height=h / k)
        p.end()
        yield "panel-" + name, im
    k = unit * settings.larger()
    im = game(w, h).toImage()
    p = QtGui.QPainter(im)
    p.translate(w - (draw.NOTICE[0] + panel.EDGE) * k, h - (draw.NOTICE[1] + panel.EDGE) * k)
    p.scale(k, k)
    draw.notice(p, "Controller 2 can join", "Select + R1, then Restart", "pads")
    p.end()
    yield "notice-late", im
    im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    p = QtGui.QPainter(im)
    p.scale(unit, unit)
    draw.kodi(p, w / unit, h / unit)
    p.end()
    yield "panel-kodi", im
    # the cards in the corner
    unit *= settings.larger()
    song, won = importlib.import_module("songcard"), importlib.import_module("achievements")
    m = int(round(song.MARGIN * unit))
    for name, words in (
        ("song", ("Dire, Dire Docks", "Super Mario 64", "Koji Kondo")),
        ("song-long", (LONG, LONG, LONG)),
    ):
        a, b = song.draw(QtCore, QtGui, words, unit)
        yield name, corner(a, b, w, h, w - m - a.width(), h - m - a.height())
    a, b = won.draw(QtCore, QtGui, LONG, *won.words((0, 12, 35, []), 1), unit)
    yield (
        "achievements",
        corner(
            a,
            b,
            w,
            h,
            w - int(round(won.MARGIN * unit)) - a.width(),
            h - int(round((won.MARGIN + won.OVER) * unit)) - a.height(),
        ),
    )
    # the way out
    unit = h / 1080
    close = importlib.import_module("close")
    for name, words, picture, dark in (("close-logo", "x", logo, 0), ("close-name", LONG, None, 0.6)):
        im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
        p = QtGui.QPainter(im)
        page = close.Scene(QtCore, QtGui, w, h, game(w, h), words, picture)
        page.write("neon")
        page.under = "5 h 59 min", "12:44 PM"
        page.paint(p, 1, dark, 0.3)
        p.end()
        yield name, im
    from forest import letters, letters_in

    page = close.Scene(QtCore, QtGui, w, h, game(w, h), "x", logo)
    for style in letters.STYLES:
        im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
        p = QtGui.QPainter(im)
        page.write(style)
        page.paint(p, 1, 0.6, 1.6)
        p.end()
        yield "close-" + style, im
    # the screensaver
    saver = importlib.import_module("saver")
    for name, shape, words, picture in (
        ("saver-wide", (854, 480), LONG, None),
        ("saver-old-tv", (640, 480), "x", logo),
        ("saver-tall", (256, 384), "x", logo),
    ):
        yield name, screensaver(saver, w, h, shape, words, picture, ABOUT)
    im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    im.fill(0xFF000000)
    p = QtGui.QPainter(im)
    on = saver.page(w, h)
    x, y = saver.where(on, saver.resting_place(3, on))[saver.CLOCK]
    clock = saver.clock_image(QtCore, QtGui, ("12:44 AM", "Wednesday, September 30", "104\u00b0F"), on.u, saver.DIM)
    p.drawImage(int(x * on.u), int(y * on.u), clock)
    p.end()
    yield "saver-rests", im
    im.fill(QtGui.QColor(saver.PAGE))
    p = QtGui.QPainter(im)
    from forest import logo as logos

    p.drawImage(
        0,
        int(saver.STARTS * h),
        saver.start_image(QtCore, QtGui, logos.load(logo, 1000 * unit, 430 * unit), "x", (w, h), 1),
    )
    word = letters_in.make("hop", "Starting", w, h)
    p.drawImage(word.area.topLeft(), saver.word_image(QtGui, word, 2.6))
    p.end()
    yield "saver-start", im
    # the year in games: each page near its end
    show = importlib.import_module("year")
    for which, found in zip(("few", "much", "long"), years(folder)):
        s = every(show.Show(found, w, h))
        for i, page in enumerate(s.pages):
            yield (
                "year-%s-%02d-%s" % (which, i + 1, type(page).__name__.lower()),
                s.picture(i, page.long - 0.8).toImage(),
            )
    # in front of Steam
    steam = importlib.import_module("scene")
    steam.IMAGES = folder + "/"
    game(1920, 620).save(folder + "/Game-scene.jpg")
    os.replace(logo, folder + "/Game-marquee.png")
    scene = steam.Scene(QtCore, QtGui, w, h, "/x/Game.steam")
    for style in letters.STYLES:
        scene.style = style
        scene.words = {}
        for name, paint in (
            ("start", lambda p: (scene.loading(p, 0.6), scene.word(p, "Starting", 2.6, 0.6))),
            ("closing", lambda p: (scene.closing(p, 0.6), scene.word(p, "Closing", 1.6))),
        ):
            im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
            p = QtGui.QPainter(im)
            paint(p)
            p.end()
            yield "steam-%s-%s" % (name, style), im
    for name, paint in (
        ("steam-updating", lambda p: (scene.loading(p, 0.6), scene.word(p, "Updating", 9, 0.6))),
        ("steam-offline", lambda p: (scene.loading(p, 0.3), scene.word(p, "Steam is offline", 9))),
    ):
        im = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
        p = QtGui.QPainter(im)
        paint(p)
        p.end()
        yield name, im


def same(one, two):
    from PyQt5 import QtGui

    bad = 0
    for name in sorted(set(os.listdir(one)) | set(os.listdir(two))):
        a, b = QtGui.QImage(os.path.join(one, name)), QtGui.QImage(os.path.join(two, name))
        if (
            a.isNull()
            or b.isNull()
            or a.convertToFormat(QtGui.QImage.Format_RGB32) != b.convertToFormat(QtGui.QImage.Format_RGB32)
        ):
            print("different:", name)
            bad = 1
    print("the same" if not bad else "not the same")
    return bad


def main(argv):
    app = start()  # noqa: F841 (must stay alive)
    if argv[:1] == ["--same"]:
        return same(*argv[1:3])
    if not argv:
        sys.exit(__doc__)
    import tempfile

    for size in [tuple(map(int, s.split("x"))) for s in argv[1:]] or SIZES:
        to = os.path.join(argv[0], "%dx%d" % size)
        os.makedirs(to, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            for name, im in pages(*size, folder):
                im.save(os.path.join(to, name + ".png"))
        print(to)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
