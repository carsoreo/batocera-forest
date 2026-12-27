#!/usr/bin/env python3
"""The theme es-theme-retrofix in this look, and back. Run on the box; the menu shows it after its next start:

setup_es.py on      keeps an untouched copy of the files that change, then runs forest_es.py. Also after an update of the theme
setup_es.py off     the theme as it was; a file that you have changed since is kept in /userdata/system/forest-yours first
setup_es.py check   what is there now; changes nothing"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.environ.get("FOREST_ROOT", "")  # goes before every path; the tests use a folder
SYS, NAME = ROOT + "/userdata/system", "es-theme-retrofix"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [HERE, os.path.dirname(HERE)]  # HERE: menu_files.py runs this too, from its own folder
from forest import look, menu_files  # noqa: E402
import choices  # noqa: E402

THEME, COPY, YOURS = ROOT + "/userdata/themes/" + NAME, SYS + "/forest-originals/" + NAME, SYS + "/forest-yours"
# what the owner has edited, while forest_es.py works
ASIDE = COPY + ".edited"
# there while forest_es.py works; and the copy while it is taken away
WORKING, OLD = COPY + ".working", COPY + ".old"
# what forest_es.py wrote: {file: SHA-256}
MADE = SYS + "/menu-theme/files.json"
NO_COPY = "there is no untouched copy of the theme: install the theme again to have its own look"
# folders that collections adds: no part of the theme
LISTS = ("Party Games", "Guitar", "Surprise Me", "Online")
# what collections has there, in green
ART = SYS + "/collections/art/theme"
# 7 MB of its 90
CHANGES = re.compile(
    r"[^/]+|_inc/(system|assets|fonts)/.+|[^/]+/theme\.xml|[^/]+/_inc/marker[^/]*\.png|resources/ubuntu_condensed\.ttf"
)


def taken():
    """what belongs to collections while it is there: also the theme.xml of two of the menu's own lists. The theme, or the
    owner, may have some by those names"""
    names = (n + "/theme.xml" for n in (os.listdir(ART) if os.path.isdir(ART) else ()))
    return {n for n in names if os.path.isfile(ART + "/" + n)}


def files(top):
    """the files of a theme that forest_es.py reads or changes"""
    out, not_its = [], taken()
    for folder, _, names in os.walk(top):
        for name in names:
            path = os.path.relpath(os.path.join(folder, name), top).replace(os.sep, "/")
            if CHANGES.fullmatch(path) and path.split("/")[0] not in LISTS and path not in not_its:
                out.append(path)
    return sorted(out)


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def sha(path):
    data = read(path)
    return data and hashlib.sha256(data).hexdigest()


def put(source, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(source, path + ".new")
    os.replace(path + ".new", path)


# written last, so it says whether the theme is whole
def ours():
    return look.PANEL[1:].lower() in (read(THEME + "/theme.xml") or b"").decode("utf-8", "replace").lower()


def untouched():
    return os.path.isfile(COPY + "/theme.xml") and read(COPY + "/theme.xml") == read(THEME + "/theme.xml")


def state():
    if not os.path.isfile(THEME + "/theme.xml"):
        return "none"
    if ours():
        return "on" if os.path.isdir(COPY) else "no copy"
    # forest_es.py was cut off: some files are ours, and only the copy is whole
    cut = os.path.exists(WORKING) and untouched()
    # new: the theme was updated or installed again
    return "off" if cut or not os.path.isdir(COPY) else "new"


def written():
    """{file: SHA-256} of what forest_es.py wrote the last time"""
    try:
        return json.loads(read(MADE) or "{}")
    except ValueError:
        return {}


def left():
    """what an update of the theme did not bring, such as folders of the owner's own: these files are still as we wrote
    them, and only the copy knows how they were"""
    made = written() if os.path.isdir(COPY) else {}
    return {n for n in files(THEME) if n in made and made[n] == sha(THEME + "/" + n)}


def edited():
    """files of the theme that are neither untouched nor as forest_es.py wrote them. Without a word on that, from an
    earlier version: all that differ"""
    if not ours():
        return []
    made = written()
    return [
        n
        for n in files(THEME)
        if not re.match(r"_inc/assets/forest-", n) and sha(THEME + "/" + n) not in (sha(COPY + "/" + n), made.get(n))
    ]


def yours():
    """what was edited goes to forest-yours, unless it stands in the theme now too; never over an earlier one. Also
    first of all: the last run may have been cut off in the middle"""
    for name in files(ASIDE) if os.path.isdir(ASIDE) else ():
        if sha(ASIDE + "/" + name) == sha(THEME + "/" + name):
            continue
        to = first = "%s/themes/%s/%s" % (YOURS, NAME, name)
        n = 1
        while sha(to) not in (None, sha(ASIDE + "/" + name)):
            n += 1
            to = "%s.%d" % (first, n)
        put(ASIDE + "/" + name, to)
    shutil.rmtree(ASIDE, ignore_errors=True)


def back(keep=True):
    """the untouched files over ours. keep: a file that is neither ours nor untouched goes to forest-yours first"""
    mine = edited() if keep else []
    for name in mine:
        put(THEME + "/" + name, ASIDE + "/" + name)
    for path in files(COPY):
        if sha(THEME + "/" + path) != sha(COPY + "/" + path):
            put(COPY + "/" + path, THEME + "/" + path)
    ours_only()
    if keep:
        yours()
    return len(mine)


def ours_only():
    """away with the pictures that the theme never had"""
    folder = THEME + "/_inc/assets"
    for name in os.listdir(folder) if os.path.isdir(folder) else ():
        if re.fullmatch(r"forest-[a-z-]+\.png(\.new)?", name):
            os.remove(folder + "/" + name)
    shutil.rmtree(THEME + "/_inc/sound/forest", ignore_errors=True)
    font = "resources/ubuntu_condensed.ttf"
    path = THEME + "/" + font
    if (
        os.path.exists(path)
        and not os.path.exists(COPY + "/" + font)
        and sha(path) in (sha(look.font_file()), written().get(font))
    ):
        os.remove(path)
        os.listdir(os.path.dirname(path)) or os.rmdir(os.path.dirname(path))


def on():
    now = state()
    if now == "none":
        sys.exit("the theme %s is not installed: main menu > Updates & Downloads > Themes" % NAME)
    if now == "no copy":
        sys.exit("the theme is changed already and there is no untouched copy of it: install the theme again first")
    if now == "new" or not os.path.isdir(COPY):
        old = left()
        names = [n for n in files(THEME) if n not in old or os.path.isfile(COPY + "/" + n)]
        need = sum(os.path.getsize(THEME + "/" + n) for n in names)
        if shutil.disk_usage(SYS).free < 3 * need:
            sys.exit("not enough room on /userdata: the copy of the theme needs %d MB" % (3 * need >> 20))
        shutil.rmtree(COPY + ".new", ignore_errors=True)
        for name in names:
            put((COPY if name in old else THEME) + "/" + name, COPY + ".new/" + name)
        if hasattr(os, "sync"):
            os.sync()
        forget(COPY + ".new")
    mine = edited()
    for name in mine:
        put(THEME + "/" + name, ASIDE + "/" + name)
    with open(WORKING, "w"):
        pass
    done = subprocess.run(
        [sys.executable, HERE + "/forest_es.py"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if done.returncode:
        back(False)
        yours()
        os.remove(WORKING)
        said = done.stderr.decode("utf-8", "replace").strip().split("\n")[-1]
        sys.exit("this version of the theme is not known, and it is as it was (%s)" % said)
    # edited, and no file that forest_es.py writes: it stays the owner's
    known = os.path.exists(MADE)
    own = {n for n in mine if known and sha(THEME + "/" + n) == sha(ASIDE + "/" + n)}
    made = {
        n: sha(THEME + "/" + n) for n in files(THEME) if n not in own and read(THEME + "/" + n) != read(COPY + "/" + n)
    }
    # what collections has taken over since: what we wrote there is known still, for forget()
    made.update((n, h) for n, h in written().items() if n in taken())
    with open(MADE + ".new", "w") as f:
        json.dump(made, f)
    os.replace(MADE + ".new", MADE)
    os.remove(WORKING)
    yours()
    choices.seen()
    print("done: %d files" % len(made))


def forget(new=None):
    """the untouched copy goes, or a new one takes its place. First each file that is still as we wrote it becomes the
    untouched one: in the theme, and where collections has put what stood there before it, to give it back"""
    kept = "%s/forest-backup/collections/userdata/themes/%s" % (SYS, NAME)
    for name, was in written().items():
        for place in (THEME, kept):
            if os.path.isfile(COPY + "/" + name) and sha(place + "/" + name) == was:
                put(COPY + "/" + name, place + "/" + name)
    shutil.rmtree(OLD, ignore_errors=True)
    os.path.isdir(COPY) and os.replace(COPY, OLD)
    new and os.replace(new, COPY)
    shutil.rmtree(OLD, ignore_errors=True)


def off():
    now = state()
    if now == "new":
        ours_only()
        print("the theme was updated since: it stays as it is")
    elif os.path.isdir(COPY) and now in ("on", "off"):
        kept = back()
        print("done")
        kept and print("%d files that you had changed are in %s" % (kept, YOURS[len(ROOT) :]))
    elif now == "no copy":
        sys.exit(NO_COPY)
    else:
        print("nothing to do")
    forget()
    for path in (MADE, WORKING):
        os.path.exists(path) and os.remove(path)
    try:
        os.rmdir(os.path.dirname(COPY))
    except OSError:
        pass


def mend():
    """the last run was cut off between the two in forget()"""
    os.path.isdir(OLD) and not os.path.isdir(COPY) and os.replace(OLD, COPY)
    yours()


def job(word):
    """off, as one of several things that are done while the menu is closed: it reads the theme when it starts again"""
    if word != "off":
        return menu_files.Job()
    mend()
    now = state()
    if now == "no copy":
        sys.exit(NO_COPY)
    if now in ("none", "off") and not any(map(os.path.exists, (COPY, MADE, WORKING))):
        return menu_files.Job()
    return menu_files.Job(off, said="the theme's own look")


def main(argv):
    if argv in (["on"], ["off"]):
        mend()
    if argv == ["on"]:
        on()
    elif argv == ["off"]:
        off()
    elif argv == ["check"]:
        print(state())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
