#!/usr/bin/env python3
"""Every game that is installed in Steam as an entry of its own in the games menu, with cover, logo, artwork and what Steam says of it.

  entries.py          add what is new, take out what was uninstalled; nothing else is touched
  entries.py show     what it would do
  entries.py remove   take out all that it has added; also when the feature is switched off
  entries.py later    the first, in the background; when the feature is off, or that is cut short, after the next game

Runs after Steam was closed (game-end.sh). Batocera starts such an entry with Steam out of sight and ends Steam with the game. It has a
tool of its own, batocera-steam-update, but that goes by desktop shortcuts, which Steam's Big Picture never makes. An entry that somebody
made by hand stays as it is: ours are listed in entries.json. The pictures come from Steam's public store data; no account is asked for."""

import glob
import html
import http.client
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forest import menu, process, qt  # noqa: E402
import config  # noqa: E402

ROOT = os.environ.get("FOREST_ROOT", "")  # goes before every path; the tests use a folder
STEAM = ROOT + config.STEAM
ROMS = ROOT + "/userdata/roms/steam"
OURS = ROOT + "/userdata/system/steam-games/entries.json"
TOOLS = re.compile(
    r"^(Proton\b|Steam Linux Runtime|Steamworks|SteamVR$)|Redistributable|Dedicated Server|\bSoundtrack$", re.I
)
STORE = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json="
DETAILS = "https://store.steampowered.com/api/appdetails?appids=%d&l=english"
ASSETS = "https://shared.fastly.steamstatic.com/store_item_assets/"
# how often it asks for words and pictures; some games are no longer in the store
TRIES = 5
KEPT = ("name", "playcount", "lastplayed", "gametime", "favorite", "hidden", "kidgame", "emulator", "core")
SHARED = {24, 37, 39}  # Steam's categories for several players on one screen
MONTHS = "JanFebMarAprMayJunJulAugSepOctNovDec"


def fetch(url):
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": "batocera-forest"}), timeout=20
        ) as r:
            return r.read()
    except (OSError, ValueError, http.client.HTTPException):
        return None


# ---- what is installed


def installed(steam=STEAM):
    """{app id: (name, its library)} of the games whose files are complete, in all of Steam's libraries"""
    folders, found = config.libraries(steam), {}
    for path in sorted(p for d in folders for p in glob.glob(glob.escape(d) + "/appmanifest_*.acf")):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                said = dict(config.values(f.read()))
        except OSError:
            continue
        if (
            said.get("appid", "").isdigit()
            and said.get("name")
            and said.get("StateFlags", "0").isdigit()
            and int(said["StateFlags"]) & 4
            and not TOOLS.search(said["name"])
        ):
            found[int(said["appid"])] = said["name"], os.path.dirname(path)
    return found


def uninstalled(app, mine, steam=STEAM):
    """is it really gone? Not when its manifest is there and only half written, or its disk is not plugged in"""
    home = mine.get("library") or steam + "/steamapps"
    return os.path.isdir(home) and not any(
        os.path.exists("%s/appmanifest_%d.acf" % (d, app)) for d in {home} | config.libraries(steam)
    )


def file_name(name):
    name = re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name))
    # a file's name has 255 bytes at most, a letter of Japanese is three, and ours get an ending
    return name.encode()[:200].decode("utf-8", "ignore").strip(" .") or "Game"


def app_of(path):
    """the app that an entry starts, or None"""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            hit = re.search(r"rungameid/(\d+)", f.read(200))
        return int(hit[1]) if hit else None
    except OSError:
        return None


def there(roms=ROMS):
    return {app: p for p in glob.glob(glob.escape(roms) + "/*.steam") if (app := app_of(p))}


# ---- what Steam says of a game


def released(text):
    """ "Nov 4, 2014" or "4 Nov, 2014" as the menu writes it"""
    month, year, day = (
        re.search("|".join(MONTHS[i : i + 3] for i in range(0, 36, 3)), text or ""),
        re.search(r"\b\d{4}\b", text or ""),
        re.search(r"\b\d{1,2}\b", text or ""),
    )
    return (
        "%s%02d%02dT000000" % (year[0], MONTHS.index(month[0]) // 3 + 1 if month else 1, int(day[0]) if day else 1)
        if year
        else ""
    )


def about(said):
    """the menu's words for what the store says"""
    kinds = {c.get("id") for c in said.get("categories", [])}
    score = (said.get("metacritic") or {}).get("score")
    return {
        "desc": re.sub(r"\s+", " ", html.unescape(said.get("short_description") or "")).strip(),
        "developer": ", ".join(said.get("developers", [])[:2]),
        "publisher": ", ".join(said.get("publishers", [])[:1]),
        "genre": ", ".join(g["description"] for g in said.get("genres", [])[:2]),
        "releasedate": released((said.get("release_date") or {}).get("date")),
        "players": "1-4" if kinds & SHARED else "1",
        "rating": "%.2f" % (score / 100) if score else "",
    }


def pictures(app, get=fetch, steam=STEAM):
    """(cover, wide artwork, logo) as they come, None for what there is none of"""
    ask = {
        "ids": [{"appid": app}],
        "context": {"language": "english", "country_code": "US"},
        "data_request": {"include_assets": True},
    }
    try:
        a = json.loads(get(STORE + urllib.parse.quote(json.dumps(ask))))["response"]["store_items"][0].get("assets", {})
    except (TypeError, ValueError, KeyError, IndexError):
        a = {}
    base = ASSETS + a.get("asset_url_format", "steam/apps/%d/${FILENAME}" % app)
    first = lambda *names: next(
        (d for d in (get(base.replace("${FILENAME}", a[n])) for n in names if a.get(n)) if d), None
    )
    mark = None
    for path in sorted(glob.glob("%s/appcache/librarycache/%d/**/logo*.png" % (steam, app), recursive=True)):
        try:
            with open(path, "rb") as f:
                mark = f.read()
                break
        except OSError:
            pass
    return (
        first("library_capsule_2x", "library_capsule"),
        first("library_hero_2x", "library_hero"),
        mark or get("https://cdn.cloudflare.steamstatic.com/steam/apps/%d/logo.png" % app),
    )


def draw(folder, name, cover, wide, mark):
    """the pictures in the menu's sizes; {the menu's word: path}. Qt reads and writes them: the box's Pillow knows no
    JPEG"""
    qt.offscreen()
    from PyQt5 import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    Qt = QtCore.Qt
    os.makedirs(folder, exist_ok=True)
    out = {}

    def save(picture, kind, ending, quality=88):
        if picture.save("%s/%s-%s.%s" % (folder, name, kind, ending), None, quality):
            return "./images/%s-%s.%s" % (name, kind, ending)

    if cover and not (i := QtGui.QImage.fromData(cover)).isNull():
        out["image"] = save(i.scaled(600, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation), "image", "jpg")
    if wide and not (i := QtGui.QImage.fromData(wide)).isNull():
        i = i.scaled(1920, 1080, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        save(i.copy((i.width() - 1920) // 2, (i.height() - 1080) // 2, 1920, 1080), "scene", "jpg")
    if mark and not (i := QtGui.QImage.fromData(mark)).isNull():
        i = i.convertToFormat(QtGui.QImage.Format_ARGB32)
        full = QtGui.QRegion(QtGui.QBitmap.fromImage(i.createAlphaMask())).boundingRect()
        if not full.isEmpty():
            i = i.copy(full)
        out["marquee"] = save(i.scaled(640, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation), "marquee", "png", -1)
    del app
    return {k: v for k, v in out.items() if v}


# ---- the menu


def element(path, name, words):
    line = lambda k, v: "\t\t<%s>%s</%s>\n" % (k, html.escape(str(v), quote=False), k)
    return "\t<game>\n%s\t</game>\n" % "".join(
        line(k, v) for k, v in {"path": "./" + os.path.basename(path), "name": name, **words}.items() if v
    )


def tell(what, games, ask=menu.ask):
    """addgames or removegames, for the menu that is open"""
    if games:
        ask("/%s/steam" % what, "<gameList>\n%s</gameList>" % "".join(games), timeout=60)


def remembered(file, ask=menu.ask):
    """what the menu knows of an entry and must not forget when it is told of it again. OSError when it does not say"""
    try:
        games = json.loads(ask("/systems/steam/games", timeout=20))
    except (ValueError, TypeError):
        return {}
    hit = next((g for g in games if os.path.basename(str(g.get("path", ""))) == file), {})
    # it calls what it was not told of by the name of the file
    return {k: hit[k] for k in KEPT if hit.get(k) and (k, hit[k]) != ("name", os.path.splitext(file)[0])}


# ---- our own list: {app id: {"file": name of the entry, "library": where Steam has the game, "done": words and
# pictures are there, "tries": number}}


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            said = json.load(f)
    except (OSError, ValueError):
        return {}
    return {a: v for a, v in said.items() if isinstance(v, dict) and v.get("file")} if isinstance(said, dict) else {}


def write(path, said):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(said, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def plan(games, entries, ours, roms=ROMS, gone=uninstalled):
    """([(app, name, file) to add or to complete], [app to take out]). Out goes only what we have put in"""
    new, taken = [], {os.path.basename(p).lower() for p in entries.values()}
    for app, (name, _) in sorted(games.items(), key=lambda g: g[1][0].lower()):
        mine = ours.get(str(app))
        if app in entries:
            if mine and not mine.get("done") and mine["file"] == os.path.basename(entries[app]):
                new.append((app, name, mine["file"]))
            continue
        file = file_name(name) + ".steam"
        # two of one name
        if file.lower() in taken or os.path.exists("%s/%s" % (roms, file)):
            file = "%s (%d).steam" % (file_name(name), app)
        taken.add(file.lower())
        new.append((app, name, file))
    old = [
        app
        for app, p in sorted(entries.items())
        if app not in games and (m := ours.get(str(app))) and m["file"] == os.path.basename(p) and gone(app, m)
    ]
    return new, old


def take_out(apps, ours, book, roms, ask):
    for app in apps:
        file = ours[str(app)]["file"]
        name = os.path.splitext(file)[0]
        # somebody has put an entry of their own in its place
        if os.path.exists("%s/%s" % (roms, file)) and app_of("%s/%s" % (roms, file)) != app:
            del ours[str(app)]
            write(book, ours)
            continue
        for p in [file] + ["images/%s-%s" % (name, k) for k in ("image.jpg", "scene.jpg", "marquee.png")]:
            try:
                os.remove("%s/%s" % (roms, p))
            except OSError:
                pass
        del ours[str(app)]
        write(book, ours)
        print("gone:", name, flush=True)
        try:
            tell("removegames", [element(file, name, {})], ask)
        except OSError:
            pass  # the menu leaves out what has no file at its next start


def main(argv, steam=STEAM, roms=ROMS, book=OURS, get=fetch, ask=menu.ask):
    ours = read(book)
    if argv == ["remove"]:
        take_out([int(a) for a in ours], ours, book, roms, ask)
        return 0
    if not os.path.isdir(steam + "/steamapps"):
        print("Steam is not installed")
        return 0
    begun = time.time()
    games = installed(steam)
    new, old = plan(games, there(roms), ours, roms, lambda app, mine: uninstalled(app, mine, steam))
    for app, (_, home) in games.items():
        # moved to another disk
        if (mine := ours.get(str(app))) and mine.get("library") != home and argv != ["show"]:
            mine["library"] = home
            write(book, ours)
    if argv == ["show"]:
        print(*["new: " + n for _, n, _ in new], *["gone: " + ours[str(a)]["file"] for a in old], sep="\n")
        return 0
    for app, name, file in new:
        mine = ours.get(str(app)) or {"file": file, "library": games[app][1], "tries": 0}
        mine["tries"] += 1
        first = not os.path.exists("%s/%s" % (roms, file))
        # before the file: what is not in the list counts as somebody else's
        ours[str(app)] = mine
        write(book, ours)
        said = get(DETAILS % app)
        try:
            words = about(json.loads(said)[str(app)]["data"])
        except (TypeError, ValueError, KeyError):
            words = {}  # no network, or a game that the store no longer has
        words.update(draw(roms + "/images", os.path.splitext(file)[0], *pictures(app, get, steam)))
        path = "%s/%s" % (roms, file)
        if first:
            with open(path + ".new", "w", encoding="utf-8") as f:
                f.write("steam://rungameid/%d\n" % app)
            os.replace(path + ".new", path)
        try:
            tell("addgames", [element(path, name, {**words, **({} if first else remembered(file, ask))})], ask)
            heard = True
        except OSError:
            heard = False
        mine["done"] = heard and (bool(words.get("desc") and words.get("image")) or mine["tries"] >= TRIES)
        write(book, ours)
        print("new:" if first else "again:", name, "" if mine["done"] else "(not complete yet)", flush=True)
    take_out(old, ours, book, roms, ask)
    loud = os.path.exists(os.path.dirname(book) + "/quiet") and config.running()
    # config.py quiet: for the new ones too
    if os.path.exists(os.path.dirname(book) + "/quiet") and not loud:
        config.quieten(sorted(games))
    # game-end.sh starts this again when Steam has changed something since
    if not loud and all(m.get("done") for m in ours.values()):
        with open(book + ".time", "w"):
            pass
        os.utime(book + ".time", (begun, begun))
    return 0


def later():
    import subprocess

    # game-end.sh looks again then
    try:
        os.remove(OURS + ".time")
    except OSError:
        pass
    subprocess.Popen(
        ["nice", "-n", "10", sys.executable, os.path.abspath(__file__)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["later"]:
        sys.exit(later())
    lock = process.only_copy(ROOT + "/var/run/steam-entries.lock")
    if sys.argv[1:] == ["remove"]:
        sys.exit(main(["remove"]) if lock else "entries are being added at this moment: try again in a minute")
    sys.exit(main(sys.argv[1:]) if lock and not process.off("steam-games") else 0)
