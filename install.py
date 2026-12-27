#!/usr/bin/env python3
"""Copies the features to the Batocera box over ssh. (Without a PC: setup.sh, which uses this file on the box itself.)

  install.py [feature ...]     install these; copies only what differs. Without a name: those that are on the box, and on a box without any the
                               recommended ones, which need nothing else
  install.py --all             install all
  install.py --check           compare the box with this folder; changes nothing
  install.py --undo <feature>  put back what was there before the first install
  install.py --off <feature>   switch it off and leave it installed; --on: switch it on again
  install.py --accent <colour> the one colour of everything: blue, or "#2A5FB0"; "list" names the presets
  install.py --set <setting> <value>   such as  --set clock 24 ; without both: all settings. More in docs/features.md
  --host <name>                the box: an address, or a name from ~/.ssh/config. Else what is in the file .host beside this one, or root@batocera.local
  --here                       this is the box

What a file replaces is kept in /userdata/system/forest-backup/<feature>. Nothing is restarted.
"""

import argparse
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

if __name__ != "__main__":
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from forest import menu_set, online, settings  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SYS = "/userdata/system"
CUSTOM, SERVICES, BACKUP = SYS + "/custom.sh", SYS + "/services", SYS + "/forest-backup"
# where our lines stood up to 0.5. Batocera 43 makes the first file the second, once, and reads it no more
OLD = CUSTOM, SERVICES + "/custom_service"


class Feature(NamedTuple):
    # (path here, path on the box); in the order they are copied, so what starts the others comes last
    files: tuple
    # what starts it at boot: its name in Batocera's menu, and of its file in SERVICES. Letters, digits and _ only
    service: str = ""
    # how its lines in custom.sh began, up to 0.5. They ended with the first "fi"; an update takes them out
    old: str = ""
    switch: bool = False  # looks for <feature>.off
    after: str = ""  # what is left to do by hand after a change
    runs: str = ""  # the program on the box that runs all the time; --undo ends it
    # (path here, path on the box): files that take the colour that was chosen. Their green originals are in `files`;
    # one of another colour is no difference
    painted: tuple = ()


CHD, DOLPHIN, PCSX2 = SYS + "/chd", SYS + "/configs/dolphin-emu/Profiles/Wiimote", SYS + "/configs/PCSX2"
HOOKS = SYS + "/configs/emulationstation/scripts"
THEME, PORTS = "/userdata/themes/es-theme-retrofix", "/userdata/roms/ports"
LISTS = ("Party Games", "Guitar", "Surprise Me")
# menu-theme/sounds/: a folder for each kind, and what is in it
STYLES, SOUNDS = settings.ALL["sounds"].of[1:], ("move", "side", "launch", "back", "panel-open")


def painted(lists, ports):
    """the pictures of these folders of the theme and of these entries of Ports"""
    return (
        *("theme/%s/%s" % (n, f) for n in lists for f in ("_inc/bg.jpg", "_inc/mainlogo.svg", "theme.xml")),
        *("ports/images/%s-%s" % (n, f) for n in ports for f in ("tile.png", "marquee.svg")),
    )


def green(names):
    return tuple(("collections/" + n, SYS + "/collections/art/" + n) for n in names)


def coloured(names):
    return tuple(("collections/" + n, (THEME if n.startswith("theme/") else PORTS) + n[5:]) for n in names)


# the menu's own lists, in the same lettering as ours
OWN = "auto-lastplayed", "auto-allgames", "auto-favorites", "ports"
PAINTED, PAINTED_ONLINE = (
    (
        *painted(LISTS, ("surprise",)),
        "theme/Surprise Me/_inc/list.jpg",
        *("theme/%s/_inc/mainlogo.svg" % n for n in OWN),
        # the theme has none for these two, and their names would stand behind the logos
        *("theme/%s/theme.xml" % n for n in OWN[:2]),
    ),
    painted(("Online",), online.ART.values()),
)
# they work on every box, and change nothing of what is there
RECOMMENDED = (
    "quick-panel",
    "sleep-timer",
    "controls-card",
    "controller-check",
    "game-start",
    "game-close",
    "achievement-card",
    "song-card",
    "game-saver",
)
FEATURES = {
    "controls-card": Feature(
        (
            ("controls-card/mapping.json", SYS + "/controls-card/mapping.json"),
            ("controls-card/guitar.py", SYS + "/controls-card/guitar.py"),
            ("controls-card/shapes.py", SYS + "/controls-card/shapes.py"),
            ("controls-card/card.py", SYS + "/controls-card/card.py"),
            ("controls-card/controls-card.sh", SYS + "/scripts/controls-card.sh"),
            ("controls-card/game-end.sh", HOOKS + "/game-end/controls-card.sh"),
            ("controls-card/game-start.sh", HOOKS + "/game-start/controls-card.sh"),
        ),
        switch=True,
    ),
    "controller-check": Feature(
        (("controls-card/players.py", SYS + "/controls-card/players.py"),),
        switch=True,
        after="needs controls-card, which shows it",
    ),
    "achievement-card": Feature(
        (
            ("achievement-card/achievements.py", SYS + "/achievement-card/achievements.py"),
            ("achievement-card/played.sh", SYS + "/scripts/achievement-card.sh"),
            ("achievement-card/game-end.sh", HOOKS + "/game-end/achievement-card.sh"),
        ),
        switch=True,
    ),
    "achievement-sync": Feature(
        (
            ("achievement-sync/sync.py", SYS + "/achievement-sync/sync.py"),
            ("achievement-sync/game-end.sh", HOOKS + "/game-end/achievement-sync.sh"),
        ),
        switch=True,
        after="for the screensaver game-saver; needs your Web API Key from retroachievements.org in /userdata/system/achievement-sync/key",
    ),
    "song-card": Feature(
        (("song-card/songcard.py", SYS + "/bin/songcard.py"), ("song-card/service.sh", SERVICES + "/song_card")),
        service="song_card",
        old="# Songs of the games menu",
        switch=True,
        after="starts with the next start of the box",
        runs=SYS + "/bin/songcard.py",
    ),
    "quick-panel": Feature(
        tuple(
            ("quick-panel/" + n, SYS + "/quick-panel/" + n)
            for n in ("pads.py", "places.py", "seats.py", "watch.py", "draw.py", "panel.py")
        )
        + (("quick-panel/service.sh", SERVICES + "/quick_panel"),),
        service="quick_panel",
        old="# The quick panel",
        switch=True,
        after="starts with the next start of the box",
        runs=SYS + "/quick-panel/panel.py",
    ),
    "sleep-timer": Feature(
        (("sleep-timer/timer.py", SYS + "/sleep-timer/timer.py"),),
        switch=True,
        after="a row of the quick panel, seen after its next start",
    ),
    "game-start": Feature(
        (
            ("game-start/start.py", SYS + "/game-start/start.py"),
            ("game-start/game-end.sh", HOOKS + "/game-end/forest-start.sh"),
            ("game-start/game-start.sh", HOOKS + "/game-start/forest-start.sh"),
        ),
        switch=True,
    ),
    "game-close": Feature(
        (
            ("game-close/close.py", SYS + "/game-close/close.py"),
            ("game-close/game-close.sh", SYS + "/scripts/game-close.sh"),
        ),
        switch=True,
    ),
    "game-saver": Feature(
        (
            ("game-saver/saver.py", SYS + "/game-saver/saver.py"),
            ("game-saver/screensaver-stop.sh", HOOKS + "/screensaver-stop/game-saver.sh"),
            ("game-saver/screensaver-start.sh", HOOKS + "/screensaver-start/game-saver.sh"),
        ),
        switch=True,
        runs=SYS + "/game-saver/saver.py",
        after='needs the menu\'s own screensaver on "black": python3 /userdata/system/forest/menu_set.py on',
    ),
    "steam-games": Feature(
        (
            ("steam-games/config.py", SYS + "/steam-games/config.py"),
            ("steam-games/entries.py", SYS + "/steam-games/entries.py"),
            *(
                ("steam-games/" + n, SYS + "/steam-games/" + n)
                for n in ("way.py", "steam.py", "windows.py", "hand.py", "scene.py", "cover.py")
            ),
            ("steam-games/game-end.sh", HOOKS + "/game-end/steam-games.sh"),
            ("steam-games/game-start.sh", HOOKS + "/game-start/steam-games.sh"),
        ),
        switch=True,
        after="needs Steam from the Flatpak store (F1 in the menu); config.py quiet on the box, with Steam closed, switches off its overlay and its notices",
    ),
    "year-in-games": Feature(
        (
            *(
                ("year-in-games/" + n, SYS + "/year-in-games/" + n)
                for n in (
                    *(
                        "playlog.py",
                        "facts.py",
                        "genres.py",
                        "favourite.py",
                        "kit.py",
                        "pages.py",
                        "worlds.py",
                        "more.py",
                        "upclose.py",
                        "choice.py",
                        "year.py",
                        "entry.py",
                    ),
                    *("extras/%s.py" % n for n in ("clone_hero", "retroachievements", "slippi")),
                )
            ),
            *(("year-in-games/images/" + n, PORTS + "/images/" + n) for n in ("year-tile.png", "year-marquee.svg")),
            ("year-in-games/play-log.sh", SYS + "/scripts/play-log.sh"),
            ("year-in-games/Your Year in Games.sh", PORTS + "/Your Year in Games.sh"),
        ),
        switch=True,
        runs=SYS + "/year-in-games/playlog.py",
        after="run  python3 /userdata/system/year-in-games/entry.py on  on the box for its name and pictures in Ports; it closes the menu for some seconds",
    ),
    "menu-theme": Feature(
        tuple(
            ("menu-theme/" + n, SYS + "/menu-theme/" + n)
            for n in (
                "motion_es.py",
                "polish_es.py",
                "forest_es.py",
                "setup_es.py",
                "scenes.py",
                "choices.py",
                *("sounds/%s/%s.wav" % (style, name) for style in STYLES for name in SOUNDS),
            )
        )
        + (
            ("menu-theme/settings-changed.sh", HOOKS + "/settings-changed/forest.sh"),
            ("menu-theme/quit.sh", HOOKS + "/quit/forest.sh"),
            ("menu-theme/started.sh", HOOKS + "/start/forest.sh"),
        ),
        after="run  python3 /userdata/system/menu-theme/setup_es.py on  on the box to redo the theme, and once  python3 /userdata/system/forest/menu_set.py on",
    ),
    "pads": Feature(
        (
            ("pads/dolphin/8BitDo Nunchuk.ini", DOLPHIN + "/8BitDo Nunchuk.ini"),
            ("pads/wii_games.py", SYS + "/pads/wii_games.py"),
        ),
        after="which Wii game uses which profile is set with pads/wii_games.py",
    ),
    "guitar-pads": Feature(
        (
            ("pads/dolphin/Guitar.ini", DOLPHIN + "/Guitar.ini"),
            ("pads/pcsx2/Guitar.ini", PCSX2 + "/inputprofiles/Guitar.ini"),
            ("pads/pcsx2/SLUS-21447_2A6C845B.ini", PCSX2 + "/gamesettings/SLUS-21447_2A6C845B.ini"),
        ),
        after="for Guitar Hero 3 on the Wii: one line in batocera.conf, see docs/pads.md",
    ),
    "collections": Feature(
        (
            *(
                ("collections/" + n, SYS + "/collections/" + n)
                for n in ("party.json", "lists.py", "surprise.py", "paint.py")
            ),
            ("collections/surprise.sh", SYS + "/bin/surprise"),
            *(
                ("collections/theme/%s/_inc/syslogo.svg" % n, "%s/%s/_inc/syslogo.svg" % (THEME, n))
                for n in (*LISTS, *OWN)
            ),
            *green(PAINTED),
            ("collections/ports/Surprise Me.sh", PORTS + "/Surprise Me.sh"),
        ),
        painted=coloured(PAINTED),
        after="run  python3 /userdata/system/collections/lists.py on  on the box; it closes the menu for some seconds",
    ),
    "online": Feature(
        (
            ("collections/theme/Online/_inc/syslogo.svg", THEME + "/Online/_inc/syslogo.svg"),
            *green(PAINTED_ONLINE),
            *(("collections/ports/" + n, PORTS + "/" + n) for n in online.PROGRAMS),
        ),
        painted=coloured(PAINTED_ONLINE),
        after="needs collections, and programs of your own (docs/features.md); then run  lists.py on  as for collections",
    ),
    "unlocked": Feature(
        (
            ("unlocked/codes.json", SYS + "/unlocked/codes.json"),
            ("unlocked/unlocked.py", SYS + "/unlocked/unlocked.py"),
            ("unlocked/unlocked.sh", SYS + "/scripts/unlocked.sh"),
            ("unlocked/system-selected.sh", HOOKS + "/system-selected/unlocked.sh"),
            ("unlocked/game-selected.sh", HOOKS + "/game-selected/unlocked.sh"),
        ),
        switch=True,
        after="needs collections, which makes the list Party Games",
    ),
    # beside its state files
    "chd": Feature((("chd/chd.py", CHD + "/chd.py"), ("chd/chd2.py", CHD + "/chd2_final.py"))),
    "rvz": Feature(
        tuple(
            (mine, SYS + "/rvz/" + os.path.basename(mine))
            for mine in ("chd/chd.py", "chd/chd2.py", "rvz/image.py", "rvz/rvz.py")
        ),
        after="needs DolphinTool.exe on the box, see docs/features.md; nothing is converted until rvz.py is run",
    ),
}


def shared():
    """the module all features use: always installed, and first"""
    names = sorted(n for n in os.listdir(os.path.join(HERE, "forest")) if n.endswith((".py", ".json")))
    names += ["fonts/" + n for n in sorted(os.listdir(os.path.join(HERE, "forest", "fonts")))]
    return Feature(tuple(("forest/" + n, SYS + "/forest/" + n) for n in names))


# ---- the box

SSH = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "LogLevel=ERROR")

PUT = r"""
keep() {    # <path> <feature>: what is there before the first install of that feature
    t=$R$1; k=$R/userdata/system/forest-backup/$2
    mkdir -p "$k"
    if [ ! -e "$k$1" ] && ! grep -qxF -e "$1" "$k/added" 2>/dev/null; then
        if [ -e "$t" ]; then
            mkdir -p "$(dirname "$k$1")"; cp -p "$t" "$k$1.new"; mv "$k$1.new" "$k$1"
        else
            printf '%s\n' "$1" >> "$k/added"
        fi
    fi
}
put() {     # <number of the file in $T> <path> <mode, or - for the one it has> <feature>
    keep "$2" "$4"
    t=$R$2
    mkdir -p "$(dirname "$t")"
    if [ "$3" = - ] && [ -e "$t" ]; then cp -p "$t" "$t.new"; else : > "$t.new"; chmod "${3#-}" "$t.new" 2>/dev/null || chmod 755 "$t.new"; fi
    cat "$T/$1" > "$t.new"
    case $t in *.sh|*/services/*) bash -n "$t.new" || { rm -f "$t.new"; exit 1; } ;; esac
    mv "$t.new" "$t"
}
"""
UNDO = r"""
k=$R/userdata/system/forest-backup/$F
if [ -f "$k/added" ]; then
    while IFS= read -r p; do
        case $p in */system/custom.sh|*/services/custom_service) continue ;; esac
        rm -f "$R$p"; d=$(dirname "$R$p"); n=$(basename "$p" .py)
        rm -f "$d/__pycache__/$n".*.pyc; rmdir "$d/__pycache__" 2>/dev/null || :
        for _ in 1 2 3 4 5; do rmdir "$d" 2>/dev/null || break; d=$(dirname "$d"); done
        echo "removed $p"
    done < "$k/added"
fi
if [ -d "$k/userdata" ]; then
    find "$k/userdata" -type f | while IFS= read -r f; do
        p=${f#"$k"}
        case $p in */system/custom.sh|*/services/custom_service) continue ;; esac
        mv "$f" "$R$p"; echo "put back $p"
    done
fi
rm -rf "$k"
"""


class Box:
    """runs shell scripts on the box; $R goes before every path and is empty there (the tests use a folder)"""

    root = ""

    def __init__(self, host):
        self.host = host

    def command(self):
        return ["ssh", *SSH, self.host, "sh -s"]

    def sh(self, script):
        script = "set -e\nR=%s\n%s" % (shlex.quote(self.root), script)
        done = subprocess.run(self.command(), input=script.encode(), stdout=subprocess.PIPE)
        if done.returncode:
            sys.exit("the box said no (exit %d); what was copied before that is in place" % done.returncode)
        return done.stdout.decode("utf-8", "replace")

    def send(self, folder, names):
        """copy the files to a new folder on the box; gives its path"""
        there = self.sh("mktemp -d /tmp/forest.XXXXXX").strip()
        subprocess.run(["scp", "-q", *SSH, *names, "%s:%s/" % (self.host, there)], cwd=folder, check=True)
        return there

    def hashes(self, paths):
        """the SHA-256 of each, None where there is no file"""
        lines = self.sh(
            "".join(
                'if [ -f "$R"%s ]; then sha256sum < "$R"%s; else echo -; fi\n' % ((shlex.quote(p),) * 2) for p in paths
            )
        ).split("\n")
        return [None if line == "-" else line.split()[0] for line in lines[: len(paths)]]

    def enabled(self):
        return self.sh("batocera-settings-get system.services 2>/dev/null || :\n").split()

    def there(self, paths):
        """which of these files and folders there are"""
        return {
            p
            for p, line in zip(
                paths,
                self.sh("".join('[ -e "$R"%s ] && echo y || echo n\n' % shlex.quote(p) for p in paths)).split("\n"),
            )
            if line == "y"
        }

    def read(self, path):
        return self.sh('[ ! -f "$R"%s ] || cat "$R"%s' % ((shlex.quote(path),) * 2))


class Here(Box):
    """this is the box: the same scripts, without ssh"""

    def __init__(self, root=""):
        self.root = root

    def command(self):
        return ["sh", "-s"]

    def send(self, folder, names):
        there = tempfile.mkdtemp(prefix="forest.")
        for name in names:
            shutil.copy(os.path.join(folder, name), there)
        return there


# ---- the lines in custom.sh, up to 0.5


def split(text, mark):
    """(before, the block, after); the block is "" when it is not there"""
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith(mark)), None)
    if start is None:
        return text, "", ""
    end = next((i for i in range(start, len(lines)) if lines[i].rstrip() == "fi"), None)
    if end is None:
        sys.exit("the lines %r in custom.sh have no end; left alone" % mark)
    return "".join(lines[:start]), "".join(lines[start : end + 1]), "".join(lines[end + 1 :])


def with_block(text, mark, block):
    """the text with this block in the place of the old one, at the end if there was none, or without it"""
    before, old, after = split(text, mark)
    if not old:
        before, after = text, ""
        end = re.search(r"\n(exit( \d+)?[ \t]*\n*)$", text)
        # behind that nothing would run
        if end:
            before, after = text[: end.start() + 1], end.group(1)
    before = before.rstrip("\n") + "\n" if before.strip() else "#!/bin/bash\n"
    if block:
        before += "\n" + block.strip("\n") + "\n"
    return before + after


def here(path):
    with open(os.path.join(HERE, path), "rb") as f:
        return f.read()


# ---- what to do

ENABLED = "the service %s among those that are on"


def compare(box, feature):
    """(paths that differ, paths that are missing) on the box"""
    differ, missing = [], []
    for (mine, there), found in zip(feature.files, box.hashes([p for _, p in feature.files])):
        if found is None:
            missing.append(there)
        elif found != hashlib.sha256(here(mine)).hexdigest():
            differ.append(there)
    missing += [
        there
        for (_, there), found in zip(
            feature.painted, box.hashes([p for _, p in feature.painted]) if feature.painted else ()
        )
        if found is None
    ]
    if feature.old:
        differ += ["its old lines in " + p for p in OLD if split(box.read(p), feature.old)[1]]
    if (
        feature.service
        and (SERVICES + "/" + feature.service in missing or any("old lines" in d for d in differ))
        and feature.service not in box.enabled()
    ):
        # when it is there and off, somebody has switched it off in Batocera's menu
        missing.append(ENABLED % feature.service)
    return differ, missing


def install(box, names, table=FEATURES, common=None, paint=True):
    """table: the features as this box takes them, if not all of their files. common: the same for the shared module.
    paint: new pictures take the chosen colour at once"""
    chosen = [("shared", common or shared())] + [(n, table[n]) for n in names]
    calls, notes, files, repaint = [], [], [], False
    with tempfile.TemporaryDirectory() as folder:

        def add(data, path, mode, name):
            with open(os.path.join(folder, str(len(files))), "wb") as f:
                f.write(data)
            calls.append("put %d %s %s %s\n" % (len(files), shlex.quote(path), mode, name))
            files.append(path)
            print("%-14s %s" % (name, path))

        custom = {p: box.read(p) for p in OLD} if any(f.old for _, f in chosen) else {}
        had = {p: [] for p in custom}
        for name, feature in chosen:
            changed = compare(box, feature)
            changed = changed[0] + changed[1]
            # first of all: a connection that breaks between the two leaves no service that looks as if somebody had
            # switched it off
            if feature.service and ENABLED % feature.service in changed:
                calls.append("batocera-services enable %s > /dev/null\n" % feature.service)
                print("%-14s service %s" % (name, feature.service))
            renewed = {mine for mine, there in feature.files if there in changed}
            for mine, there in feature.files + feature.painted:
                if there in changed or mine in renewed:
                    add(here(mine), there, "755" if here(mine).startswith(b"#!") else "644", name)
                    repaint |= (mine, there) in feature.painted
            for p in custom:
                if feature.old and split(custom[p], feature.old)[1]:
                    custom[p] = with_block(custom[p], feature.old, "")
                    had[p].append(name)
            if changed and feature.after:
                notes.append("%s: %s" % (name, feature.after))
        # last, when the service is there. One file for all; each feature keeps its own copy of the old one
        for p in custom:
            calls += ["keep %s %s\n" % (p, name) for name in had[p]]
            if had[p]:
                add(custom[p].encode(), p, "-", had[p][0])
        if not calls:
            print("nothing to do")
            return
        start = (
            "T=%s\ntrap 'rm -rf \"$T\"' EXIT\n" % shlex.quote(box.send(folder, [str(i) for i in range(len(files))]))
            if files
            else ""
        )
        box.sh(start + PUT + "".join(calls))
    print("copied: %d" % len(files), *notes, sep="\n")
    # green came with the files
    if repaint and paint and box.read(SYS + "/forest.json"):
        accent(box, "again")


def fitted(box):
    """({name: the feature with the files that make sense on this box}, {name: why it cannot be there})"""
    theme = THEME + "/theme.xml"
    found = box.there([theme, *online.PROGRAMS.values()])
    gone = set()
    for file, program in online.PROGRAMS.items():  # their programs are not ours
        if program not in found:
            gone |= {
                PORTS + "/" + file,
                *("%s/images/%s-%s" % (PORTS, online.ART[file], end) for end in ("tile.png", "marquee.svg")),
            }
    fits = lambda rows: tuple(
        (mine, there)
        for mine, there in rows
        if there not in gone and (theme in found or not there.startswith(THEME + "/"))
    )
    cannot = {} if theme in found else {"menu-theme": "needs the theme RetroFix: Updates & Downloads > Themes"}
    if not found - {theme}:
        cannot["online"] = "needs Slippi or Project+, put on the box by you: docs/features.md"
    return {name: f._replace(files=fits(f.files), painted=fits(f.painted)) for name, f in FEATURES.items()}, cannot


def known_by(feature):
    """the files that say whether a feature is on a box: it is when more than half of them are. Not its sounds: a version
    that brings many of them would not know the one before"""
    return [p for _, p in feature.files if not p.endswith(".wav")]


def there(box, table):
    """the features that are on the box"""
    files = {n: known_by(f) for n, f in table.items()}
    found = box.there([p for its in files.values() for p in its])
    return [n for n, its in files.items() if 2 * sum(p in found for p in its) > len(its)]


def check(box, names):
    bad = False
    table, _ = fitted(box)
    off = box.sh("".join('[ ! -e "$R"%s/%s.off ] || echo %s\n' % (SYS, n, n) for n in names)).split()
    on = box.enabled()
    for name, feature in [("shared", shared())] + [(n, table[n]) for n in names]:
        differ, missing = compare(box, feature)
        none = len(missing) == len(feature.files) + len(feature.painted) + bool(feature.service) and not differ
        bad |= bool(differ or missing) and not none
        print(
            "%-14s %s%s"
            % (
                name,
                "not installed" if none else "differs" if differ or missing else "same",
                ", off"
                if name in off
                else ", its service is off"
                if feature.service and not none and feature.service not in on
                else "",
            )
        )
        if not none:
            for p in differ:
                print("    other content: " + p)
            for p in missing:
                print("    missing: " + p)
    return int(bad)


def undo(box, name, feature=None):
    feature = feature or FEATURES[name]
    kept = "%s/%s" % (BACKUP, name)
    if not box.sh('[ ! -d "$R"%s ] || echo yes' % kept):
        print("nothing to undo: install.py changed nothing for " + name)
        return
    added = box.sh('cat "$R"%s/added 2>/dev/null || :' % kept).split("\n")
    if feature.service and "%s/%s" % (SERVICES, feature.service) in added:
        box.sh(
            'bash "$R"%s/%s stop < /dev/null > /dev/null 2>&1 || :\nbatocera-services disable %s > /dev/null\n'
            % (SERVICES, feature.service, feature.service)
        )
        print("the service %s is off" % feature.service)
    if feature.old:  # only these lines: the rest may have changed since
        there = [p for p, found in zip(OLD, box.hashes(OLD)) if found]
        at, before = next(
            ((p, lines) for p in OLD if (lines := split(box.read(kept + p), feature.old)[1])), (CUSTOM, "")
        )
        # then the lines were of an earlier version of this program, and would start what is not there
        if feature.runs in added:
            before = ""
        # Batocera has moved the file since
        if at not in there and there:
            at = there[0]
        for p in dict.fromkeys([*there, at]):
            now, lines = box.read(p), before if p == at else ""
            if not lines and not split(now, feature.old)[1] or (new := with_block(now, feature.old, lines)) == now:
                continue
            with tempfile.TemporaryDirectory() as folder:
                with open(os.path.join(folder, "0"), "wb") as f:
                    f.write(new.encode())
                sent = box.send(folder, ["0"])
            box.sh("T=%s\ntrap 'rm -rf \"$T\"' EXIT\n%sput 0 %s - %s\n" % (shlex.quote(sent), PUT, p, name))
            print("%s its lines in %s" % ("put back" if lines else "removed", p))
    # what started it does not start it again then
    if feature.runs and box.sh('! pkill -f "python3 .*$R"%s || echo yes' % shlex.quote(feature.runs)):
        print("ended " + feature.runs)
    print(box.sh("F=%s\n%s" % (name, UNDO)), end="")


def menu_back(box, name):
    """the menu's own setting that the feature needed, as it was before. While its program is still there"""
    if name in menu_set.NEEDS:
        print(
            box.sh(
                'p="$R"%s/forest/menu_set.py; [ ! -f "$p" ] || FOREST_ROOT=$R python3 "$p" off=%s 2>&1 || :'
                % (SYS, name)
            ),
            end="",
        )


def accent(box, colour):
    """the command on the box; gives its exit code"""
    said, _, code = box.sh(
        'FOREST_ROOT=$R python3 "$R"%s/forest/accent.py %s 2>&1 && c=0 || c=$?; echo "=$c"' % (SYS, shlex.quote(colour))
    ).rpartition("=")
    print(said, end="")
    return int(code)


def choose(box, words):
    """a setting on the box; gives the exit code"""
    said, _, code = box.sh(
        'FOREST_ROOT=$R python3 "$R"%s/forest/settings.py %s 2>&1 && c=0 || c=$?; echo "=$c"'
        % (SYS, " ".join(map(shlex.quote, words)))
    ).rpartition("=")
    print(said, end="")
    return int(code)


def switch(box, name, on):
    if not FEATURES[name].switch:
        sys.exit("%s has no switch; use --undo %s" % (name, name))
    path = '"$R"%s/%s.off' % (SYS, name)
    box.sh("rm -f " + path if on else ": > " + path)
    print(name, "is on" if on else "is off")
    if name in menu_set.NEEDS:
        print(
            "the menu's own setting for it:  python3 /userdata/system/forest/menu_set.py "
            + ("on" if on else "off=" + name)
        )


def host():
    try:
        with open(os.path.join(HERE, ".host"), encoding="utf-8") as f:
            return f.read().strip() or "root@batocera.local"
    except OSError:
        return "root@batocera.local"


def main(argv, box=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("features", nargs="*", metavar="feature", help=", ".join(FEATURES))
    where = p.add_mutually_exclusive_group()
    where.add_argument("--host", default=host())
    where.add_argument("--here", action="store_true")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--check", action="store_true")
    how.add_argument("--all", action="store_true")
    for name in ("undo", "off", "on"):
        how.add_argument("--" + name, metavar="feature", choices=list(FEATURES))
    how.add_argument("--accent", metavar="colour")
    how.add_argument("--set", nargs="*", metavar="word")
    a = p.parse_args(argv)
    for name in a.features:
        if name not in FEATURES:
            p.error("no feature %r; there are: %s" % (name, ", ".join(FEATURES)))
    if a.features and (a.undo or a.off or a.on or a.accent is not None or a.set is not None):
        p.error("one feature at a time")
    if a.features and a.all:
        p.error("all of them, or those that you name")
    box = box or (Here() if a.here else Box(a.host))
    names = list(dict.fromkeys(a.features))
    if a.check:
        return check(box, names or list(FEATURES))
    if a.undo:
        menu_back(box, a.undo)
        undo(box, a.undo)
    elif a.accent is not None:
        return accent(box, a.accent)
    elif a.set is not None:
        return choose(box, a.set)
    elif a.off or a.on:
        switch(box, a.off or a.on, bool(a.on))
    else:
        table, cannot = fitted(box)
        if a.all:
            names = list(FEATURES)
        elif not names:
            names = there(box, table)
            if not names:
                names = list(RECOMMENDED)
                print("none is on the box yet: these, which are recommended. Others by name, or --all")
        for n in names:
            if n in cannot:
                print("without %s: it %s" % (n, cannot[n]))
        install(box, [n for n in names if n not in cannot], table)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
