#!/usr/bin/env python3
"""The one colour that is yours to choose, and every other accent colour made from it. On the box:

  accent.py blue           one of the presets, or a colour of your own: accent.py "#2A5FB0"
  accent.py show           what is set, and the colours that come of it
  accent.py list           the presets
  accent.py again          the menu's theme and pictures once more, in the colour that is set

It is kept in /userdata/system/forest.json: {"accent": "blue"}. Without that file, or with something in it that is no colour,
everything is green. Hue and strength come from the choice. How light each colour is does not: cream text has to be read on the
area, and the area has to be seen on the page and on the cards. That leaves a narrow band, and a choice outside it is moved into it."""

import contextlib
import math
import os
import sys
import time

ROOT = os.environ.get("FOREST_ROOT", "")  # goes before every path; the tests use a folder
SYS = "/userdata/system"
FILE, BUILT, LOCK = SYS + "/forest.json", SYS + "/menu-theme/built.json", "/var/run/forest-accent.lock"
PAGE, CARD, CREAM = "#0F1110", "#171918", "#F3F1EA"
DEFAULT = "#187542"
# area: buttons, the lit row. ring: focus, thin lines, small text. pressed: a button under the finger. logo: the drawn
# logos. saver: the
# screensaver's words. glow, light: the light that runs over a loading screen, and its edge. flash: the line of an old
# TV that goes out
ROLES = {
    "area": DEFAULT,
    "ring": "#2FA866",
    "pressed": "#125A33",
    "logo": "#34B86C",
    "saver": "#5FD39A",
    "glow": "#78E6AA",
    "light": "#D6FFE8",
    "flash": "#DEFFEC",
}
PRESETS = {
    "forest": DEFAULT,
    "teal": "#0E7274",
    "blue": "#2C66B8",
    "violet": "#7653B7",
    "rose": "#A8436F",
    "red": "#B43F39",
    "amber": "#8F5E10",
    "slate": "#5C6B78",
}


# ---- colours: sRGB, light as it adds up, and OKLCH (how light, how strong, which hue)


def channels(text):
    return tuple(int(text[i : i + 2], 16) / 255 for i in (1, 3, 5))


def hexa(rgb):
    return "#%02X%02X%02X" % tuple(round(255 * min(max(v, 0), 1)) for v in rgb)


def linear(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def gamma(v):
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def luminance(text):
    return sum(k * linear(v) for k, v in zip((0.2126, 0.7152, 0.0722), channels(text)))


def contrast(a, b):
    """1 to 21, as WCAG counts it"""
    a, b = sorted((luminance(a), luminance(b)))
    return (b + 0.05) / (a + 0.05)


def oklch(rgb):
    r, g, b = map(linear, rgb)
    l, m, s = (
        math.copysign(abs(v) ** (1 / 3), v)
        for v in (
            0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
            0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
            0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b,
        )
    )
    light, a, b = (
        0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    )
    return light, math.hypot(a, b), math.atan2(b, a)


def straight(light, strong, hue):
    """linear red, green and blue; may lie outside 0 to 1"""
    a, b = strong * math.cos(hue), strong * math.sin(hue)
    l, m, s = (
        v**3
        for v in (
            light + 0.3963377774 * a + 0.2158037573 * b,
            light - 0.1055613458 * a - 0.0638541728 * b,
            light - 0.0894841775 * a - 1.291485548 * b,
        )
    )
    return (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    )


def rgb(light, strong, hue):
    """a colour that a screen can show: as strong as asked, or as strong as there is"""
    light = min(max(light, 0), 1)
    fits = lambda c: all(-1e-4 <= v <= 1.0001 for v in straight(light, c, hue))
    if not fits(strong):
        low, high = 0.0, strong
        for _ in range(14):
            middle = (low + high) / 2
            low, high = (middle, high) if fits(middle) else (low, middle)
        strong = low
    return tuple(gamma(min(max(v, 0), 1)) for v in straight(light, strong, hue))


def as_light_as(target, strong, hue):
    """the colour of this hue with this luminance"""
    low, high = 0.0, 1.0
    for _ in range(16):
        middle = (low + high) / 2
        if luminance(hexa(rgb(middle, strong, hue))) < target:
            low = middle
        else:
            high = middle
    return hexa(rgb(high, strong, hue))


# ---- the setting


def colour(value):
    """ "blue", "#2456A8", "2456a8" or "#25a" -> "#2456A8"; None when it is no colour"""
    if not isinstance(value, str) or len(value) > 40:
        return None
    value = value.strip().lower()
    if value in PRESETS:
        return PRESETS[value]
    digits = value[value.startswith("#") :]
    if len(digits) not in (3, 6) or not set(digits) <= set("0123456789abcdef"):
        return None
    return "#" + (digits if len(digits) == 6 else "".join(c * 2 for c in digits)).upper()


def name(found):
    return next((n for n, c in PRESETS.items() if c == found), "")


def load(path):
    """what a JSON file says, or None"""
    try:
        import json

        with open(ROOT + path, encoding="utf-8") as f:
            return json.loads(f.read(65536))
    except (OSError, ValueError, RecursionError):
        return None


def read():
    """(the colour, what is wrong with the setting or ""). Never fails: a program over a game must not end for a
    comma"""
    if not os.path.exists(ROOT + FILE):
        return DEFAULT, ""
    said = load(FILE)
    if not isinstance(said, dict):
        return DEFAULT, "forest.json cannot be read"
    if "accent" not in said:
        return DEFAULT, ""
    found = colour(said["accent"])
    return (found, "") if found else (DEFAULT, "forest.json: no colour: %.40r" % (said["accent"],))


def stamp():
    """changes with the file"""
    try:
        s = os.stat(ROOT + FILE)
        return s.st_mtime_ns, s.st_ino, s.st_size
    except OSError:
        return None


def write(path, said):
    """whole, then moved over the old one: a power cut leaves the old file or the new one"""
    import json

    # two at the same moment do not share it
    path = ROOT + path
    new = "%s.%d.new" % (path, os.getpid())
    try:
        with open(new, "w", encoding="utf-8") as f:
            f.write(json.dumps(said) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, path)
    except OSError:
        # a full disk
        if os.path.exists(new):
            os.remove(new)
        raise


WAIT = 2  # seconds for another program's turn


@contextlib.contextmanager
def turn(wait=WAIT):
    """one program at a time, from reading the file to moving the new one into its place. All projects of Forest take
    this lock, on a file of its own that is never deleted or replaced. Who does not get it in time, or where there are
    no locks, goes on without"""
    f = None
    try:
        import fcntl

        f = open(ROOT + FILE + ".lock", "a")
        end = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    break
                time.sleep(0.02)
    except (ImportError, OSError):
        pass
    try:
        yield
    finally:
        if f:
            f.close()


def rescue(data):
    """what can still be read of a damaged file: a comma too many or too few, a mark at its start, an end that is
    missing"""
    import json
    import re

    text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")
    text = re.sub(r'("(?:\\.|[^"\\])*")|,(?=[\s,]*[}\]])', lambda m: m.group(1) or "", text).lstrip()
    out, one, at = {}, json.JSONDecoder().raw_decode, 1
    if not text.startswith("{"):
        return out
    try:
        while True:
            at = re.compile(r"[\s,]*").match(text, at).end()
            if text[at : at + 1] != '"':
                return out
            name, at = one(text, at)
            at = re.compile(r"\s*:\s*").match(text, at).end()
            out[name], at = one(text, at)
    except (ValueError, AttributeError, RecursionError):
        return out  # the rest cannot be told


def set_aside(path, data):
    """a damaged file is kept under a name that is free: an earlier one can hold more"""
    for n in range(1, 100):
        kept = "%s.broken%s" % (path, n if n > 1 else "")
        try:
            with open(kept, "xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
                return
        except FileExistsError:
            with open(kept, "rb") as f:
                if f.read() == data:
                    return


def change(what):
    """what(said) changes the file's content. The parts of the other projects stay, also when the file is damaged"""
    with turn():
        said = load(FILE)
        if not isinstance(said, dict):
            try:
                with open(ROOT + FILE, "rb") as f:
                    data = f.read(1 << 20)
            except FileNotFoundError:
                data = b""
            said = rescue(data) if data.strip() else {}
            if data.strip():
                set_aside(ROOT + FILE, data)
        what(said)
        write(FILE, said)


def save(value):
    """value: a preset's name or a colour. What else is in the file stays"""
    change(lambda said: said.update(accent=value))


# ---- which colours the menu may show: the theme's own, and the ones before it, since a menu that runs keeps the old
# one. The last twelve


def built():
    said = load(BUILT)
    said = [c for c in map(colour, said) if c] if isinstance(said, list) else []
    return said or [DEFAULT]


def build(new):
    write(BUILT, list(dict.fromkeys([new] + built()))[:12])


# ---- from one colour to all of them

FLOOR, ROOF = 3.05, 4.6  # a little more than 3 and 4.5: colours are whole numbers
# how much stronger than the greens the ring and the rest may be: neon tires on a TV
MOST = 1.3
# the card is lighter than the page, so it is the one that counts
LOWEST = FLOOR * (luminance(CARD) + 0.05) - 0.05
HIGHEST = (luminance(CREAM) + 0.05) / ROOF - 0.05


def palette(accent=DEFAULT):
    """{role: "#RRGGBB"}"""
    accent = colour(accent) or DEFAULT
    if accent == DEFAULT:
        return dict(ROLES)
    _, strong, hue = oklch(channels(accent))
    known = oklch(channels(DEFAULT))[1]
    # a grey: its hue is an accident of rounding
    if strong < 0.012:
        strong, hue = 0.0, 0.0
    light = luminance(accent)
    out = {"area": accent if LOWEST <= light <= HIGHEST else as_light_as(min(max(light, LOWEST), HIGHEST), strong, hue)}
    for role, now in ROLES.items():
        if role != "area":
            out[role] = as_light_as(luminance(now), min(strong / known, MOST) * oklch(channels(now))[1], hue)
    return out


# ---- pictures with the green in them


def smooth(v, a, b):
    v = min(max((v - a) / (b - a), 0), 1)
    return v * v * (3 - 2 * v)


def mover(accent):
    """a function (r, g, b) -> (r, g, b), each 0 to 1: greens go to the new hue, each shade to its own new shade; all
    else stays"""
    new = palette(accent)
    of = lambda c: oklch(channels(c))
    home = of(DEFAULT)[2]
    stops = [(0.0, 0.0, None)]
    for role in sorted(ROLES, key=lambda r: of(ROLES[r])[0]):
        (l0, c0, _), (l1, c1, _) = of(ROLES[role]), of(new[role])
        stops.append((l0, l1 - l0, c1 / c0))
    stops[0] = (0.0, 0.0, stops[1][2])
    stops.append((1.0, 0.0, stops[-1][2]))
    hue = of(new["area"])[2]

    def move(r, g, b):
        light, strong, h = oklch((r, g, b))
        away = abs((h - home + math.pi) % (2 * math.pi) - math.pi)
        much = smooth(strong, 0.008, 0.03) * (1 - smooth(away, 0.5, 0.8))
        if much <= 0:
            return r, g, b
        i = next((i for i in range(1, len(stops)) if light <= stops[i][0]), len(stops) - 1)
        a, z = stops[i - 1], stops[i]
        t = (light - a[0]) / ((z[0] - a[0]) or 1)
        moved = rgb(light + a[1] + (z[1] - a[1]) * t, strong * (a[2] + (z[2] - a[2]) * t), hue + (h - home) * 0.5)
        return tuple(old + (n - old) * much for old, n in zip((r, g, b), moved))

    return move


# ---- the command


def show():
    found, wrong = read()
    p = palette(found)
    print(name(found) or "your own", found, *("%-8s %s" % r for r in p.items()), sep="\n")
    print("contrast: text on it %.1f, on a card %.1f" % (contrast(CREAM, p["area"]), contrast(p["area"], CARD)))
    if wrong:
        print(wrong + "; everything is green")


def alone():
    """one at a time; the lock goes with the program"""
    try:
        import fcntl
    except ImportError:
        return None  # a PC
    os.makedirs(os.path.dirname(ROOT + LOCK), exist_ok=True)
    f = open(ROOT + LOCK, "w")
    fcntl.flock(f, fcntl.LOCK_EX)
    return f


def redo(top=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
    """the menu's theme and the pictures of the lists, if those features are installed: [(what, "" or what went
    wrong)]"""
    import subprocess

    out = []
    # setup_es.py runs forest_es.py, and first keeps what the owner has changed in the theme by hand
    theme = (
        ("/menu-theme/setup_es.py", "on")
        if os.path.exists(top + "/menu-theme/setup_es.py")
        else ("/menu-theme/forest_es.py",)
    )
    for what, program, *words in (("theme", *theme), ("pictures", "/collections/paint.py")):
        if not os.path.exists(top + program):
            continue
        if what == "theme":
            # before the first file changes; an older forest_es.py does not do it itself
            try:
                build(read()[0])
            except OSError as e:
                out.append((what, str(e)))
                continue
        try:
            done = subprocess.run(
                [sys.executable, top + program, *words],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            out.append((what, "took too long"))
            continue
        said = done.stderr.decode("utf-8", "replace").strip().split("\n")[-1]
        out.append((what, (said or "exit %d" % done.returncode) if done.returncode else ""))
    return out


def main(argv):
    if argv in ([], ["show"]):
        show()
        return 0
    if argv == ["list"]:
        now = read()[0]
        for n, c in PRESETS.items():
            print("%-8s %s%s" % (n, c, "  *" if c == now else ""))
        return 0
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__)
        return 2
    if argv != ["again"]:
        chosen = colour(argv[0])
        if not chosen:
            print(
                'no colour: %.40r. There are: %s, or your own, as "#2A5FB0"' % (argv[0], ", ".join(PRESETS)),
                file=sys.stderr,
            )
            return 1
        try:
            save(name(chosen) or chosen)
        except OSError as e:
            print("not saved: %s" % e, file=sys.stderr)
            return 1
        print("saved", chosen, flush=True)  # whoever has asked may go now
    else:
        chosen = read()[0]
    lock = alone()  # noqa: F841 (must stay open)
    # another one was chosen meanwhile, and it does the rest
    if read()[0] != chosen:
        return 0
    # a game may be running
    if hasattr(os, "nice"):
        os.nice(10)
    done = redo()
    bad = [(what, wrong) for what, wrong in done if wrong]
    for what, wrong in bad:
        print("the menu's %s: %s" % (what, wrong), file=sys.stderr)
    print(
        "the games menu shows it after its next start; all else from now on"
        if len(bad) < len(done)
        else "cards and panels show it from now on"
    )
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
