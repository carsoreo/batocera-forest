#!/usr/bin/env python3
"""The games menu's screensaver in the look of Kodi's: a game's video in a frame, its logo, how far you are, what it is about, the time
and the date, over a dark and blurred copy of the same video. Start on a controller starts the game that is shown. mpv plays in a window past the window manager, which never gets the focus: every press goes to the menu.
Started by the menu's hook screensaver-start. Gone when screensaver-stop has removed SHOWN or when the menu is
gone, and off the screen while a game or Kodi runs; the menu's own black screen is under it."""

import ctypes, glob, html, json, math, os, queue, random, re, signal, socket, subprocess, sys, threading, time
import xml.etree.ElementTree as ET
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import counts, logo, motion, pads, process, qt, settings, x11
from forest.menu import ask as ask_menu, setting
from forest.look import CREAM, LOW, SAVER as ACCENT, WARN

ROMS = "/userdata/roms"
SHOWN = os.environ.get("GAME_SAVER_SHOWN", "/var/run/forest-saver")
# touched by screensaver-stop: the menu runs both hooks at once, and the press may come right at the start
ENDED = SHOWN + ".ended"
LOCK, PIPE, SHM = "/var/run/game-saver.lock", "/var/run/game-saver.sock", "/dev/shm/game-saver-%d"
SYSTEMS = "/usr/share/emulationstation/es_systems.cfg"
LIST = "/userdata/system/configs/emulationstation/collections/custom-%s.cfg"
# a line of your own for the bottom, see own_line(); no file, no line
OWN = "/userdata/screensaver/line.txt"
# "65\u00b0F  \u00b7  Rain"; the first part goes beside the date. No file or an old one, no weather
WEATHER = "/userdata/screensaver/weather.txt"
PAGE, DATE, QUIET, DOT = "#0B0D0C", "#D2D5D3", "#C0C3C1", "#9A9E9C"  # as in Kodi's screensaver
LONGEST, SHORTEST, FADE = 30, 5, 0.7  # seconds
# seconds at the end of a video with nothing but the page: what is still seen when it ends would vanish at once
EMPTY = 0.1
CONF = "osc=no\n"  # the player's own settings
# of the frame's shadow: in how many it comes and goes, and how much of the picture is there before it. Alone it would
# be an empty box
STEPS, LATE = 8, 0.25
# games until everything moves a little: no letter stands in one place all night
MOVE = 10
SPOTS = ((0, 0), (15, -9), (27, 0), (15, 9))  # px; multiples of 3, see card()
EDGE, RIGHT, GAP, WIDE, HIGH, ROUND = 80, 80, 64, 1160, 870, 20  # px at 1080p
# the room of the longest date, with the temperature
BESIDE = 570
# the text begins and ends with the frame of an old television's picture
TOP, FOOT = 84, 84 + HIGH
# of the description: from line to line, the soft edge, and where it ends
LINE, SOFT, BOTTOM = 43, 48, 749
HEAD = 10
WIDEST = 1000  # of the text
CLOCK_TOP = FOOT - 160 + 29  # of the clock's digits
# seconds until it moves, and px a second: slow enough to read along
REST, PACE = 4.0, 15
# seconds from which a game counts as played, and not only tried
PLAYED = 600
# controllers in the row at the top; a place that is free is dim
SLOTS = 4
# seconds, once Start was pressed: the logo; the menu has to start the game; then it has to show something
COMES, TAKES, GONE = 0.2, 6, 4
# every third game is one that you have played, if there are any
MINE = 3
# batocera-phone-remote, for whoever has it: it can tell whether the TV is on
REMOTE = "/userdata/system/remote/remote.py"
# seconds from one question to the TV to the next, also while the page rests; how often it has to say off with no on
# between, and after how many questions without an answer it has been away and not only slow
ASK, SOON, SURE, SILENT = 300, 60, 2, 5
# while the page rests: how much of the clock is seen, seconds until it is there or gone, and minutes in one place
DIM, SLOW, STAYS = 0.4, 1.0, 5


# ---- which game. Knows nothing of windows, so it can be tested

TAG = re.compile(
    r"\s*[(\[](?:%s)(?:, ?(?:%s))*[)\]]"
    % (
        (
            "USA?|Canada|Europe|Australia|Japan|World|Korea|[EUJ]|Rev [\\dA-Z]|v\\d[\\d.]*|S[CL][EU]S-\\d+|(?:NDSi |SGB )?Enhanced|En|Ja|Fr|De|Es|It|Nl|Pt|Sv|No|Da|Fi|Zh|Ko|Ru",
        )
        * 2
    )
)


def title(name):
    """as on the box: "Last Story, The (USA) (En,Fr,Es)" is The Last Story. A name that is nothing but tags stays"""
    clean = re.sub(r"\s+: ", ": ", TAG.sub("", name).strip() or name)
    return re.sub(r"^(.+?), (The|A|An)(?= - |: |$)", r"\2 \1", clean)


def full_names(path=SYSTEMS):
    """{"gbc": "Game Boy Color"}"""
    try:
        return {
            s.findtext("name"): s.findtext("fullname").replace("Nintendo Entertainment System", "Nintendo")
            for s in ET.parse(path).getroot().iter("system")
            if s.findtext("fullname")
        }
    except (OSError, ET.ParseError):
        return {}


class Game(NamedTuple):
    console: str
    path: str
    video: str
    name: str
    year: str = ""
    about: str = ""
    played: int = 0  # seconds
    last: str = ""  # 20261104
    logo: str = ""


STILL = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def still(path):
    return path.lower().endswith(STILL)


def games(folder, kind="video"):
    """the games of a console's list that have a video and are not hidden. kind "image": its picture, for a box without
    videos"""
    found = []
    try:
        rows = ET.parse(folder + "/gamelist.xml").getroot().iter("game")
    except (OSError, ET.ParseError):
        return found
    for g in rows:
        get = lambda what: (g.findtext(what) or "").strip()
        if get(kind) and get("name") and get("hidden") != "true":
            year, sec = get("releasedate")[:4], get("gametime")
            found.append(
                Game(
                    os.path.basename(folder),
                    get("path"),
                    os.path.normpath(os.path.join(folder, get(kind))),
                    " ".join(get("name").split()).replace(" : ", ": "),
                    year if year.isdigit() and year > "1950" else "",
                    " ".join(get("desc").split()),
                    int(sec) if sec.isdigit() else 0,
                    get("lastplayed")[:8],
                    os.path.normpath(os.path.join(folder, get("marquee"))) if get("marquee") else "",
                )
            )
    return found


def lists(roms, hidden):
    return [
        os.path.dirname(p)
        for p in glob.glob(roms + "/*/gamelist.xml")
        if os.path.basename(os.path.dirname(p)) not in hidden
    ]


def listed(path=LIST, names=lambda: setting("CollectionSystemsCustom")):
    """the games in the menu's own lists that are shown, as whole paths: the menu writes "./roms/gb/A.gb" """
    found = set()
    for name in filter(None, html.unescape(names()).split(",")):
        try:
            with open(path % name, encoding="utf-8", errors="surrogateescape") as f:
                found.update(os.path.normpath(os.path.join("/userdata", line.strip())) for line in f if line.strip())
        except OSError:
            pass
    return found


def draw_lots(roms=ROMS, hidden=(), listed=set):
    """for ever, any game. A console first and then a game of it, or the one with the most games would be on all the
    time; every console comes once before one comes again. When there is no video at all it goes on with pictures. The
    consoles that are hidden are left out, unless nothing is left then, as for somebody who shows only lists: then the
    games of these lists, or any. Ends when there are none either"""
    for without, only in (hidden, None), ((), listed), ((), set):
        only, any_ = only and only(), False
        for kind in "video", "image":
            found = True
            while found:
                found = False
                folders = lists(roms, without)
                random.shuffle(folders)
                for folder in folders:
                    some = games(folder, kind)
                    if only:
                        some = [g for g in some if os.path.normpath(os.path.join(folder, g.path)) in only]
                    random.shuffle(some)
                    one = next((g for g in some if os.path.exists(g.video)), None)
                    if one:
                        found = any_ = True
                        yield one
        # a file that cannot be read for a moment brings nothing in that was left out
        if any_:
            return


def mine(roms=ROMS, hidden=()):
    """the games that you have played"""
    return [
        g for folder in lists(roms, hidden) for g in games(folder) if g.played >= PLAYED and os.path.exists(g.video)
    ]


def mix(any_, played):
    """for ever: every third one of `played`, a list that may be filled later; each of them once before one comes
    again"""
    left = []
    for n, g in enumerate(any_, 1):
        yield g
        if n % (MINE - 1) == 0:
            if not left:
                left = random.sample(played, len(played))
            if left:
                yield left.pop()


def how_far(game, now, have):
    """(how long you have played, when last, (achievements you have, all of them) or None), or None for a game you have
    not played. have: {"snes/Game.sfc": [3, 35]}"""
    had, every = (have.get(game.console + "/" + os.path.basename(game.path)) or [0, 0])[:2]
    if game.played < PLAYED and not had:
        return None
    long = settings.long(game.played // 60)
    rest = ""
    try:
        day = time.strptime(game.last, "%Y%m%d")
    except ValueError:
        day = None
    if day:
        this = (now.tm_year, now.tm_mon) == (day.tm_year, day.tm_mon)
        rest = (
            "last on " + time.strftime("%b ", day) + str(day.tm_mday)
            if this
            else "last in " + time.strftime("%b" if now.tm_year == day.tm_year else "%b %Y", day)
        )
    return long if game.played >= PLAYED else "", rest, (had, every) if every else None


def own_line(path=OWN):
    """the parts of your own line, up to three with | between them: "Tonight|Movie night|Popcorn at eight", or None"""
    try:
        with open(path, encoding="utf8") as f:
            parts = [p.strip() for p in f.read().strip().split("|", 2)]
    except (OSError, ValueError):
        return None
    return tuple(p for p in parts if p) or None


def degrees(now, path=WEATHER):
    """ "65\u00b0F", or "" when nobody said so in the last three hours"""
    try:
        if not 0 <= now - os.path.getmtime(path) < 3 * 3600:
            return ""
        with open(path, encoding="utf8") as f:
            return settings.warmth(f.readline().split("\u00b7")[0].strip())
    except (OSError, ValueError):
        return ""


def scrolled(t, tall, seen, k=1.0):
    """how many px of a text `tall` have gone up after t seconds, when `seen` px of it are shown; in halves, which is as
    fine as it is drawn. k: how much larger the text is. With less motion it goes page by page, and is at its end at the
    same time"""
    all_, gone = max(0, tall - seen), max(0.0, (t - REST) * PACE * k)
    if not all_ or not settings.calm():
        return min(int(gone * 2) / 2, all_)
    page = max(1, int(seen / (LINE * k)) - 1) * LINE * k
    pages = math.ceil(all_ / page)
    return min(int(pages * min(1, gone / all_)) * page, all_)


def measure(video):
    """(width, height, seconds) as it is to be seen, or None"""
    try:
        said = json.loads(
            subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height,sample_aspect_ratio,duration:format=duration",
                    "-of",
                    "json",
                    video,
                ],
                capture_output=True,
                timeout=10,
            ).stdout
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if still(video) and isinstance(said, dict):
        said["format"] = {"duration": LONGEST + 0.1}
        [s.pop("duration", None) for s in said.get("streams", [])]
    return seen_size(said)


def seen_size(said):
    try:
        s = said["streams"][0]
        wide, high, long = int(s["width"]), int(s["height"]), float(said["format"]["duration"])
    except (KeyError, IndexError, ValueError):
        return None
    # the sound may be longer than the picture, and the player ends with that
    try:
        long = min(long, float(s["duration"]))
    except (KeyError, ValueError):
        pass
    a, _, b = s.get("sample_aspect_ratio", "1:1").partition(":")
    if a.isdigit() and b.isdigit() and int(a) and int(b):
        wide = wide * int(a) / int(b)
    return (wide, high, long) if wide > 0 and high > 0 and long >= SHORTEST else None


# ---- where things are


class Page(NamedTuple):
    """the screen in px of a 1080p page. Never less than 1920 x 1080: what fits there fits on every screen, and one of
    another shape has more room below or at the side"""

    u: float  # px of the screen for each of these
    wide: int
    high: int

    @property
    def foot(self):
        return self.high - (1080 - FOOT)


HD = Page(1.0, 1920, 1080)


def page(w, h):
    u = min(w / 1920, h / 1080) * settings.larger()
    return Page(u, round(w / u), round(h / u))


def card(wide, high, spot=(0, 0), on=HD):
    """(x, y, width, height) of the frame at 1080p: as large as fits, at the right. All of it in threes: the video is
    put together with two thirds of the points and stays level with its shadow, which is not"""
    room = HIGH + on.high - 1080
    by = min((WIDE + (on.wide - 1920) * 0.6) / wide, room / high)
    # with larger text: the date stays beside it
    if on.wide < 1920:
        by = min(by, (on.wide - RIGHT - GAP - EDGE - BESIDE) / wide)
    w, h = int(wide * by) // 3 * 3, int(high * by) // 3 * 3
    return (on.wide - RIGHT - w) // 3 * 3 + spot[0], TOP + (room - h) // 6 * 3 + spot[1], w, h


def where(on, spot=(0, 0), k=1.0, below=0):
    """{number: (x, y)} of the left top corner of each picture over the video. k: how much larger the text is; below:
    what stands over the description"""
    x, y = EDGE + spot[0], spot[1]
    return {
        TITLE: (x, TOP - HEAD * k + y),
        ABOUT: (x, TOP + below + y),
        CLOCK: (x - 5, on.foot - 160 + y),
        OWN_LINE: (x, on.foot + 26 + y),
        ROW: (x, TOP - 68 + y),
    }


def seen_of_it(on, below):
    """how much of the description is seen"""
    return on.high - (1080 - BOTTOM) - TOP - below


def column(x):
    """(width, how much larger the text is) of what stands beside a frame that begins at x: it always reaches up to the
    frame. Beside a narrow picture there is more room; larger letters use it, or the lines would get too long to read"""
    room = min(x - EDGE - GAP, WIDEST)
    return room, (room / (1920 - RIGHT - WIDE - EDGE - GAP)) ** 0.6


def dark(now):
    """the pictures are darker then, the text is not; also as in Kodi"""
    return settings.at_night(now.tm_hour)


def graph(box, seconds, night, mask, on=HD, still=False):
    """mpv's lavfi-complex: the blurred copy, the frame with round corners on it, and the way in and out. It has two
    thirds of the page's points, and the page's shape"""
    x, y, w, h, wide, high = (int(v * 2 / 3) // 2 * 2 for v in (*box, on.wide, on.high))
    small = wide // 40 * 2, high // 40 * 2
    fade = "fade=t=in:d=%.2f:c=0x%s,fade=t=out:st=%.2f:d=%.2f:c=0x%s" % (
        FADE,
        PAGE[1:],
        seconds - EMPTY - FADE,
        FADE,
        PAGE[1:],
    )
    night = 0.4 if night else 1
    # All that costs time is done while the picture is tiny. The copy is blurred over half a second too, so that a white
    # flash in the
    # game does not light up the room. It is mixed with the page's colour, so both fade to the same. In eight bits so
    # dark a gradient
    # would show steps: ten, and dithered when it grows. 64 is black there, 512 is grey, 105 the page; and
    # however bright the game, it stays under #282828, so that the text on it can be read
    return (
        "[vid1]"
        + "loop=loop=-1:size=1:start=0,setpts=N/30/TB," * still
        + "trim=duration=%.2f,fps=30,format=yuv420p,setsar=1,split[a][b];"
        "[a]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,tmix=frames=16,gblur=sigma=6,format=yuv420p10le,lutyuv=y='105+if(lt(val,105),(val-105)*%.3f,%.1f*(1-exp((105-val)/317)))':u='512+(val-512)*%.2f':v='512+(val-512)*%.2f',%s,"
        "scale=%d:%d:flags=bicubic:sws_dither=bayer,format=yuv420p[back];"
        "[b]%s%s,scale=%d:%d:flags=bicubic[game];movie=filename=%s,scale=%d:%d,format=gray[mask];[game][mask]alphamerge[front];[back][front]overlay=%d:%d[vo]"
        % (
            seconds,
            *small,
            *small,
            0.30 * night,
            95 * night,
            0.34 * night,
            0.34 * night,
            fade,
            wide,
            high,
            "" if night == 1 else "lutyuv=y='16+(val-16)*.4':u='128+(val-128)*.4':v='128+(val-128)*.4',",
            fade,
            w,
            h,
            mask,
            w,
            h,
            x,
            y,
        )
    )


def clock_there(n, t, long, shown):
    """how much of the clock is seen, 0 to 1: always all of it, but where everything moves. There it goes with the last
    game before and comes with the first one after. n: which game, t: seconds since it began or None, shown: how much of
    the game's name is seen"""
    before, after = (n + 1) % MOVE == 0, n and n % MOVE == 0
    if t is None:
        return 0.0 if after else 1.0
    return round(shown, 2) if before and t > long / 2 or after and t < long / 2 else 1.0


def there(t, long):
    """how much is seen of a game, 0 to 1. t: seconds since it began or None; long: how long its video is"""
    return 0.0 if t is None else min(motion.part(t / FADE), motion.part((long - EMPTY - t) / FADE))


def shade(shown):
    """in which of STEPS steps the frame's shadow is"""
    return round(motion.part((shown - LATE) / (1 - LATE)) * STEPS)


def stuck(asked, t, long):
    """has the player stopped without a word? asked: seconds since it got the game, t: since it began or None"""
    return asked > 15 if t is None else t > long + 8


class Launch:
    """Start was pressed: how long does our page stay? Knows no windows, so it can be tested"""

    def __init__(self, now):
        self.at, self.runs = now, None

    def over(self, now, busy, refused, covered):
        """busy: the launcher runs; refused: the menu did not take it; covered: the game's window is there, or another
        page of ours lies over this one"""
        if self.runs is None and busy:
            self.runs = now
        return refused or now - self.at > TAKES if self.runs is None else covered or now - self.runs > GONE


class Rest:
    """is it time for the page to rest, with the clock alone and no video? After hours without a press, and while the TV
    is off, where something on the box can tell. Knows no windows, so it can be tested"""

    def __init__(self, now, hours):
        """hours: as the setting says it, "4" or "never" """
        self.since, self.next, self.off, self.away = now, now + SOON, 0, 0
        self.after = int(hours) * 3600 if hours.isdigit() else 0

    def due(self, now):
        return self.off >= SURE or 0 < self.after <= now - self.since

    def asks(self, now):
        """is it time to ask the TV?"""
        if now < self.next:
            return False
        self.next = now + (SOON if self.off or self.due(now) else ASK)
        return True

    def hear(self, said, now):
        """what the TV says: on, off, or anything else when nobody knows. A TV that comes on is as good as a press"""
        if said == "on":
            if self.off >= SURE or self.away >= SILENT:
                self.since = now
            self.off = self.away = 0
            return
        self.away += 1
        if said == "off":
            self.off += 1
            self.next = min(self.next, now + SOON)


class RestingClock:
    """the clock while the page rests: dim, and every few minutes somewhere else, so that it burns in nowhere"""

    def __init__(self, now, spot, on, seen):
        """seen: how much of it was seen last, in its usual place"""
        self.at, self.spot, self.on, self.seen, self.most = now, spot, on, seen, 1.0

    def step(self, now, minute, ends):
        """(where, how much of it is seen), or None once the rest has ended and the clock has gone"""
        by, self.at = (now - self.at) / SLOW, now
        to = resting_place(minute // STAYS, self.on)
        if not ends and to == self.spot:
            self.seen = min(1.0, self.seen + by)
        else:
            self.seen = max(0.0, self.seen - by)
            if not self.seen:
                if ends:
                    return None
                self.spot, self.most = to, DIM
        return self.spot, round(self.seen * self.most, 2)

    @property
    def alone(self):
        """has it left its usual place, where the other things are?"""
        return self.most < 1

    @property
    def moves(self):
        return self.seen < 1


def resting_place(n, on):
    """how far from its usual place the clock is, for the n-th time: anywhere on the page in the end, and always far from
    the last one"""
    across, up = on.wide - EDGE - RIGHT - BESIDE, on.foot - (FOOT - CLOCK_TOP) - TOP
    return int(across * (n * 0.618034 % 1)), -int(up * (n * 0.754878 % 1))


def tv():
    """on, off, or "" when nobody knows. A TV that is asleep may miss the first question and answer the second"""
    for _ in range(2):
        try:
            said = subprocess.run(
                ["nice", "-n19", sys.executable, "-I", REMOTE, "tv"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=20,
            )
        except (OSError, ValueError, subprocess.SubprocessError):
            return ""
        if said.returncode or said.stdout.strip() in ("on", "off"):
            return "" if said.returncode else said.stdout.strip()
    return ""


def look_ahead(lots, into):
    """for a thread: the next games that can be read, with their sizes. Lists and videos may lie on a disk that has to
    wake up"""
    for game in lots:
        size = measure(game.video)
        if size:
            into.put((game, size))
    into.put(None)


def empty(player, screen, window):
    """the bare page, before it goes: what is on the screen then stays there until something draws, and a game may need
    half a minute"""
    try:
        player.mpv.kill()
        player.mpv.wait(0.3)
        screen.blank(window)
    except (OSError, subprocess.SubprocessError):
        pass


def tidy():
    """nothing of ours stays in memory"""
    for path in glob.glob(SHM.replace("%d", "*")) + [PIPE]:
        try:
            os.remove(path)
        except OSError:
            pass


def go():
    tidy()
    process.leave()


def words(t, twelve):
    """(time, date), as Kodi's screensaver says them"""
    return settings.clock(t, twelve), settings.date(t)


def over(menu, now):
    """is it time to go? menu: the pid of the menu that started the screensaver"""
    # abs: a clock that was put right since
    try:
        ended = abs(now - os.path.getmtime(ENDED)) < 3
    except OSError:
        ended = False
    if ended:
        try:
            os.remove(SHOWN)
        except OSError:
            pass
    return ended or not os.path.exists(SHOWN) or menu is None or not process.is_menu(menu) or process.off("game-saver")


# ---- the player


class Player:
    """mpv, spoken to through its socket. It dies with us: the kernel sees to that"""

    def __init__(self, window, heard):
        try:
            os.remove(PIPE)
        except OSError:
            pass
        # without it its own logo stands on the screen between two videos. In a file: a mpv that was built without Lua
        # would not start with a word it does not know
        with open(SHM % 8 + ".conf", "w") as f:
            f.write(CONF)
        libc = ctypes.CDLL(None)
        self.mpv = subprocess.Popen(
            [
                "mpv",
                "--no-config",
                "--include=" + SHM % 8 + ".conf",
                "--no-terminal",
                "--idle=yes",
                "--force-window=yes",
                "--wid=%d" % window,
                "--input-ipc-server=" + PIPE,
                "--no-audio",
                "--load-scripts=no",
                "--osd-level=0",
                "--no-input-default-bindings",
                "--input-vo-keyboard=no",
                "--no-input-cursor",
                "--stop-screensaver=no",
                "--vo=gpu",
                "--gpu-context=x11egl",
                "--hwdec=no",
                "--keepaspect=no",
                "--background=color",
                "--background-color=" + PAGE,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            preexec_fn=lambda: libc.prctl(1, signal.SIGKILL),
        )
        self.pipe = socket.socket(socket.AF_UNIX)
        for _ in range(400):
            if not os.path.exists(SHOWN):
                go()
            try:
                self.pipe.connect(PIPE)
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise OSError("mpv does not answer")
        threading.Thread(target=self.listen, args=(heard,), daemon=True).start()

    def listen(self, heard):
        try:
            for line in self.pipe.makefile("r", encoding="utf8", errors="replace"):
                try:
                    said = json.loads(line)
                except ValueError:
                    continue
                if said.get("event") in ("playback-restart", "end-file"):
                    heard(said["event"], said.get("reason", ""))
        except OSError:
            pass  # killed, not closed
        heard("gone", "")

    def ask(self, *command, **named):
        try:
            self.pipe.sendall(json.dumps({"command": named or list(command)}).encode() + b"\n")
        except OSError:
            pass  # it is gone; listen() says so


# ---- the pictures over it


def clock_image(QtCore, QtGui, said, u, alpha):
    """time, date and temperature, for the bottom left corner"""
    # the date stands on the frame's lower edge
    big, small = qt.font(int(88 * u), bold=True), qt.font(int(32 * u), bold=True)
    im = blank(QtGui, 640 * u, 170 * u)
    p = pen(QtGui, im, alpha)
    p.setFont(small)
    x = 5 * u
    for text, colour in ((said[1], DATE), ("  \u00b7  " if said[2] else "", DOT), (said[2], DATE)):
        p.setPen(QtGui.QColor(colour))
        p.drawText(QtCore.QPointF(x, im.height() - 10 * u), text)
        x += p.fontMetrics().horizontalAdvance(text)
    p.setFont(big)
    p.setPen(QtGui.QColor(CREAM))
    p.drawText(QtCore.QPointF(0, im.height() - 77 * u), said[0])
    p.end()
    return im


def line_image(QtCore, QtGui, parts, u, alpha, on=HD):
    """your own line under it all: what it is in colour, then what matters, then the rest. With fewer parts the first
    ones are left out"""
    font = qt.font(int(29 * u))
    m = QtGui.QFontMetrics(font)
    room = int((on.wide - EDGE - RIGHT) * u)
    im = blank(QtGui, room, 48 * u)
    p = pen(QtGui, im, alpha)
    p.setFont(font)
    x = 0
    for i, (part, colour) in enumerate(zip(parts, (ACCENT, CREAM, QUIET)[-len(parts) :])):
        for text, colour in (("  \u00b7  " if i else "", DOT), (part, colour)):
            text = qt.short(m, text, room - x)
            p.setPen(QtGui.QColor(colour))
            p.drawText(QtCore.QPointF(x, 34 * u), text)
            x += m.horizontalAdvance(text)
    p.end()
    return im


def title_image(QtCore, QtGui, name, under, far, room, sign, u, alpha):
    """the game's logo, or its name in up to three lines when there is none, its console, and how far you are; (picture,
    where the text under it may begin). The logo and the tops of the capitals are HEAD under the top of the picture, for
    what is taller, and level with the frame"""
    big, small = qt.font(int(48 * u), bold=True), qt.font(int(30 * u))
    m, s = QtGui.QFontMetrics(big), QtGui.QFontMetrics(small)
    room = int(room * u)
    lines = [] if sign else even(name, m.horizontalAdvance, room)
    lines = lines[:2] + [" ".join(lines[2:])] if len(lines) > 3 else lines
    tall = sign.height() / u + 20 if sign else 60 * len(lines)
    im = blank(QtGui, room + 4, (tall + 134 + HEAD) * u)
    p = pen(QtGui, im, alpha)
    p.setFont(big)
    p.setPen(QtGui.QColor(CREAM))
    y = HEAD * u + m.capHeight()
    if sign:
        p.drawImage(0, int(HEAD * u), sign)
        y += tall * u
    for l in lines:
        p.drawText(QtCore.QPointF(0, y), qt.short(m, l, room))
        y += int(60 * u)
    y += int(-2 * u)  # the facts stand closer to each other than to the name
    p.setFont(small)
    p.setPen(QtGui.QColor(QUIET))
    p.drawText(QtCore.QPointF(0, y), qt.short(s, under, room))
    if far and (far[0] or far[1]):
        y += int(46 * u)
        x = 0
        p.setFont(small)
        for text, colour in (
            (("Played ", ACCENT), (far[0], CREAM), ("  \u00b7  " + far[1], QUIET))
            if far[0]
            else (("Played ", ACCENT), (far[1], QUIET))
        ):
            if not text.strip(" \u00b7") or x + s.horizontalAdvance(text) > room:
                continue
            p.setPen(QtGui.QColor(colour))
            p.drawText(QtCore.QPointF(x, y), text)
            x += s.horizontalAdvance(text)
    if far and far[2]:
        had, every = far[2]
        y += int(46 * u)
        said = "%d of %d achievements" % (had, every)
        x = s.horizontalAdvance(said) + 20 * u
        long = room - x
        high = 8 * u
        at = y - s.capHeight() / 2 - high / 2
        p.setFont(small)
        p.setPen(QtGui.QColor(QUIET))
        p.drawText(QtCore.QPointF(0, y), said)
        p.setPen(QtCore.Qt.NoPen)
        for share, colour in ((1, QtGui.QColor(255, 255, 255, 71)), (had / every, QtGui.QColor(ACCENT))):
            if share:
                p.setBrush(colour)
                p.drawRoundedRect(QtCore.QRectF(x, at, max(high, long * share), high), high / 2, high / 2)
    p.end()
    return im, y / u - HEAD + 44


def pad_shape(QtCore, QtGui):
    """a controller, 48 x 32"""
    p = QtGui.QPainterPath(QtCore.QPointF(13, 2))
    p.lineTo(35, 2)
    p.cubicTo(42, 2, 44.5, 9, 46.8, 19)
    p.cubicTo(48.4, 26, 46.8, 31, 42.6, 31)
    p.cubicTo(38, 31, 37, 23.5, 32.4, 23.5)
    p.lineTo(15.6, 23.5)
    p.cubicTo(11, 23.5, 10, 31, 5.4, 31)
    p.cubicTo(1.2, 31, -0.4, 26, 1.2, 19)
    p.cubicTo(3.5, 9, 6, 2, 13, 2)
    p.closeSubpath()
    cut = QtGui.QPainterPath()
    cut.addRoundedRect(QtCore.QRectF(11.2, 6.8, 3.6, 11.4), 1, 1)
    cross = QtGui.QPainterPath()
    cross.addRoundedRect(QtCore.QRectF(7.3, 10.7, 11.4, 3.6), 1, 1)
    cut = cut.united(cross)
    for x, y in ((35, 7.6), (35, 17.4), (30.1, 12.5), (39.9, 12.5)):
        dot = QtGui.QPainterPath()
        dot.addEllipse(QtCore.QPointF(x, y), 2.1, 2.1)
        cut = cut.united(dot)
    return p.subtracted(cut)


def guitar_shape(QtCore, QtGui):
    """a guitar, 48 x 32"""
    body, hole, neck, head = (QtGui.QPainterPath() for _ in range(4))
    body.addEllipse(QtCore.QPointF(10, 18), 9.5, 10)
    body.addEllipse(QtCore.QPointF(19.5, 16.5), 7, 7.4)
    body.setFillRule(QtCore.Qt.WindingFill)
    hole.addEllipse(QtCore.QPointF(18, 16.8), 2.8, 2.8)
    neck.addRect(QtCore.QRectF(24, 14.8, 16, 3.6))
    head.addRoundedRect(QtCore.QRectF(39.4, 12.4, 8, 8), 2, 2)
    return body.simplified().subtracted(hole).united(neck).united(head)


def top_image(QtCore, QtGui, found, u, alpha, on=HD):
    """the line over the picture, from its right edge: which controllers are awake, and which button starts the game"""
    room = on.wide - EDGE - RIGHT
    im = blank(QtGui, room * u, 48 * u)
    p = pen(QtGui, im, alpha)
    p.scale(u, u)
    Qt, R = QtCore.Qt, QtCore.QRectF
    middle, x = 24, room
    # the free places are the last ones
    for pad in [None] * (SLOTS - len(found)) + list(reversed(found[:SLOTS])):
        if pad and pad.battery is not None:
            x -= 30
            p.setPen(QtGui.QPen(QtGui.QColor(DOT), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(R(x, middle - 7, 25, 14), 3.5, 3.5)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(DOT))
            p.drawRoundedRect(R(x + 26.4, middle - 3, 2.6, 6), 1, 1)
            p.setBrush(QtGui.QColor(WARN if pad.battery <= LOW else ACCENT))
            p.drawRoundedRect(R(x + 2.6, middle - 4.4, max(3.4, 19.8 * pad.battery / 100), 8.8), 1.6, 1.6)
            x -= 10
        x -= 48
        p.save()
        p.translate(x, middle - 16.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(CREAM) if pad else QtGui.QColor(255, 255, 255, 46))
        p.drawPath((guitar_shape if pad and pad.name == "Guitar" else pad_shape)(QtCore, QtGui))
        p.restore()
        x -= 22
    if found:
        key, word = qt.font(18, bold=True, hinting=False), qt.font(26, hinting=False)
        a, b = QtGui.QFontMetricsF(key), QtGui.QFontMetricsF(word)
        wide = a.horizontalAdvance("START") + 28
        x -= 22 + b.horizontalAdvance("Play")
        p.setFont(word)
        p.setPen(QtGui.QColor(QUIET))
        p.drawText(QtCore.QPointF(x, middle + b.capHeight() / 2), "Play")
        x -= 14 + wide
        p.setPen(QtGui.QPen(QtGui.QColor(DOT), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(R(x, middle - 16, wide, 32), 16, 16)
        p.setFont(key)
        p.setPen(QtGui.QColor(CREAM))
        p.drawText(QtCore.QPointF(x + 14, middle + a.capHeight() / 2), "START")
    p.end()
    return im


STARTS = 0.2  # of the screen's height: where start_image() begins
FILLS = 4  # seconds until two thirds of it


def start_image(QtCore, QtGui, sign, name, size, alpha):
    """while the game starts: its logo, where the screen in front of a Steam game has it"""
    w, h = size
    u = h / 1080
    im = blank(QtGui, w, h * 0.74)
    p = pen(QtGui, im, alpha)
    middle = QtCore.QRectF(w * 0.1, h * 0.06, w * 0.8, h * 0.4)
    if sign:
        p.drawImage(int((w - sign.width()) / 2), int(middle.center().y() - sign.height() / 2), sign)
    else:
        f = qt.font(int(80 * u), bold=True)
        p.setFont(f)
        p.setPen(QtGui.QColor(CREAM))
        p.drawText(
            middle,
            int(QtCore.Qt.AlignCenter),
            qt.short(QtGui.QFontMetrics(f), name, int(middle.width())),
        )
    p.end()
    return im


def word_image(QtGui, word, t):
    """Starting, t seconds after the press. There is no word here on how far the game is: the letters that show that
    fill up in time"""
    im = blank(QtGui, word.area.width(), word.area.height())
    p = pen(QtGui, im, 1)
    p.translate(-word.area.x(), -word.area.y())
    word.draw(p, t, 0.94 * (1 - math.exp(-t / FILLS)))
    p.end()
    return im


def about_images(QtCore, QtGui, text, room, u):
    """the description as two pictures, the second half a px higher: moved by turns they glide, where whole px would
    tick"""
    font = qt.font(int(29 * u), hinting=False)
    m = QtGui.QFontMetrics(font)
    room = int(room * u)
    step = LINE * u
    found = []
    lines = wrap(text, lambda t: m.horizontalAdvance(t) <= room)
    for half in (0, 0.5):
        im = blank(QtGui, room + 4, step * len(lines) + 4)
        p = pen(QtGui, im, 1)
        p.setFont(font)
        p.setPen(QtGui.QColor(QUIET))
        for i, l in enumerate(lines):
            p.drawText(QtCore.QPointF(0, i * step + (step + m.capHeight()) / 2 - half), l)
        p.end()
        found.append(im)
    return found


def about_view(QtCore, QtGui, images, gone, seen, u, alpha):
    """the part of the description that is seen, with a soft edge where it goes on"""
    tall = images[0].height()
    high = min(int(seen * u), tall)
    im = blank(QtGui, images[0].width(), high)
    p = pen(QtGui, im, alpha)
    whole = int(gone)
    p.drawImage(0, 0, images[1 if gone > whole else 0], 0, whole, im.width(), high)
    p.setOpacity(1)
    p.setCompositionMode(QtGui.QPainter.CompositionMode_DestinationIn)
    for at, end, there in (
        (0, SOFT * u, min(gone / (SOFT * u), 1)),
        (high, high - SOFT * u, min((tall - high - gone) / (SOFT * u), 1)),
    ):
        if there <= 0:
            continue
        g = QtGui.QLinearGradient(0, at, 0, end)
        g.setColorAt(0, QtGui.QColor(0, 0, 0, int(255 * (1 - there))))
        g.setColorAt(1, QtGui.QColor(0, 0, 0, 255))
        p.fillRect(QtCore.QRectF(0, min(at, end), im.width(), abs(at - end)), g)
    p.end()
    return im


def shadow_image(QtCore, QtGui, box, u):
    """what falls around the frame, without the frame itself; (picture, x, y)"""
    far, down = 72, 16
    x, y, w, h = box
    im = blank(QtGui, (w + 2 * far) * u, (h + 2 * far) * u)
    p = pen(QtGui, im, 1)
    p.setPen(QtCore.Qt.NoPen)
    # each a little stronger than the one around it: soft outside, darkest at the frame
    for i in range(0, far, 2):
        p.setBrush(QtGui.QColor(0, 0, 0, 1 + i * 7 // far))
        p.drawRoundedRect(
            QtCore.QRectF(i * u, i * u, (w + 2 * (far - i)) * u, (h + 2 * (far - i)) * u),
            (ROUND + far - i) * u,
            (ROUND + far - i) * u,
        )
    p.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
    p.drawRoundedRect(
        QtCore.QRectF((far + 1) * u, (far - down + 1) * u, (w - 2) * u, (h - 2) * u), ROUND * u, ROUND * u
    )
    p.end()
    return im, x - far, y - far + down


def faint(QtGui, image, alpha):
    im = blank(QtGui, image.width(), image.height())
    p = pen(QtGui, im, alpha)
    p.drawImage(0, 0, image)
    p.end()
    return im


def wrap(text, fits):
    lines = [""]
    for word in text.split():
        longer = (lines[-1] + " " + word).strip()
        if fits(longer) or not lines[-1]:
            lines[-1] = longer
        else:
            lines.append(word)
    return lines


def even(text, wide, room):
    """the lines of a name, about equally long: not one word left over for the last. wide(text): how long it is"""
    lines = wrap(text, lambda t: wide(t) <= room)
    if len(lines) == 1:
        return lines
    first, colon, rest = text.partition(": ")
    if colon and wide(first + ":") <= room and wide(rest) <= room:
        return [first + ":", rest]
    for less in range(int(max(map(wide, text.split()))), int(room), 8):
        tight = wrap(text, lambda t: wide(t) <= less)
        if len(tight) == len(lines):
            return tight
    return lines


def blank(QtGui, w, h):
    im = QtGui.QImage(max(int(w), 1), max(int(h), 1), QtGui.QImage.Format_ARGB32_Premultiplied)
    im.fill(0)
    return im


def pen(QtGui, im, alpha):
    p = QtGui.QPainter(im)
    p.setRenderHints(QtGui.QPainter.Antialiasing | QtGui.QPainter.TextAntialiasing)
    p.setOpacity(alpha)
    return p


def mask_file(QtCore, QtGui, box, path):
    """the frame's shape, white on black"""
    im = QtGui.QImage(box[2], box[3], QtGui.QImage.Format_RGB32)
    im.fill(0)
    p = pen(QtGui, im, 1)
    p.setPen(QtCore.Qt.NoPen)
    p.setBrush(QtCore.Qt.white)
    p.drawRoundedRect(QtCore.QRectF(0, 0, box[2], box[3]), ROUND, ROUND)
    p.end()
    im.save(path)


# ---- all of it

# mpv draws the higher number on top
STARTING, ROW, OWN_LINE, CLOCK, ABOUT, TITLE, SHADOW = 7, 6, 5, 4, 3, 2, 1


def main():
    lock = process.only_copy(LOCK)
    if not lock:
        return 0
    menu = process.menu()
    hidden = set(re.split(r"[;,]", setting("HiddenSystems")))
    played = []
    lots = mix(draw_lots(hidden=hidden, listed=listed), played)
    ahead = queue.Queue(2)
    # reading every list takes seconds
    threading.Thread(target=lambda: played.extend(mine(hidden=hidden)), daemon=True).start()
    # Kodi is about to end, and the menu's screen is already black
    while process.busy() and not over(menu, time.time()):
        time.sleep(0.5)
    if over(menu, time.time()):
        return 0
    # Qt only draws the text: mpv hangs in a window of Qt's
    x11.wait()
    screen = x11.Screen()
    size = screen.size()
    qt.offscreen()
    process.time_limit(60)
    from PyQt5 import QtCore, QtGui, QtWidgets
    from forest import letters, letters_in

    app = QtWidgets.QApplication(sys.argv[:1])
    twelve = settings.twelve()
    full = full_names()

    class Saver(QtCore.QObject):
        heard = QtCore.pyqtSignal(str, str)
        told = QtCore.pyqtSignal(str)

        def __init__(self):
            super().__init__()
            self.page = page(*size)
            self.u = self.page.u
            (
                self.said,
                self.look,
                self.game,
                self.began,
                self.long,
                self.n,
                self.spot,
                self.alpha,
                self.clock_alpha,
                self.bad,
            ) = None, 0, None, None, 0, -1, SPOTS[0], -1, 1.0, 0
            self.heard.connect(self.hear)
            self.rest, self.resting = Rest(time.monotonic(), settings.get("screensaver_rest")), None
            self.told.connect(lambda said: self.rest.hear(said, time.monotonic()))
            self.player = None
            self.presses, self.found, self.last, self.starting = pads.Presses(), [], None, None
            self.clock = QtCore.QTimer(self)
            self.clock.timeout.connect(self.tick)
            self.clock.start(33)
            self.window, self.starts = screen.cover(PAGE), 0
            self.play()

        def play(self):
            """a player, and the first game for it. When it breaks, a new one: some times, not for ever"""
            self.starts += 1
            if self.starts > 5:
                go()
            self.player = Player(self.window, self.heard.emit)
            self.said = self.row = None
            self.next()

        def put(self, number, im, x, y):
            """a picture over the video, through shared memory"""
            path = SHM % number
            bits = im.constBits()
            bits.setsize(im.sizeInBytes())
            with open(path + ".new", "wb") as f:
                f.write(bits)
            os.replace(path + ".new", path)
            self.player.ask(
                "overlay-add",
                number,
                int(x * self.u),
                int(y * self.u),
                path,
                0,
                "bgra",
                im.width(),
                im.height(),
                im.bytesPerLine(),
            )

        def next(self):
            """the next game, or none yet: then tick() asks again"""
            if self.game:
                [self.player.ask("overlay-remove", n) for n in (TITLE, ABOUT, SHADOW)]
            self.began, self.asked, self.game = None, time.monotonic(), None
            if self.resting or self.rest.due(self.asked):
                self.lie_down()
                return
            try:
                found = ahead.get_nowait()
            except queue.Empty:
                return
            if not found:
                go()
            game, shape = found
            self.n += 1
            self.spot = SPOTS[self.n // MOVE % len(SPOTS)]
            now = time.localtime()
            box = card(shape[0], shape[1], self.spot, self.page)
            self.long = min(shape[2] - 0.1, LONGEST)
            self.alpha, self.gone = -1, -1
            room, self.k = column(box[0] - self.spot[0])
            room /= self.k
            under = "  \u00b7  ".join(w for w in (full.get(game.console, game.console), game.year) if w)
            sign = logo.load(game.logo, min(room, 500) * self.u * self.k, 150 * self.u * self.k)
            self.on = title(game.name), game.logo, os.path.normpath(os.path.join(ROMS, game.console, game.path))
            self.game = (self.on[0], under, how_far(game, now, counts.read()), room, sign)
            self.about = about_images(QtCore, QtGui, game.about, room, self.u * self.k) if game.about else None
            mask_file(QtCore, QtGui, box, SHM % 9 + ".png")
            self.shadow, self.step = shadow_image(QtCore, QtGui, box, self.u), 0
            self.asked = time.monotonic()
            self.player.ask(
                name="loadfile",
                url=game.video,
                flags="replace",
                options={
                    "lavfi-complex": graph(box, self.long, dark(now), SHM % 9 + ".png", self.page, still(game.video))
                },
            )

        def lie_down(self):
            """no more videos: only the clock, on black. The button starts nothing then, it only wakes the menu"""
            seen = self.said[3] if self.said else 0.0
            self.resting = self.resting or RestingClock(self.asked, self.spot, self.page, seen)
            self.last = None
            self.player.ask("set_property", "background-color", "#000000")

        def lie(self, now):
            t = time.monotonic()
            at = self.resting.step(t, int(now // 60), not self.rest.due(t))
            # nothing moves for minutes, and nobody looks
            rate = 33 if self.resting.moves else 100
            if at and rate != self.clock.interval():
                self.clock.setInterval(rate)
            if at:
                self.stand(now, *at, self.resting.alone)
                return
            self.resting = None
            self.clock.setInterval(33)
            self.player.ask("set_property", "background-color", PAGE)
            # everything moves with the next game, and the clock comes with it
            self.n += -(self.n + 1) % MOVE
            self.next()

        def hear(self, what, why):
            if self.starting:
                return
            if what == "gone":
                self.play()
            elif what == "playback-restart":
                self.bad = 0
                self.began = self.began or time.monotonic()
            elif why in ("eof", "error"):
                self.bad = self.bad + 1 if why == "error" else 0
                # better the menu's black screen than a race through thousands of files
                if self.bad > 5:
                    go()
                self.next()

        def leave(self):
            empty(self.player, screen, self.window)
            go()

        def start(self):
            """Start was pressed. The menu only wakes up from that; it is asked for the game, and this page stays until
            the game shows something"""
            self.starting, self.looked, self.refused, self.alpha, self.others = (
                Launch(time.monotonic()),
                0,
                False,
                0,
                screen.windows(*size),
            )
            name, sign, path = self.last

            def tell():
                try:
                    ask_menu("/launch", path)
                except OSError:
                    self.refused = True

            threading.Thread(target=tell, daemon=True).start()
            process.time_limit(30)
            self.player.ask("stop")
            [self.player.ask("overlay-remove", n) for n in (ROW, OWN_LINE, CLOCK, ABOUT, TITLE, SHADOW)]
            self.word = letters_in.make(letters.begin(path), "Starting", *size)
            self.name, self.sign = name, logo.load(sign, 1000 * size[1] / 1080, 430 * size[1] / 1080)

        def wait(self, t):
            # Start pressed twice would open the menu's own menu, and with that open it starts no game
            self.presses.keep()
            shown = motion.part((t - self.starting.at) / COMES)
            area = self.word.area
            self.put(
                STARTING,
                word_image(QtGui, self.word, t - self.starting.at),
                (area.x() + 0.5) / self.u,
                (area.y() + 0.5) / self.u,
            )
            if shown != self.alpha:
                self.alpha = shown
                self.put(
                    TITLE, start_image(QtCore, QtGui, self.sign, self.name, size, shown), 0, STARTS * size[1] / self.u
                )
            if t - self.looked < 0.2:
                return
            self.looked = t
            # the size anew: the game may have another one than the menu
            if self.starting.over(
                t,
                process.busy(),
                self.refused,
                bool(screen.windows(*screen.size()) - self.others) or screen.hidden(self.window),
            ):
                self.refused and letters.over(self.last[2])
                self.leave()

        def tick(self):
            now = time.time()
            if self.starting:
                self.wait(time.monotonic())
                return
            # before the next line: the same press ends the menu's screensaver. Once only: the menu keeps what it cannot
            # start at once and starts it later
            if self.presses.start() and self.last and not process.busy():
                self.start()
                return
            if not os.path.exists(SHOWN):
                self.leave()
            if int(now) != self.look:
                self.look = int(now)
                if over(menu, now):
                    self.leave()
                self.found = pads.awake()
                self.presses.watch([p.device for p in self.found])
                # off the screen at once, and wait again
                if process.busy():
                    empty(self.player, screen, self.window)
                    tidy()
                    process.no_time_limit()
                    os.execv(sys.executable, [sys.executable, "-I", os.path.abspath(__file__)])
                if self.look % 20 == 0:
                    process.time_limit(60)
                if self.rest.asks(time.monotonic()) and os.path.exists(REMOTE):
                    threading.Thread(target=lambda: self.told.emit(tv()), daemon=True).start()
            if self.resting:
                self.lie(now)
                return
            if self.game is None and self.player.mpv.poll() is None:
                self.next()
            t = time.monotonic()
            on = None if self.began is None else t - self.began
            shown = there(on, self.long)
            # hear() starts a new one
            if self.game and stuck(t - self.asked, on, self.long):
                self.game, self.began = None, None
                self.player.mpv.kill()
                return
            # in the dark between two games the button still means the one before
            if shown > 0.5:
                self.last = self.on
            if self.began is not None:
                new, step = shown != self.alpha, shade(shown)
                if step != self.step:
                    self.step = step
                    self.put(SHADOW, faint(QtGui, self.shadow[0], step / STEPS), *self.shadow[1:])
                if new:
                    self.alpha = shown
                    im, below = title_image(QtCore, QtGui, *self.game, self.u * self.k, shown)
                    self.below = below * self.k
                    self.put(TITLE, im, *where(self.page, self.spot, self.k)[TITLE])
                if self.about:
                    seen = seen_of_it(self.page, self.below)
                    gone = scrolled(t - self.began, self.about[0].height() / self.u, seen, self.k)
                    if new or gone != self.gone:
                        self.gone = gone
                        self.put(
                            ABOUT,
                            about_view(QtCore, QtGui, self.about, gone * self.u, seen, self.u, shown),
                            *where(self.page, self.spot, self.k, self.below)[ABOUT],
                        )
            there_ = clock_there(max(self.n, 0), on, self.long, shown) if self.game or not self.said else self.said[3]
            self.stand(now, self.spot, there_)

        def stand(self, now, spot, alpha, alone=False):
            """what stands there all the time: the clock, a line of your own and the row at the top; alone: the clock"""
            at = where(self.page, spot)
            row = None if alone else (self.found, spot, alpha)
            if row != self.row:
                self.row = row
                if row:
                    self.put(ROW, top_image(QtCore, QtGui, self.found, self.u, alpha, self.page), *at[ROW])
                else:
                    self.player.ask("overlay-remove", ROW)
            said = words(time.localtime(now), twelve) + (degrees(now),), None if alone else own_line(), spot, alpha
            if said != self.said:
                self.said = said
                self.put(CLOCK, clock_image(QtCore, QtGui, said[0], self.u, alpha), *at[CLOCK])
                if said[1]:
                    self.put(OWN_LINE, line_image(QtCore, QtGui, said[1], self.u, alpha, self.page), *at[OWN_LINE])
                else:
                    self.player.ask("overlay-remove", OWN_LINE)

    threading.Thread(target=look_ahead, args=(lots, ahead), daemon=True).start()
    saver = Saver()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
