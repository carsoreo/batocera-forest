#!/usr/bin/env python3
"""A scene of each game behind its logo, in the lists and over them: a cover has the title on it, and it would stand there twice. The scenes come from
the short videos that the menu's scraper has fetched. Nothing is asked of the internet, and no picture that is there is changed. On the box:

  scenes.py make [console ...]   the pictures: about 90 games a minute, beside everything else; waits while a game runs. What is there is not made again
  scenes.py on                   the menu shows them; it closes for some seconds
  scenes.py off                  the covers again
  scenes.py remove               and the pictures are deleted
  scenes.py check                how many there are

The pictures have a folder of their own beside the console's others, and nothing else is ever in it. A game that has a "title shot" of its own in the
menu keeps that one. Games without a video keep their cover."""

import glob
import html
import io
import os
import posixpath
import re
import shutil
import subprocess
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, process  # noqa: E402
from forest.menu_files import Job, read, together, write  # noqa: E402

ROMS, FOLDER, WIDE = "/userdata/roms", "images/forest-scenes", 640
# is there while the menu shows them: polish_es.py makes the theme for it
SHOWN = "/userdata/system/menu-theme/scenes.on"
TWO_SCREENS = "nds", "3ds"
MOMENTS = 0.35, 0.5, 0.65, 0.8, 0.92  # of a video: it begins with the title, as a rule
ROOM = 1 << 30  # bytes that stay free
GAME = re.compile(r"<game\b[^>]*>.*?</game>", re.S)
HAS = re.compile(r"[ \t]*<titleshot>([^<]*)</titleshot>[ \t]*\r?\n?")
VIDEO = re.compile(r"([ \t]*)<video>([^<]*)</video>[ \t]*(\r?\n)?")


# ---- the lists, as text: whatever else is in them stays as it is


def value(game, tag):
    found = re.search(r"<%s>([^<]*)</%s>" % (tag, tag), game)
    return html.unescape(found[1]).strip() if found else ""


def whole(top, path):
    """a path as a list has it, from the console's folder or from ~, as a whole one"""
    return posixpath.normpath("/userdata/system" + path[1:] if path.startswith("~/") else posixpath.join(top, path))


def scene_of(video):
    """./videos/Zelda-video.mp4 -> ./images/forest-scenes/Zelda.jpg. Videos of other folders may have the same names, so
    theirs get a number"""
    folder, name = posixpath.split(posixpath.normpath(video))
    stem = re.sub(r"-video$", "", posixpath.splitext(name)[0])
    return "./%s/%s%s.jpg" % (
        FOLDER,
        stem,
        "" if folder == "videos" else "-%08x" % zlib.crc32(folder.encode("utf-8", "surrogateescape")),
    )


def ours(shot):
    return posixpath.dirname(posixpath.normpath(html.unescape(shot).strip())).endswith(FOLDER)


def there(scene):
    """an empty file is what a power cut leaves"""
    try:
        return os.path.getsize(accent.ROOT + scene) > 0
    except OSError:
        return False


def games(console):
    """[(video, scene)] of a console's list, as whole paths"""
    top = "%s/%s" % (ROMS, console)
    out = {}
    for game in GAME.findall(read(top + "/gamelist.xml") or ""):
        video = value(game, "video")
        if video and value(game, "hidden") != "true":
            out[whole(top, scene_of(video))] = whole(top, video)
    return [(video, scene) for scene, video in out.items()]


def marked(text, console, show):
    """the list with the scenes in it, or without them"""
    top = "%s/%s" % (ROMS, console)

    def one(m):
        plain = HAS.sub(lambda has: "" if ours(has[1]) else has[0], m[0])
        line = VIDEO.search(plain)
        video = value(plain, "video")
        # one that is left is the owner's own
        if not show or not video or HAS.search(plain) or not there(whole(top, scene_of(video))):
            return plain
        return (
            plain[: line.end()]
            + "%s<titleshot>%s</titleshot>%s" % (line[1], escape(scene_of(video)), line[3] or "")
            + plain[line.end() :]
        )

    return GAME.sub(one, text)


def consoles():
    return sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(accent.ROOT + ROMS + "/*/gamelist.xml"))


def plan(show):
    """{list: its new text} of those that change"""
    out = {}
    for console in consoles():
        path = "%s/%s/gamelist.xml" % (ROMS, console)
        text = read(path) or ""
        new = marked(text, console, show)
        if new != text:
            out[path] = new
    return out


def shown():
    return os.path.exists(accent.ROOT + SHOWN)


def folders():
    return glob.glob("%s/*/%s" % (glob.escape(accent.ROOT + ROMS), FOLDER))


def job(word):
    """word: on, off or remove"""
    show = word == "on"
    seen = show != shown() or bool(plan(show))
    waste = folders() if word == "remove" else []

    def work():
        for path in waste:
            shutil.rmtree(path)
        if not seen:
            return
        # once more: the menu has written its lists when it closed
        for path, text in plan(show).items():
            write(path, text)
        if show == shown():
            return
        if show:
            write(SHOWN, "")
        else:
            os.remove(accent.ROOT + SHOWN)
        theme = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "setup_es.py")]
        if subprocess.run(theme + ["check"], stdout=subprocess.PIPE).stdout.strip() == b"on":
            subprocess.run(theme + ["on"])

    return Job(work if seen or waste else None, seen, "done")


# ---- the pictures


def run(*words):
    try:
        return subprocess.run(
            words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return b""


def length(video):
    try:
        return float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video))
    except ValueError:
        return 0.0


def picture(video, at, part, *how):
    return run(
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        "%.2f" % at,
        "-i",
        video,
        "-frames:v",
        "1",
        "-vf",
        part + "scale=%d:-2" % WIDE,
        *how,
        "-",
    )


def parts(video):
    """the whole picture; of a console with two screens, one above the other, each of them alone: a tile would show the
    seam"""
    if not video.startswith(tuple("%s%s/%s/" % (accent.ROOT, ROMS, name) for name in TWO_SCREENS)):
        return ("",)
    size = re.findall(
        rb"\d+",
        run(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            video,
        ),
    )
    return (
        ("crop=iw:ih/2:0:0,", "crop=iw:ih/2:0:ih/2,") if len(size) >= 2 and int(size[1]) > 1.1 * int(size[0]) else ("",)
    )


def worth(data):
    """how much there is to see: many tones and colours, and not a dark page with some words on it. None when it is no
    picture"""
    from PIL import Image, ImageStat

    try:
        small = Image.open(io.BytesIO(data)).convert("RGB").resize((96, 72))
    except (OSError, ValueError):
        return None
    grey = small.convert("L")
    told = ImageStat.Stat(grey)
    dark = sum(grey.histogram()[:18]) / (96 * 72)
    return (
        grey.entropy() * 10
        + min(told.stddev[0], 60) * 0.4
        + len(small.quantize(64).getcolors()) * 0.3
        - dark * 45
        - abs(told.mean[0] - 115) * 0.12
    )


def make(video, scene):
    """is it there now?"""
    # somebody plays: later
    while process.find(process.GAME, 3):
        time.sleep(5)
    long = length(accent.ROOT + video)
    if long < 3 or shutil.disk_usage(accent.ROOT + ROMS).free < ROOM:
        return False
    found = [
        (w, long * at, part)
        for part in parts(accent.ROOT + video)
        for at in MOMENTS
        for w in [worth(picture(accent.ROOT + video, long * at, part, "-f", "image2pipe", "-c:v", "png"))]
        if w is not None
    ]
    data = picture(accent.ROOT + video, *max(found)[1:], "-q:v", "3", "-f", "mjpeg") if found else b""
    if len(data) < 1000:
        return False
    path = accent.ROOT + scene
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)
    return True


def make_all(names):
    lock = process.only_copy("/var/run/forest-scenes.lock")
    if not lock:
        sys.exit("it runs already")
    if hasattr(os, "nice"):
        os.nice(19)
    for name in names or consoles():
        todo = [(v, s) for v, s in games(name) if os.path.exists(accent.ROOT + v) and not there(s)]
        if not todo:
            continue
        with ThreadPoolExecutor(2) as two:
            done = sum(two.map(lambda x: make(*x), todo))
        print("%s: %d of %d" % (name, done, len(todo)), flush=True)


def main(argv):
    if argv[:1] == ["make"]:
        return make_all(argv[1:])
    if argv == ["check"]:
        for name in consoles():
            all_ = games(name)
            if all_:
                print("%-14s %d of %d" % (name, sum(there(s) for _, s in all_), len(all_)))
        return print("shown" if shown() else "not shown")
    if argv not in (["on"], ["off"], ["remove"]):
        sys.exit(__doc__)
    together([lambda: job(argv[0])])


if __name__ == "__main__":
    main(sys.argv[1:])
