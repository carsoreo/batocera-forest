"""The games menu's (EmulationStation's) own web API. It answers on the box only, and not while Kodi is open from the
boot. Every function raises OSError when the menu does not answer. Never ask for /restart: it restarts the whole box."""

import http.client
import json
import os
import re
import urllib.request

URL = "http://localhost:1234"
SETTINGS, CONF = "/userdata/system/configs/emulationstation/es_settings.cfg", "/userdata/system/batocera.conf"


_texts = {}


def _text(path):
    """a file that is asked for again and again, thirty times a second in the screensaver: read anew when it has
    changed"""
    try:
        s = os.stat(path)
        stamp = s.st_mtime_ns, s.st_ino, s.st_size
        if _texts.get(path, (None,))[0] != stamp:
            with open(path, encoding="utf-8", errors="replace") as f:
                _texts[path] = stamp, f.read()
        return _texts[path][1]
    except OSError:
        return ""


def setting(name, path=SETTINGS):
    """one of the menu's own settings as it stands in its file, "" when nobody has changed it"""
    found = re.search(r'name="%s" value="([^"]*)"' % re.escape(name), _text(path))
    return found.group(1) if found else ""


def conf(name, path=CONF):
    """a line of batocera.conf, such as kodi.enabled, or "" """
    found = re.findall(r"(?m)^%s=(.*?)\s*$" % re.escape(name), _text(path))
    return found[-1] if found else ""


def after(words, name):
    """the word that follows a name, or None"""
    return words[words.index(name) + 1] if name in words[:-1] else None


def as_picked(words):
    """would picking the game in the menu start it the same way? Not when a saved state was chosen, "New game"
    (-autosave 0), or a game online. An ordinary start names the state it saved by itself: -autosave 1 -state_slot 3
    -state_file x.state.auto"""
    state = after(words, "-state_file") or after(words, "-state_filename")
    return (
        "-netplaymode" not in words and after(words, "-autosave") != "0" and (state is None or state.endswith(".auto"))
    )


def ask(path, data=None, timeout=10):
    """the answer as text; with data (text) it is a POST"""
    question = urllib.request.Request(
        URL + path, None if data is None else os.fsencode(data), {"Content-Type": "text/plain"}
    )
    try:
        with urllib.request.urlopen(question, timeout=timeout) as answer:
            return answer.read().decode("utf-8", "replace")
    except http.client.HTTPException as e:
        raise OSError("no whole answer: %r" % e) from e  # the menu has ended in the middle of it


def running():
    """what the menu knows of the game that runs, as a dict, or None"""
    text = ask("/runningGame")
    if "NO GAME" in text:
        return None
    try:
        found = json.loads(text)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def reload():
    """save the play data and read the game lists again; shows the loading screen for about a second"""
    ask("/reloadgames", timeout=180)


def plain(name):
    """as one says it, without what a file name adds: Daxter (USA) (En,Fr) -> Daxter; Last Story, The -> The Last
    Story"""
    return re.sub(
        r"^(.+?), (The|A|An)(?= - |: |$)", r"\2 \1", re.sub(r"\s*[(\[][^()\[\]]*[)\]]\s*", " ", name).strip() or name
    )
