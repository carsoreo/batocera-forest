#!/usr/bin/env python3
"""Steam's own settings on the box, changed from outside, with Steam closed. The game is the name of its entry, or its number in Steam.

  config.py quiet                       no overlay, no notices of friends, and no preparing of shaders, which takes minutes on a small box
  config.py "Hollow Knight" windows     install and start the Windows version, with Valve's own Proton; linux: the other way round
  config.py "SpeedRunners" input on     hear the controller through Steam, for games that listen to nothing else; off, or default
  config.py "Terraria" options "..."    start options as Steam's own window takes them; "" for none

windows is worth a try when the Linux version does not know the controller, or when your saves in the cloud come from the Windows version; Steam loads
the other files at the next start. A game with "input on" has the overlay: Steam learns through it that the game is in front; cover.py sees to that at each start.
What a file was before is kept in /userdata/system/backups."""

import glob
import os
import re
import shutil
import sys
import time

STEAM = "/userdata/saves/flatpak/data/.var/app/com.valvesoftware.Steam/.local/share/Steam"
ROMS, BACKUPS = "/userdata/roms/steam", "/userdata/system/backups"
# is there when it was asked for: entries.py keeps it so for new games
QUIET = "/userdata/system/steam-games/quiet"
FRIENDS = (
    "Notifications_ShowIngame",
    "Notifications_ShowOnline",
    "Notifications_ShowMessage",
    "Notifications_EventsAndAnnouncements",
    "Sounds_PlayIngame",
    "Sounds_PlayOnline",
    "Sounds_PlayMessage",
    "Sounds_EventsAndAnnouncements",
)
APPS, VALVE = ("Software", "Valve", "Steam", "apps"), ("Software", "Valve", "Steam")


def libraries(steam=STEAM):
    """the folders that Steam keeps games in"""
    try:
        with open(steam + "/steamapps/libraryfolders.vdf", encoding="utf-8", errors="replace") as f:
            return {steam + "/steamapps"} | {p + "/steamapps" for _, p in values(f.read(), "path", r"\t*") if p}
    except OSError:
        return {steam + "/steamapps"}


def values(text, key=r"\w+", tabs=r"\t"):
    """[(name, value)] of the lines "name" "value" this deep. A quotation mark in a value has a backslash before it"""
    return [
        (k, re.sub(r"\\(.)", r"\1", v))
        for k, v in re.findall(r'^%s"(%s)"\s+"((?:[^"\\\n]|\\.)*)"' % (tabs, key), text, re.M)
    ]


# ---- Steam's text files: "name" "value", and "name" { ... }, one tab deeper each time


def section(lines, start, end, depth, name):
    """(first line, last line) between the braces of a section, or None"""
    head = re.compile(r'\t{%d}"%s"\s*$' % (depth, re.escape(name)), re.I)
    for i in range(start, end - 1):
        if head.match(lines[i]) and lines[i + 1].rstrip("\r\n") == "\t" * depth + "{":
            return i + 2, next(j for j in range(i + 2, end) if lines[j].rstrip("\r\n") == "\t" * depth + "}")
    return None


def get(text, where, key):
    lines = text.splitlines(keepends=True)
    at = section(lines, 0, len(lines), 0, lines[0].strip().strip('"'))
    for depth, name in enumerate(where, 1):
        if not (at := at and section(lines, *at, depth, name)):
            return None
    return next(
        (
            m[1]
            for line in lines[slice(*at)]
            if (m := re.match(r'\t{%d}"%s"\s+"(.*)"\s*$' % (len(where) + 1, re.escape(key)), line, re.I))
        ),
        None,
    )


def put(text, where, key, value):
    """the text with this value; sections that are missing are made. None takes the line out"""
    if value is None and get(text, where, key) is None:
        return text
    lines = text.splitlines(keepends=True)
    at = section(lines, 0, len(lines), 0, lines[0].strip().strip('"'))
    for depth, name in enumerate(where, 1):
        found = section(lines, *at, depth, name)
        if not found:
            t = "\t" * depth
            lines[at[0] : at[0]] = ['%s"%s"\n' % (t, name), t + "{\n", t + "}\n"]
            found = at[0] + 2, at[0] + 2
        at = found
    old = [i for i in range(*at) if re.match(r'\t{%d}"%s"\s+"' % (len(where) + 1, re.escape(key)), lines[i], re.I)]
    new = [] if value is None else ['%s"%s"\t\t"%s"\n' % ("\t" * (len(where) + 1), key, value)]
    if old:
        lines[old[0] : old[0] + 1] = new
    else:
        lines[at[0] : at[0]] = new
    return "".join(lines)


def change(path, make, name, keep=True):
    """one of Steam's files, with a copy of the one from before"""
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as h:
        old = h.read()
    try:
        new = make(old)
    except (StopIteration, IndexError, TypeError):
        new = None
    if new is None or new.count("{") != new.count("}") or not new.startswith(old[:10]):
        print("not understood, left alone:", path)
        return False
    if new == old:
        return False
    if keep:
        # it may hold a sign-in
        os.makedirs(BACKUPS, exist_ok=True)
        copy = "%s/steam-%s-%s.vdf" % (BACKUPS, name, time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(path, copy)
        os.chmod(copy, 0o600)
    # Steam's games can write into this folder, and we are root: a link that lies there in place of the new file is not
    # followed
    if os.path.lexists(path + ".new"):
        os.remove(path + ".new")
    with open(
        os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
        encoding="utf-8",
        errors="surrogateescape",
        newline="",
    ) as h:
        h.write(new)
        h.flush()
        os.fsync(h.fileno())
    os.chmod(path + ".new", os.stat(path).st_mode & 0o777)
    os.replace(path + ".new", path)
    return True


# ---- what is changed


def silent(text, apps):
    """localconfig.vdf. "OverlayAppEnable" is from before: Steam does not go by it when it shows its notice at a game's
    start"""
    for key in FRIENDS:
        text = put(text, ("friends",), key, "0")
    for app in apps:
        text = put(text, APPS + (str(app),), "OverlayAppEnable", None)
    return put(text, ("system",), "EnableGameOverlay", "0")


def overlay_for(app):
    """right before a start, with Steam closed: the overlay only when the game hears the controller through Steam, for
    Steam learns through it which game is in front. Nothing when config.py quiet was never asked for"""
    if not app or not os.path.exists(QUIET) or running():
        return
    for f in local():
        change(
            f,
            lambda s: put(
                s,
                ("system",),
                "EnableGameOverlay",
                "1" if get(s, ("apps", str(app)), "UseSteamControllerConfig") == "2" else "0",
            ),
            "local",
            keep=False,
        )


def hears(text, app, how):
    return put(text, ("apps", str(app)), "UseSteamControllerConfig", {"on": "2", "off": "0", "default": None}[how])


def version(text, app, windows):
    """config.vdf"""
    where = VALVE + ("CompatToolMapping", str(app))
    if not windows and get(text, where, "name") is None:
        return text
    for key, value in (("priority", "250"), ("config", ""), ("name", "proton-stable" if windows else "")):
        text = put(text, where, key, value)
    return text


def running(proc="/proc"):
    for p in glob.glob(proc + "/[0-9]*/cmdline"):
        try:
            with open(p, "rb") as f:
                if os.path.basename(f.read().split(b"\0")[0]) == b"steam":
                    return True
        except OSError:
            pass
    return False


def number(name, roms=ROMS):
    """the app that is meant"""
    if name.isdigit():
        return int(name)
    try:
        with open("%s/%s.steam" % (roms, name), encoding="utf-8") as f:
            return int(re.search(r"rungameid/(\d+)", f.read())[1])
    except (OSError, TypeError):
        return None


def local():
    return glob.glob(STEAM + "/userdata/[1-9]*/config/localconfig.vdf")


def quieten(apps):
    """for every account that has signed in here"""
    done = [change(f, lambda s: silent(s, apps), "local-" + f.split("/")[-3]) for f in local()]
    if os.path.exists(STEAM + "/config/config.vdf"):
        done.append(
            change(
                STEAM + "/config/config.vdf",
                lambda s: put(s, VALVE + ("ShaderCacheManager",), "DisableShaderCache", "1"),
                "config",
            )
        )
    return any(done)


def main(argv):
    if argv == ["quiet"]:
        if running():
            sys.exit("Steam is running")
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import entries

        with open(QUIET, "w"):
            pass
        print("quiet now" if quieten(sorted(entries.installed(STEAM))) else "was quiet already")
        return
    what = argv[1:]
    if len(argv) < 2 or not (
        what in (["windows"], ["linux"])
        or what[0] == "input"
        and what[1:] in (["on"], ["off"], ["default"])
        or what[0] == "options"
        and len(what) == 2
    ):
        sys.exit(__doc__)
    if running():
        sys.exit("Steam is running")
    app = number(argv[0])
    if app is None:
        sys.exit("there is no entry %s in %s" % (argv[0], ROMS))
    if what[0] in ("windows", "linux"):
        done = change(STEAM + "/config/config.vdf", lambda s: version(s, app, what[0] == "windows"), "config")
    elif what[0] == "input":
        done = any([change(f, lambda s: hears(s, app, what[1]), "local-" + f.split("/")[-3]) for f in local()])
    else:
        text = what[1].replace("\\", "\\\\").replace('"', '\\"') or None
        done = any(
            [
                change(f, lambda s: put(s, APPS + (str(app),), "LaunchOptions", text), "local-" + f.split("/")[-3])
                for f in local()
            ]
        )
    print("done" if done else "as it was")


if __name__ == "__main__":
    main(sys.argv[1:])
