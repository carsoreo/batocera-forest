#!/usr/bin/env python3
"""PS1 (.cue + .bin) and PSP (.iso) -> .chd on the Batocera box. The steps are separate; only `delete` removes an original.

  chd2.py psx|psp convert [n]   make <name>.chd.ok next to each disc (the first n). A PS1 .chd is unpacked again and must give
                                the same bytes and the same tracks; a PSP .chd must hold the .iso's SHA1. Waits during games and video
  chd2.py psx|psp switch        rename them to .chd; point game list, .m3u, collections, batocera.conf at them; move the originals
                                to /userdata/chd-originals/<system>; reload the menu. Safe to run again at any time
  chd2.py psx|psp undo          put the originals and the old names back (before `delete`)
  chd2.py psx|psp delete        for every switched disc: hash the originals again, unpack the .chd again, and only if both still give
                                the SHA1 from the conversion, remove the originals
  chd2.py psx|psp status
`convert` stops before less than 5 GB would be free: a game could not save on a full disk.
Keep it in the folder that holds chd.py and the psx/ and psp/ folders with the state files, and that beside forest/.
"""

import fcntl, hashlib, html, json, os, re, shutil, subprocess as sp, sys, time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
sys.path.append(os.path.dirname(BASE))
import chd
from forest import kodi

state, put, nice = chd.state, chd.put, ["nice", "-n", "19", chd.CHDMAN]


def setup(system, exts, kind="chd", base=BASE):
    """which system, the endings of its originals, what they become, and the folder for the state files (rvz.py uses
    this too)"""
    global SYS, EXTS, KIND, EXT, ROMS, ASIDE, HERE
    SYS, EXTS, KIND, EXT = system, exts, kind, "." + kind
    ROMS = chd.ROMS = "/userdata/roms/" + SYS
    ASIDE = "/userdata/%s-originals/" % KIND + SYS
    HERE = chd.HERE = base + "/" + SYS
    os.makedirs(HERE, exist_ok=True)
    chd.LOG, chd.STATE = "%s/%s.log" % (HERE, KIND), "%s/%s-state.json" % (HERE, KIND)


menu_idle = chd.idle
LISTS = ("/userdata/system/collections/state.json", "/userdata/system/collections/picks.json")
KEEP_FREE = 5  # GB
WAIT = 30  # /reloadgames answers before the menu has saved and re-read its lists

log = chd.log


# asked every few seconds for as long as a job runs
KODI = kodi.Line(keeps=60)


def playing():
    """does Kodi play something? None: there is no Kodi that answers"""
    said = KODI.ask("Player.GetActivePlayers", wait=3)
    return None if said is None else bool(said)


def idle():
    try:
        game = "NO GAME" not in chd.r.urlopen("http://localhost:1234/runningGame", timeout=10).read().decode()
    except Exception:
        return (
            playing() is False
        )  # a box that starts in Kodi: the menu does not answer until Kodi is closed, and no game can run
    return not game and not playing()


chd.idle = idle

at = lambda n: os.path.join(ROMS, n)
aside = lambda n: os.path.join(ASIDE, n)
now = lambda n: aside(n) if os.path.exists(aside(n)) else at(n)  # where an original is now
stem = lambda n: at(os.path.splitext(n)[0])
new = lambda n: os.path.splitext(n)[0] + EXT
stamp = lambda p: (lambda s: (s.st_size, s.st_mtime_ns, s.st_ino))(os.stat(p))
inside = lambda f: not f.startswith(("..", "/"))


def walk(root, exts):
    for d, _, files in os.walk(root):
        rel = os.path.relpath(d, root)
        if rel.split("/")[0] in ("images", "videos", "manuals", "media"):
            continue
        for f in files:
            if f.lower().endswith(exts):
                yield os.path.normpath(os.path.join(rel, f))


def discs():
    return sorted(walk(ROMS, EXTS))


def save(s):
    put(chd.STATE, json.dumps(s, indent=1).encode())


def cue(path, find=lambda p: p):
    """the .bin files, and for each track its kind and the sector it starts at, counted over all files"""
    bins, tracks, base = [], [], 0
    for line in open(path, encoding="utf-8", errors="surrogateescape"):
        if m := re.match(r'\s*FILE\s+"(.+)"\s+BINARY', line, re.I) or re.match(r"\s*FILE\s+(\S+)\s+BINARY", line, re.I):
            base += os.path.getsize(find(bins[-1])) // 2352 if bins else 0
            bins.append(os.path.join(os.path.dirname(path), m[1]))
        elif m := re.match(r"\s*TRACK\s+\d+\s+(\S+)", line, re.I):
            kind = m[1].upper()
        elif m := re.match(r"\s*INDEX\s+01\s+(\d+):(\d+):(\d+)", line, re.I):
            tracks.append((kind, base + (int(m[1]) * 60 + int(m[2])) * 75 + int(m[3])))
    return bins, tracks


def rest():
    """wait here for as long as a game or a video runs; looks every 5 seconds"""
    said = False
    while time.time() - rest.asked > 5:
        rest.asked = time.time()
        if not idle():
            if not said:
                log("waiting: a game or a video runs, or the menu does not answer")
                said = True
            time.sleep(20)
            rest.asked = 0


rest.asked = 0


def sha(paths, each=None):
    """the SHA1 of all the files as one; each, a dict, also gets the SHA1 of every file. Waits during games and video"""
    h = hashlib.sha1()
    for p in paths:
        one = hashlib.sha1()
        with open(p, "rb") as f:
            while b := f.read(8 << 20):
                h.update(b)
                one.update(b)
                rest()
        if each is not None:
            each[p] = one.hexdigest()
    return h.hexdigest()


def tidy():
    for f in (HERE + "/back.cue", HERE + "/back.bin"):
        if os.path.exists(f):
            os.remove(f)


def unpack(path):
    """(SHA1, tracks) of what a .chd holds right now, or (None, why)"""
    tidy()
    if chd.quiet(nice + ["verify", "-i", path])[0]:
        return None, "verify"
    if SYS == "psp":
        m = re.search(
            r"(?m)^Data SHA1:\s*([0-9a-f]{40})",
            sp.run([chd.CHDMAN, "info", "-i", path], capture_output=True, text=True, errors="replace").stdout,
        )
        return (m[1], []) if m else (None, "no SHA1 in it")
    try:
        code, out = chd.quiet(nice + ["extractcd", "-i", path, "-o", HERE + "/back.cue", "-ob", HERE + "/back.bin"])
        if code:
            return None, "extract: " + out[-200:].replace("\n", " ")
        return sha([HERE + "/back.bin"]), cue(HERE + "/back.cue")[1]
    finally:
        tidy()


class Full(Exception):
    pass


def one(n):
    src, part, ok = at(n), stem(n) + ".chd.part", stem(n) + ".chd.ok"
    if any(new(k) == new(n) for k in state()):
        return "another disc has the same name"
    for f in (part, ok):
        if os.path.exists(f):
            os.remove(f)
    psx = SYS == "psx"
    bins, tracks = cue(src) if psx else ([src], [])
    files = [os.path.relpath(p, ROMS) for p in ([src] + bins if psx else [src])]
    before = dates(files)
    # the .chd, and a PS1 disc that is unpacked again
    if shutil.disk_usage(ROMS).free < KEEP_FREE * 1e9 + (2 if psx else 1) * sum(map(os.path.getsize, bins)):
        raise Full
    # that is done here, maybe on another disk
    if psx and shutil.disk_usage(HERE).free < KEEP_FREE * 1e9 + sum(map(os.path.getsize, bins)):
        raise Full
    code, out = chd.quiet(
        nice + (["createcd"] if psx else ["createdvd", "-hs", "2048"]) + ["-i", src, "-o", part, "-np", "3"]
    )
    if code or not os.path.exists(part):
        return "create: " + out[-200:].replace("\n", " ")
    want = sha(bins)
    got, again = unpack(part)
    if got is None:
        return again
    if again != tracks:
        return "tracks differ: %s / %s" % (tracks[:3], again[:3])
    if got != want:
        return "the bytes differ"
    if dates(files) != before:
        return "the original changed meanwhile"
    os.rename(part, ok)
    s = state()
    s[n] = {
        "files": files,
        "dates": before,
        "old": sum(map(os.path.getsize, bins)),
        "chd": os.path.getsize(ok),
        "sha1": want,
        "tracks": len(tracks),
    }
    save(s)
    made(n)


def dates(files):
    """size and time of each: by them another one is seen"""
    return [[s.st_size, s.st_mtime_ns] for s in (os.stat(now(f)) for f in files)]


def other(v):
    """is an original not the one that was converted? OSError: a part is missing"""
    if "dates" in v:
        return dates(v["files"]) != v["dates"]
    return sum(os.path.getsize(now(f)) for f in v["files"][len(v["files"]) > 1 :]) != v["old"]


def again():
    """forgets what was converted once and is no more, or it would be passed over for ever: its new file is gone, there is another original
    now, or one has come back after both steps"""
    s = state()
    names = {new(n) for n in discs()}
    for n, v in list(s.items()):
        ok, there = stem(n) + EXT + ".ok", [os.path.exists(p) for p in (stem(n) + EXT + ".ok", at(new(n)))]
        if v.get("deleted"):
            # with other parts than before, or another ending
            gone = new(n) in names and not any(there)
        elif v.get("switched") or v.get("busy"):
            continue
        else:
            try:
                gone = other(v)
            except OSError:
                continue  # a part of it is missing: that is said elsewhere
            gone = not any(there) or there[0] and gone
        if gone:
            log("AGAIN", n, "it is another one than was converted" if any(there) else "what was made of it is gone")
            if os.path.exists(ok):
                os.replace(ok, ok + ".old")
                log("its file is kept until there is a new one:", os.path.basename(ok) + ".old")
            del s[n]
            save(s)


def made(n):
    """there is a new one, and the old one goes. Not if that was much larger: then the new original may be a copy that broke off"""
    ok = stem(n) + EXT + ".ok"
    if not os.path.exists(ok + ".old"):
        return
    if os.path.getsize(ok) < 0.9 * os.path.getsize(ok + ".old"):
        log("KEPT", os.path.basename(ok) + ".old", "it is larger than the new one: is the new original whole?")
    else:
        os.remove(ok + ".old")


def convert(limit):
    again()
    done = 0
    for n in discs():
        if n in state() or os.path.exists(stem(n) + ".chd"):
            continue
        if done == limit:
            break
        t = time.time()
        done += 1
        try:
            bad = one(n)
        except Full:
            log("STOP: less than %d GB would be free. `switch`, try some, `delete`, then go on" % KEEP_FREE)
            break
        except Exception as e:
            bad = repr(e)  # a .cue that names a missing file, or makes no sense, must not end the run
        v = state().get(n)
        if bad:
            log("FAIL", n, bad)
            tidy()
            if os.path.exists(stem(n) + ".chd.part"):
                os.remove(stem(n) + ".chd.part")
        else:
            log(
                "OK  ",
                n,
                "%d -> %d MB, %d tracks, %d s" % (v["old"] >> 20, v["chd"] >> 20, v["tracks"], time.time() - t),
            )
    status()


def users():
    """for each file a .cue names, in lower case: the .cue files, here or moved aside, that name it"""
    out = {}
    for root in (ROMS, ASIDE):
        for c in walk(root, ".cue"):
            for m in re.finditer(
                r'(?mi)^\s*FILE\s+(?:"(.+)"|(\S+))',
                open(os.path.join(root, c), encoding="utf-8", errors="surrogateescape").read(),
            ):
                f = os.path.relpath(os.path.join(ROMS, os.path.dirname(c), (m[1] or m[2]).replace("\\", "/")), ROMS)
                out.setdefault(f.lower(), set()).add(c)
    return out


def playlists(pairs, write=True):
    """point the lines of every .m3u, in any folder, at the other name; returns (files changed, {lower-case path: .m3u}
    of the lines)"""
    swap = {a: b for a, b in pairs}
    low = {a.lower(): b for a, b in pairs}
    count, named = 0, {}
    for m in walk(ROMS, ".m3u"):
        raw = open(at(m), "rb").read()
        lines = raw.split(b"\n")
        gone = []
        for i, l in enumerate(lines):
            text = os.fsdecode(l)
            path = text.lstrip("\ufeff").split("|")[0].strip()
            if not path or path.startswith("#"):
                continue
            rel = os.path.relpath(os.path.join(ROMS, os.path.dirname(m), path.replace("\\", "/")), ROMS)
            named[rel.lower()] = m
            to = swap.get(rel) or (None if os.path.exists(at(rel)) else low.get(rel.lower()))
            if to:
                keep = path[: -len(os.path.splitext(path)[1])] + os.path.splitext(to)[1]
                lines[i] = os.fsencode(text.replace(path, keep, 1))
                rel = to
            if write and not os.path.exists(at(rel)):
                gone.append(rel)
        data = b"\n".join(lines)
        if write and data != raw:
            back = HERE + "/before-" + m.replace("/", "__")
            if not os.path.exists(back):
                put(back, raw)
            put(at(m), data)
            count += 1
        if gone:
            log("MISSING in", m, gone)
    return count, named


TAG = re.compile(r"(<path>)\s*([^<]*?)\s*(</path>)")


def listed(path):
    """a <path> of the game list as we write names: from the system's folder on"""
    p = html.unescape(path)
    return p[len(ROMS) + 1 :] if p.startswith(ROMS + "/") else p[2:] if p.startswith("./") else p


def cut(raw=None):
    """is the game list only half there? The menu writes it in place. raw: what was read of it"""
    path = ROMS + "/gamelist.xml"
    if raw is None:
        raw = open(path, "rb").read() if os.path.isfile(path) else b"</gameList>"
    return not raw.rstrip().endswith((b"</gameList>", b"<gameList />", b"<gameList/>"))


def mentions():
    """{lower-case path: where} of all that a list still asks for: .m3u, the game list, collections, batocera.conf"""
    named = playlists([], write=False)[1]
    text = lambda p: open(p, "rb").read().decode("utf-8", "surrogateescape") if os.path.isfile(p) else ""
    for _, p, _ in TAG.findall(text(ROMS + "/gamelist.xml")):
        named.setdefault(listed(p).lower(), "gamelist.xml")
    for f in os.listdir(chd.COLL) if os.path.isdir(chd.COLL) else []:
        for line in map(str.strip, text(os.path.join(chd.COLL, f)).split("\n")) if f.endswith(".cfg") else []:
            for top in (ROMS + "/", "./roms/%s/" % SYS):
                if line.startswith(top):
                    named.setdefault(line[len(top) :].lower(), f)
    for name in re.findall(r'(?m)^%s\["(.+?)"\]' % re.escape(SYS), text(chd.CONF)):
        named.setdefault(name.lower(), "batocera.conf")
    return named


def gamelist(pairs):
    """give the entries their other name; if the menu already made a second entry of that name, keep one with everything
    both know"""
    path = ROMS + "/gamelist.xml"
    if not os.path.isfile(path):
        return 0
    raw = open(path, "rb").read()
    text = raw.decode("utf-8", "surrogateescape")
    swap = dict(pairs)
    names = set(swap.values())
    count = 0
    tag = TAG
    if cut(raw):
        log("the game list is only half there: not changed; run this again")
        return 0

    def rel(block):
        m = tag.search(block)
        return listed(m[2]) if m else ""

    kids = lambda b: dict(re.findall(r"<([A-Za-z_]\w*)(?:\s[^>]*)?>([^<]*)</\1>", b))
    seen = {}
    parts = re.split(r"([ \t]*<game(?:\s[^>]*)?>.*?</game>[ \t]*\r?\n?)", text, flags=re.S)
    for i in range(1, len(parts), 2):
        b = parts[i]
        p = rel(b)
        if p in swap:
            end = len(os.path.splitext(p)[1])
            p = swap[p]
            b = tag.sub(lambda m: m[1] + m[2][:-end] + os.path.splitext(p)[1] + m[3], b, count=1)
            count += 1
        elif p not in names:
            continue
        if p in seen:
            a = parts[seen[p]]
            ka, kb = kids(a), kids(b)
            if len(kb) > len(ka):
                a, ka, b, kb = b, kb, a, ka
            for k in set(ka) | set(kb):
                if k == "path":
                    continue
                va, vb = ka.get(k), kb.get(k)
                if k in ("playcount", "gametime"):
                    best = str(max(int(x) if (x or "").strip().isdigit() else 0 for x in (va, vb)))
                elif k == "lastplayed":
                    best = max(va or "", vb or "")
                else:
                    best = va or vb
                if best and va is None:
                    a = a.replace("</game>", "\t<%s>%s</%s>\n\t</game>" % (k, best, k), 1)
                elif best and best != va:
                    a = re.sub(r"(<%s(?:\s[^>]*)?>)[^<]*" % k, lambda m: m[1] + best, a, count=1)
            parts[seen[p]] = a
            parts[i] = ""
            count += 1
        else:
            parts[i] = b
            seen[p] = i
    data = "".join(parts).encode("utf-8", "surrogateescape")
    if data != raw:
        keep = HERE + "/before-%s-gamelist.xml" % KIND
        if not os.path.exists(keep):
            put(keep, raw)
        put(path, data)
    return count


def others(pairs):
    """collections, with what lists.py and surprise.py remember of them, and batocera.conf; returns the count of lines
    changed in each"""
    full = {top + a: top + b for a, b in pairs for top in (ROMS + "/", "./roms/%s/" % SYS)}
    plain = lambda n: os.path.basename(n).replace("=", "").replace("#", "")
    keys = {'%s["%s"]' % (SYS, f(a)): '%s["%s"]' % (SYS, f(b)) for a, b in pairs for f in (os.path.basename, plain)}

    def lines(path, change):
        if not os.path.isfile(path):
            return 0
        raw = open(path, "rb").read()
        old = raw.decode("utf-8", "surrogateescape").split("\n")
        fresh = [change(l) for l in old]
        n = sum(a != b for a, b in zip(old, fresh))
        keep = HERE + "/before-%s-" % KIND + os.path.basename(path)
        if n:
            # batocera.conf holds passwords
            if not os.path.exists(keep):
                put(keep, raw)
                os.chmod(keep, 0o600)
            put(path, "\n".join(fresh).encode("utf-8", "surrogateescape"))
        return n

    def conf(l):
        end = l.find('"]')
        if end > 0 and l[: end + 2] in keys:
            return keys[l[: end + 2]] + l[end + 2 :]
        k, eq, v = l.partition("=")
        return k + eq + full[v.strip()] if eq and v.strip() in full else l

    line = lambda l: l.replace(l.strip(), full[l.strip()]) if l.strip() in full else l

    def deep(x):
        return (
            "\n".join(map(line, x.split("\n")))
            if isinstance(x, str)
            else [deep(y) for y in x]
            if isinstance(x, list)
            else {k: deep(y) for k, y in x.items()}
            if isinstance(x, dict)
            else x
        )

    def memory(path):
        try:
            old = json.loads(open(path, "rb").read())
        except (OSError, ValueError):
            return 0
        if (fresh := deep(old)) == old:
            return 0
        put(path, (json.dumps(fresh, indent=1) + "\n").encode())
        return 1

    folder = os.listdir(chd.COLL) if os.path.isdir(chd.COLL) else []
    return sum(lines(os.path.join(chd.COLL, f), line) for f in folder if f.endswith(".cfg")) + sum(
        map(memory, LISTS)
    ), lines(chd.CONF, conf)


def menu():
    """have the menu save its play data and read its lists again; None if that is not possible now"""
    if not menu_idle():
        return log("a game or Kodi is open (or the menu is not running): nothing changed; close it and run this again")
    code = chd.reload()
    if code != 200:
        return log("the menu did not answer:", code)
    time.sleep(WAIT)
    if not menu_idle():
        return log("a game or Kodi was opened just now: nothing changed; run this again")
    if cut():
        return log("the game list is only half there: nothing changed; run this again")
    return True


def texts(pairs):
    return [gamelist(pairs), playlists(pairs)[0], *others(pairs)]


def finish(word, count, pairs):
    n = texts(pairs)
    code = chd.reload()
    time.sleep(WAIT)
    # the menu had written an old entry back
    if menu_idle() and gamelist(pairs):
        code = chd.reload()
    log(word, count, "discs; game list, .m3u, collections, batocera.conf:", n, "menu reload:", code)
    if code != 200:
        log("the menu did not reload: restart it before playing")
    return code == 200


def beside(old, fresh):
    """a game's own buttons lie beside it under its whole name"""
    for end in (".keys", ".cfg"):
        if os.path.exists(at(old) + end) and not os.path.exists(at(fresh) + end):
            os.rename(at(old) + end, at(fresh) + end)


def switch(only=None):
    """only: these discs. Returns None when nothing was changed because the menu was not ready, else whether it has
    reloaded"""
    s = state()
    todo = [
        n
        for n, v in s.items()
        if (only is None or n in only) and not v.get("deleted") and (not v.get("switched") or v.get("busy"))
    ]
    if not s:
        return log("nothing to do")
    mine = chd.turn()  # noqa: F841 (until the end)
    if not menu():
        return
    good = []
    for n in todo:
        v = s[n]
        ok, c = stem(n) + EXT + ".ok", at(new(n))
        why = None
        have = [f for f in (ok, c) if os.path.exists(f)]
        if len(have) != 1:
            why = "its %s is not as expected" % EXT
        elif os.path.getsize(have[0]) != v["chd"]:
            why = "its %s changed size" % EXT
        elif not all(os.path.exists(now(f)) for f in v["files"]):
            why = "an original is missing"
        elif (
            other(v)
            or "dates" not in v
            and any(os.path.getmtime(now(f)) > os.path.getmtime(have[0]) for f in v["files"])
        ):
            why = "an original changed after it was converted"
        elif any(os.path.exists(at(f)) and os.path.exists(aside(f)) for f in v["files"]):
            why = "an original is there twice"
        if why:
            log("LEFT ALONE", n, why)
        else:
            good.append(n)
            v["busy"] = True
    save(s)  # from here a cut is safe: `switch` goes on with these discs, `undo` puts them back
    for n in good:
        if os.path.exists(stem(n) + EXT + ".ok"):
            os.rename(stem(n) + EXT + ".ok", at(new(n)))
    # not one that the owner put back
    pairs = [
        (n, new(n))
        for n, v in s.items()
        if n in good or v.get("switched") and os.path.exists(at(new(n))) and not os.path.exists(at(n))
    ]
    before = texts(pairs)
    use = users()
    for n in good:
        for f in s[n]["files"]:
            if not inside(f) or not os.path.exists(at(f)):
                continue
            if any(u not in good and not s.get(u, {}).get("switched") for u in use.get(f.lower(), ()) if u != n):
                log("stays, another .cue uses it:", f)
                continue
            try:
                os.makedirs(os.path.dirname(aside(f)), exist_ok=True)
                os.rename(at(f), aside(f))
            except OSError as e:
                log("could not move", f, e)  # it stays where it is; undo and delete look in both places
        beside(n, new(n))
    for n in good:
        s[n]["switched"] = True
        s[n].pop("busy", None)
    save(s)
    log("changed:", before)
    return finish("switch:", len(good), pairs)


def ready(done):
    """for the shell: `switch && delete` goes on only when the menu knows the new names"""
    if not done and state():
        sys.exit(1)


def undo():
    s = state()
    todo = [n for n, v in s.items() if not v.get("deleted") and (v.get("switched") or v.get("busy"))]
    if not todo:
        return log("nothing to do")
    mine = chd.turn()  # noqa: F841 (until the end)
    if not menu():
        return
    good = []
    for n in todo:
        ok, c = stem(n) + EXT + ".ok", at(new(n))
        fs = s[n]["files"]
        if not all(os.path.exists(now(f)) for f in fs):
            log("LEFT ALONE", n, "an original is missing (a `delete` had begun?): the %s stays in use" % EXT)
        elif any(os.path.exists(at(f)) and os.path.exists(aside(f)) for f in fs):
            log("LEFT ALONE", n, "a new file is in the place of an original")
        elif os.path.exists(ok) and os.path.exists(c):
            log("LEFT ALONE", n, "it has two %s files" % EXT)
        else:
            good.append(n)
            s[n]["busy"] = True
            s[n].pop("deleting", None)
    save(s)
    for n in good:
        for f in s[n]["files"]:
            if os.path.exists(aside(f)):
                os.makedirs(os.path.dirname(at(f)), exist_ok=True)
                os.rename(aside(f), at(f))
    pairs = [(new(n), n) for n in good]
    before = texts(pairs)
    for n in good:
        beside(new(n), n)
        if os.path.exists(at(new(n))):
            os.rename(at(new(n)), stem(n) + EXT + ".ok")
    for n in good:
        s[n]["switched"] = False
        s[n].pop("busy", None)
    save(s)
    log("changed:", before)
    finish("undo:", len(good), pairs)


def blocked(n, v, named):
    """why the originals of n must stay, or None if a full copy of them exists right now. Reads the originals and the
    .chd in full"""
    c, fs = at(new(n)), v["files"]
    bins = fs[SYS == "psx" :]
    old = v.get("deleting")
    left = [f for f in fs if os.path.exists(now(f))]
    if v.get("busy"):
        return "a switch or undo was cut: run it again first"
    if not all(map(inside, fs)):
        return "it uses files outside the system's folder"
    if not os.path.isfile(c) or os.path.getsize(c) != v["chd"]:
        return "its %s is not right" % EXT
    if any(os.path.exists(at(f)) and os.path.exists(aside(f)) for f in fs):
        return "an original is there twice"
    for f in fs:
        if f.lower() in named:
            return "still named in " + named[f.lower()]
    if old is None and len(left) != len(fs):
        return "an original is missing"
    each, seen = {}, {f: stamp(now(f)) for f in left}
    if old is None:
        if sha([now(f) for f in bins], each) != v["sha1"]:
            return "an original changed after it was converted"
    else:
        sha([now(f) for f in left if f in bins], each)
        if any(old.get(f) != each[now(f)] for f in left if f in bins):
            return "an original changed after it was converted"
    got, tracks = unpack(c)
    if got != v.get("disc", v["sha1"]):
        return "its %s does not give the original bytes: " % EXT + str(tracks if got is None else "other SHA1")
    if SYS == "psx" and n in left:
        if cue(now(n), lambda p: now(os.path.relpath(p, ASIDE if now(n) == aside(n) else ROMS)))[1] != tracks:
            return "the .cue and the .chd have different tracks"
    if any(stamp(now(f)) != seen[f] for f in left):
        return "an original changed just now"
    if old is None:
        v["deleting"] = {f: each[now(f)] for f in bins}


def delete(only=None):
    s = state()
    freed = done = 0
    named = mentions()
    os.sync()
    for n, v in s.items():
        if not v.get("switched") or v.get("deleted") or only is not None and n not in only:
            continue
        try:
            why = blocked(n, v, named)
        except (OSError, ValueError) as e:
            why = repr(e)
        if why:
            log("KEPT", n, why)
            continue
        # the hashes are written down first, so a cut between two files can be taken up again
        save(s)
        use = users()
        for f in reversed(list(dict.fromkeys(v["files"]))):  # the .cue last
            if not os.path.exists(now(f)):
                continue
            if any(not s.get(u, {}).get("deleted") for u in use.get(f.lower(), ()) if u != n):
                log("stays, another .cue uses it:", f)
                continue
            freed += os.path.getsize(now(f))
            os.remove(now(f))
        v["deleted"] = True
        v.pop("deleting", None)
        save(s)
        freed -= v["chd"]
        done += 1
    for d, _, _ in os.walk(ASIDE, topdown=False):
        if not os.listdir(d):
            os.rmdir(d)
    log("deleted the originals of %d discs; %.1f GB freed" % (done, freed / 1e9))
    status()


def status():
    s = state()
    v = s.values()
    total = len(set(discs()) | set(s))
    log(
        SYS,
        "%d of %d converted, %.1f -> %.1f GB; switched %d, deleted %d"
        % (
            len(s),
            total,
            sum(x["old"] for x in v) / 1e9,
            sum(x["chd"] for x in v) / 1e9,
            sum(bool(x.get("switched")) for x in v),
            sum(bool(x.get("deleted")) for x in v),
        ),
    )
    if cut := [n for n, x in s.items() if x.get("busy")]:
        log("cut half way, run switch or undo again:", len(cut))
    for f in sorted(walk(ROMS, (".ok.old",))):
        log("kept, made of an original that was replaced; delete it when the new one is good:", f)


def converting():
    """a `convert` of the first chd2.py, which takes no lock (also one queued in the same shell command)"""
    mine, p = set(), os.getpid()
    while p > 1:
        mine.add(p)
        try:
            p = int(open("/proc/%d/stat" % p).read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError):
            break
    for p in filter(str.isdigit, os.listdir("/proc")):
        if int(p) in mine:
            continue
        try:
            line = open("/proc/%s/cmdline" % p, "rb").read().replace(b"\0", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        for m in re.finditer(r"chd2\S*\s+(\S+)\s+(?:convert|switch|undo|delete)", line):
            if m[1].strip("\"'") not in {"psx", "psp"} - {SYS}:
                return p


if __name__ == "__main__":
    if (
        len(sys.argv) < 3
        or sys.argv[1] not in ("psx", "psp")
        or sys.argv[2] not in ("convert", "switch", "undo", "delete", "status")
    ):
        sys.exit(__doc__)
    CMD = sys.argv[2]
    setup(sys.argv[1], ".cue" if sys.argv[1] == "psx" else ".iso")
    if CMD != "status":
        chd.ends_well()
        lock = open(HERE + "/lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("another chd2.py is running")
        if p := converting():
            sys.exit("another chd2.py is at work on %s (process %s): wait until it is done" % (SYS, p))
    {
        "convert": lambda: convert(int(sys.argv[3]) if len(sys.argv) > 3 else -1),
        "switch": lambda: ready(switch()),
        "undo": undo,
        "delete": delete,
        "status": status,
    }[CMD]()
