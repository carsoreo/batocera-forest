"""What is on the screen, and what the panel can do there: hold a game, its sound and its save states, the volume, Kodi, the
power. No Qt in here."""

import json
import os
import re
import signal
import socket
import struct
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.dirname(HERE))
from forest import accent, kodi, menu, online, process  # noqa: E402

SURPRISE = "/userdata/system/bin/surprise"  # a command of the feature collections
RETROARCH = "/userdata/system/configs/retroarch/retroarchcustom.cfg"  # written anew for every game
# the names of the streams that are mute because of us
MUTED = "/userdata/system/cache/quick-panel-muted.json"
PICKED = "/tmp/game.xml"  # what the menu knows of the game it started last
LIVE = ("moonlight", "steam", "flatpak")  # a stream or a program of its own: not to be held
NEVER = (b"evmapy", b"hotkeygen", b"batocera-evmapy")
os.environ.setdefault("XDG_RUNTIME_DIR", "/var/run")  # where the sound server is


# ---- what runs


class Game:
    """the game that runs, from the command line of Batocera's launcher"""

    def __init__(self, pid, words):
        self.pid, words = int(pid), [w.decode("utf-8", "replace") for w in words]
        said = {a[1:]: b for a, b in zip(words, words[1:]) if a.startswith("-") and not b.startswith("-")}
        self.system, self.emulator, self.core, self.rom = (
            said.get(k, "") for k in ("system", "emulator", "core", "rom")
        )
        # {the controller's path: 1 to 8}, as the emulator was told
        self.players = {said["p%ddevicepath" % n]: n for n in range(1, 9) if said.get("p%ddevicepath" % n)}
        self.online = online.is_one(self.system, self.rom)
        # would picking it in the menu start it the same way?
        self.plain = menu.as_picked(words)
        # others play along: they would wait, or drop out
        self.netplay = self.online or "-netplaymode" in words

    @property
    def name(self):
        return title(self.rom)

    def there(self, proc="/proc"):
        return process.is_game(self.pid, proc)


def title(rom):
    """a file's name as a person writes it"""
    name = os.path.splitext(os.path.basename(rom.rstrip("/")))[0]
    name = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", name).replace("_", " ").strip()
    name = re.sub(r"^(.+?), (The|A|An)\b", r"\2 \1", name)
    return name.replace(" - ", ": ", 1) or "Game"


def look(proc="/proc"):
    """("game", Game), ("kodi", None), ("menu", None) or (None, None)"""
    pid = process.find(process.GAME, 3, proc)
    if pid:
        game = Game(pid, process.words(pid, proc))
        return ("kodi", None) if game.system == "kodi" else ("game", game)
    if process.find(process.KODI, 3, proc):
        return "kodi", None
    return ("menu", None) if process.menu(proc) else (None, None)


def knows(path=None):
    """(the emulator's name, the hotkeys it has: save_state, restore_state, exit ...)"""
    said = process.hotkeys((path,) if path else process.HOTKEYS)
    return said["name"], set(said["keys"])


def saving(path=None, context=None):
    """How the state can be saved without anybody's choice and without writing over an older one: "quit" when quitting
    does it by itself, "key" when the save hotkey makes a new slot each time, "" when neither is sure. The other
    emulators' save key writes over the slot that is chosen, and Batocera's hotkeys reach no other slot of theirs"""
    name, keys = knows(context)
    if name != "retroarch":
        return ""
    try:
        with open(path or RETROARCH, encoding="utf-8", errors="replace") as f:
            said = dict((w.strip(' "\n') for w in line.split("=", 1)) for line in f if "=" in line)
    except OSError:
        return ""
    on = lambda k: said.get(k) == "true"
    # no states in there
    if on("cheevos_enable") and on("cheevos_hardcore_mode_enable"):
        return ""
    if on("savestate_auto_save"):
        return "quit"
    return (
        "key"
        if on("savestate_auto_index") and said.get("savestate_max_keep", "0") == "0" and "save_state" in keys
        else ""
    )


# ---- hold a game


def family(top, proc="/proc"):
    """the processes under the launcher, not the launcher itself: it only waits. Not the process group: the menu and the
    window manager are in the same one"""
    under = {}
    for pid in filter(str.isdigit, os.listdir(proc)):
        try:
            with open("%s/%s/stat" % (proc, pid)) as f:
                under.setdefault(int(f.read().rsplit(")", 1)[1].split()[1]), []).append(int(pid))
        except (OSError, IndexError, ValueError):
            pass
    found, next_ = [], [top]
    while next_:
        for pid in under.get(next_.pop(), []):
            if any(os.path.basename(w) in NEVER for w in process.words(pid, proc)[:3]):
                continue
            found.append(pid)
            next_.append(pid)
    return sorted(found)


def stopped(pid, proc="/proc"):
    try:
        with open("%s/%s/stat" % (proc, pid)) as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "T"
    except (OSError, IndexError):
        return False


def tell(pids, what):
    for pid in pids:
        try:
            os.kill(pid, what)
        except OSError:
            pass


def run(*words, wait=None):
    """start a program; wait: seconds to wait for what it prints, "" when that takes longer or fails"""
    quiet = dict(stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if wait:
            return subprocess.run(words, stdout=subprocess.PIPE, timeout=wait, **quiet).stdout.decode(
                "utf-8", "replace"
            )
        return subprocess.Popen(words, stdout=subprocess.DEVNULL, start_new_session=True, **quiet)
    except (OSError, subprocess.SubprocessError):
        return "" if wait else None


def called(stream):
    """what the sound server knows a stream by when the program comes back; it brings back mute with it"""
    p = stream.get("properties", {})
    return str(p.get("module-stream-restore.id") or p.get("application.name") or p.get("node.name") or "")


def sounds(pids, inputs, clients):
    """(number, name) of the streams these processes play, from pactl's two lists. One that is mute already counts too:
    it can only be so because a game died, or the power went, while we had it mute. A game in a space of its own
    (Project+) tells the number it has in there; the one that PipeWire saw is its sound server's, which is one of these
    processes too"""
    owner = {}
    for c in clients:
        p = c.get("properties", {})
        owner[str(c.get("index"))] = {str(p.get(k)) for k in ("application.process.id", "pipewire.sec.pid") if p.get(k)}
    mine = {str(p) for p in pids}
    return [
        (i["index"], called(i))
        for i in inputs
        if (
            str(i.get("properties", {}).get("application.process.id", "")) in mine
            or owner.get(str(i.get("client")), set()) & mine
        )
    ]


def listed(what):
    return json.loads(run("pactl", "-f", "json", "list", what, wait=1) or "[]")


def streams(pids):
    try:
        return sounds(pids, listed("sink-inputs"), listed("clients"))
    except (ValueError, KeyError, TypeError):
        return []


def mute(index, on):
    """False when the stream is gone"""
    try:
        return (
            subprocess.run(
                ["pactl", "set-sink-input-mute", str(index), "1" if on else "0"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


def muted():
    """the names of the streams that may still be mute because of us"""
    try:
        with open(MUTED, encoding="utf-8") as f:
            said = json.load(f)
        return {str(n) for n in said} if isinstance(said, list) else set()
    except (OSError, ValueError):
        return set()


def remember(names):
    """on the disk, so it lives through a power cut"""
    try:
        if not names:
            if os.path.exists(MUTED):
                os.remove(MUTED)
            return
        os.makedirs(os.path.dirname(MUTED), exist_ok=True)
        with open(MUTED + ".new", "w", encoding="utf-8") as f:
            json.dump(sorted(names), f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(MUTED + ".new", MUTED)
    except OSError:
        pass


def unmute(which):
    """sound for these (number, name); what could not be reached stays remembered"""
    done = {name for index, name in which if mute(index, False)}
    if done:
        remember(muted() - done)


def heal():
    """sound for what was left mute, once it plays again. True while something is left to look for"""
    names = muted()
    if not names or look()[0] != "game":
        return bool(names)
    try:
        unmute([(i["index"], called(i)) for i in listed("sink-inputs") if called(i) in names])
    except (ValueError, KeyError, TypeError):
        pass
    return bool(muted())


def picked(game, path=PICKED):
    """(the file that the menu started, how many can play it as the menu writes that: "1-4"). A packed game lies somewhere
    else while it runs"""
    try:
        said = ET.parse(path).getroot().find(".//game")
        file, players = (said.findtext("path") or "").strip(), (said.findtext("players") or "").strip()
    except (OSError, ET.ParseError, AttributeError):
        return game.rom, ""
    same = os.path.basename(file) == os.path.basename(game.rom) or not game.rom.startswith("/userdata/roms/")
    return (file, players) if file.startswith("/") and same else (game.rom, "")


def menu_free():
    """is the menu back, with no game?"""
    try:
        return look()[0] == "menu" and menu.running() is None
    except OSError:
        return False


def launch(rom):
    """as if it was picked in the menu"""
    try:
        menu.ask("/launch", rom)
    except OSError:
        pass


def can_wait(game):
    """may it be held?"""
    return not game.netplay and not {game.system, game.emulator, knows()[0]} & set(LIVE)


class Hold:
    """A game that stands still, without sound. Its sound goes first: the last bit of it would drone on. A second
    program (watch.py) lets the game go on when this one ends or hangs; without it the game is not held at all."""

    def __init__(self, game):
        self.guard, self.pids, self.mute, self.game, self.since = None, [], [], game.pid, process.since_boot()
        if not can_wait(game):
            return
        pids = family(game.pid)
        if not pids:
            return
        quiet = streams(pids)
        remember(muted() | {name for _, name in quiet if name})
        try:
            guard = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    os.path.join(HERE, "watch.py"),
                    str(os.getpid()),
                    ",".join(map(str, pids)),
                    ",".join(str(i) for i, _ in quiet),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            for i, _ in quiet:
                mute(i, True)
            if guard.stdout.readline().strip() != b"ready":
                raise OSError("no guard")
        except OSError:
            unmute(quiet)
            return
        self.guard, self.pids, self.mute = guard, pids, quiet
        tell(pids, signal.SIGSTOP)

    @property
    def held(self):
        return self.guard is not None

    def beat(self):
        """once a second: we are still here. False when the guard is not"""
        if not self.guard:
            return True
        try:
            self.guard.stdin.write(b".")
            self.guard.stdin.flush()
            return self.guard.poll() is None
        except OSError:
            return False

    def go(self):
        """the game goes on, then its sound"""
        if not self.guard:
            return
        tell(self.pids, signal.SIGCONT)
        unmute(self.mute)
        process.stood(self.game, process.since_boot() - self.since)
        guard, self.guard = self.guard, None
        try:
            guard.stdin.write(b"x")
            guard.stdin.close()
            guard.stdout.close()
            guard.wait(1)
        except (OSError, subprocess.SubprocessError):
            guard.kill()


def mend():
    """at our own start: a game that was left standing, by whatever, goes on"""
    kind, game = look()
    if kind == "game":
        tell([p for p in family(game.pid) if stopped(p)], signal.SIGCONT)


# as if home and a button were pressed: save_state, restore_state, exit
def hotkey(name):
    run("hotkeygen", "--send", name)


def deaf(folder="/var/run/evmapy", proc="/proc"):
    """has Batocera lost the controller that quits the game? Its evmapy opens player 1's at the start of the game, by a
    file with its number, and keeps listening to the old one when that controller goes off and comes back"""
    try:
        wanted = {"/dev/input/" + f[:-5] for f in os.listdir(folder) if re.fullmatch(r"event\d+\.json", f)}
    except OSError:
        return False
    pid = process.find((b"evmapy",), 3, proc)
    if not wanted or not pid:
        return False
    try:
        files = os.listdir("%s/%s/fd" % (proc, pid))
    except OSError:
        return False
    has = set()
    for f in files:
        try:
            has.add(os.readlink("%s/%s/fd/%s" % (proc, pid, f)))
        except OSError:
            pass
    return any(w + " (deleted)" in has for w in wanted) and not wanted & has


# ---- volume: the box's own in the menu and in games, Kodi's own over Kodi, so neither changes the other


class Volume:
    def __init__(self, kodi):
        self.kodi, self.running, self.next, self.changed = kodi, None, None, False
        self.level = self.read()

    def read(self):
        if self.kodi:
            level = (rpc("Application.GetProperties", {"properties": ["volume"]}) or {}).get("volume")
            return level if isinstance(level, int) else None
        text = run("batocera-audio", "getSystemVolume", wait=1).strip()
        return int(text) if text.isdigit() else None

    def step(self, by):
        if self.level is None:
            return
        level = min(max((self.level + by) // 5 * 5 if by > 0 else -(-(self.level + by) // 5) * 5, 0), 100)
        if level != self.level:
            self.level = self.next = level
            self.changed = True
            self.send()

    def send(self):
        """one order at a time, only the newest: a held button is faster than the sound server"""
        if self.next is None or (self.running and self.running.poll() is None):
            return
        level, self.next = self.next, None
        if self.kodi:
            rpc("Application.SetVolume", {"volume": level})
        else:
            self.running = run("batocera-audio", "setSystemVolume", str(level))

    def keep(self):
        """for the next start of the box; Kodi keeps its own"""
        if self.running and self.next is not None:
            try:
                self.running.wait(1)
            except subprocess.SubprocessError:
                pass
        self.send()
        if self.changed and not self.kodi:
            run("batocera-settings-set", "audio.volume", str(self.level))


# ---- Kodi


LINE = kodi.Line()


def rpc(method, params=None):
    """Kodi's answer, or None. The panel stands still until then"""
    return LINE.ask(method, params, 1.5)


def builtin(text, port=9777):
    """a command of Kodi's own, through its event server"""
    body = b"\x01" + text.encode() + b"\0"
    head = b"XBMC\2\0" + struct.pack(">HLLHL", 0x0A, 1, 1, len(body), 4242) + bytes(10)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(head + body, ("127.0.0.1", port))
    except OSError:
        pass


def home_menu_closes():
    """what the home button opens over there: Kodi's own window, or the one that Arctic Fuse has in its place"""
    for window in "shutdownmenu", "1170":
        builtin("Dialog.Close(%s)" % window)


ADDONS, GAMES, FENLIGHT = "/userdata/system/.kodi/addons/", "script.forest.games", "plugin.video.fenlight"
SLEEP = "Window(Home).Property(fenlight.sleep_timer)"


def addon(name):
    return os.path.isdir(ADDONS + name)


def kodi_timer():
    """ "22:45", "Episode" or ""; None without Fen Light, whose timer it is"""
    return (rpc("XBMC.GetInfoLabels", {"labels": [SLEEP]}) or {}).get(SLEEP, "") if addon(FENLIGHT) else None


def kodi_opens():
    """can the menu be made to open Kodi? Its main menu has to have the line, and menu-theme's colour on it"""
    return menu.conf("kodi.enabled") != "0" and os.path.exists(accent.BUILT)


def to_games():
    """from Kodi to the games menu: with the Forest theme's own page over it, or plainly"""
    return ("Addons.ExecuteAddon", {"addonid": GAMES}) if addon(GAMES) else ("Application.Quit", None)


# ---- power


def power(what, kodi):
    """ "off" or "restart". Kodi closes itself first, or its settings would be cut short; the menu saves its play
    data"""
    if kodi:
        rpc("System.Shutdown" if what == "off" else "System.Reboot")
    else:
        run("batocera-es-swissknife", "--shutdown" if what == "off" else "--reboot")
