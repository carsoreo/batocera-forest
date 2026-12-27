#!/usr/bin/env python3
"""GameCube and Wii discs (.gcz .iso .ciso .wbfs) -> .rvz on the Batocera box, with DolphinTool.exe under the box's own Wine.
Only `delete` and `all` remove an original.

  rvz.py gamecube|wii convert [n | file ...]   make <name>.rvz.ok next to each disc: the next n, these, or all. Each is read again in
                                               full: it must give the SHA1 of the whole disc, and no problem that the original does not
                                               have. Waits during games and video. Stops before less than 60 GB would be free
  rvz.py gamecube|wii switch                   rename them to .rvz; point game list, .m3u, collections and batocera.conf at them; move
                                               the originals to /userdata/rvz-originals/<system>; reload the menu. Safe to run again
  rvz.py gamecube|wii undo                     put the originals and the old names back (before `delete`)
  rvz.py gamecube|wii delete                   for every switched disc: read the original and the .rvz again in full, and only if both are
                                               still what they were, remove the original
  rvz.py gamecube|wii all [n | file ...]       convert, switch and delete one disc after the other, first those that are converted already.
                                               NO UNDO for these discs
  rvz.py gamecube|wii status

Discs named in keep.txt, in the folder of this program, stay as they are: no step converts, switches or deletes them.
"""

import collections, fcntl, fnmatch, json, os, re, shutil, signal, subprocess as sp, sys, time, unicodedata

# on the box all are in one folder
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [BASE, os.path.join(os.path.dirname(BASE), "chd")]
sys.path.append(os.path.dirname(BASE))
import chd2, image
from forest import settings
from chd2 import at, log, new, put, sha, stamp, state, stem

KEEP_FREE = settings.get("rvz_free")  # GB
LIMIT = 1800  # seconds for one call of DolphinTool, without the time it stands still for a game
KEEP = BASE + "/keep.txt"
KEEP_FIRST = """# Discs that stay as they are, for GameCube and Wii. One name or shell pattern (* ?) a line; capitals do not matter.
# Read again for every disc. The first ones are for Slippi and for mods, which need the plain image.
Super Smash Bros. Melee*
20XX*
*Slippi*
*Patched*
Super Smash Bros. Brawl*
"""
PROGRAM = "/userdata/system/dolphintool"  # DolphinTool.exe, its folder Sys, and the Wine prefix
WORK = PROGRAM + "/tmp"
WINE = "/usr/wine/wine-tkg"
RUN = ["nice", "-n", "19", WINE + "/lib/wine/x86_64-unix/wine64", PROGRAM + "/DolphinTool.exe"]
# with our folder, in the environment of all we start: Wine's helpers are not our children
MARK = "FOREST_RVZ"
ENV = {k: v for k, v in os.environ.items() if k != "DISPLAY"}
ENV.update(
    {
        MARK: BASE,
        "HOME": "/userdata/system",
        "WINEPREFIX": PROGRAM + "/prefix",
        "WINEDEBUG": "-all",
        "WINEDLLOVERRIDES": "mscoree,mshtml,winemenubuilder.exe=",
        "LD_LIBRARY_PATH": "/lib32:%s/lib/wine/i386-unix:/lib:/usr/lib:%s/lib/wine/x86_64-unix" % (WINE, WINE),
    }
)


# ---- the discs to keep


def rules():
    """the lines of the list. A list that cannot be read ends the run: nothing may be converted or deleted then"""
    for _ in range(5):  # an editor may be writing it this moment
        try:
            with open(KEEP, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            raw = b""
        if raw:
            break
        time.sleep(1)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if not raw or "\0" in text:
        sys.exit(
            "STOP: %s is empty, gone or not saved as UTF-8 (to keep nothing, leave one line that starts with #)" % KEEP
        )
    return [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("#")]


def fits(n, rule):
    """does the line mean this disc? Its name counts with the old, the new and no ending, and with its folder"""
    plain = lambda x: unicodedata.normalize("NFC", x).strip().casefold()
    rule = re.sub("^(%s/(gamecube|wii)|[.])/" % re.escape(plain(os.path.dirname(chd2.ROMS))), "", plain(rule))
    return any(
        fnmatch.fnmatchcase(plain(form), rule.replace("[", "[[]"))
        for x in (n, new(n))
        for y in (x, os.path.basename(x))
        for form in (y, os.path.splitext(y)[0])
    )


def kept(n):
    return any(fits(n, rule) for rule in rules())


def lost():
    """the lines that fit no disc of either system, here or moved aside: a slip of the pen, or the disc is gone"""
    names = {
        n
        for s in ("gamecube", "wii")
        for top in (chd2.ROMS, chd2.ASIDE)
        for n in chd2.walk(os.path.dirname(top) + "/" + s, chd2.EXTS + (".rvz",))
    }
    return [rule for rule in rules() if not any(fits(n, rule) for n in names)]


def allowed(names):
    """those that are not on the list"""
    on = {n for n in names if kept(n)}
    for n in sorted(on):
        log(n, "kept on purpose")
    return [n for n in names if n not in on]


def blocked(n, v, named, really=chd2.blocked):
    """chd2's `delete` asks this for each disc. The list is read before and after, for the check in between takes
    long"""
    if kept(n):
        return "kept on purpose"
    why = really(n, v, named)
    if not why and kept(n):
        v.pop("deleting", None)
        return "kept on purpose"
    return why


def switch(only=None):
    return chd2.switch(
        set(allowed([n for n, v in state().items() if not v.get("deleted") and (only is None or n in only)]))
    )


# ---- DolphinTool


def send(sig):
    """to every process that we started, and what those started. Returns how many"""
    count = 0
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/environ" % p, "rb") as f:
                ours = (MARK + "=" + BASE).encode() in f.read().split(b"\0")
            if ours and int(p) != os.getpid():
                os.kill(int(p), sig)
                count += 1
        except OSError:
            pass
    return count


def stop():
    for _ in range(50):
        if not send(signal.SIGKILL):
            return
        time.sleep(0.1)


def tool(*args):
    """run DolphinTool. (what it said, None) or (None, why it failed). It stands still during games and video"""
    if not chd2.idle():
        log("waiting: a game or a video runs, or the menu does not answer")
        while not chd2.idle():
            time.sleep(20)
    with open(chd2.HERE + "/last.out", "w+b") as out:  # not a pipe: Wine's helpers would keep it open
        p = sp.Popen(
            RUN + list(args), env=ENV, cwd=WORK, stdin=sp.DEVNULL, stdout=out, stderr=sp.STDOUT, start_new_session=True
        )
        held, used, last, asked = False, 0, time.monotonic(), time.monotonic()
        try:
            while p.poll() is None:
                time.sleep(0.2)
                t = time.monotonic()
                used += 0 if held else t - last
                last = t
                if used > LIMIT:
                    return None, "DolphinTool did not end in %d s" % LIMIT
                if t - asked < 5:
                    continue
                asked = t
                free = chd2.idle()
                if free == held:
                    held = not free
                    send(signal.SIGCONT if free else signal.SIGSTOP)
                    log("pause" if held else "go on")
        finally:
            if p.poll() is None:
                stop()
                p.wait()
            elif held:
                send(signal.SIGCONT)
        out.seek(0)
        said = out.read().decode("utf-8", "replace").replace("\r", "")
    return (
        (said, None)
        if p.returncode == 0
        else (None, "DolphinTool %s: %d %s" % (args[0], p.returncode, said[-200:].replace("\n", " ")))
    )


def link(path, name):
    """a plain name for DolphinTool: Windows does not take every name that Linux does"""
    name += os.path.splitext(path)[1].lower()
    clear(name)
    os.symlink(path, WORK + "/" + name)
    return name


def clear(*names):
    for f in names or [f for f in os.listdir(WORK) if f.startswith(("in.", "check.", "out."))]:
        if os.path.lexists(WORK + "/" + f):
            os.remove(WORK + "/" + f)


def report(path):
    """((SHA1 of the whole disc, its problems), None) or (None, why)"""
    fd = os.open(path, os.O_RDONLY)  # read it from the disk, not from memory
    try:
        os.fsync(fd)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)
    name = link(path, "check")
    try:
        said, why = tool("verify", "-u", "user", "-i", name)
    finally:
        clear(name)
    if why:
        return None, why
    hashes, found = re.findall(r"(?m)^SHA1: ([0-9a-f]{40})$", said), re.findall(r"(?m)^Problems Found: (Yes|No)$", said)
    problems = re.findall(r"(?m)^Severity: (.*)\nSummary: (.*)$", said)
    if len(hashes) != 1 or len(found) != 1 or (found[0] == "Yes") != bool(problems):
        return None, "DolphinTool's answer is not as expected"
    return (hashes[0], collections.Counter(problems)), None


def unpack(path):
    """for chd2's `delete`: (SHA1, tracks) of what an .rvz holds right now, or (None, why)"""
    found, why = report(path)
    return (None, why) if why else (found[0], [])


# ---- one disc


def one(n):
    """make <name>.rvz.ok; returns why not, or None"""
    src, out = at(n), WORK + "/out.rvz"
    clear()
    if os.path.islink(src):
        return "it is a link"
    if any(os.path.islink(at(x)) and os.path.realpath(at(x)) == os.path.realpath(src) for x in chd2.discs()):
        return "a link points to it"
    before = stamp(src)
    found, why = report(src)
    if why:
        return why
    # DolphinTool sees another size or other blocks there
    if image.kind(src) in (b"WBFS", b"CISO"):
        name = "in.iso"
        image.unpack(src, WORK + "/in.iso", chd2.rest)
        want = sha([WORK + "/in.iso"])
    else:
        name = link(src, "in")
        want = found[0]
    # with small blocks DolphinTool mixes up two stretches of filler on some discs whose unused parts were taken out;
    # not with large ones
    for block in "131072", "2097152":
        why = tool(
            "convert", "-u", "user", "-i", name, "-o", "out.rvz", "-f", "rvz", "-b", block, "-c", "zstd", "-l", "5"
        )[1]
        if why:
            break
        if not os.path.isfile(out):
            why = "DolphinTool made no file"
            break
        if image.kind(out) != b"RVZ\1":
            why = "DolphinTool made something else"
            break
        got, why = report(out)
        if why:
            break
        if got[0] == want:
            break
        why = "the bytes differ"
        os.remove(out)
    clear(name)
    if why:
        return why
    if worse := got[1] - found[1]:
        return "a problem that the original does not have: " + "; ".join(text for _, text in worse)
    whole = sha([src])
    if stamp(src) != before:
        return "the original changed meanwhile"
    os.rename(out, stem(n) + ".rvz.ok")
    s = state()
    s[n] = {
        "files": [n],
        "dates": chd2.dates([n]),
        "old": before[0],
        "chd": os.path.getsize(stem(n) + ".rvz.ok"),
        "sha1": whole,
        "disc": want,
    }
    chd2.save(s)
    chd2.made(n)


def failed():
    try:
        with open(chd2.HERE + "/failed.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def attempt(n):
    """convert one disc. True, False, or None: no space"""
    t = time.time()
    try:
        need = os.path.getsize(at(n)) + (image.TWO if image.kind(at(n)) in (b"WBFS", b"CISO") else 0)
        if shutil.disk_usage(chd2.ROMS).free - need < KEEP_FREE * 1e9:
            log("STOP: less than %d GB would be free. `switch`, try some, `delete`, then go on" % KEEP_FREE)
            return None
        why = one(n)
    except Exception as e:
        why = repr(e)  # whatever is wrong with this disc must not end the run
    clear()
    bad = failed()
    bad.pop(n, None)
    if why:
        log("FAIL", n, why)
        bad[n] = why
    else:
        v = state()[n]
        log("OK  ", n, "%d -> %d MB, %d s" % (v["old"] >> 20, v["chd"] >> 20, time.time() - t))
    put(chd2.HERE + "/failed.json", json.dumps(bad, indent=1).encode())
    return not why


# ---- the steps


def todo(names):
    """the discs to convert, of these names or (None) of all; those that failed before come last"""
    s, here, bad = state(), chd2.discs(), failed()
    times = collections.Counter(new(n) for n in {*here, *s})
    out = []
    for n in names or ():
        if n not in here:
            log("SKIP", n, "no such disc")
    for n in here:
        if n in s or names is not None and n not in names:
            continue
        if times[new(n)] > 1:
            log("SKIP", n, "another disc has the same name")
        elif os.path.lexists(at(new(n))):
            log("SKIP", n, "an .rvz of that name is already there")
        else:
            out.append(n)
    return sorted(allowed(out), key=lambda n: n in bad)


def convert(limit, names, after=lambda n: True):
    chd2.again()
    done = row = 0
    for n in todo(names):
        if done == limit:
            break
        # put on the list meanwhile
        if not allowed([n]):
            continue
        good = attempt(n)
        if good is None:
            break
        row = 0 if good else row + 1
        done += good
        if row == 3:
            log("STOP: three discs in a row failed")
            break
        if good and not after(n):
            break
    status()


def finish(n):
    """switch one converted disc and delete its original. False: stop, something is wrong with the menu"""
    for _ in range(10):
        if not chd2.menu_idle():
            log("waiting: a game or Kodi is open, or the menu does not answer")
        while not chd2.menu_idle():
            time.sleep(60)
        good = switch({n})
        if good is not None:
            break
    if not good:
        log("STOP: the menu does not answer")
        return False
    chd2.delete({n})
    return True


def everything(limit, names):
    chd2.again()
    ready = [n for n, v in state().items() if not v.get("deleted") and (names is None or n in names)]
    for n in allowed(ready):
        if limit == 0:
            return
        if not finish(n):
            return
        limit -= limit > 0 and bool(state()[n].get("deleted"))
    convert(limit, None if names is None else [n for n in names if n not in state()], finish)


def status():
    chd2.status()
    allowed(sorted({*chd2.discs(), *(n for n, v in state().items() if not v.get("deleted"))}))
    for rule in lost():
        log("keep.txt: no disc for:", rule)
    if bad := failed():
        log("failed, tried again last:", len(bad))
    log("free: %d GB" % (shutil.disk_usage(chd2.ROMS).free / 1e9))


def main(argv):
    if (
        len(argv) < 2
        or argv[0] not in ("gamecube", "wii")
        or argv[1] not in ("convert", "switch", "undo", "delete", "all", "status")
    ):
        sys.exit(__doc__)
    system, step, rest = argv[0], argv[1], argv[2:]
    if rest and step not in ("convert", "all"):
        sys.exit(__doc__)
    limit, names = (
        (int(rest[0]), None)
        if len(rest) == 1 and rest[0].isdigit()
        else (-1, [os.path.normpath(n) for n in rest] or None)
    )
    chd2.setup(system, (".gcz", ".iso", ".ciso", ".wbfs"), "rvz", BASE)
    chd2.unpack, chd2.blocked = unpack, blocked
    if not os.path.exists(KEEP) and not any(
        os.path.exists("%s/%s/rvz-state.json" % (BASE, s)) for s in ("gamecube", "wii")
    ):
        put(KEEP, KEEP_FIRST.encode())
        log("made", KEEP)
    if step == "status":
        return status()
    lock = open(BASE + "/lock", "w")  # one for both systems: they share Wine and the menu
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another rvz.py is running")
    if step in ("convert", "delete", "all"):
        for f in RUN[3:]:
            if not os.path.isfile(f):
                sys.exit("missing: " + f)
        os.makedirs(WORK, exist_ok=True)
        if os.stat(WORK).st_dev != os.stat(chd2.ROMS).st_dev:
            sys.exit("%s and %s must be on the same drive" % (WORK, chd2.ROMS))
        for s in (signal.SIGTERM, signal.SIGHUP):
            # so that Wine is ended too
            if signal.getsignal(s) == signal.SIG_DFL:
                signal.signal(s, lambda *_: sys.exit(1))
        # what a cut left
        stop()
        clear()
    if step != "undo":
        wrong = [rule for rule in lost() if rule not in KEEP_FIRST.splitlines()]
        for rule in wrong:
            log("keep.txt: no disc for:", rule)
        if wrong and step in ("delete", "all"):
            sys.exit("STOP: correct these lines or take them out; nothing was deleted")
    {
        "convert": lambda: convert(limit, names),
        "switch": lambda: chd2.ready(switch()),
        "undo": chd2.undo,
        "delete": chd2.delete,
        "all": lambda: everything(limit, names),
    }[step]()


if __name__ == "__main__":
    main(sys.argv[1:])
