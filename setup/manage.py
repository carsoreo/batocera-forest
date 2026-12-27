#!/usr/bin/env python3
"""Forest: add-ons for this box.

  forest                      what is installed, and what is on
  forest update               the newest version; your features, switches and colour stay
  forest add [feature ...]    install more; without a name: a list to choose from
  forest remove [feature ...] take them out, and put back what was there before. Without a name: all of Forest
  forest off <feature ...>    switch off and leave installed;  forest on <feature ...>
  forest colour <colour>      the colour of everything: blue, or "#2A5FB0";  forest colour list
  forest set                  all settings, what they are and what they can be
  forest set clock 24         change one;  "default" as the value takes it back
  forest back                 undo the last install, update or removal

Behind each: --yes asks nothing, --force goes on where a check says no, --dry-run only tells."""

import argparse
import contextlib
import glob
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from typing import NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [TOP, HERE]
import before, choose, install  # noqa: E402
from forest import menu, menu_files, menu_set, process, settings  # noqa: E402

ROOT = os.environ.get("FOREST_ROOT", "")  # goes before every path; the tests use a folder
SYS, SETUP, YOURS, COMMAND = (
    install.SYS,
    install.SYS + "/forest-setup",
    install.SYS + "/forest-yours",
    install.SYS + "/bin/forest",
)
STATE, CURRENT, LINK, LOCK = SETUP + "/state.json", SETUP + "/current", "/usr/bin/forest", "/var/run/forest-setup.lock"
# how it was before the change that is under way, and before the one that is done
NOW, LAST = SETUP + "/before", SETUP + "/last"
WAITING = SETUP + "/waiting.json"  # what is to be done when the menu's file manager is closed
KNOWN, TRIED = range(42, 45), (42,)  # versions of Batocera
FREE = 60  # MB
SHARED = "shared"
heard = []  # a signal came where nothing may stop
last = []  # what is said at the very end, where it is read
SIGNALS = [getattr(signal, s) for s in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, s)]


class More(NamedTuple):
    """what the installer on the box knows of a feature beside its files"""

    about: str  # in the list to choose from
    needs: tuple = ()  # other features
    wants: str = ""  # what it needs from the owner; said once, after the install
    makes: tuple = ()  # files its programs write, with * for any name: they go with it
    yours: tuple = ()  # what the owner has put in or made with it: it stays, and is named


MORE = {
    "quick-panel": More(
        "Home + minus holds the game: save, volume, quit", makes=(SYS + "/cache/quick-panel-muted.json",)
    ),
    "sleep-timer": More("Quits the game after 15, 30 or 60 minutes", ("quick-panel",)),
    "controls-card": More("The console's buttons on your pad, while a game loads", makes=(SYS + "/forest-pad",)),
    "controller-check": More("Asks for a controller when none is awake; players 1 to 4", ("controls-card",)),
    "game-start": More("A page with the game's logo while it loads"),
    "game-close": More("A page with the game's logo while it closes", yours=(SYS + "/game-close/quit-files",)),
    "achievement-card": More("How many achievements a game has, after it", makes=(SYS + "/achievement-card.json",)),
    "song-card": More("The song that plays in the games menu", makes=()),
    "game-saver": More(
        "A screensaver of your games' videos",
        wants="it shows the videos that the menu's scraper has downloaded. The menu's own screensaver is set to \"black\": this one plays over it",
    ),
    "online": More(
        "Slippi, Project+ and Brawlback as entries with pictures",
        needs=("collections",),
        wants="it starts programs that you have put on the box: docs/features.md on Forest's page",
    ),
    "collections": More(
        "Lists: Continue Playing, Party Games, Guitar, Surprise Me",
        makes=(SYS + "/collections/painted.json",),
        yours=(SYS + "/collections/party-own.json", SYS + "/collections/taken-out.json"),
        wants='Surprise Me, and most of Party Games, come from your own lists named "Best of ...", else from your favourites or what is rated well',
    ),
    "unlocked": More(
        "Party games with everything open, and a save of their own",
        needs=("collections",),
        yours=(
            "/userdata/saves/dolphin-emu/GC-party",
            "/userdata/saves/dolphin-emu/Wii-party",
            "/userdata/saves/n64-party",
        ),
    ),
    "menu-theme": More(
        "One look for the menu, on the theme es-theme-retrofix",
        makes=tuple(SYS + "/menu-theme/" + n for n in ("built.json", "files.json", "choices.json")),
    ),
    "achievement-sync": More(
        "Achievements of more consoles, for the screensaver",
        wants="your Web API Key from retroachievements.org as the only line of /userdata/system/achievement-sync/key",
        makes=(SYS + "/achievement-sync/games.json",),
        yours=(SYS + "/achievement-sync/key",),
    ),
    "year-in-games": More("What you played this year, as a show. Keeps a play log", yours=(SYS + "/play-log/*",)),
    "steam-games": More(
        "Steam games as entries of their own, with a loading screen",
        wants="needs Steam from the Flatpak store (F1, then Applications) and your sign-in there. Each game that is installed in Steam gets its entry by itself",
        makes=tuple(SYS + "/steam-games/" + n for n in ("entries.json", "entries.json.time", "quiet")),
        yours=(SYS + "/backups/steam-*.vdf",),
    ),
    "guitar-pads": More(
        "Guitar Hero II and 3 with a guitar",
        wants='for a guitar that shows up as "RedOctane Guitar Hero X-plorer": docs/pads.md on Forest\'s page',
    ),
    "pads": More(
        "Remote and Nunchuk for Wii games, on one pad",
        wants="which Wii game uses which profile is set with /userdata/system/pads/wii_games.py: docs/pads.md on Forest's page",
        yours=(install.DOLPHIN + "/* Nunchuk.ini",),
    ),
    "chd": More(
        "Smaller PS1, PS2 and PSP discs",
        wants="nothing is converted until you run it: docs/features.md on Forest's page",
        yours=(SYS + "/chd/*", "/userdata/chd-originals"),
    ),
    "rvz": More(
        "Smaller GameCube and Wii discs",
        wants="needs DolphinTool.exe, from Dolphin for Windows, in /userdata/system/dolphintool: docs/features.md on Forest's page",
        makes=(SYS + "/rvz/lock",),
        yours=(SYS + "/rvz/keep.txt", SYS + "/rvz/gamecube", SYS + "/rvz/wii", "/userdata/rvz-originals"),
    ),
}
# of the shared module: these go with the last feature. Not menu_set.STATE: that program takes it away itself, and a
# copy of it that comes back would say that all is set
COMMON = (SYS + "/achievement-counts.json", SYS + "/achievement-counts.json.lock")
CHOSEN = SYS + "/forest.json"  # what you have chosen, also for the other projects of Forest: it stays
# what has to be run on the box beside copying files: (feature, program, word). Each says "nothing to do" when that is
# so. They may close the menu for some seconds
SET = "/forest/menu_set.py"  # the menu's own settings that a feature needs
ENTRY = "/year-in-games/entry.py"  # its row in the list of Ports
START = (
    ("menu-theme", "/menu-theme/setup_es.py", "on"),
    ("collections", "/collections/lists.py", "on"),
    ("online", "/collections/lists.py", "on"),
    *((n, SET, "on") for n in menu_set.NEEDS),
    ("year-in-games", ENTRY, "on"),
    ("steam-games", "/steam-games/entries.py", "later"),
)
# those that close the menu
CLOSES = "/collections/lists.py", "/menu-theme/scenes.py", "/menu-theme/choices.py", SET, ENTRY
THEME_OFF = "/menu-theme/setup_es.py", "off"  # see closes()
# the lists' pictures, which are copied green, in the chosen colour
# these have settings in Batocera's menu: menu-theme/choices.py
IN_MENU = "game-start", "game-close", "steam-games", "game-saver", "quick-panel", "sleep-timer"
PAINT = ("collections", "/collections/paint.py", "again")
END = (
    ("unlocked", "/unlocked/unlocked.py", "stop"),
    ("steam-games", "/steam-games/entries.py", "remove"),
    *((n, SET, "off=" + n) for n in menu_set.NEEDS),
    ("year-in-games", ENTRY, "remove"),
    ("collections", "/collections/lists.py", "remove"),
    ("menu-theme", "/menu-theme/choices.py", "remove"),
    ("menu-theme", "/menu-theme/scenes.py", "remove"),
    # last, and in the same closing: the menu reads the theme when it starts again
    ("menu-theme", *THEME_OFF),
)
MARK = '# Forest: finds the command "forest". "forest remove" takes these two lines out\n'
LINES = MARK + "case :$PATH: in *:/userdata/system/bin:*) ;; *) PATH=$PATH:/userdata/system/bin ;; esac\n"
# a shell that signs in reads the first of these, any other one .bashrc
SHELLS = (".bash_profile", ".bash_login", ".profile")
# files of the owner in which only some lines are ours
OWNERS = (*install.OLD, *(SYS + "/" + n for n in (".bashrc", *SHELLS)))
WRAPPER = """#!/bin/sh
# Forest: add-ons for this box. "forest help" says what it can do
S=${FOREST_ROOT:-}/userdata/system/forest-setup
n=; [ ! -f "$S/current" ] || read -r n < "$S/current"
[ -n "$n" ] && [ -f "$S/$n/setup/manage.py" ] || { echo "Forest is not whole. Run the line that installed it once more." >&2; exit 1; }
exec python3 -I -B "$S/$n/setup/manage.py" "$@"
"""


# ---- small things


def real(path):
    return ROOT + path


def say(*words):
    """a terminal that is gone must not stop what is under way"""
    try:
        print(*words, flush=True)
    except OSError:
        pass


def read(path):
    try:
        with open(real(path), "rb") as f:
            return f.read()
    except OSError:
        return None


def write(path, data, mode=None):
    """whole, then moved over the old one. A link stays a link"""
    path = os.path.realpath(real(path))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if mode is None:
        mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
    with open(path + ".new", "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(path + ".new", mode)
    except OSError:
        pass  # a drive that knows no modes
    os.replace(path + ".new", path)


def sha(path):
    data = read(path)
    return None if data is None else hashlib.sha256(data).hexdigest()


def shipped(mine):
    return hashlib.sha256(install.here(mine)).hexdigest()


def found(patterns):
    return sorted({p[len(ROOT) :] for x in patterns for p in glob.glob(glob.escape(ROOT) + x)})


def version():
    with open(TOP + "/VERSION") as f:
        return f.read().strip()


def of(feature):
    return feature.files + feature.painted


def by_hand(feature):
    """the pictures that take the chosen colour, and that the owner has changed: neither green, as new or as here
    before, nor as paint.py wrote them"""
    try:
        made = json.loads(read(SYS + "/collections/painted.json") or "{}")
    except ValueError:
        made = {}
    green = {mine: sha(there) for mine, there in feature.files}
    return [
        p
        for mine, p in feature.painted
        if sha(p) not in (None, green.get(mine), made.get(p), shipped(mine) if mine else None)
    ]


def coloured():
    return os.path.exists(real(CHOSEN))


@contextlib.contextmanager
def deaf():
    """nothing stops what is inside: a program that has closed the games menu has to open it again. Not SIG_IGN: what we
    start would inherit that, and a service could not be stopped any more"""
    old = {s: signal.signal(s, lambda *_: heard.append(1)) for s in SIGNALS}
    try:
        yield
    finally:
        for s, how in old.items():
            signal.signal(s, how)


def ask(text, yes):
    """is there somebody who says no? Without a terminal nobody is asked"""
    if yes or not sys.stdin.isatty():
        return True
    try:
        return input(text + " [Y/n] ").strip().lower() in ("", "y", "yes")
    except EOFError:
        return False


# ---- may it be here?


def batocera():
    """(42, "42 2025/10/12 09:32"); 0 when it is not known"""
    text = (read("/usr/share/batocera/batocera.version") or b"").decode("utf-8", "replace").strip()
    m = re.match(r"\d+", text)
    return int(m.group()) if m else 0, text


def wayland():
    """the image for newer processors draws in another way: our windows cannot lie over a game there"""
    return (
        process.find((b"labwc", b"sway"), 1) is not None
        or re.search(r"v3|zen3", (read("/usr/share/batocera/batocera.arch") or b"").decode("utf-8", "replace"))
        is not None
    )


def problems():
    """a line for each thing that is not as it has to be"""
    out, (number, text) = [], batocera()
    if number not in KNOWN:
        out.append("Batocera %s: Forest knows %d to %d" % (text or "of an unknown version", KNOWN[0], KNOWN[-1]))
    if wayland():
        out.append("this image of Batocera uses Wayland: Forest needs the x86_64 one, which uses X11")
    for name, test in (
        ("PyQt5", "from PyQt5 import QtCore, QtGui, QtWidgets"),
        ("evdev", "import evdev"),
        ("Pillow", "from PIL import Image"),
    ):
        if subprocess.run(
            [sys.executable, "-P", "-c", test],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode:
            out.append("Python has no %s here" % name)
    free = shutil.disk_usage(real("/userdata")).free >> 20
    if free < FREE:
        out.append("%d MB free on /userdata: Forest needs %d" % (free, FREE))
    return out


def allowed(force):
    bad = problems()
    for line in bad:
        say("-", line)
    if bad and not force:
        sys.exit(
            "Nothing was changed." + (" --force goes on all the same." if not any("free on" in b for b in bad) else "")
        )
    if batocera()[0] in KNOWN and batocera()[0] not in TRIED:
        say("Batocera %d: made for it, but tried on %s only." % (batocera()[0], ", ".join(map(str, TRIED))))


def idle(force):
    if not force and process.busy():
        sys.exit("A game or Kodi is running. Leave it first; nothing was changed.")


def alone():
    """one at a time; the lock goes with the program"""
    import fcntl

    os.makedirs(os.path.dirname(real(LOCK)), exist_ok=True)
    f = open(real(LOCK), "a")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("Forest is being installed or changed already, in another window.")
    return f


# ---- the features as they fit this box


def table():
    """({name: feature with the files that make sense here}, {name: why it cannot be here})"""
    return install.fitted(install.Here(ROOT))


def with_needs(names):
    """in the order of the table"""
    out = set(names)
    for name in names:
        out |= set(with_needs(MORE.get(name, More("")).needs))
    return [n for n in install.FEATURES if n in out]


def along():
    return {n: [x for x in with_needs([n]) if x != n] for n in install.FEATURES}


def load():
    try:
        said = json.loads(read(STATE) or "null")
    except ValueError:
        said = None
    return said if isinstance(said, dict) and isinstance(said.get("features"), dict) else None


def adopted(features):
    """what install.py has put here from a PC is known by its files"""
    files = {name: install.known_by(f) for name, f in features.items()}
    return {
        name: {"files": {}} for name, its in files.items() if 2 * sum(os.path.exists(real(p)) for p in its) > len(its)
    }


def installed(state, features):
    """the features on this box: ours, and those that came from a PC, also since"""
    if state is None:
        return adopted(features)
    return {
        **state["features"],
        **{
            n: x
            for n, x in adopted(features).items()
            if n not in state["features"] and os.path.isdir(real(install.BACKUP + "/" + n))
        },
    }


# ---- a change


class Change:
    """from the features that are here to those that are wanted. Nothing is touched before go()"""

    def __init__(self, want, source=None, server=None, everything=False):
        self.box, (self.features, self.cannot) = install.Here(ROOT), table()
        self.begun = []  # steps of END that have changed something, or may have
        self.state, self.everything, self.source = load(), everything, source
        self.server = server
        self.fresh = self.state is None
        self.had = installed(self.state, self.features)
        self.common = install.shared()
        self.want = [n for n in install.FEATURES if n in want]
        self.gone = [n for n in reversed(list(self.had)) if n not in self.want]
        # {feature: {file: SHA-256 as we wrote it}}
        self.known = {
            SHARED: (self.state or {}).get("shared", {}),
            **{n: x.get("files", {}) for n, x in self.had.items()},
        }
        # files of ours that the owner has changed and that stay; those to copy first; {feature: files that change}
        self.paint = False
        self.leave, self.copy, self.new = {}, [], {}
        for name in self.names():
            feature, rows, last = self.of(name), [], self.known.get(name, {})
            kept = "%s/%s" % (install.BACKUP, name)
            added = (read(kept + "/added") or b"").decode("utf-8", "surrogateescape").split("\n")
            for mine, there in feature.files:
                now, ship, was = sha(there), shipped(mine), last.get(there)
                if now == ship:
                    continue
                if now and was and now != was and was == ship:
                    self.leave.setdefault(name, {})[there] = was
                    continue
                if now and now != was and (was or there in added or os.path.exists(real(kept + there))):
                    self.copy.append(there)
                rows.append(there)
            renewed = {mine for mine, there in feature.files if there in rows}
            again = [p for mine, p in feature.painted if mine in renewed]
            self.copy += [p for p in by_hand(feature) if p in again]
            missing = [p for _, p in feature.painted if sha(p) is None]
            rows += missing
            self.paint |= bool(again or missing) and coloured()
            # its service is not on yet, or its old lines are in custom.sh
            more = feature.service and any(
                not x.startswith("/") for found in install.compare(self.box, feature) for x in found
            )
            if rows or more:
                self.new[name] = rows
        for name in self.gone:
            self.copy += [p for p, was in self.known[name].items() if sha(p) not in (None, was)] + by_hand(
                self.away(name)
            )
        if everything:
            self.copy += [p for p, was in self.known[SHARED].items() if sha(p) not in (None, was)]

    def names(self):
        return [SHARED, *self.want] if self.want else []

    def of(self, name):
        return self.common if name == SHARED else self.features[name]

    def short(self, name):
        """the feature without the files that the owner has changed"""
        return self.of(name)._replace(
            files=tuple(r for r in self.of(name).files if r[1] not in self.leave.get(name, {}))
        )

    def away(self, name):
        """a feature that goes; one that this version does not have any more, by what was written down of it"""
        x = self.had.get(name, {})
        return self.features.get(name) or install.Feature(
            tuple(("", p) for p in x.get("files", {})), service=x.get("service", ""), runs=x.get("runs", "")
        )

    def orphans(self):
        return {
            n: [p for p in self.known.get(n, {}) if p not in {q for _, q in self.of(n).files}] for n in self.names()
        }

    def tell(self):
        """what would happen; False when that is nothing"""
        lines = []
        for name in self.want:
            if name not in self.had:
                lines.append("  new       " + name)
            elif name in self.new:
                lines.append("  changes   %s (%d files)" % (name, len(self.new[name])))
        if SHARED in self.new and self.had:
            lines.append("  changes   what they share (%d files)" % len(self.new[SHARED]))
        lines += ["  goes      " + n for n in self.gone] + [
            "  goes      %s: %s" % (n, p) for n, ps in self.orphans().items() for p in ps
        ]
        lines += ["  stays     %s: you have changed it" % p for ps in self.leave.values() for p in ps] + [
            "  copied    to %s first: %s" % (YOURS, p) for p in self.copy
        ]
        for line in lines:
            say(line)
        return bool(lines)

    def touched(self):
        """every file that go() may change"""
        out = [STATE, CURRENT, COMMAND, LINK, *self.owners()]
        for name in self.names():
            out += [p for _, p in of(self.of(name))]
        for files in self.known.values():
            out += files
        gone = [*self.gone, SHARED] if self.everything else self.gone
        for name in gone:
            out += [p for _, p in of(self.common if name == SHARED else self.away(name))] + [
                p[len(ROOT) :] for x in found(self.made(name)) for p in before.files_in(real(x))
            ]
        return out

    def owners(self):
        """{file: which of OWNERS it is}: where a link leads"""
        return {os.path.realpath(real(p))[len(os.path.realpath(ROOT)) if ROOT else 0 :]: p for p in OWNERS}

    def writes(self):
        """{file: SHA-256}: what go() leaves in our own files; None for one that goes"""
        gone = {p: None for name in self.gone for _, p in of(self.away(name))}
        return {**gone, **{there: shipped(mine) for name in self.names() for mine, there in of(self.of(name))}}

    def made(self, name):
        return [*(COMMON if name == SHARED else MORE.get(name, More("")).makes), "%s/%s.off" % (SYS, name)]

    def services(self):
        return sorted(
            {
                s
                for s in [f.service for f in install.FEATURES.values()]
                + [x.get("service", "") for x in self.had.values()]
                if s
            }
        )

    def go(self, what):
        """all of it or nothing"""
        with whole(self, what):
            self.end()
            for path in self.copy:
                keep(path)
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                for name in self.gone:
                    install.undo(self.box, name, self.away(name))
                if self.everything:
                    install.undo(self.box, SHARED, self.common)
                for name in [*self.gone, *([SHARED] if self.everything else [])]:
                    self.clean(name)
                with contextlib.suppress(OSError):
                    os.rmdir(real(install.BACKUP))
                for name, paths in self.orphans().items():
                    for path in paths:
                        drop(name, path)
                if self.want:
                    install.install(
                        self.box, self.want, {n: self.short(n) for n in self.want}, self.short(SHARED), paint=False
                    )
            if self.want:
                self.settle(what, log.getvalue())
            else:
                uncommand((self.state or {}).get("command"))
                [os.remove(real(p)) for p in (STATE, CURRENT) if os.path.exists(real(p))]
        prune()
        restart(
            self.box,
            [self.of(n).service for n in self.want if self.of(n).service and (n in self.new or SHARED in self.new)],
        )
        start(self.steps())

    def todo(self):
        return [tuple(s) for s in (self.state or {}).get("todo", []) if s[0] in self.want]

    def steps(self):
        """what is left to run when the files are there"""
        again = {"collections"} if "online" in self.gone else set()  # its list goes too
        if (set(self.want) ^ set(self.had)) & set(IN_MENU):
            again.add("menu-theme")  # their rows in Batocera's menu come or go
        return once(
            [PAINT] * self.paint
            + [s for s in START if s[0] in self.want and (s[0] in self.new or s[0] not in self.had or s[0] in again)]
            + self.todo()
        )

    def ends(self):
        # these at once: the menu closes for each
        out = [s for s in END if s[0] in self.gone and os.path.exists(real(SYS + s[1]))]
        sets = [s for s in out if s[1] == SET]
        return [
            s if s[1] != SET else (s[0], SET, "off=" + ",".join(x[0] for x in sets))
            for s in out
            if s[1] != SET or s is sets[0]
        ]

    def mark(self):
        """first of all, on the disk: what has to be started again if the end does not come. Our files are put back from
        a copy, the lists and the theme are not"""
        state = load()
        again = once(s for s in START if s[0] in self.gone) if self.ends() else []
        if state and again:
            write(
                STATE,
                json.dumps(
                    {**state, "todo": list(dict.fromkeys([*map(tuple, state.get("todo", [])), *again]))}, indent=1
                ).encode(),
            )
        return bool(again)

    def end(self):
        """what has to be undone while the programs are still there"""
        for some in at_once(self.ends()):
            heard.clear()
            self.begun += some
            code, said = run(some)
            if code == menu_files.NOTHING:
                self.begun = [s for s in self.begun if s not in some]
            if code or heard:
                raise SystemExit("%s: %s" % (some[0][0], said) if code else "it was stopped")

    def owed(self):
        """what has to be started again when all is put back. The theme only when it was taken away: "on" would write over
        what the owner has edited there"""
        off = any(tuple(s[1:]) == THEME_OFF for s in self.begun)
        before_it = [tuple(s) for s in (self.state or {}).get("todo", [])]
        return once(before_it + [s for s in START if s[0] in self.gone and (off or s[1] != THEME_OFF[0])])

    def renew(self):
        """nothing differs: only the installer itself is the new one. "forest back" goes on meaning the last real
        change"""
        command()
        write(
            STATE,
            json.dumps(
                {
                    **self.state,
                    "from": self.source or self.state.get("from", ""),
                    "server": self.state.get("server", "") if self.server is None else self.server,
                },
                indent=1,
            ).encode(),
        )
        if os.path.dirname(TOP) == real(SETUP):
            write(CURRENT, (os.path.basename(TOP) + "\n").encode())
        prune()

    def clean(self, name):
        """what the feature's programs have written, and their compiled copies"""
        for path in found(self.made(name)):
            os.remove(real(path))
            before.tidy(os.path.dirname(real(path)), real(SYS))
        for path in [p for _, p in of(self.away(name) if name != SHARED else self.common)]:
            before.tidy(os.path.dirname(real(path)), real(SYS))
        for folder in {SYS + "/forest" if name == SHARED else SYS + "/" + name} | {
            os.path.dirname(p) for _, p in self.away(name).files if p.startswith(SYS + "/" + name + "/")
        }:
            shutil.rmtree(real(folder) + "/__pycache__", ignore_errors=True)
            before.tidy(real(folder), real(SYS))

    def settle(self, what, log):
        """the command, and what we have to know the next time"""
        rows = lambda n: {**{p: s for p, s in ((p, sha(p)) for _, p in self.of(n).files) if s}, **self.leave.get(n, {})}
        tree = os.path.basename(TOP)
        old = self.state or {}
        state = {
            "version": version(),
            "from": self.source or old.get("from", ""),
            "server": old.get("server", "") if self.server is None else self.server,
            "shared": rows(SHARED),
            "todo": self.steps(),
            "features": {
                n: {"files": rows(n), "service": self.features[n].service, "runs": self.features[n].runs}
                for n in self.want
            },
        }
        state["command"] = command() or old.get("command", "")
        write(SETUP + "/log", (what + "\n" + log).encode("utf-8", "replace"))
        write(STATE, json.dumps(state, indent=1).encode())
        if os.path.dirname(TOP) == real(SETUP):
            write(CURRENT, (tree + "\n").encode())


@contextlib.contextmanager
def whole(change, what):
    """what is inside happens whole or not at all, whether it fails, is stopped, loses its terminal, or the box is
    switched off"""
    newer_word()
    was, box = before.Before(real(NOW), ROOT), change.box
    enabled = box.enabled()
    marked = False

    def stop(*_):
        raise SystemExit("it was stopped")

    old = {s: signal.signal(s, stop) for s in SIGNALS}
    try:
        try:
            marked = change.mark()
            was.take(
                change.touched(),
                [install.BACKUP],
                what=what,
                had=list(change.had),
                names=[SHARED, *dict.fromkeys([*change.had, *change.want])],
                wrote=change.writes(),
                ours=list(change.writes()),
                services=[s for s in change.services() if s in enabled],
                all_services=change.services(),
                owners=change.owners(),
            )
            yield
            before.sync()
            with deaf():
                was.note(wrote={path: sha(path) for path, _ in was.said()["files"]})
                was.keep_as(real(LAST))
        except BaseException as e:
            with deaf():
                say("It did not work: %s" % (str(e).split(";")[0] or type(e).__name__))
                undone(box, was)
                if marked:
                    start(change.owed(), quiet=True)
            sys.exit("Everything is as it was before.")
    finally:
        for s, how in old.items():
            signal.signal(s, how)


def todo_now():
    return [tuple(s) for s in (load() or {}).get("todo", [])]


def plain(path, data):
    """one of the owner's own files, custom.sh or what a shell reads, without the lines that we put into it or take
    out"""
    text = (data or b"").decode("utf-8", "surrogateescape").replace(LINES, "")
    for old in [f.old for f in install.FEATURES.values() if f.old and path in install.OLD]:
        with contextlib.suppress(SystemExit):
            text = install.with_block(text, old, "") if install.split(text, old)[1] else text
    return text.strip().replace("#!/bin/bash", "", 1).strip()


def owners(was):
    """before the way back: what the owner has done since is not ours to undo. Gives the files to leave as they are, and
    copies the others that he has changed"""
    said, leave = was.said(), set()
    painted = {p for f in install.FEATURES.values() for _, p in f.painted}
    drawn = [p for f in table()[0].values() for p in by_hand(f)]
    # what was there before Forest: a removal that was cut off has put some of it in its place already
    first = [
        was.kept(n) or read(path)
        for n, (path, there) in enumerate(said["files"])
        if path.startswith(install.BACKUP + "/")
    ]
    for n, (path, there) in enumerate(said["files"]):
        now = read(path)
        if path in said["owners"]:
            then = was.kept(n)
            file = said["owners"][path]
            # it is back already, or only our lines differ
            if there is True and then is None or plain(file, now) == plain(file, then):
                continue
            leave.add(path)
            if now and LINES.encode() in now and LINES.encode() not in (then or b""):
                write(path, now.replace(LINES.encode(), b""))
            if (
                then
                and file in install.OLD
                and plain(file, then)
                != then.decode("utf-8", "surrogateescape").strip().replace("#!/bin/bash", "", 1).strip()
            ):
                write(YOURS + path[len("/userdata") :] + ".before", then)
                say("%s: you have changed it since, so it stays. How it was before is in %s" % (path, YOURS))
        elif now is None or path not in said["ours"] or there is True and was.kept(n) is None:
            continue  # gone, or none of our features' files, or back already
        elif (
            path in drawn
            if path in painted
            else sha(path) != said["wrote"].get(path) and now != was.kept(n) and now not in first
        ):
            keep(path)
    return leave


def undone(box, was):
    """back to what the copy says, services too"""
    # it ended before anything was changed
    if not was.there():
        shutil.rmtree(was.folder + ".new", ignore_errors=True)
        return None
    said = was.said()
    services = said["all_services"]
    with contextlib.suppress(SystemExit):
        halt(box, services)
    # came from a PC since
    kept = real(install.BACKUP)
    others = [
        install.BACKUP + "/" + n for n in (os.listdir(kept) if os.path.isdir(kept) else ()) if n not in said["names"]
    ]
    was.back(owners(was), others)
    with contextlib.suppress(SystemExit):
        on = box.enabled()
        for s in services:
            if (s in on) != (s in said["services"]):
                box.sh("batocera-services %s %s > /dev/null\n" % ("enable" if s in said["services"] else "disable", s))
        restart(box, services)
    return said


def mend(box):
    """the last change was cut off: the box was switched off, or the program was killed"""
    was = before.Before(real(NOW), ROOT)
    if was.there():
        said = undone(box, was)
        say("The last run was cut off (%s). What it had changed is put back." % said["what"])
        start(todo_now(), quiet=True)
    shutil.rmtree(real(NOW), ignore_errors=True)
    shutil.rmtree(real(NOW) + ".new", ignore_errors=True)


def keep(path):
    """a file that the owner has changed: a copy that no update and no removal touches. Gives where it is"""
    to = YOURS + path[len("/userdata") :]
    n = 1
    while sha(to) not in (None, sha(path)):
        n += 1
        to = "%s%s.%d" % (YOURS, path[len("/userdata") :], n)
    if sha(to) is None:
        os.makedirs(os.path.dirname(real(to)), exist_ok=True)
        before.copy(real(path), real(to))
    return to


def drop(feature, path):
    """a file that this version does not have any more"""
    kept = "%s/%s" % (install.BACKUP, feature)
    added = (read(kept + "/added") or b"").split(b"\n")
    name = path.encode("utf-8", "surrogateescape")
    if os.path.lexists(real(kept + path)):
        before.move(real(kept + path), real(path))
        before.tidy(os.path.dirname(real(kept + path)), real(install.BACKUP))
    elif name in added and os.path.lexists(real(path)):
        os.remove(real(path))
        before.tidy(os.path.dirname(real(path)), real("/userdata"))
    if name in added:
        write(kept + "/added", b"\n".join(x for x in added if x != name))


# ---- services, and the programs that have to be run once


def halt(box, services):
    box.sh(
        "".join(
            '[ ! -f "$R"%s/%s ] || bash "$R"%s/%s stop < /dev/null > /dev/null 2>&1 || :\n'
            % ((install.SERVICES, s) * 2)
            for s in services
        )
    )


def restart(box, services):
    """those that are on, as Batocera does it at boot; they outlive this terminal"""
    on = box.enabled()
    mine = [s for s in services if s in on and os.path.exists(real(install.SERVICES + "/" + s))]
    if not mine:
        return
    halt(box, mine)
    box.sh(
        "sleep 1\n"
        + "".join(
            'setsid bash "$R"%s/%s start < /dev/null > /dev/null 2>&1 || :\n' % (install.SERVICES, s) for s in mine
        )
    )


def closes(step):
    """does it close the menu? Of the theme's program only "off", which until 0.6.0 did not: an update runs the one that is
    on the box"""
    return step[1] in CLOSES or tuple(step[1:]) == THEME_OFF and b"\ndef job(" in (read(SYS + step[1]) or b"")


def at_once(steps):
    """[[step, ...]]: those that close the menu and come one after the other are done in one closing"""
    out = []
    for s in steps:
        out[-1].append(s) if out and closes(s) and closes(out[-1][0]) else out.append([s])
    return out


def run(steps):
    """(its exit code, 0 when it worked; its last line)"""
    words = [w for s in steps for w in (real(SYS + s[1]), s[2])]
    # out of the reach of a Ctrl-C
    with deaf():
        done = subprocess.run(
            [sys.executable, *([real(SYS + "/forest/menu_files.py")] if len(steps) > 1 else []), *words],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={**os.environ, "HOME": real(SYS)},
            start_new_session=True,
        )
    said = [x for x in done.stdout.decode("utf-8", "replace").split("\n") if x.strip()]
    return done.returncode, said[-1].strip() if said else "exit %d" % done.returncode


def once(steps):
    """two features may need the same program run"""
    seen = {}
    for s in steps:
        seen.setdefault((s[1], s[2]), tuple(s))
    return list(seen.values())


def start(steps, quiet=False):
    """run them, and keep in mind those that did not work: the next change tries them again. While the menu waits for
    its file manager, what has to close the menu comes after that"""
    steps = once(steps)
    late = [s for s in steps if closes(s) and os.path.exists(real(SYS + s[1]))] if menu_files.held() else []
    steps = [s for s in steps if s not in late]
    left = []
    if steps and not quiet:
        say("The games menu may close for some seconds.")
    for some in at_once(s for s in steps if os.path.exists(real(SYS + s[1]))):
        code, said = run(some)
        if code:
            left += some
            say("%s: %s" % (", ".join(dict.fromkeys(s[0] for s in some)), said))
    state = load()
    if state and [tuple(s) for s in state.get("todo", [])] != left + late:
        write(STATE, json.dumps({**state, "todo": left + late}, indent=1).encode())
    if left:
        say('The rest is installed. "forest update" tries this again.')
    if late:
        afterwards([], quiet)


def waiting():
    """what forest has to do when the menu's file manager is closed, as words behind the command; [] nothing"""
    try:
        said = json.loads(read(WAITING) or "[]")
    except ValueError:
        said = []
    return said if isinstance(said, list) else []


def newer_word():
    """a removal that still waited is not meant any more: what comes now takes its place"""
    with contextlib.suppress(FileNotFoundError):
        os.remove(real(WAITING))


def someone_waits():
    """is afterwards() still there, to go on by itself?"""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        words = [w.decode("utf-8", "replace") for w in process.words(pid) if w]
        if (
            len(words) > 1
            and words[-1] == "after"
            and re.fullmatch(re.escape(real(SETUP)) + r"/[^/]+/setup/manage\.py", words[-2])
        ):
            return True
    return False


def until():
    """what after() waits for"""
    if menu_files.held():
        return "Close the menu's file manager, and the terminal in it. Then this is done by itself"
    return "This is done by itself when no game and no Kodi is open"


def afterwards(words=(), quiet=False):
    """the menu cannot close while its file manager is open, and this terminal may be in there: go on when that is
    closed. words: what forest has to do then; none: what is left to do"""
    write(WAITING, json.dumps(list(words)).encode()) if words else newer_word()
    subprocess.Popen(
        [sys.executable, "-I", "-B", real("%s/%s/setup/manage.py" % (SETUP, current())), "after"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    if not quiet:
        last.append(
            "Now close this window and the file manager: the games menu then closes for some seconds, and the rest is done by itself."
        )


def after():
    import time

    end = time.monotonic() + 6 * 3600
    while (menu_files.held() or menu_files.busy()) and time.monotonic() < end:
        time.sleep(1)
    if menu_files.held():
        return
    # the one that asked for this, or another change, is not at its end yet
    for _ in range(60):
        try:
            lock = alone()
            break
        except SystemExit:
            time.sleep(1)
    else:
        return
    words = waiting()
    if words:
        os.remove(real(WAITING))
        lock.close()
        main(words)
        return
    mend(install.Here(ROOT))
    start(todo_now(), quiet=True)


def in_the_way(change):
    return menu_files.held() and any(map(closes, change.ends()))


# ---- the command


def shells():
    """the files that a shell reads when it starts"""
    return [
        SYS + "/.bashrc",
        next((SYS + "/" + n for n in SHELLS if os.path.exists(real(SYS + "/" + n))), SYS + "/" + SHELLS[-1]),
    ]


def command():
    """ "forest", in every shell from the next one on, and in this one: /usr is empty again after a restart, home is
    not. Gives where a command of that name went which the owner had"""
    theirs = keep(COMMAND) if b"forest-setup" not in (read(COMMAND) or b"forest-setup") else ""
    write(COMMAND, WRAPPER.encode(), 0o755)
    for path in shells():
        text = read(path) or b""
        if MARK.encode() not in text:
            write(path, text + (b"\n" if text and not text.endswith(b"\n") else b"") + LINES.encode())
    with contextlib.suppress(OSError):
        if not os.path.lexists(real(LINK)):
            os.symlink(COMMAND, real(LINK))
    return theirs


def uncommand(theirs=""):
    for path in (SYS + "/" + n for n in (".bashrc", *SHELLS)):
        text = read(path)
        if text is None or LINES.encode() not in text:
            continue
        text = text.replace(LINES.encode(), b"")
        if text.strip():
            write(path, text)
        else:
            os.remove(real(path))
    if b"forest-setup" in (read(COMMAND) or b""):
        os.remove(real(COMMAND))
        before.tidy(os.path.dirname(real(COMMAND)), real(SYS))
    if theirs and os.path.exists(real(theirs)) and not os.path.exists(real(COMMAND)):
        before.move(real(theirs), real(COMMAND))
        before.tidy(os.path.dirname(real(theirs)), real(SYS))
    unlink()


def unlink():
    with contextlib.suppress(OSError):
        if (
            os.path.islink(real(LINK))
            and os.readlink(real(LINK)) == COMMAND
            and b"forest-setup" not in (read(COMMAND) or b"")
        ):
            os.remove(real(LINK))


def current():
    return (read(CURRENT) or b"").decode("utf-8", "replace").strip()


def prune():
    """older versions, but for the one that "forest back" needs, and what a download left that was cut off. The number
    at the end is that of the program that made it: one that still runs is another setup, which has not come to its turn
    yet"""
    keep_these = {current()}
    was = before.Before(real(LAST), ROOT)
    if was.there():
        for n, (path, there) in enumerate(was.said()["files"]):
            if path == CURRENT and there:
                with open("%s/%d" % (was.folder, n)) as f:
                    keep_these.add(f.read().strip())
    for name in os.listdir(real(SETUP)) if os.path.isdir(real(SETUP)) else ():
        m = re.fullmatch(r"\d.*-(\d+)(\.part|\.tar)?", name)
        if m and name not in keep_these and not os.path.exists("/proc/" + m.group(1)):
            path = real(SETUP + "/" + name)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)


# ---- what one can ask for


def rows(cannot):
    return [
        (n, MORE.get(n, More("")).about, cannot.get(n, ""))
        for n in sorted(install.FEATURES, key=lambda n: list(MORE).index(n) if n in MORE else 99)
    ]


def names_of(words):
    out = [n for w in words for n in w.replace(",", " ").split()]
    wrong = [n for n in out if n not in install.FEATURES]
    if wrong:
        sys.exit("There is no %s. There are: %s" % (", ".join(wrong), ", ".join(n for n, _, _ in rows({}))))
    return out


def news(old, new):
    """the lines of the changelog between two versions"""
    with open(TOP + "/CHANGELOG.md", encoding="utf-8") as f:
        parts = re.split(r"(?m)^## ", f.read())[1:]
    number = lambda t: tuple(int(x) for x in re.findall(r"\d+", t.split()[0])[:3])
    return [
        line
        for p in parts
        if number(old) < number(p) <= number(new)
        for line in p.split("\n")[1:]
        if line.startswith("- ")
    ]


def setup(a):
    """setup.sh ends here"""
    say("Forest %s" % version())
    allowed(a.force)
    idle(a.force or a.dry_run)
    lock = None if a.dry_run else alone()
    box = install.Here(ROOT)  # noqa: F841 (the lock must stay open)
    if not a.dry_run:
        mend(box)
    elif before.Before(real(NOW), ROOT).there():
        say("The last run was cut off; what it had changed would be put back first.")
    features, cannot = table()
    state = load()
    had = list(installed(state, features))
    asked = with_needs(names_of(a.features or []))
    no = [n for n in asked if n in cannot and n not in had]
    for n in no:
        say("%s %s" % (n, cannot[n]))
    if no:
        sys.exit("Nothing was changed.")
    want = had + asked
    if a.all:
        want += [n for n in install.FEATURES if n not in cannot]
        [say("without %s: it %s" % (n, why)) for n, why in cannot.items() if n not in had]
    if not want:
        if a.update:
            sys.exit("Forest is not installed here.")
        if not sys.stdin.isatty():
            sys.exit(
                "There is no terminal to ask in. Say what you want: --all, or --features with names from this list:\n"
                + "\n".join("  %-17s %s" % (n, why or about) for n, about, why in rows(cannot))
            )
        want = choose.pick(rows(cannot), list(install.RECOMMENDED), along(), sys.stdin.fileno())
        a.picked = True
        if not want:
            sys.exit("Nothing was changed.")
    apply(a, Change(want, a.source, a.server), had, state)


def number(version):
    return tuple(map(int, re.findall(r"\d+", version)))


def apply(a, change, had, state=None):
    """tell, ask, do"""
    old = (state or {}).get("version", "")
    if old and number(old) > number(version()) and not a.force:
        sys.exit(
            "This is Forest %s, and %s is on the box. Nothing was changed. The older one all the same: --force"
            % (version(), old)
        )
    if old and old != version():
        say("From %s to %s:" % (old, version()))
    some = change.tell()
    if had and not some:
        say("Nothing differs.")
    if old and old != version():
        new = news(old, version())
        for line in (
            ["What is new:"] * bool(new)
            + new[:12]
            + ["- and %d more, in CHANGELOG.md" % (len(new) - 12)] * (len(new) > 12)
        ):
            say(line)
    if a.dry_run:
        say("Nothing was changed: --dry-run.")
        return
    if in_the_way(change):
        sys.exit(
            "The games menu has to close for this, and waits for its file manager. This does it when that is closed:  forest remove %s\nNothing was changed."
            % " ".join(change.gone)
        )
    if had and some and (change.gone or not a.picked) and not ask("Go on?", a.yes):
        sys.exit("Nothing was changed.")
    if state and not some and old == version() and not change.todo():
        change.renew()
    else:
        change.go(
            "; ".join(
                ["install of " + ", ".join(n for n in change.want if n not in had)]
                * any(n not in had for n in change.want)
                + ["removal of " + ", ".join(change.gone)] * bool(change.gone)
            )
            or "update to " + version()
        )
    fresh = [n for n in change.want if n not in had]
    say("Forest %s is on this box: %s." % (version(), ", ".join(change.want)))
    for n in fresh:
        if MORE.get(n, More("")).wants:
            say("- %s: %s" % (n, MORE[n].wants))
    if "menu-theme" in fresh and other_theme():
        say("- menu-theme: " + other_theme())
    if not had or change.fresh:
        say("The command is  forest  (in this window too). It says what is on, updates and removes.")


def add(a):
    features, cannot = table()
    state = load()
    had = list(installed(state, features))
    names = names_of(a.names)
    if not names:
        if not sys.stdin.isatty():
            sys.exit("There is no terminal to ask in: forest add <feature ...>")
        want = choose.pick(rows({n: w for n, w in cannot.items() if n not in had}), had, along(), sys.stdin.fileno())
        if want is None:
            sys.exit("Nothing was changed.")
        a.picked = True  # with the controller, perhaps: that cannot answer a question
    else:
        for n in with_needs(names):
            if n in cannot:
                sys.exit("%s %s" % (n, cannot[n]))
        want = had + with_needs(names)
    apply(a, Change(want), had, state)


def remove(a):
    state = load()
    had = list(installed(state, table()[0]))
    names = names_of(a.names)
    if names:
        missing = [n for n in names if n not in had]
        need = [n for n in had if n not in names and set(MORE.get(n, More("")).needs) & set(names)]
        if missing:
            sys.exit("Not installed: " + ", ".join(missing))
        if need:
            sys.exit(
                "%s would not work without it. Together: forest remove %s" % (", ".join(need), " ".join(names + need))
            )
        if set(names) == set(had):
            names = []
    change = Change([n for n in had if n not in names] if names else [], everything=not names)
    change.tell()
    if a.dry_run:
        say("Nothing was changed: --dry-run.")
        return
    if not names and not a.yes and not sys.stdin.isatty():
        sys.exit("This removes all of Forest. If that is meant: forest remove --yes")
    if not ask("Remove %s?" % (", ".join(names) or "all of Forest"), a.yes):
        sys.exit("Nothing was changed.")
    if in_the_way(change):
        return afterwards(["remove", *names, "--yes"])
    here = [p for n in ([SHARED] if not names else []) + (names or had) for p in change.known[n]]
    change.go("removal of " + (", ".join(names) or "everything"))
    if not names:
        shutil.rmtree(real(SETUP), ignore_errors=True)
    left = [p for p in here if os.path.exists(real(p))]
    mine = found([p for n in names or had for p in MORE.get(n, More("")).yours] + [YOURS] + [CHOSEN] * (not names))
    say("Removed: %s." % (", ".join(names) or "all of Forest"))
    for text, paths in (("These were there before Forest:", left), ("This is yours, and stays:", mine)):
        for line in (
            [text] * bool(paths)
            + ["  " + p for p in paths[:40]]
            + ["  and %d more" % (len(paths) - 40)] * (len(paths) > 40)
        ):
            say(line)
    if "steam-games" in (names or had) and found([SYS + "/backups/steam-*.vdf"]):
        say("What config.py has changed in Steam's settings stays: those files are how they were before.")
    if "pads" in (names or had):
        say("Lines that pads/wii_games.py has written into batocera.conf stay too.")


def back(a):
    was = before.Before(real(LAST), ROOT)
    box = install.Here(ROOT)
    if not was.there():
        sys.exit("There is nothing to go back to.")
    said = was.said()
    say("The last change: %s." % said["what"])
    if a.dry_run or not ask("Undo it?", a.yes):
        sys.exit("Nothing was changed.")
    # for what goes away
    change = Change([n for n in said["had"] if n in install.FEATURES])
    now = list(change.had)
    # one that came from a PC since is none of this
    change.gone = [n for n in change.gone if n in said["names"]]
    if in_the_way(change):
        return afterwards(["back", "--yes"])
    newer_word()
    files = lambda: {n: [sha(p) for _, p in change.of(n).files] for n in change.want}
    first = files()
    change.mark()
    try:
        change.end()
    except SystemExit:
        start(change.owed(), quiet=True)
        raise
    with deaf():
        os.replace(real(LAST), real(NOW))
        undone(box, before.Before(real(NOW), ROOT))
        second = files()
        for name in change.gone:
            change.clean(name)
        if load():
            prune()
        else:
            if not change.want:
                change.clean(SHARED)
            unlink()
            shutil.rmtree(real(SETUP), ignore_errors=True)
    start(
        [PAINT] * ("collections" in change.want and coloured())
        + [s for s in START if s[0] in change.want and (first[s[0]] != second[s[0]] or s[0] not in now)]
        + todo_now()
    )
    say("Undone: %s." % said["what"])


def switch(a, on):
    had = installed(load(), table()[0])
    names = names_of(a.names)
    if a.dry_run:
        say("Nothing was changed: --dry-run.")
        return
    if not names:
        sys.exit("Which one? " + ", ".join(n for n in had if n in install.FEATURES and install.FEATURES[n].switch))
    for n in names:
        if n not in had:
            sys.exit("%s is not installed" % n)
        if not install.FEATURES[n].switch:
            sys.exit("%s has no switch. To take it out: forest remove %s" % (n, n))
    newer_word()
    for n in names:
        install.switch(install.Here(ROOT), n, on)
    # the last word counts, also when an earlier one still waits
    if any(n in menu_set.NEEDS for n in names):
        step = names[0], SET, "on" if on else "off=" + ",".join(n for n in names if n in menu_set.NEEDS)
        start([s for s in todo_now() if s[1:] != step[1:]] + [step])


def colour(a):
    program = real(SYS + "/forest/accent.py")
    if not a.names or a.names[0] in ("show", "list"):
        sys.exit(subprocess.run([sys.executable, program, *(a.names or ["show"])]).returncode)
    if a.dry_run:
        say("Nothing was changed: --dry-run.")
        return
    lock = alone()
    mend(install.Here(ROOT))
    state = load()  # noqa: F841 (the lock must stay open)
    if not state:
        sys.exit("Forest is not installed any more.")
    # if it is cut off, "forest update" goes on with it
    had = installed(state, table()[0])
    again = [s for s in (START[0], PAINT) if s[0] in had]
    todo = [tuple(s) for s in state["todo"]]
    write(STATE, json.dumps({**state, "todo": list(dict.fromkeys(todo + again))}, indent=1).encode())
    with deaf():
        code = subprocess.run([sys.executable, program, *a.names], start_new_session=True).returncode
    # 1: that was no colour
    if code in (0, 1):
        write(STATE, json.dumps({**state, "todo": [s for s in todo if code or s not in again]}, indent=1).encode())
    if code == 0:
        newer_word()
    sys.exit(code)


def choose_one(a):
    """a setting, and what has to run for it to show"""
    if not a.names:
        sys.exit(settings.main([]))
    name, words = a.names[0], a.names[1:]
    if name not in settings.ALL:
        sys.exit("There is no setting %s. There are: %s" % (name, ", ".join(settings.ALL)))
    if not words:
        say("%s: %s" % (name, settings.shown(settings.get(name))))
        return
    if a.dry_run:
        say("Nothing was changed: --dry-run.")
        return
    lock = alone()
    mend(install.Here(ROOT))
    state = load()  # noqa: F841 (the lock must stay open)
    if not state:
        sys.exit("Forest is not installed any more.")
    # a list with spaces or with commas
    was = settings.get(name)
    value = ("," if isinstance(settings.ALL[name].default, tuple) else " ").join(words)
    if settings.main([name, value], quiet=True):
        sys.exit(1)
    newer_word()
    then = settings.ALL[name].then.split()
    if then and settings.get(name) != was:
        start(
            list(
                dict.fromkeys(
                    [s for s in START if SYS + s[1] == then[0] and s[0] in installed(state, table()[0])] + todo_now()
                )
            )
        )


def other_theme():
    """what is to be done when the menu shows another theme than the one that menu-theme changes"""
    shown = menu.setting("ThemeSet", real(menu.SETTINGS))
    return (
        ""
        if shown == os.path.basename(install.THEME)
        else "the menu shows another theme. Choose RetroFix: START > User Interface Settings > Theme Set"
    )


def status(a):
    state = load()
    features, _ = table()
    box = install.Here(ROOT)
    on = box.enabled()
    number, text = batocera()
    say("Forest %s on Batocera %s" % (state["version"], text))
    if before.Before(real(NOW), ROOT).there():
        say('The last run was cut off: "forest update" puts it right.')
    for line in problems():
        say("-", line)
    broken = False
    had = installed(state, features)
    for n, x in had.items():
        f = features.get(n) or install.Feature(())
        missing = [p for p in x["files"] if not os.path.exists(real(p))]
        broken |= bool(missing)
        say(
            "  %-17s %s"
            % (
                n,
                "files are missing"
                if missing
                else "off"
                if os.path.exists(real("%s/%s.off" % (SYS, n)))
                else "its service is off in Batocera's menu"
                if f.service and f.service not in on
                else "on" + (", but " + other_theme()) * bool(n == "menu-theme" and other_theme()),
            )
        )
    rest = [n for n in install.FEATURES if n not in had]
    if rest:
        say("Not installed:", ", ".join(rest))
    changed = [
        p for x in (*had.values(), {"files": state["shared"]}) for p, s in x["files"].items() if sha(p) not in (None, s)
    ]
    if changed:
        say("Changed by you:", *changed)
    if waiting():
        words = "forest " + " ".join(w for w in waiting() if w != "--yes")
        if someone_waits():
            say("%s:  %s\nAnother change before that takes its place." % (until(), words))
        else:
            say("Not done:  %s\nNothing waits for that any more. Type it again if it is still meant." % words)
    if state["todo"]:
        names = ", ".join(sorted({s[0] for s in state["todo"]}))
        if someone_waits():
            say("%s: %s" % (until(), names))
        else:
            say('Not done yet: %s. "forest update" tries again.' % names)
    if broken:
        say('"forest update" puts them back.')


def update(a):
    """the line of the README again, with what it says today"""
    import tempfile

    source, server = load()["from"], load()["server"]
    env = {**os.environ, **({"FOREST_FROM": server} if server else {})}
    if not source:
        sys.exit("Where it came from is not known. Run the line that installed it.")
    if not re.match(r"https://|http://(127\.0\.0\.1|localhost)[:/]", source):
        sys.exit("It came from %s, a trial over a line that anybody can change. Run the line of the README." % source)
    with tempfile.TemporaryDirectory() as folder:
        file = folder + "/setup.sh"
        if subprocess.run(["curl", "-fsSL", "--connect-timeout", "15", "--retry", "2", "-o", file, source]).returncode:
            sys.exit("%s does not answer. Nothing was changed." % source)
        with open(file, "rb") as f:
            text = f.read()
        if not text.endswith(b'main "$@"\n'):
            sys.exit("The download broke off. Nothing was changed.")
        # setup.sh hears a Ctrl-C itself, and we wait until it has cleaned up
        with deaf():
            code = subprocess.run(
                [
                    "bash",
                    file,
                    "--update",
                    *(["--yes"] if a.yes else []),
                    *(["--force"] if a.force else []),
                    *(["--dry-run"] if a.dry_run else []),
                ],
                env=env,
            ).returncode
        sys.exit(code)


def main(argv):
    if argv[:1] in (["help"], ["-h"], ["--help"]):
        print(__doc__)
        return
    if argv[:1] == ["after"]:
        return after()
    p = argparse.ArgumentParser(
        prog="forest", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.set_defaults(names=[], picked=False)
    what = p.add_subparsers(dest="what")
    flags = argparse.ArgumentParser(add_help=False)
    for f in ("--yes", "--force", "--dry-run"):
        flags.add_argument(f, action="store_true")
    for name in ("status", "update", "back"):
        what.add_parser(name, parents=[flags])
    for name in ("add", "remove", "on", "off", "colour", "color", "set"):
        what.add_parser(name, parents=[flags]).add_argument("names", nargs="*")
    s = what.add_parser("setup", parents=[flags])
    s.add_argument("--from", dest="source")
    s.add_argument("--server")
    s.add_argument("--features", action="append")
    s.add_argument("--all", action="store_true")
    s.add_argument("--update", action="store_true")
    # "forest clock 24" is the same as "forest set clock 24"
    a = p.parse_args(["set", *argv] if argv and argv[0] in settings.ALL else argv or ["status"])
    # Batocera's services and its menu do not all say so
    if not ROOT:
        os.environ["HOME"] = SYS
    if a.what == "setup":
        return setup(a)
    if not load():
        sys.exit("Forest is not whole. Run the line that installed it once more.")
    if a.what in ("colour", "color"):
        return colour(a)
    if a.what == "set":
        return choose_one(a)
    if a.what in ("status", "update"):
        return {"status": status, "update": update}[a.what](a)
    if a.what in ("add", "remove", "back"):
        idle(a.force or a.dry_run)
    lock = alone() if not a.dry_run else None  # noqa: F841 (must stay open)
    if lock:
        mend(install.Here(ROOT))
        if not load():
            sys.exit("Forest is not installed any more.")
    return (
        switch(a, a.what == "on")
        if a.what in ("on", "off")
        else {"add": add, "remove": remove, "back": back}[a.what](a)
    )


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        say("")
        sys.exit("Stopped.")
    finally:
        for line in last:
            say(line)
