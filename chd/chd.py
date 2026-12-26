#!/usr/bin/env python3
"""PS2 .iso -> .chd on the Batocera box. Nothing is deleted until a .chd passes two checks, and no .iso that is
another one than was converted.

  chd.py convert [name.iso ...]   make <name>.chd.ok next to each .iso (all of them if none named); checks:
                                  chdman verify, and the .chd's data SHA1 equals the .iso's SHA1
  chd.py switch [name.iso ...]    for every .iso with a .chd.ok: rename it to .chd, point the game list, the
                                  collections and batocera.conf at it, reload the games menu, then delete the .iso.
                                  Waits until no game and no Kodi is running.
  chd.py status
"""

import fcntl, hashlib, json, os, re, signal, subprocess as sp, sys, time, urllib.request as r

ROMS = "/userdata/roms/ps2"
HERE = os.path.dirname(os.path.abspath(__file__))
LOG, STATE = HERE + "/chd.log", HERE + "/chd-state.json"
CHDMAN = "/usr/bin/mame/chdman"
CONF = "/userdata/system/batocera.conf"
COLL = "/userdata/system/configs/emulationstation/collections"
TURN = "/var/run/forest-lists.lock"


def log(*a):
    # a name that is not UTF-8
    line = (time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)).encode("utf-8", "replace").decode()
    try:
        print(line, flush=True)
    except OSError:  # a full disk must not stop a switch half way
        pass
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def state():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}


def save(s):
    json.dump(s, open(STATE + ".tmp", "w"), indent=1)
    os.replace(STATE + ".tmp", STATE)


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            b = f.read(8 << 20)
            if not b:
                return h.hexdigest()
            h.update(b)
            while time.time() - sha1.asked > 5:
                sha1.asked = time.time()
                if not idle():
                    time.sleep(20)
                    sha1.asked = 0


def quiet(cmd):
    """run cmd, stopped for as long as a game or Kodi is open: the disk and the processor are theirs then"""
    # a file, not a pipe: chdman's progress lines would fill a pipe and stop it
    out = open(HERE + "/chd-last.out", "w+", encoding="utf-8", errors="replace")
    p = sp.Popen(cmd, stdout=out, stderr=sp.STDOUT, text=True)
    held = False
    try:
        while p.poll() is None:
            free = idle()
            if free == held:  # held and now free, or running and now busy
                os.kill(p.pid, signal.SIGCONT if free else signal.SIGSTOP)
                held = not free
                log("pause" if held else "go on")
            time.sleep(5)
    finally:
        if p.poll() is None:
            os.kill(p.pid, signal.SIGCONT)
            p.terminate()
    out.seek(max(0, out.tell() - 2000))
    tail = out.read()
    out.close()
    return p.returncode, tail


sha1.asked = 0


def holds(path):
    """the SHA1 of what a .chd holds, all of it read again; None when it is damaged"""
    if quiet(["nice", "-n", "19", CHDMAN, "verify", "-i", path])[0]:
        return None
    m = re.search(
        r"(?m)^Data SHA1:\s*([0-9a-f]{40})",
        sp.run([CHDMAN, "info", "-i", path], capture_output=True, text=True, errors="replace").stdout,
    )
    return m and m.group(1)


def isos(names):
    names = names or sorted(n for n in os.listdir(ROMS) if n.lower().endswith(".iso"))
    return [n for n in names if os.path.isfile(os.path.join(ROMS, n))]


def convert(names):
    s = state()
    for n in isos(names):
        src, ok, tmp = (
            os.path.join(ROMS, n),
            os.path.join(ROMS, n[:-4] + ".chd.ok"),
            os.path.join(ROMS, n[:-4] + ".chd.part"),
        )
        if s.get(n, {}).get("ok") and os.path.exists(ok):
            continue
        if os.path.exists(os.path.join(ROMS, n[:-4] + ".chd")):
            log("SKIP", n, "a .chd of that name is already there")
            continue
        free = os.statvfs(ROMS)
        if free.f_bavail * free.f_frsize < os.path.getsize(src) + (20 << 30):
            log("STOP: under 20 GB would be left free")
            return
        for f in (tmp, ok):
            if os.path.exists(f):
                os.remove(f)
        t = time.time()
        code, out = quiet(["nice", "-n", "19", CHDMAN, "createdvd", "-i", src, "-o", tmp, "-np", "3"])
        if code or not os.path.exists(tmp):
            log("FAIL create", n, out[-200:].replace("\n", " "))
            if os.path.exists(tmp):
                os.remove(tmp)
            continue
        got, want = holds(tmp), sha1(src)
        if got != want:
            log("FAIL check", n, "chd sha1", got, "iso sha1", want)
            os.remove(tmp)
            continue
        os.rename(tmp, ok)
        a, b = os.path.getsize(src), os.path.getsize(ok)
        s[n] = {"ok": True, "iso": a, "chd": b, "sha1": want}
        save(s)
        log("OK  ", n, "%.2f GB -> %.2f GB (%d%%) in %d s" % (a / 1e9, b / 1e9, 100 * b / a, time.time() - t))
    done = [v for v in s.values() if v.get("ok")]
    log(
        "converted so far: %d, %.1f GB -> %.1f GB"
        % (len(done), sum(v["iso"] for v in done) / 1e9, sum(v["chd"] for v in done) / 1e9)
    )


def idle():
    try:
        game = "NO GAME" not in r.urlopen("http://localhost:1234/runningGame", timeout=10).read().decode()
    except Exception:
        return False
    return not game and sp.call(["pgrep", "-x", "kodi|kodi.bin|kodi-x11|kodi-gbm|kodi-wayland"], stdout=sp.DEVNULL) != 0


def turn():
    """one program at a time changes the menu's lists and batocera.conf: this one, chd2.py for either system, rvz.py and
    collections/lists.py. Waits for the others; it is the next one's turn when what this gives is let go"""
    f = open(TURN, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("waiting: another program changes the menu's lists")
        fcntl.flock(f, fcntl.LOCK_EX)
    return f


def swap_in(path, pairs, pattern):
    """in one text file, replace each old name with the new one inside pattern (a format string); returns the count"""
    if not os.path.isfile(path):
        return 0
    text = open(path, encoding="utf-8").read()
    new, count = text, 0
    for old, chd in pairs:
        a, b = pattern % old, pattern % chd
        count += new.count(a)
        new = new.replace(a, b)
    if new != text:
        keep = os.path.join(HERE, "before-chd-" + os.path.basename(path))
        if not os.path.exists(keep):
            open(keep, "w", encoding="utf-8").write(text)
            os.chmod(keep, 0o600)  # batocera.conf holds passwords
        open(path + ".tmp", "w", encoding="utf-8").write(new)
        os.replace(path + ".tmp", path)
    return count


def xml(name):
    return name.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def reload():
    try:
        return r.urlopen("http://localhost:1234/reloadgames", timeout=180).status
    except Exception as e:
        return repr(e)


def drop_stale(pairs):
    """remove game list entries that still name a deleted .iso (the menu writes one back if it had unsaved play data)"""
    path = ROMS + "/gamelist.xml"
    text = open(path, encoding="utf-8").read()
    new, count = text, 0
    for old, _ in pairs:
        if os.path.exists(os.path.join(ROMS, old)):
            continue
        new, k = re.subn(
            r"[ \t]*<game(?: [^>]*)?>(?:(?!</game>).)*?<path>\./%s</path>.*?</game>\n?" % re.escape(xml(old)),
            "",
            new,
            flags=re.S,
        )
        count += k
    if count:
        open(path + ".tmp", "w", encoding="utf-8").write(new)
        os.replace(path + ".tmp", path)
    return count


def stamp(n):
    s = os.stat(os.path.join(ROMS, n))
    return s.st_size, s.st_mtime_ns, s.st_ino


def switch(names):
    s = state()
    ready = [
        n
        for n in isos(names)
        if s.get(n, {}).get("ok")
        and not s[n].get("switched")
        and (
            os.path.exists(os.path.join(ROMS, n[:-4] + ".chd.ok"))
            or os.path.exists(os.path.join(ROMS, n[:-4] + ".chd"))
        )
    ]
    if not ready:
        log("switch: nothing ready")
        return
    seen = {}
    for n in list(ready):
        seen[n] = stamp(n)
        if sha1(os.path.join(ROMS, n)) != s[n].get("sha1"):
            log("switch: KEPT", n, "it is another one than was converted; remove its .chd.ok and convert it again")
            ready.remove(n)
        elif (
            holds(next(p for p in (os.path.join(ROMS, n[:-4] + e) for e in (".chd.ok", ".chd")) if os.path.exists(p)))
            != s[n]["sha1"]
        ):
            log("switch: KEPT", n, "its .chd is damaged; remove that and convert it again")
            ready.remove(n)
    if not ready:
        return
    waited, mine = 0, None
    while not mine:
        while not idle():
            if waited == 0:
                log("switch: waiting until no game and no Kodi is running")
            time.sleep(60)
            waited += 1
        mine = turn()  # only now: the others would wait for the game too
        if not idle():
            mine = None
    pairs = [(n, n[:-4] + ".chd") for n in ready]
    if any(stamp(n) != seen[n] for n in ready):
        log("switch: an .iso changed just now; nothing changed, run switch again")
        return
    first = reload()  # the menu saves its unsaved play data now, so it does not write old names back later
    if first != 200:
        log("switch: the menu did not answer (%s); nothing changed" % first)
        return
    for n, c in pairs:
        ok = os.path.join(ROMS, n[:-4] + ".chd.ok")
        if os.path.exists(ok):
            os.rename(ok, os.path.join(ROMS, c))
    # some scrapers write these; the menu does not
    marks = lambda n: xml(n).replace("'", "&apos;").replace('"', "&quot;")
    g = swap_in(ROMS + "/gamelist.xml", [(f(a), f(b)) for f in (xml, marks) for a, b in pairs], "<path>./%s</path>")
    k = sum(
        swap_in(os.path.join(COLL, f), pairs, "/userdata/roms/ps2/%s\n")
        for f in (os.listdir(COLL) if os.path.isdir(COLL) else [])
        if f.endswith(".cfg")
    )
    b = swap_in(CONF, pairs, 'ps2["%s"].')
    code = reload()
    log(
        "switch: %d games; game list entries %d, collection lines %d, batocera.conf lines %d; games menu reload: %s"
        % (len(pairs), g, k, b, code)
    )
    if code != 200:
        log(
            "switch: the menu did not reload, so the .iso files are kept (each game shows twice until then); run switch again"
        )
        return
    freed = 0
    os.sync()  # a .chd that is still in memory would be lost with the power, and its .iso is gone then
    for n, c in pairs:
        src, chd = os.path.join(ROMS, n), os.path.join(ROMS, c)
        if os.path.getsize(chd) != s[n]["chd"] or stamp(n) != seen[n]:
            log("switch: KEPT", n, "it or its .chd changed")
            continue
        freed += os.path.getsize(src) - os.path.getsize(chd)
        os.remove(src)
        s[n]["switched"] = True
        save(s)
    stale = drop_stale(pairs)
    if stale:
        reload()
    log(
        "switch: done, %.1f GB freed%s"
        % (freed / 1e9, ", %d old entries removed from the game list" % stale if stale else "")
    )


if __name__ == "__main__":
    cmd, names = (sys.argv[1] if len(sys.argv) > 1 else "status"), sys.argv[2:]
    if cmd == "convert":
        convert(names)
    elif cmd == "switch":
        switch(names)
    elif cmd == "all":  # eight at a time, so the space comes back as it goes
        todo = isos(names)
        for i in range(0, len(todo), 8):
            convert(todo[i : i + 8])
            switch(todo[i : i + 8])
    elif cmd == "tidy":
        n = drop_stale([(k, k[:-4] + ".chd") for k, v in state().items() if v.get("switched")])
        print(n, "old entries removed; menu reload:", reload() if n else "not needed")
    else:
        s = state()
        print(
            len([v for v in s.values() if v.get("ok")]),
            "converted,",
            len([v for v in s.values() if v.get("switched")]),
            "switched,",
            len(isos([])),
            ".iso files left",
        )
