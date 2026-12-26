"""Games menu motion, used by forest_es.py: pages move as one piece, nothing waits, nothing repeats for ever."""

import re
from forest import look, motion, settings

FADE = 1 if settings.calm() else round(motion.OUT * 1000)  # ms
# ms, the system list. Very fast first, 90 % is over after 90; the menu's own 500 is still under way at the next press
MOVE = 1 if settings.calm() else 250
fade = lambda to: '<animation property="opacity" from="0" to="%s" begin="0" duration="%d" mode="easeOut"/>' % (to, FADE)
# The few that stay, all in the system view. The last two rest at an opacity that only a storyboard can set.
KEEP = {
    "systemName": fade("1"),
    "mainlogo": fade("1"),
    "syslogoBG": '<animation property="opacity" from="0.5" to="0.5" begin="0" duration="1" mode="linear"/>',
    "releaseYear": fade("0.2"),
}


def one(text, old, new):
    assert text.count(old) == 1, "%d times: %s" % (text.count(old), old)
    return text.replace(old, new)


def storyboards(text):
    system, rest = text[: text.index("<!-- ----- Detailed view")], text[text.index("<!-- ----- Detailed view") :]
    # the marker waits off the left edge for its slide: give it its place instead
    system = one(system, "<pos>-0.009 0.4166666666666667</pos>", "<pos>0 0.4166666666666667</pos>")
    kept = []

    def swap(m):
        name = re.findall(
            r'<(?:image|text|textlist|imagegrid|datetime|helpsystem|\w+) name="([^"]+)"', m.string[: m.start()]
        )[-1]
        if name not in KEEP or name in kept:
            return ""
        kept.append(name)
        return "%s<storyboard>\n%s\t%s\n%s</storyboard>\n" % (m.group(1), m.group(1), KEEP[name], m.group(1))

    board = re.compile(r"([ \t]*)<storyboard>.*?</storyboard>[ \t]*\r?\n?", re.S)
    system = board.sub(swap, system)
    tail = rest.index('<feature supported="manufacturer">')
    rest = board.sub("", rest[:tail]) + board.sub(swap, rest[tail:])
    # the selected cover's border blinked
    rest, n = re.subn(r'[ \t]*<ninepatch name="gridtile:selected">.*?</ninepatch>[ \t]*\r?\n', "", rest, flags=re.S)
    assert n == 1 and sorted(kept) == sorted(KEEP), (n, kept)
    out = system + rest
    assert "forever" not in out and "animateColor" not in out and out.count("<storyboard>") == len(KEEP)
    return out


def theme(text):
    if settings.calm():
        text = one(
            one(text, 'defaultTransition="fade & slide"', 'defaultTransition="instant"'),
            "<defaultTransition>fade</defaultTransition>",
            "<defaultTransition>instant</defaultTransition>",
        )
    # the game count, and the move from system to system
    text = one(
        text,
        "<systemInfoDelay>700</systemInfoDelay>",
        "<systemInfoDelay>200</systemInfoDelay>\n\t\t<transitionSpeed>%d</transitionSpeed>" % MOVE,
    )
    return (
        one(
            text,
            "<backgroundEdgeColor>909090</backgroundEdgeColor>",
            "<backgroundEdgeColor>%s</backgroundEdgeColor>" % look.CREAM[1:],
        )
        if text.count("<backgroundEdgeColor>909090<") == 1
        else text
    )
