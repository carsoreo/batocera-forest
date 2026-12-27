#!/usr/bin/env python3
"""Draws the pictures of the four lists and of their entries into theme/ and ports/ here. Only needed to change them; run on a PC with Pillow
and fontTools:  art.py <RedHatDisplay-Bold.ttf of the untouched theme>

The logos' letters are the theme's own, saved as outlines. The rest is drawn
from plain shapes: nothing of a game, a maker or a console is in it."""

import math
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from forest import accent, look

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, K = 1480, 1080, 2  # the theme's size of a background; drawn at twice that
LIST = 620  # as high is the picture over a list's tiles
# always green: paint.py gives them the colour that was chosen
BACK, CARD, LINE, GREEN, RING, CREAM = (
    look.rgb(c) for c in (look.BG, look.PANEL, look.LINE, accent.ROLES["area"], accent.ROLES["ring"], look.CREAM)
)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def ground(w, h, x, y, glow=0.55):
    """the dark page with a soft green light behind (x, y)"""
    small = Image.new("RGB", (w // 8, h // 8))
    px = small.load()
    far = math.hypot(w, h) * 0.62 / 8
    for j in range(small.height):
        for i in range(small.width):
            t = max(0, 1 - math.hypot(i - x / 8, j - y / 8) / far)
            px[i, j] = mix(BACK, mix(BACK, GREEN, 0.75), t * t * (3 - 2 * t) * glow)
    im = small.resize((w, h), Image.BICUBIC)
    grain = Image.effect_noise((w, h), 5).convert("L")  # without it the light shows steps
    return Image.blend(im, Image.merge("RGB", (grain,) * 3), 0.012)


def turned(im, part, x, y, angle):
    """paste part with its middle on (x, y), turned, over a soft shadow"""
    part = part.rotate(angle, Image.BICUBIC, expand=True)
    shade = Image.new("RGBA", part.size, (0, 0, 0, 0))
    shade.putalpha(part.getchannel("A").point(lambda a: a * 120 // 255))
    room = 60 * K
    wide = Image.new("RGBA", (part.width + 2 * room, part.height + 2 * room), (0, 0, 0, 0))
    wide.paste(shade, (room, room))
    wide = wide.filter(ImageFilter.GaussianBlur(16 * K))
    im.paste(wide, (round(x - wide.width / 2), round(y - wide.height / 2 + 14 * K)), wide)
    im.paste(part, (round(x - part.width / 2), round(y - part.height / 2)), part)


def pad(size, body, edge, ink):
    """a game pad of no make: two grips, a cross, four buttons, two sticks"""
    s = size / 400
    im = Image.new("RGBA", (round(400 * s), round(300 * s)), (0, 0, 0, 0))

    def shape(grow):
        m = Image.new("L", im.size, 0)
        d = ImageDraw.Draw(m)
        g = grow
        d.rounded_rectangle([v * s for v in (62 - g, 42 - g, 338 + g, 172 + g)], radius=(62 + g) * s, fill=255)
        for side in (1, -1):
            points = [(70, 90), (140, 150), (112, 205), (80, 252), (46, 262), (22, 236), (28, 170)]
            points = [((x if side == 1 else 400 - x) * s, y * s) for x, y in points]
            d.polygon(points, fill=255)
            d.line(points + points[:2], fill=255, width=round((26 + 2 * g) * s), joint="curve")
            for x, y in points:
                r = (13 + g) * s
                d.ellipse((x - r, y - r, x + r, y + r), fill=255)
        # corners round
        return m.filter(ImageFilter.GaussianBlur(9 * s)).point(lambda v: max(0, min(255, (v - 118) * 12)))

    im.paste(edge + (255,), (0, 0), shape(5))
    im.paste(body + (255,), (0, 0), shape(0))
    d = ImageDraw.Draw(im)

    def dot(x, y, r, fill):
        d.ellipse([v * s for v in (x - r, y - r, x + r, y + r)], fill=fill)

    d.rounded_rectangle([v * s for v in (92, 88, 146, 106)], radius=5 * s, fill=ink)
    d.rounded_rectangle([v * s for v in (110, 70, 128, 124)], radius=5 * s, fill=ink)
    for x, y in ((281, 74), (281, 120), (258, 97), (304, 97)):
        dot(x, y, 11, ink)
    for x in (158, 242):
        dot(x, 150, 24, edge)
        dot(x, 150, 17, body)
        dot(x, 150, 12, mix(body, ink, 0.35))
    for x in (182, 218):
        d.rounded_rectangle([v * s for v in (x - 8, 84, x + 8, 91)], radius=3 * s, fill=ink)
    return im


def party():
    im = ground(W * K, H * K, 860 * K, 430 * K)
    places = ((590, 250, 14), (1090, 222, -12), (680, 552, -9), (1150, 556, 11))
    for i, (x, y, angle) in enumerate(places):
        mine = i == 1
        body = GREEN if mine else mix(CARD, LINE, 0.8)
        edge = RING if mine else mix(LINE, CREAM, 0.22)
        ink = CREAM if mine else mix(LINE, CREAM, 0.55)
        turned(im, pad(440 * K, body, edge, ink), x * K, y * K, angle)
    return im


def guitar():
    """five strings of light that run to the back, with round notes on them"""
    im = ground(W * K, H * K, 820 * K, 250 * K, 0.7)
    d = ImageDraw.Draw(im, "RGBA")
    # the board: where it ends, how wide it is there
    top, low, mid, near, far = 210, 1180, 820, 560, 92

    def at(lane, t):
        """t: 0 at the back, 1 in front; even steps in t look farther apart in front"""
        z = t**2.1
        half = far + (near - far) * z
        return (mid + lane * half) * K, (top + (low - top) * z) * K, half / near

    edge = [at(-1.12, 0)[:2], at(1.12, 0)[:2], at(1.12, 1)[:2], at(-1.12, 1)[:2]]
    d.polygon(edge, fill=mix(BACK, CARD, 0.8) + (235,))
    for i in range(1, 15):
        (x1, y, w), (x2, *_) = at(-1.12, i / 14), at(1.12, i / 14)
        d.line((x1, y, x2, y), fill=mix(LINE, CREAM, 0.12) + (255,), width=max(1, round(5 * w * K)))
    lanes = [-0.88, -0.44, 0, 0.44, 0.88]
    for lane in lanes:
        (x1, y1, a), (x2, y2, b) = at(lane, 0), at(lane, 1)
        a, b = 4 * a * K, 4 * b * K
        d.polygon(((x1 - a, y1), (x1 + a, y1), (x2 + b, y2), (x2 - b, y2)), fill=mix(LINE, CREAM, 0.42) + (255,))
    for side in (-1.12, 1.12):
        (x1, y1, a), (x2, y2, b) = at(side, 0), at(side, 1)
        a, b = 9 * a * K, 9 * b * K
        d.polygon(((x1 - a, y1), (x1 + a, y1), (x2 + b, y2), (x2 - b, y2)), fill=RING + (255,))
    notes = ((2, 0.2), (3, 0.29), (1, 0.37), (4, 0.45), (0, 0.5), (2, 0.56), (3, 0.64), (1, 0.7), (2, 0.78), (4, 0.82))
    for lane, t in notes:
        x, y, w = at(lanes[lane], t)
        r = 92 * w * K
        lit = lane in (1, 3)
        rim, face = (CREAM, GREEN) if lit else (mix(LINE, CREAM, 0.7), mix(CARD, LINE, 0.9))
        d.ellipse((x - r, y - r * 0.42 + r * 0.16, x + r, y + r * 0.42 + r * 0.16), fill=BACK + (200,))
        d.ellipse((x - r, y - r * 0.46, x + r, y + r * 0.42), fill=rim + (255,))
        d.ellipse((x - r * 0.8, y - r * 0.36, x + r * 0.8, y + r * 0.3), fill=face + (255,))
        d.ellipse((x - r * 0.34, y - r * 0.2, x + r * 0.34, y + r * 0.1), fill=CREAM + (255,))
    mist = Image.new("L", (1, im.height))
    mist.putdata([round(255 * max(0, 1 - abs(y / K - top) / 130) ** 1.5) for y in range(im.height)])
    # the board comes out of the light
    im.paste(ground(W * K, H * K, 820 * K, 250 * K, 0.7), (0, 0), mist.resize(im.size))
    return im


def die(size, face, side, dots, pips):
    """one die from the front, corners round"""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = size * 0.2
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=r, fill=side + (255,))
    m = size * 0.022
    d.rounded_rectangle((m, m, size - 1 - m, size - 1 - m), radius=r - m, fill=face + (255,))
    a, b, c, p = 0.27 * size, 0.5 * size, 0.73 * size, 0.085 * size
    spots = {
        1: ((b, b),),
        2: ((a, a), (c, c)),
        3: ((a, a), (b, b), (c, c)),
        4: ((a, a), (a, c), (c, a), (c, c)),
        5: ((a, a), (a, c), (c, a), (c, c), (b, b)),
        6: ((a, a), (a, b), (a, c), (c, a), (c, b), (c, c)),
    }[pips]
    for x, y in spots:
        d.ellipse((x - p, y - p, x + p, y + p), fill=dots + (255,))
    return im


def surprise():
    x, y, size = 860 * K, 400 * K, 330 * K
    im = ground(W * K, H * K, x, y, 0.6)
    grey, rim = mix(CARD, LINE, 0.8), mix(LINE, CREAM, 0.25)
    for dx, dy, part, pips, angle in ((-1.5, -0.5, 0.5, 3, 24), (1.4, 0.7, 0.56, 4, -28), (1.55, -0.62, 0.4, 2, 12)):
        turned(im, die(round(size * part), grey, rim, mix(LINE, CREAM, 0.6), pips), x + dx * size, y + dy * size, angle)
    turned(
        im,
        die(round(size * 0.92), mix(CARD, LINE, 0.95), mix(LINE, CREAM, 0.35), CREAM, 6),
        x + size * 0.5,
        y + size * 0.14,
        -17,
    )
    turned(im, die(size, GREEN, RING, CREAM, 5), x - size * 0.4, y - size * 0.06, 11)
    return im


def tile():
    """the same dice at the sides: the menu writes the name over the middle, and shows the middle only"""
    im = ground(1280 * K, 720 * K, 640 * K, 360 * K, 0.9)
    turned(im, die(360 * K, GREEN, RING, CREAM, 5), 5 * K, 130 * K, 14)
    turned(im, die(330 * K, mix(CARD, LINE, 0.95), mix(LINE, CREAM, 0.35), CREAM, 6), 1290 * K, 610 * K, -17)
    return im


def beside():
    """the dice over the one entry of the list: beside its name, clear of the logos in the corners. The menu has the
    entry's own picture only as large as the tile, and blown up over the whole width it shows its pixels"""
    im = ground(1920 * K, LIST * K, 960 * K, 160 * K, 0.6)
    grey, rim = mix(CARD, LINE, 0.95), mix(LINE, CREAM, 0.35)
    turned(im, die(190 * K, GREEN, RING, CREAM, 5), 500 * K, 178 * K, 14)
    turned(im, die(64 * K, grey, rim, CREAM, 2), 392 * K, 330 * K, -21)
    turned(im, die(176 * K, grey, rim, CREAM, 6), 1424 * K, 190 * K, -17)
    turned(im, die(58 * K, grey, rim, CREAM, 3), 1560 * K, 318 * K, 24)
    return im


# ---- online: things of light. A mask says where the light is


def light(im, mask, colour, soft=14, glow=0.75):
    """shine in this colour where the mask is white, with a soft edge around it"""
    im.paste(colour, (0, 0), mask.filter(ImageFilter.GaussianBlur(soft * K)).point(lambda v: round(v * glow)))
    im.paste(colour, (0, 0), mask)


def trail(size, points, wide, bright=lambda t: 1.0):
    """the mask of a line through the points (in pixels of the finished picture); wide(t) and bright(t): t goes from 0
    to 1 along it"""
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    n = len(points) - 1
    for i, ((x1, y1), (x2, y2)) in enumerate(zip(points, points[1:])):
        t = i / n
        w = wide(t) * K / 2
        a = math.hypot(x2 - x1, y2 - y1) or 1
        u, v = (y1 - y2) / a * w, (x2 - x1) / a * w
        fill = round(255 * bright(t))
        x1, y1, x2, y2 = x1 * K, y1 * K, x2 * K, y2 * K
        d.polygon(((x1 + u, y1 + v), (x2 + u, y2 + v), (x2 - u, y2 - v), (x1 - u, y1 - v)), fill=fill)
        d.ellipse((x2 - w, y2 - w, x2 + w, y2 + w), fill=fill)
    return mask


def ball(size, x, y, r):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).ellipse([v * K for v in (x - r, y - r, x + r, y + r)], fill=255)
    return m


def globe(im, x, y, r, roll, tip=24):
    """a dark globe with its net of lines, turned a little to the viewer"""
    size = im.size
    body = Image.new("RGB", (128, 128))
    px = body.load()
    for j in range(128):
        for i in range(128):
            px[i, j] = mix(mix(CARD, LINE, 0.9), BACK, min(1, math.hypot(i - 46, j - 38) / 92) ** 1.4)
    disc = ball(size, x, y, r)
    light(im, disc, GREEN, 40, 0.55)
    im.paste(
        body.resize((2 * r * K, 2 * r * K), Image.BICUBIC),
        (round((x - r) * K), round((y - r) * K)),
        disc.crop([round(v * K) for v in (x - r, y - r, x + r, y + r)]),
    )
    a, b = math.radians(tip), math.radians(roll)
    net = Image.new("L", size, 0)
    d = ImageDraw.Draw(net)

    def seen(lat, lon):
        lat, lon = math.radians(lat), math.radians(lon)
        u, v, w = math.cos(lat) * math.sin(lon), math.sin(lat), math.cos(lat) * math.cos(lon)
        v, w = v * math.cos(a) - w * math.sin(a), v * math.sin(a) + w * math.cos(a)
        return ((x + r * (u * math.cos(b) + v * math.sin(b))) * K, (y + r * (u * math.sin(b) - v * math.cos(b))) * K), w

    rows = [[seen(lat, lon) for lon in range(0, 361, 4)] for lat in range(-60, 61, 30)] + [
        [seen(lat, lon) for lat in range(-90, 91, 4)] for lon in range(10, 370, 30)
    ]
    for row in rows:
        for (p, z), (q, _) in zip(row, row[1:]):
            if z > 0:
                d.line((p, q), fill=round(60 + 150 * z), width=round(3.2 * K))
    im.paste(mix(LINE, CREAM, 0.5), (0, 0), net)
    ring = ImageChops.subtract(disc, ball(size, x, y, r - 4))
    im.paste(mix(LINE, CREAM, 0.35), (0, 0), ring)
    return seen


def online():
    """two pads, far apart, on one line of light around the globe"""
    x, y, r, roll = 890, 385, 235, -19
    im = ground(W * K, H * K, x * K, y * K, 0.7)
    c, s = math.cos(math.radians(roll)), math.sin(math.radians(roll))

    def way(t):
        u, v = 405 * math.cos(t), 112 * math.sin(t)
        return x + u * c - v * s, y + u * s + v * c

    far = [way(math.pi + math.pi * i / 160) for i in range(161)]
    near = [way(math.pi - math.pi * i / 160) for i in range(44, 161)]
    light(im, trail(im.size, far, lambda t: 5, lambda t: 0.5), RING, 10, 0.5)
    globe(im, x, y, r, roll)
    light(im, trail(im.size, near, lambda t: 11), RING, 18, 0.9)
    light(im, trail(im.size, near, lambda t: 3.5), CREAM, 5, 0.5)
    for t, big in ((0.36, 9), (0.5, 14), (0.64, 9)):
        light(im, ball(im.size, *way(math.pi * t), big), CREAM, 12, 0.8)
    turned(
        im,
        pad(350 * K, mix(CARD, LINE, 0.8), mix(LINE, CREAM, 0.3), mix(LINE, CREAM, 0.6)),
        way(0)[0] * K,
        way(0)[1] * K,
        -10,
    )
    turned(im, pad(390 * K, GREEN, RING, CREAM), way(math.pi)[0] * K, way(math.pi)[1] * K, 9)
    return im


# The menu lays the name over the middle of a tile. Behind the list it shows the tile again, large and dim, without its
# top and bottom.

TW, TH = 1280, 720


def bezier(a, b, c, d, n=160):
    return [
        tuple(
            (1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t**3 * s
            for p, q, r, s in zip(a, b, c, d)
        )
        for t in (i / n for i in range(n + 1))
    ]


def slide():
    """a ball that slides up a curve, and the tracks beside it"""
    im = ground(TW * K, TH * K, 900 * K, 300 * K, 0.8)
    x, y = 1185, 250
    for i, (paint, wide) in enumerate(
        ((mix(LINE, CREAM, 0.3), 7), (mix(LINE, CREAM, 0.45), 9), (GREEN, 16), (RING, 42))
    ):
        lift = (3 - i) * 44
        way = bezier((-60, 300 + lift), (360, 700 + lift), (900, 740 + lift * 0.9), (x + lift * 0.5, y + lift * 1.3))
        main = i == 3
        light(
            im,
            trail(
                im.size,
                way,
                lambda t: wide * (0.3 + 0.7 * t),
                lambda t: t**0.8 if main else math.sin(math.pi * t) ** 0.8,
            ),
            paint,
            16,
            0.8 if main else 0.25,
        )
    light(im, ball(im.size, x, y, 74), RING, 40, 1)
    im.paste(CREAM, (0, 0), ball(im.size, x, y, 64))
    return im


def target():
    """a target with the name in its middle"""
    im = ground(TW * K, TH * K, 640 * K, 360 * K, 0.7)
    x, y = 640, 360
    for r, wide, paint in ((590, 5, mix(LINE, CREAM, 0.18)), (500, 44, mix(CARD, LINE, 0.9)), (400, 16, RING)):
        ring = ImageChops.subtract(ball(im.size, x, y, r), ball(im.size, x, y, r - wide))
        if paint == RING:
            light(im, ring, paint, 22, 0.9)
        else:
            im.paste(paint, (0, 0), ring)
    d = ImageDraw.Draw(im)
    for i in range(60):
        a = math.radians(i * 6)
        lit = i % 5 == 0
        p, q = (462, 494) if lit else (470, 486)
        d.line(
            [v * K for v in (x + p * math.cos(a), y + p * math.sin(a), x + q * math.cos(a), y + q * math.sin(a))],
            fill=CREAM if lit else mix(LINE, CREAM, 0.45),
            width=(9 if lit else 4) * K,
        )
    for side in (-1, 1):
        light(im, trail(im.size, [(x + side * 610, y), (x + side * 415, y)], lambda t: 12), CREAM, 8, 0.4)
    return im


def plus(size, x, y, arm, angle, less=0):
    """the mask of a plus with round corners; less: smaller by this much on every side"""
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    k = arm * 0.09 - less * 0.6
    for a, b in ((arm - less, arm * 0.32 - less), (arm * 0.32 - less, arm - less)):
        at = lambda u, v: ((x + u * c - v * s) * K, (y + u * s + v * c) * K)
        d.polygon(
            [
                at(u, v)
                for u, v in (
                    (k - a, -b),
                    (a - k, -b),
                    (a, k - b),
                    (a, b - k),
                    (a - k, b),
                    (k - a, b),
                    (-a, b - k),
                    (-a, k - b),
                )
            ],
            fill=255,
        )
        for u in (k - a, a - k):
            for v in (k - b, b - k):
                p, q = at(u, v)
                d.ellipse((p - k * K, q - k * K, p + k * K, q + k * K), fill=255)
    return m


def linked():
    """two pluses, far apart, on one line of light"""
    im = ground(TW * K, TH * K, 420 * K, 330 * K, 0.8)
    a, b = (80, 330), (1220, 440)
    light(im, trail(im.size, bezier(a, (330, 70), (900, 30), b), lambda t: 12), RING, 18, 0.9)
    im.paste(mix(LINE, CREAM, 0.5), (0, 0), plus(im.size, *b, 165, -12))
    im.paste(mix(CARD, LINE, 0.9), (0, 0), plus(im.size, *b, 165, -12, 8))
    light(im, plus(im.size, *a, 215, 10), RING, 40, 0.9)
    im.paste(GREEN, (0, 0), plus(im.size, *a, 215, 10, 11))
    return im


def echoes():
    """a plus, and where it was a moment before"""
    im = ground(TW * K, TH * K, 980 * K, 360 * K, 0.85)
    x, y, arm = 1190, 350, 215
    for i in range(5, 0, -1):
        t = (i / 5.6) ** 0.7
        one = lambda less: plus(im.size, x - 200 * i, y, arm, 12, less)
        im.paste(mix(RING, BACK, t), (0, 0), one(0))
        im.paste(mix(mix(BACK, GREEN, 0.55), BACK, t), (0, 0), one(7))
    light(im, plus(im.size, x, y, arm, 12), RING, 44, 0.9)
    im.paste(CREAM, (0, 0), plus(im.size, x, y, arm, 12))
    im.paste(GREEN, (0, 0), plus(im.size, x, y, arm, 12, 12))
    return im


def together():
    """four pluses close round the middle, one for each player on the couch"""
    im = ground(TW * K, TH * K, TW * K / 2, TH * K / 2, 0.95)
    for x, y, arm, angle in ((TW - 150, 110, 165, -14), (140, TH - 95, 165, -10), (TW - 130, TH - 105, 175, 16)):
        im.paste(mix(LINE, CREAM, 0.5), (0, 0), plus(im.size, x, y, arm, angle))
        im.paste(mix(CARD, LINE, 0.9), (0, 0), plus(im.size, x, y, arm, angle, 8))
    x, y, arm, angle = 150, 115, 180, 12
    light(im, plus(im.size, x, y, arm, angle), RING, 40, 0.9)
    im.paste(GREEN, (0, 0), plus(im.size, x, y, arm, angle, 10))
    return im


# ---- logos: white for the list at the left, in colour for the picture, as the consoles have them

# the players; the frets have LIME too
RED, BLUE, YELLOW, ORANGE, LIME = "#E5484D", "#3D8FE0", "#F0BC3E", "#EE8434", "#34B86C"
WHITE, HIGH = "#FFFFFF", 140


def number(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def letters(word, font_path, x, line, cap, spread=0.0, lean=0.0, place=lambda i: (0, 0)):
    """[svg path of each letter] and where the last one ends; cap: height of a capital; place(i): (up, degrees) of a
    letter"""
    from fontTools.misc.transform import Transform
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(font_path)
    glyphs, names = font.getGlyphSet(), font.getBestCmap()
    k = cap / font["OS/2"].sCapHeight
    out = []
    for i, c in enumerate(word):
        if c == " ":
            x += 0.3 * cap
            continue
        name = names[ord(c)]
        box = BoundsPen(glyphs)
        glyphs[name].draw(box)
        left, _, right, _ = box.bounds
        up, angle = place(i)
        mid = x + (right - left) * k / 2
        t = (
            Transform()
            .translate(mid, line - up - cap / 2)
            .rotate(math.radians(angle))
            .translate(-(right + left) / 2 * k, cap / 2)
            .transform((k, 0, lean * k, -k, 0, 0))
        )
        pen = SVGPathPen(glyphs, number)
        glyphs[name].draw(TransformPen(pen, t))
        out.append(pen.getCommands())
        x += (right - left) * k + spread * cap
    return out, x - spread * cap


def svg(parts, wide, least=0):
    """parts: (path, colour); a path with holes in it uses evenodd. least: with room at both sides if it is less wide"""
    room = max(0, least - wide) // 2
    wide += 2 * room
    return (
        '<svg width="%d" height="%d" viewBox="%d 0 %d %d" fill="none" xmlns="http://www.w3.org/2000/svg">\n%s\n</svg>\n'
        % (
            wide,
            HIGH,
            -room,
            wide,
            HIGH,
            "\n".join('<path fill="%s" fill-rule="evenodd" d="%s"/>' % (colour, path) for path, colour in parts),
        )
    )


def disc(x, y, r):
    return "M%s %sa%s %s 0 1 0 %s 0a%s %s 0 1 0 %s 0Z" % tuple(number(v) for v in (x - r, y, r, r, 2 * r, r, r, -2 * r))


def box(x, y, wide, high, r, angle=0):
    """a box with round corners, turned round its middle; (x, y) is the middle"""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    a, b = wide / 2, high / 2
    at = lambda u, v: "%s %s" % (number(x + u * c - v * s), number(y + u * s + v * c))
    n = number(r)
    return (
        ("M%s" % at(-a + r, -b))
        + "".join(
            "L%sA%s %s 0 0 1 %s" % (at(*p), n, n, at(*q))
            for p, q in (
                ((a - r, -b), (a, -b + r)),
                ((a, b - r), (a - r, b)),
                ((-a + r, b), (-a, b - r)),
                ((-a, -b + r), (-a + r, -b)),
            )
        )
        + "Z"
    )


def shape(points):
    return "M" + "L".join("%s %s" % (number(x), number(y)) for x, y in points) + "Z"


def logo_surprise(font, colour):
    """a die that has just been thrown, and three that still roll"""

    def die(x, y, size, angle, spots):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        d, r = size * 0.25, size * (0.092 if size > 60 else 0.115)
        pips = "".join(disc(x + d * (u * c - v * s), y + d * (u * s + v * c), r) for u, v in spots)
        body = box(x, y, size, size, size * 0.22, angle)
        return [(body, LIME), (pips, WHITE)] if colour else [(body + pips, WHITE)]

    one, end = letters("SURPRISE", font, 148, 62, 48, 0.13)
    two, _ = letters("ME", font, 148, 124, 48, 0.13)
    line = [(-1, -1), (0, 0), (1, 1)]
    return svg(
        die(68, 70, 100, -14, line + [(1, -1), (-1, 1)])
        + [(" ".join(one + two), WHITE)]
        + die(302, 101, 45, 20, line)
        + die(384, 99, 39, -30, line[::2])
        + die(end - 19, 103, 32, 14, line[1:2]),
        math.ceil(end + 3),
    )


def logo_party(font, colour):
    """five letters that jump, in the colours of the players, and a crown for the one who wins"""
    jump = ((0, -7), (7, 5), (-1, -4), (8, 6), (1, -6))
    top, end = letters("PARTY", font, 6, 92, 66, 0.1, place=lambda i: jump[i])
    low, last = letters("GAMES", font, 0, 134, 24, 0.62)
    shift = (end - last) / 2
    low, _ = letters("GAMES", font, 6 + shift, 134, 24, 0.62)
    paints = (RED, BLUE, YELLOW, LIME, ORANGE) if colour else (WHITE,) * 5
    x, y = end + 76, 68
    crown = [(-44, 28), (-52, -22), (-25, -2), (0, -38), (25, -2), (52, -22), (44, 28)]
    c, s = math.cos(0.14), math.sin(0.14)
    at = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    tips = "".join(disc(*at(u, v), 8) for u, v in ((-53, -32), (0, -49), (53, -32)))
    band = box(*at(0, 43), 88, 13, 5, math.degrees(0.14))
    return svg(
        list(zip(top, paints))
        + [(" ".join(low), WHITE), (shape([at(*p) for p in crown]) + tips + band, YELLOW if colour else WHITE)],
        math.ceil(x + 70),
    )


def logo_guitar(font, colour):
    """a pick with a bolt through it, and the five frets under the name"""
    pick = "M58 8C88 8 110 15 114 30C119 50 88 118 68 131C61 135 55 135 48 131C28 118 -3 50 2 30C6 15 28 8 58 8Z"
    bolt = shape(((68, 24), (34, 72), (55, 72), (46, 112), (84, 60), (62, 60)))
    word, end = letters("GUITAR", font, 138, 84, 68, 0.1)
    paints = (LIME, RED, YELLOW, BLUE, ORANGE)
    wide = (end - 138 - 4 * 11) / 5
    frets = [
        (box(138 + wide / 2 + i * (wide + 11), 115, wide, 18, 9), paints[i] if colour else WHITE) for i in range(5)
    ]
    return svg(
        ([(pick, LIME), (bolt, WHITE)] if colour else [(pick + bolt, WHITE)]) + [(" ".join(word), WHITE)] + frets,
        math.ceil(end + 3),
    )


def logo_playing(font, colour):
    """the sign for play in a ring that is open where you left off"""
    x, y, r, w = 64, 70, 58, 13
    a, b = math.radians(-60), math.radians(235)
    at = lambda k, t: (x + k * math.cos(t), y + k * math.sin(t))
    n = 60
    ring = shape(
        [at(r, a + (b - a) * i / n) for i in range(n + 1)] + [at(r - w, b - (b - a) * i / n) for i in range(n + 1)]
    )
    ends = [disc(*at(r - w / 2, t), w / 2) for t in (a, b)]
    sign = shape(((50, 45), (50, 95), (91, 70)))
    one, end = letters("CONTINUE", font, 146, 62, 48, 0.12)
    two = fit("PLAYING", font, 146, 124, 48, end - 146)
    return svg(
        [(part, LIME if colour else WHITE) for part in [ring] + ends] + [(sign, WHITE), (" ".join(one + two), WHITE)],
        math.ceil(end + 3),
    )


def logo_all(font, colour):
    """four games, one of them chosen"""
    boxes = [box(37 + 54 * (i % 2), 43 + 54 * (i // 2), 46, 46, 10) for i in range(4)]
    one, a = letters("ALL", font, 148, 62, 48, 0.13)
    two, b = letters("GAMES", font, 148, 124, 48, 0.13)
    return svg(
        [(boxes[0], LIME if colour else WHITE), ("".join(boxes[1:]), WHITE), (" ".join(one + two), WHITE)],
        math.ceil(max(a, b) + 3),
    )


def logo_favorites(font, colour):
    """the star that the menu puts on such a game"""
    x, y = 64, 74
    star = shape(
        [
            (x + r * math.sin(math.pi * i / 5), y - r * math.cos(math.pi * i / 5))
            for i in range(10)
            for r in [62 if i % 2 == 0 else 27]
        ]
    )
    word, end = letters("FAVORITES", font, 146, 95, 50, 0.1)
    return svg([(star, LIME if colour else WHITE), (" ".join(word), WHITE)], math.ceil(end + 3))


def logo_ports(font, colour):
    """a game that comes in from elsewhere: a frame that is open where the arrow goes through"""
    x, y, r, w = 64, 70, 56, 13
    frame = (
        box(x, y, 2 * r, 2 * r, 20)
        + box(x, y, 2 * (r - w), 2 * (r - w), 9)
        + shape(((x - r, 48), (x - r + w, 48), (x - r + w, 92), (x - r, 92)))
    )
    arrow = shape(((1, 63), (52, 63), (52, 42), (88, 70), (52, 98), (52, 77), (1, 77)))
    word, end = letters("PORTS", font, 150, 96, 52, 0.12)
    return svg([(frame, WHITE), (arrow, LIME if colour else WHITE), (" ".join(word), WHITE)], math.ceil(end + 3))


def fit(word, font, x, line, cap, wide, **more):
    """letters() with the space between them so that the word is this wide"""
    end = letters(word, font, x, line, cap, **more)[1]
    return letters(word, font, x, line, cap, (wide - (end - x)) / (len(word.replace(" ", "")) - 1) / cap, **more)[0]


def cross(x, y, arm, half):
    return shape(
        [
            (x + u, y + v)
            for u, v in (
                (-half, -arm),
                (half, -arm),
                (half, -half),
                (arm, -half),
                (arm, half),
                (half, half),
                (half, arm),
                (-half, arm),
                (-half, half),
                (-arm, half),
                (-arm, -half),
                (-half, -half),
            )
        ]
    )


def logo_online(font, colour):
    """a globe in nine pieces, and two players at the ends of one line"""
    x, y, r, gap, n, cells = 64, 70, 60, 3.6, 14, ""
    bows = (-1, -0.42, 0.42, 1)
    steps = (-r, -r * 0.36, r * 0.36, r)
    for top, low in zip(steps, steps[1:]):
        top, low = top + gap * (top > -r), low - gap * (low < r)
        rows = [top + (low - top) * i / n for i in range(n + 1)]
        for a, b in zip(bows, bows[1:]):
            edge = lambda bow, side: [
                (x + bow * math.sqrt(max(0, r * r - v * v)) + side * gap * (abs(bow) < 1), y + v) for v in rows
            ]
            one, two = edge(a, 1), edge(b, -1)
            keep = [(p, q) for p, q in zip(one, two) if q[0] - p[0] > 1]
            cells += shape([p for p, _ in keep] + [q for _, q in reversed(keep)])
    word, end = letters("ONLINE", font, 148, 82, 66, 0.13)
    a, b = 148 + 12, end - 12
    return svg(
        [
            (cells, LIME if colour else WHITE),
            (" ".join(word), WHITE),
            (box((a + b) / 2, 115, b - a - 40, 9, 4.5), WHITE),
            (disc(a, 115, 12), RED if colour else WHITE),
            (disc(b, 115, 12), BLUE if colour else WHITE),
        ],
        math.ceil(end + 3),
    )


def logo_slippi(font, colour):
    """leaning letters over the curve they slide on"""
    word, end = letters("SLIPPI", font, 10, 86, 80, 0.12, 0.2)
    n = 40
    way = [
        (4 + (end + 46) * i / n, 110 + 20 * math.sin(math.pi * (i / n) ** 0.8) - 26 * (i / n) ** 3)
        for i in range(n + 1)
    ]
    half = lambda i: 1 + 6.5 * (i / n) ** 0.7
    x, y = way[-1]
    curve = shape(
        [(u, v - half(i)) for i, (u, v) in enumerate(way)]
        + [(u, v + half(i)) for i, (u, v) in reversed(list(enumerate(way)))]
    )
    return svg(
        [
            (" ".join(word), WHITE),
            (curve, LIME if colour else WHITE),
            (disc(x + 8, y - 3, 17), LIME if colour else WHITE),
        ],
        math.ceil(x + 28),
        440,
    )


def logo_project(font, colour, under):
    word, end = letters("PROJECT", font, 4, 74, 66, 0.1)
    arm = 35
    low = fit(under, font, 4, 134, 38, end + 14 + 2 * arm - 4)
    return svg(
        [
            (" ".join(word), WHITE),
            (cross(end + 14 + arm, 41, arm, 10.5), LIME if colour else WHITE),
            (" ".join(low), WHITE),
        ],
        math.ceil(end + 14 + 2 * arm + 4),
        480,
    )


def logo_brawlonline(font, colour):
    return logo_project(font, colour, "BRAWL ONLINE")


def logo_brawlback(font, colour):
    return logo_project(font, colour, "BRAWLBACK")


def logo_projectplus(font, colour):
    """the game itself: one line, larger than its two online programs have it"""
    word, end = letters("PROJECT", font, 4, 108, 82, 0.1)
    arm = 44
    return svg(
        [(" ".join(word), WHITE), (cross(end + 16 + arm, 67, arm, 13), LIME if colour else WHITE)],
        math.ceil(end + 16 + 2 * arm + 4),
    )


def logo_20xx(font, colour):
    """the 0 is a target"""
    two, x = letters("2", font, 4, 84, 80)
    r = 42
    mid = x + 12 + r
    rest, end = letters("XX", font, mid + r + 11, 84, 80, 0.1)
    low = fit("5.0.2", font, 4 + 90, 134, 30, end - 4 - 180)
    return svg(
        [
            (" ".join(two + rest), WHITE),
            (disc(mid, 44, r) + disc(mid, 44, r - 13), LIME if colour else WHITE),
            (disc(mid, 44, 13), LIME if colour else WHITE),
            (" ".join(low), WHITE),
            (box(4 + 34, 119, 68, 8, 4) + box(end - 34, 119, 68, 8, 4), LIME if colour else WHITE),
        ],
        math.ceil(end + 4),
        440,
    )


def main(font_path):
    for name, draw, logo in (
        ("Party Games", party, logo_party),
        ("Guitar", guitar, logo_guitar),
        ("Surprise Me", surprise, logo_surprise),
        ("Online", online, logo_online),
    ):
        folder = os.path.join(HERE, "theme", name, "_inc")
        os.makedirs(folder, exist_ok=True)
        draw().convert("RGB").resize((W, H), Image.LANCZOS).save(
            os.path.join(folder, "bg.jpg"), quality=88, optimize=True
        )
        for f in ("syslogo.svg", "mainlogo.svg"):
            with open(os.path.join(folder, f), "w", encoding="utf-8", newline="\n") as out:
                out.write(logo(font_path, f == "mainlogo.svg"))
    beside().convert("RGB").resize((1920, LIST), Image.LANCZOS).save(
        os.path.join(HERE, "theme", "Surprise Me", "_inc", "list.jpg"), quality=88, optimize=True
    )
    # the menu's own lists, in the same lettering
    for name, logo in (
        ("auto-lastplayed", logo_playing),
        ("auto-allgames", logo_all),
        ("auto-favorites", logo_favorites),
        ("ports", logo_ports),
    ):
        folder = os.path.join(HERE, "theme", name, "_inc")
        os.makedirs(folder, exist_ok=True)
        for f in ("syslogo.svg", "mainlogo.svg"):
            with open(os.path.join(folder, f), "w", encoding="utf-8", newline="\n") as out:
                out.write(logo(font_path, f == "mainlogo.svg"))
    folder = os.path.join(HERE, "ports", "images")
    os.makedirs(folder, exist_ok=True)
    for name, draw, logo in (
        ("surprise", tile, logo_surprise),
        ("slippi", slide, logo_slippi),
        ("brawlonline", linked, logo_brawlonline),
        ("brawlback", echoes, logo_brawlback),
        ("20xx", target, logo_20xx),
        ("projectplus", together, logo_projectplus),
    ):
        draw().resize((TW, TH), Image.LANCZOS).quantize(256, dither=Image.Dither.FLOYDSTEINBERG).save(
            os.path.join(folder, name + "-tile.png"), optimize=True
        )
        with open(os.path.join(folder, name + "-marquee.svg"), "w", encoding="utf-8", newline="\n") as out:
            out.write(logo(font_path, True))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
