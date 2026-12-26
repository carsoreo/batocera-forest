#!/usr/bin/env python3
"""Forest's settings in Batocera's own menu: Main menu > User interface settings > Theme configuration. Each is a choice of
the theme there (a "subset", as the theme has some of its own), so the menu draws it and keeps it in es_settings.cfg.

  choices.py changed     the menu has saved its settings: what was chosen there goes into forest.json
  choices.py after       the same when it has gone
  choices.py started     the menu has started, and has read its file
  choices.py remove      they go out of es_settings.cfg; closes the menu for some seconds
  choices.py write       the menu ends: what was set elsewhere meanwhile goes into es_settings.cfg, which it reads when it starts

forest.json is what counts. The menu writes its file from memory whenever something is changed in it, so an old choice there
is not taken for a new one: LAST says what this run of the menu had when this program looked the last time."""

import contextlib
import json
import os
import re
import subprocess
import sys
import time
from typing import NamedTuple

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, menu, menu_files, process, settings  # noqa: E402

SYS, NAME = "/userdata/system", "es-theme-retrofix"
LAST, LOCK, PREFIX = SYS + "/menu-theme/choices.json", "/var/run/forest-choices.lock", "forest-"
COLOUR = SYS + "/forest/accent.py"
STYLES = settings.ALL["sounds"].of[1:]  # the first one is off
SOUNDS = "./_inc/sound/forest/%s/%s.wav"
# the theme's own two ticks and ours in their place; what the menu asks a theme for, and this one has not
OWN, ASKED = {"cursor": "move", "slide": "side"}, (("launch", "launch"), ("back", "back"), ("menuOpen", "panel-open"))


class Choice(NamedTuple):
    name: str  # of the setting
    label: str
    values: dict  # {as it is written: as it is read}; the first one is how it comes
    needs: tuple = ()  # one of these features


SWITCH = {"on": "On", "off": "Off"}
CHOICES = (
    Choice("accent", "Color", {name: name.capitalize() for name in accent.PRESETS}),
    Choice("text", "Text size", {"normal": "Normal", "large": "Large"}),
    Choice("motion", "Motion", {"full": "Full", "less": "Less"}),
    Choice(
        "letters",
        "Letters",
        {name: name.capitalize() for name in settings.ALL["letters"].of},
        ("game-close", "steam-games", "game-saver"),
    ),
    Choice("season_letters", "Seasonal letters", SWITCH, ("game-close", "steam-games", "game-saver")),
    Choice(
        "starting",
        "Starting page",
        {"2": "2 seconds", "3": "3 seconds", "4": "4 seconds", "5": "5 seconds", "1": "1 second", "0": "Off"},
        ("game-start",),
    ),
    Choice("sounds", "Sounds", {name: name.capitalize() for name in settings.ALL["sounds"].of}),
    Choice("clock", "Clock", {"auto": "Auto", "12": "12 hours", "24": "24 hours"}, ("quick-panel", "game-saver")),
    Choice("date", "Date", {"auto": "Auto", "month first": "Month first", "day first": "Day first"}, ("game-saver",)),
    Choice("temperature", "Temperature", {"auto": "Auto", "F": "\u00b0F", "C": "\u00b0C"}, ("game-saver",)),
    Choice(
        "screensaver_rest",
        "Screensaver rests after",
        {
            "4": "4 hours",
            "6": "6 hours",
            "8": "8 hours",
            "12": "12 hours",
            "never": "Never",
            "1": "1 hour",
            "2": "2 hours",
            "3": "3 hours",
        },
        ("game-saver",),
    ),
    Choice(
        "pad",
        "Controller",
        {
            "auto": "Auto",
            "xbox": "Xbox",
            "playstation": "PlayStation",
            "nintendo": "Nintendo",
            "8bitdo": "8BitDo",
            "gamecube": "GameCube",
            "n64": "N64",
            "plain": "Plain",
        },
    ),
    Choice("menu_pads", "Controller marks", SWITCH),
    Choice("controls_button", "Controls on home + RB", {"auto": "Auto", "on": "On", "off": "Off"}, ("quick-panel",)),
    Choice("controller_off", "If a controller goes off", {"pause": "Pause", "play on": "Play on"}, ("quick-panel",)),
    Choice("sleep_then", "After the sleep timer", {"stay": "Stay on", "off": "Turn off"}, ("sleep-timer",)),
)


def there(choice):
    """is there something on this box that goes by it?"""
    return not choice.needs or any(os.path.exists("%s%s/%s" % (accent.ROOT, SYS, name)) for name in choice.needs)


# ---- the settings, as the menu writes them


def now(name):
    if name == "accent":
        colour = accent.read()[0]
        return accent.name(colour) or colour
    return settings.shown(settings.get(name))


def choose(name, value):
    """set it, and say what has to run for the menu to show it"""
    if name == "accent":
        return [[COLOUR, value]]  # writes it down as well
    if (meant := settings.meant(name, value)) is None:
        return []
    settings.put(name, meant)
    then = settings.ALL[name].then.split()
    return [then] if then and then[0].endswith("setup_es.py") else []


# ---- in the theme


def rows(tag, name, own=""):
    """one line for each kind of sound; the menu takes the one that is chosen"""
    lines = ['<%s ifSubset="%ssounds:off">%s</%s>' % (tag, PREFIX, own, tag)] if own else []
    return lines + [
        '<%s ifSubset="%ssounds:%s">%s</%s>' % (tag, PREFIX, style, SOUNDS % (style, name), tag) for style in STYLES
    ]


def values(choice):
    """what can be chosen. What is set, or was when the menu started, always has a row: without one the menu would show the
    first, and take that for the owner's choice as soon as anything is changed there"""
    out = dict(choice.values)
    for value in (now(choice.name), last().get(choice.name)):
        if value and value not in out:
            out[value] = "Your own" if choice.name == "accent" else value.capitalize()
    return out


def subset(name, label, values):
    lines = "".join('\t<include name="%s" displayName="%s"/>\n' % pair for pair in values.items())
    return '<subset name="%s%s" displayName="%s">\n%s</subset>\n\n' % (PREFIX, name, label, lines)


def theme(text):
    """theme.xml with the choices, and with a line for every sound that can be chosen"""
    found = re.findall(r"<scrollSound>\./_inc/sound/(cursor|slide)\.wav</scrollSound>", text)
    assert set(found) == set(OWN) and text.count("<scrollSound") == len(found), "scrollSound"

    def lines(m):
        return "".join(m[1] + line + m[4] for line in rows("scrollSound", OWN[m[3]], m[2]))

    text = re.sub(r"([ \t]*)<scrollSound>(\./_inc/sound/(cursor|slide)\.wav)</scrollSound>[ \t]*(\r?\n)", lines, text)
    asked = "".join(
        '\t<sound name="%s">\n%s\t</sound>\n' % (what, "".join("\t\t%s\n" % line for line in rows("path", file)))
        for what, file in ASKED
    )
    mine = ""
    for choice in filter(there, CHOICES):
        mine += subset(choice.name, choice.label, values(choice))
    mine += '<subset name="%sgap" displayName="-">\n\t<include name="-"/>\n</subset>\n\n' % PREFIX  # an empty row
    first, lists, copies = (text.index(what) for what in ("<subset ", '<view name="detailed">', "<customView"))
    assert first < lists < copies, "subset, view, customView"  # the custom views copy the lists' view as it is there
    return (
        text[:first] + mine + text[first:lists] + '<view name="detailed, grid">\n%s</view>\n\n' % asked + text[lists:]
    )


# ---- the menu's file


def in_menu(text):
    """{setting: what is chosen in the menu}"""
    out = {}
    for choice in filter(there, CHOICES):
        found = re.search(r'name="subset\.%s%s" value="([^"]*)"' % (PREFIX, choice.name), text)
        out[choice.name] = found[1] if found and found[1] else next(iter(choice.values))
    return out


def session():
    """which run of the menu this is: a file from an earlier one says nothing about what this one has in its memory"""
    pid = process.menu() or ""
    try:
        with open("/proc/%s/stat" % pid) as f:
            return "%s-%s" % (pid, f.read().rpartition(")")[2].split()[19])
    except (OSError, IndexError):
        return pid


def ours(text):
    """is it our theme that is shown? With another one all these choices are empty, and nobody has chosen that"""
    return re.search(r'name="ThemeSet" value="([^"]*)"', text or "") is None or 'value="%s"' % NAME in text


def last():
    """{setting: what this run of the menu had when it was looked at the last time}, or {}"""
    try:
        with open(accent.ROOT + LAST) as f:
            said = json.load(f)
        return said["said"] if said["menu"] == session() and isinstance(said["said"], dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def note(said):
    menu_files.write(LAST, json.dumps({"menu": session(), "said": said}))


def seen():
    """from here on a difference is something that the owner has chosen in the menu"""
    text = menu_files.read(menu.SETTINGS) or ""
    if not last() and ours(text):
        note(in_menu(text))


@contextlib.contextmanager
def turn():
    """the menu saves twice in a row, and starts this program each time: one after the other"""
    try:
        import fcntl

        with open(accent.ROOT + LOCK, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            yield
    except (ImportError, OSError):
        yield


def command(program, *words):
    """without -I: setup_es.py needs what lies beside it"""
    return [sys.executable, accent.ROOT + program, *words]


def changed(tell=menu.ask, run=subprocess.run):
    """what the owner has just chosen in the menu"""
    with turn():
        text = menu_files.read(menu.SETTINGS) or ""
        chosen, was = in_menu(text), last()
        if chosen == was or not ours(text):
            return []
        note(chosen)
        new, todo = [n for n, value in chosen.items() if n in was and value != was[n] and value != now(n)], []
        for name in new:
            try:
                todo += [step for step in choose(name, chosen[name]) if step not in todo]
            except OSError:
                pass
    if todo:
        label = next(c.label for c in CHOICES if c.name == new[0]) if len(new) == 1 else "New settings"
        fine = True
        for program, *words in todo:
            lock = accent.alone() if program != COLOUR else None  # noqa: F841 (until it is done; COLOUR takes it itself)
            done = run(command(program, *words), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            fine &= done.returncode == 0
            lock = None  # noqa: F841
        try:
            tell(
                "/notify", "%s: %s" % (label, "after the next start of the menu" if fine else "the menu's theme stays")
            )
        except OSError:
            pass
    return new


def without(text):
    return re.sub(r'[ \t]*<string name="subset\.%s[^"]*" value="[^"]*" ?/>\r?\n?' % PREFIX, "", text)


def write():
    """the menu's file as it has to be when the menu starts. Only while the menu does not write it"""
    text = menu_files.read(menu.SETTINGS)
    if not text:
        return
    new = without(text)
    for choice in filter(there, CHOICES):
        value = now(choice.name)
        if value != next(iter(choice.values)):
            line = '\t<string name="subset.%s%s" value="%s" />\n' % (PREFIX, choice.name, value)
            new = line.join(new.rsplit("</config>", 1)[:1] + ["</config>\n"]) if "</config>" in new else new
    if new != text:
        menu_files.write(menu.SETTINGS, new)


def after(wait=10, sleep=time.sleep, there=process.menu):
    """the same once more when the menu has gone: on its way out it may write its file from memory"""
    for _ in range(wait * 10):
        if there() is None:
            write()
            return True
        sleep(0.1)
    return False


def job(word):
    """remove: nothing of ours stays in the menu's file"""
    text = menu_files.read(menu.SETTINGS) or ""
    if word != "remove" or without(text) == text:
        return menu_files.Job()

    def work():
        menu_files.write(menu.SETTINGS, without(menu_files.read(menu.SETTINGS) or ""))
        with contextlib.suppress(OSError):
            os.remove(accent.ROOT + LAST)

    return menu_files.Job(work)


if __name__ == "__main__":
    if sys.argv[1:] == ["changed"]:
        changed()
    elif sys.argv[1:] == ["write"]:
        write()
    elif sys.argv[1:] == ["after"]:
        after()
    elif sys.argv[1:] == ["started"]:
        seen()
    elif sys.argv[1:] == ["remove"]:
        menu_files.together([lambda: job("remove")])
    else:
        sys.exit(__doc__)
