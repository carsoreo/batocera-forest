#!/usr/bin/env python3
"""Party Games with everything unlocked. A game that is started from the list Party Games gets the codes of codes.json that
open all characters, tracks and minigames, and a save of its own. Started from its console it is the game as the owner left it.

  unlocked.py start <system> <emulator> <core> <rom>     before the emulator: set it up, if the game was picked in that list
  unlocked.py feed <rom>                                 during an N64 game: keep its codes in the memory
  unlocked.py stop                                       after it: put every file back
  unlocked.py list                                       which of the party games have codes

The settings are files that the emulators read for one game only. What was in them is kept in `now.json` until it is put
back; after a power cut the next start of any game does that first."""

import json
import os
import re
import shutil
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = ""  # goes before every path; the tests use a folder
PARTY = "Party Games"
# the list that is open in the menu and the game under the cursor, written by the menu's hooks
PICKED, GAME = "/var/run/forest-list", "/var/run/forest-game"
NOW, OFF = "/userdata/system/unlocked/now.json", "/userdata/system/unlocked.off"
DOLPHIN, SAVES = "/userdata/saves/dolphin-emu", "/userdata/saves"
RETROARCH = "/userdata/system/configs/retroarch/config"
# where RetroArch listens for commands; unlocked.sh closes it to other computers
PORT = 55355
# bytes that stay free when the Wii of the party games is made: the games have to save
SPARE = 1 << 30
# RetroArch's own name for the core of a system with codes
CORES = {"mupen64plus-next": "Mupen64Plus-Next"}


def codes():
    with open(os.path.join(HERE, "codes.json"), encoding="utf-8") as f:
        return json.load(f)


def read(path):
    try:
        with open(ROOT + path, encoding="utf-8", errors="surrogateescape", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(path, text):
    """text None: take the file away"""
    if text is None:
        try:
            os.remove(ROOT + path)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(ROOT + path), exist_ok=True)
    with open(ROOT + path + ".new", "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(ROOT + path + ".new", ROOT + path)


def disc_id(path):
    """the six letters of a GameCube or Wii disc and its revision, in any of the formats that Dolphin plays; None when
    it is none"""
    try:
        with open(path, "rb") as f:
            h = f.read(0x60)
            if h[:4] == b"WBFS":
                f.seek(0x200)
                d = f.read(8)
            elif h[:4] == b"CISO":
                f.seek(0x8000)
                d = f.read(8)
            elif h[:4] in (b"RVZ\1", b"WIA\1"):
                d = h[0x58:0x60]
            elif h[:4] == b"\x01\xc0\x0b\xb1":
                blocks = struct.unpack_from("<I", h, 28)[0]
                f.seek(32)
                at, end = struct.unpack("<QQ", f.read(16))
                base = 32 + 12 * blocks
                flag = 1 << 63
                f.seek(base + (at & ~flag))
                d = f.read((end & ~flag) - (at & ~flag) if blocks > 1 else -1)
                d = (d if at & flag else zlib.decompress(d))[:8]
            else:
                d = h[:8]
    except (OSError, struct.error, zlib.error):
        return None
    return (d[:6].decode("ascii"), d[7]) if len(d) == 8 and re.fullmatch(rb"[A-Z0-9]{6}", d[:6]) else None


def cartridge(path):
    """the two checksums in the head of an N64 game, which name it and its revision; None when it is none"""
    try:
        with open(path, "rb") as f:
            h = f.read(0x18)
    except OSError:
        return None
    if len(h) < 0x18:
        return None
    # .v64
    if h[:4] == b"\x37\x80\x40\x12":
        h = b"".join(h[i + 1 : i + 2] + h[i : i + 1] for i in range(0, 24, 2))
    elif h[:4] == b"\x40\x12\x37\x80":
        h = b"".join(h[i : i + 4][::-1] for i in range(0, 24, 4))  # a true .n64
    return h[16:24].hex().upper() if h[:4] == b"\x80\x37\x12\x40" else None


def named(kind, title):
    """how Dolphin knows a code: a Gecko code without its author"""
    return "$" + (title.split("[")[0].strip() if kind == "Gecko" else title)


def ini(text, wanted):
    """the ini file with more lines: wanted is {section: [line, ...]}. A key that is there already gets the new value"""
    parts = re.split(r"(?m)^(?=\[)", (text or "").replace("\r\n", "\n"))
    done = set()
    for i, part in enumerate(parts):
        name = re.match(r"\[([^\]\n]*)\]", part)
        if not name or name.group(1) not in wanted or name.group(1) in done:
            continue
        done.add(name.group(1))
        lines = part.rstrip("\n").split("\n")
        new = wanted[name.group(1)]
        keys = {n.split("=")[0].strip().lower() for n in new if "=" in n and n[0] not in "$*"}
        # elsewhere two codes may well have a line in common
        twice = set(new) if name.group(1).endswith("_Enabled") else ()
        parts[i] = (
            "\n".join(
                [
                    l
                    for l in lines
                    if l not in twice and ("=" not in l or l[:1] in "$*" or l.split("=")[0].strip().lower() not in keys)
                ]
                + new
            )
            + "\n"
        )
    out = "".join(parts)
    if out and not out.endswith("\n"):
        out += "\n"
    return out + "".join("[%s]\n%s\n" % (s, "\n".join(new)) for s, new in wanted.items() if s not in done)


def dolphin(system, rom):
    found = disc_id(ROOT + rom)
    if not found:
        return None
    game, revision = found
    entry = codes().get(system, {}).get(game)
    if not entry or entry.get("revision", revision) != revision:
        return None
    wanted = {
        "Core": ["EnableCheats = True"],
        "Dolphin.Core": ["EnableCheats = True"],
        "Achievements.Achievements": ["Enabled = False"],
    }
    # "Dolphin" is its own name for its main settings; a section it does not know, as [Main.Core], it passes over
    # without a word
    if system == "wii":
        wanted["Dolphin.General"] = ["NANDRootPath = %s/Wii-party" % DOLPHIN]
    else:
        wanted["Dolphin.Core"] += [
            "SlotA = 8",
            "SlotB = 255",
            "GCIFolderAPathOverride = %s/GC-party/Card A" % DOLPHIN,
        ]  # 8: a folder with the saves, which is what the path is for; 255: no second card
    for c in entry["codes"]:
        kind = {"gecko": "Gecko", "ar": "ActionReplay", "onframe": "OnFrame"}[c["type"]]
        if c.get("lines"):
            wanted.setdefault(kind, []).extend(["$" + c["title"]] + c["lines"])
        wanted.setdefault(kind + "_Enabled", []).append(named(kind, c["title"]))
    path = "%s/GameSettings/%s.ini" % (DOLPHIN, game)
    # a game tied to one kind of controller: at a party every controller plays
    own = re.sub(r"(?ms)^\[Controls\]\s*?\n.*?(?=^\[|\Z)", "", (read(path) or "").replace("\r\n", "\n"))
    return {path: ini(own, wanted)}, (
        [DOLPHIN + "/GC-party/Card A"] if system == "gamecube" else [DOLPHIN + "/Wii-party"]
    )


def pokes(lines):
    """GameShark lines -> {address: byte}. 80 writes a byte, 81 two; 5000nnss vvvv before one of them: n times, s
    further and v more each time"""
    out, times, step, more = {}, 1, 0, 0
    for line in lines:
        code, value = (int(x, 16) for x in line.split())
        kind = code >> 24
        if kind == 0x50:
            times, step, more = code >> 8 & 0xFF, code & 0xFF, value
            continue
        if kind not in (0x80, 0x81):
            raise ValueError(line)
        for n in range(times):
            at, v = (code & 0xFFFFFF) + n * step, value + n * more
            if kind == 0x80:
                out[at] = v & 0xFF
            else:
                out[at], out[at + 1] = v >> 8 & 0xFF, v & 0xFF
        times, step, more = 1, 0, 0
    return out


def commands(bytes_):
    """for RetroArch: the core keeps the console's memory as numbers of 32 bits, so the bytes of each four are the other
    way round"""
    raw, out = sorted((at ^ 3, v) for at, v in bytes_.items()), []
    for at, v in raw:
        if out and out[-1][0] + len(out[-1][1]) == at and len(out[-1][1]) < 64:
            out[-1][1].append(v)
        else:
            out.append((at, [v]))
    return ["WRITE_CORE_RAM %x %s" % (at, " ".join("%02x" % v for v in vs)) for at, vs in out]


def feed(rom):
    """keeps the codes in the memory of the game that runs, as a GameShark does: RetroArch's own way of loading them
    does nothing on this box. Ends with the game: when now.json is gone, or RetroArch has not answered for 20
    seconds."""
    import socket
    import time

    say = commands(pokes([l for c in codes()["n64"][cartridge(ROOT + rom)]["codes"] for l in c["lines"]]))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(0.5)
    mine, limit = read(NOW), time.time() + 60
    while mine and read(NOW) == mine and time.time() < limit:  # another game has another now.json
        try:
            s.sendto(b"VERSION", ("127.0.0.1", PORT))
            s.recv(200)
        except OSError:
            time.sleep(0.5)
            continue
        limit = time.time() + 20
        for _ in range(4):
            for c in say:
                s.sendto(c.encode(), ("127.0.0.1", PORT))
            time.sleep(0.25)


def retroarch(system, core, rom):
    name = os.path.splitext(os.path.basename(rom))[0]
    folder = CORES.get(core)
    entry = codes().get(system, {}).get(cartridge(ROOT + rom)) if folder else None
    if not entry:
        return None
    path = "%s/%s/%s.cfg" % (RETROARCH, folder, name)
    save = "%s/%s-party" % (SAVES, system)
    more = {
        "savefile_directory": save,
        "savestate_directory": save,
        "cheevos_enable": "false",
        "network_cmd_enable": "true",
        "network_cmd_port": str(PORT),
    }
    old = [l for l in (read(path) or "").split("\n") if l.strip() and l.split("=")[0].strip() not in more]
    return {path: "\n".join(old + ['%s = "%s"' % kv for kv in more.items()]) + "\n"}, [save]


def picked(rom):
    """was this game chosen in that list? Not when something else starts it, as Kodi or Surprise Me do, while the list
    is open"""
    return (
        (read(PICKED) or "").strip() == PARTY
        and (read(GAME) or "").rstrip("\n") == rom
        and not os.path.exists(ROOT + OFF)
    )


def is_on(system, rom, emulator=None):
    """would this game start unlocked now?"""
    if not picked(rom):
        return False
    # its codes go through RetroArch
    if system == "n64" and emulator not in (None, "libretro"):
        return False
    if system == "n64":
        return cartridge(ROOT + rom) in codes().get(system, {})
    game, revision = disc_id(ROOT + rom) or (None, None)
    entry = codes().get(system, {}).get(game)
    return bool(entry) and entry.get("revision", revision) == revision


def stop():
    text = read(NOW)
    if text is None:
        return
    # whole or not there at all: see write(). If it ever were broken it stays, and the owner's files can be read in it
    before = json.loads(text)
    for path, was in before.items():
        write(path, was)
    # of the party's console: after a crash Dolphin would put it into the owner's
    if any(re.search(r"/GameSettings/[RS]", p) for p in before):
        shutil.rmtree(ROOT + DOLPHIN + "/Backup", ignore_errors=True)
    write(NOW, None)


# copytree follows links too
def weight(folder):
    return sum(
        os.path.getsize(os.path.join(d, f))
        for d, _, files in os.walk(folder, followlinks=True)
        for f in files
        if os.path.exists(os.path.join(d, f))
    )


def once(src, dst):
    """copy a file, but not again: a large console may need more than one start, unlocked.sh gives each 25 seconds"""
    try:
        a, b = os.stat(src), os.stat(dst)
        if (a.st_size, a.st_mtime_ns) == (b.st_size, b.st_mtime_ns):
            return dst
    except FileNotFoundError:
        pass
    return shutil.copy2(src, dst)


def console(folder):
    """a console of its own for the party games, that begins as a copy: its settings and Miis are there. False: no room
    for it"""
    old, new = ROOT + folder.replace("-party", ""), ROOT + folder + ".new"
    if os.path.exists(ROOT + folder) or not os.path.isdir(old):
        return True
    if shutil.disk_usage(os.path.dirname(new)).free < weight(old) - weight(new) + SPARE:
        shutil.rmtree(new, ignore_errors=True)
        return False
    shutil.copytree(old, new, copy_function=once, dirs_exist_ok=True)
    os.replace(new, ROOT + folder)
    return True


def start(system, emulator, core, rom):
    stop()
    if not picked(rom):
        return False
    found = (
        dolphin(system, rom)
        if emulator == "dolphin"
        else retroarch(system, core, rom)
        if emulator == "libretro"
        else None
    )
    if not found:
        return False
    files, folders = found
    if system == "wii" and not all(map(console, folders)):
        return False
    write(NOW, json.dumps({p: read(p) for p in files}))  # first, so that a power cut loses nothing
    for folder in folders:
        os.makedirs(ROOT + folder, exist_ok=True)
    for path, text in files.items():
        write(path, text)
    return True


def main(argv):
    if argv[:1] == ["start"] and len(argv) == 5:
        print("unlocked" if start(*argv[1:]) else "as it is")
    elif argv == ["stop"]:
        stop()
    elif argv[:1] == ["feed"] and len(argv) == 2:
        feed(argv[1])
    elif argv == ["list"]:
        for system, games in codes().items():
            for key, g in sorted(games.items(), key=lambda x: x[1]["name"]):
                print("%-9s %-28s %s" % (system, g["name"], g["unlocks"]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
