"""Games menu polish, used by forest_es.py: one style of button hint with what is printed on the pad,
names in the system list that can be read, facts only where there are any, no text under 18 px at 1080p."""

import os, re
from PIL import Image, ImageDraw, ImageFont
from forest import look, pads, settings
from forest.families import SIGNS
import scenes

GREEN, DIM = look.GREEN[1:], look.DIM[1:]
# EmulationStation's own name of a button -> its place
PLACES = {name: pads.PLACES[name] for name in "abxy"}
# at 1080p, in px
GLYPH, GAP, LEFT, WORD, SECOND, TEXT, DOWN = 36, 10, 100, 70, 235, 20, 54
# for the descriptions and the menus. A game's facts have room for a little of it, the names of the buttons for none
BIG = settings.larger()
# px of a game's description and of its facts, and from one fact to the next in the row under the tiles' logo
ABOUT, FACT, STEP = round(23 * BIG), 21 if BIG == 1 else 23, 228
FACTS = (
    ("genre", "{game:genre}"),
    ("players", "{game:players}"),
    ("publisher", "{game:publisher}"),
    ("date", "{game:releaseyear}"),
)

n = lambda v: ("%.6f" % v).rstrip("0").rstrip(".")
px, py = lambda v: n(v / 1920), lambda v: n(v / 1080)


def swap(text, old, new, times=1, flags=re.S):
    text, count = re.subn(old, new, text, flags=flags)
    assert count == times, "%d times, not %d: %s" % (count, times, old)
    return text


# ---- pictures, drawn at twice their size


def font(folder, name, size):
    return ImageFont.truetype("%s/ForestInter-%s.ttf" % (folder, name), size)


def glyph(d, x, y, words, face, wide=None):
    """a ring with a letter in it, or a longer one with a word; gives its right edge"""
    high = 2 * GLYPH
    wide = wide or high
    ink = look.rgb(look.CREAM, 255)
    d.rounded_rectangle(
        (x + 1, y + 1, x + wide - 2, y + high - 2),
        radius=(high - 3) / 2,
        fill=look.rgb(look.PANEL, 200),
        outline=ink,
        width=4,
    )
    d.text((x + wide / 2, y + high / 2), words, font=face, fill=ink, anchor="mm")
    return x + wide


def blank(wide, high):
    return Image.new("RGBA", (int(round(wide)), high), look.rgb(look.CREAM, 0))


def save(im, path):
    im.save(path + ".new", "PNG", optimize=True)
    os.replace(path + ".new", path)


def pictures(folder, fonts, its=None):
    """its: the kind of controller whose letters are shown, else that of the one that is awake"""
    its = its or pads.kind()
    bold, word, small = font(fonts, "Bold", 40), font(fonts, "Regular", 2 * TEXT), font(fonts, "Bold", 36)
    ink = look.rgb(look.CREAM, 255)
    for place in PLACES.values():
        im, letter = blank(2 * GLYPH, 2 * GLYPH), its.printed[place]
        d = ImageDraw.Draw(im)
        if letter in SIGNS:
            d.text((GLYPH, GLYPH), letter, font=font(fonts, "Bold", 62), fill=ink, anchor="mm")
        else:
            glyph(d, 0, 0, {"C up": "\u25b2", "C left": "\u25c0"}.get(letter, letter), bold)
        save(im, folder + "/forest-%s.png" % place)
    for name in ("Select", "Back"):
        im = blank(2 * WORD, 2 * GLYPH)
        ImageDraw.Draw(im).text((0, GLYPH), name, font=word, fill=ink, anchor="lm")
        save(im, folder + "/forest-%s.png" % name.lower())
    for file, hints in (("menu", (("START", "Menu"),)), ("options", (("START", "Menu"), ("SELECT", "Options")))):
        row, x = [], 0
        for key, name in hints:
            wide = int(small.getlength(key)) + 44
            row.append((x, key, wide, name))
            x += wide + 2 * GAP + int(word.getlength(name)) + 2 * 28
        im = blank(x - 2 * 28 + 2, 2 * DOWN)
        d = ImageDraw.Draw(im)
        for x, key, wide, name in row:
            right = glyph(d, x, DOWN - GLYPH, key, small, wide)
            d.text((right + 2 * GAP, DOWN), name, font=word, fill=ink, anchor="lm")
        save(im, folder + "/forest-%s.png" % file)
    im = Image.new("RGBA", (4, 100), (0x5F, 0x62, 0x60, 255))
    save(im, folder + "/forest-divider.png")
    save(shade(), folder + "/forest-shade.png")
    for on in False, True:
        save(field(on), folder + "/forest-field%s.png" % ("-on" * on))
    # a game without any picture: a plain tile with its name
    save(Image.new("RGB", (336, 184), look.rgb(look.LINE)), folder + "/forest-tile.png")


def field(on, side=48, big=4):
    """where text is typed: the search, a new name, the password of the Wi-Fi. The menu cuts it in nine and stretches the middle. Its own is
    white, and our letters are cream"""
    im = Image.new("RGBA", (side * big, side * big), look.rgb(look.BG, 0))
    ImageDraw.Draw(im).rounded_rectangle(
        (0, 0, side * big - 1, side * big - 1),
        radius=8 * big,
        fill=look.rgb(look.BG, 255),
        outline=look.rgb(look.SAVER if on else "#5F6260", 255),
        width=2 * big,
    )
    return im.resize((side, side), Image.LANCZOS)


def shade(wide=480, high=270):
    """dark where words stand on a console's artwork: at its lower left, and a little in the upper right corner. A
    quarter of the screen's size: it is soft"""
    r, g, b = look.rgb(look.BG)
    im = Image.new("L", (wide, high))

    def soft(d):
        d = min(max(1 - d, 0), 1)
        return d * d * (3 - 2 * d)

    im.putdata(
        [
            round(
                255
                * max(
                    0.72 * soft(((x / wide - 0.30) / 0.36) ** 2 + ((y / high - 0.80) / 0.42) ** 2),
                    0.6 * soft(((x / wide - 0.93) / 0.15) ** 2 + ((y / high - 0.05) / 0.2) ** 2),
                )
            )
            for y in range(high)
            for x in range(wide)
        ]
    )
    out = Image.new("RGBA", (wide, high), (r, g, b, 0))
    out.putalpha(im)
    return out


# ---- primary-b.xml, secondary-a.xml and the like: which button is shown


def button(text, name):
    file = "forest-%s.png" % PLACES[name]
    found = re.findall(r"[ \t]*<path\b.*?</path>[ \t]*\r?\n?", text)
    assert len(found) == 32, len(found)
    first = True

    def one(_):
        nonlocal first
        out = (
            "\t\t\t<path>./_inc/assets/%s</path>\n\t\t\t<path>./../_inc/assets/%s</path>\n" % (file, file)
            if first
            else ""
        )
        first = False
        return out

    return re.sub(r"[ \t]*<path\b.*?</path>[ \t]*\r?\n?", one, text)


# ---- a system's own theme.xml


def system(text):
    text = re.sub(r"(<selectorColor>)(?:4B4793|F79226|FF3333)(?=<)", r"\g<1>" + GREEN, text, flags=re.I)
    # a thin line round the chosen tile
    text = re.sub(
        r"(<backgroundEdgeColor>)(?:4B4793|F79226|FF3333|%s)(?=<)" % GREEN, r"\g<1>" + look.RING[1:], text, flags=re.I
    )
    # a delay of its own for the video behind it, whatever is chosen in the menu, "Video off" too: the DS has one
    text = re.sub(
        r'(<video name="backgroundvideo"(?:(?!</video>).)*?)[ \t]*<delay>[\d.]+</delay>[ \t]*\r?\n?',
        r"\1",
        text,
        flags=re.S,
    )
    return browse(video(text))


def video(text):
    """the video behind the list of consoles fills its place, and keeps its shape: what is too much of it is cut off. The
    theme stretches it, so that a wide one is a quarter too narrow"""
    return re.sub(
        r'(<video name="backgroundvideo"(?:(?!</video>).)*?)<size>(0\.77083\d* 1)</size>',
        r"\1<minSize>\2</minSize>",
        text,
        flags=re.S,
    )


def browse(text):
    """the words beside the button of the system view, in line with it"""
    return re.sub(
        r"<pos>0\.3239583333333333 0\.933</pos>(\s*)<origin>0 1</origin>",
        r"<pos>%s %s</pos>\1<origin>0 0.5</origin>" % (px(540 + GLYPH + GAP), py(995)),
        text,
    )


# ---- theme.xml


def block(name, tag="image"):
    return r'<%s name="%s"[^>]*>(?:(?!</%s>).)*</%s>' % (tag, name, tag, tag)


def picture(name, x, y, wide, high, file=None):
    return (
        '<image name="%s" extra="true">\n\t\t<linearSmooth>true</linearSmooth>\n\t\t<origin>0 0.5</origin>\n\t\t<pos>%s %s</pos>\n\t\t<size>%s %s</size>\n%s\t\t<zIndex>100</zIndex>\n\t</image>'
        % (name, px(x), py(y), px(wide), py(high), "\t\t<path>./_inc/assets/%s</path>\n" % file if file else "")
    )


def hints(text):
    seen = []

    def place(m):
        y = float(re.search(r"<pos>\S+ ([\d.]+)</pos>", m.group(0)).group(1))
        y = 532 if y < 0.6 else 1010 if y < 0.9 else 995
        seen.append(y)
        return picture("primaryBtn", 540 if y == 995 else LEFT, y, GLYPH, GLYPH)

    text = re.sub(block("primaryBtn"), place, text, flags=re.S)
    assert sorted(seen) == [532, 995] + [1010] * 4, seen
    rows = iter([y for y in seen if y != 995])
    row = {}

    def rest(m):
        name = m.group(1)
        if name == "selectTxt":
            row["y"] = next(rows)
            return picture(name, LEFT + GLYPH + GAP, row["y"], WORD, GLYPH, "forest-select.png")
        if name == "secondaryBtn":
            return picture(name, SECOND, row["y"], GLYPH, GLYPH)
        return picture(name, SECOND + GLYPH + GAP, row["y"], WORD, GLYPH, "forest-back.png")

    text, count = re.subn(
        r'<image name="(selectTxt|secondaryBtn|backTxt)"[^>]*>(?:(?!</image>).)*</image>', rest, text, flags=re.S
    )
    assert count == 15, count
    text = swap(text, r"assets/syshelp\.svg", "assets/forest-menu.png")
    return browse(
        swap(text, r"assets/(?:gridhelp|tilehelp|detailhelp|detailboxhelp)\.svg", "assets/forest-options.png", 6)
    )


def facts(text):
    """The four facts of each layout become texts of the theme's own: those can ask whether there is anything to say.
    A row on its middle stays on its middle and a row from the left starts at the left, however many there are."""
    empty = ["empty(%s)" % value for _, value in FACTS]

    def layout(part):
        icons = [re.search(block("meta-" + name), part, re.S) for name, _ in FACTS]
        if not all(icons):
            return part
        tiles = part.startswith('<customView name="Tiles"')
        spots = [tuple(map(float, re.search(r"<pos>(\S+) (\S+)</pos>", m.group(0)).groups())) for m in icons]
        middle = "<origin>0.5 0</origin>" in icons[0].group(0)
        step = (spots[3][0] - spots[0][0]) / 3
        middles = [x + (0 if middle else 0.03125) for x, _ in spots]
        # there is room, and "Role playing games" was cut off
        if tiles:
            step = STEP / 1920
            middles = [0.5 + (i - 1.5) * step for i in range(4)]

        def at(i, more=0):
            before, after = " + ".join(empty[:i]), " + ".join(empty[i + 1 :])
            out, half = n(middles[i] + more), n(step / 2)
            if middle:
                return (
                    out
                    + (" + %s * (%s)" % (half, after) if after else "")
                    + (" - %s * (%s)" % (half, before) if before else "")
                )
            return out + (" - %s * (%s)" % (n(step), before) if before else "")

        # its place in the row: the text's box is 37 px high, from its own y
        ys = [
            float(
                re.search(
                    r"<pos>\S+ (\S+)</pos>",
                    re.search(
                        block("md_" + ("releasedate" if name == "date" else name), "(?:text|datetime)"), part, re.S
                    ).group(0),
                ).group(1)
            )
            for name, _ in FACTS
        ]
        for i, (name, value) in enumerate(FACTS):
            icon = icons[i].group(0)
            new = re.sub(
                r"<origin>[^<]*</origin>\s*<pos>[^<]*</pos>",
                lambda _: (
                    "<origin>0.5 0</origin>\n\t\t<pos>%s %s</pos>\n\t\t<x>%s</x>\n\t\t<visible>!empty(%s)</visible>"
                    % (n(middles[i]), n(spots[i][1]), at(i), value)
                ),
                icon,
            )
            assert new != icon
            if i:
                new += (
                    '\n\n\t<image name="fact-divider-%d" extra="true">\n\t\t<path>./_inc/assets/forest-divider.png</path>\n\t\t<origin>0.5 0</origin>\n\t\t<pos>%s %s</pos>\n\t\t<x>%s</x>\n\t\t<size>%s %s</size>\n'
                    "\t\t<visible>!empty(%s) &amp;&amp; (%s)</visible>\n\t\t<zIndex>99</zIndex>\n\t</image>"
                    % (
                        i,
                        n(middles[i] - step / 2),
                        n(spots[i][1]),
                        at(i, -step / 2),
                        px(2),
                        py(50),
                        value,
                        " || ".join("!" + e for e in empty[:i]),
                    )
                )
            part = part.replace(icon, new, 1)
            md, kind = ("md_releasedate", "datetime") if name == "date" else ("md_" + name, "text")
            fact = (
                '<text name="fact-%s" extra="true">\n\t\t<text>%s</text>\n\t\t<visible>!empty(%s)</visible>\n\t\t<origin>0.5 0.5</origin>\n\t\t<pos>%s %s</pos>\n\t\t<x>%s</x>\n\t\t<size>%s 0.04</size>\n\t\t<alignment>center</alignment>\n'
                '\t\t<color>%s</color>\n\t\t<fontSize>%s</fontSize>\n\t\t<fontPath>./_inc/fonts/RedHatDisplay-Medium.ttf</fontPath>\n\t\t<zIndex>99</zIndex>\n\t</text>\n\n\t<%s name="%s">\n\t\t<pos>-2 -2</pos>\n\t</%s>'
                % (
                    name,
                    value,
                    value,
                    n(middles[i]),
                    n(ys[i] + 0.01713),
                    at(i),
                    px(STEP - 14) if tiles else "0.1",
                    DIM,
                    py(FACT if tiles else TEXT),
                    kind,
                    md,
                    kind,
                )
            )
            part = swap(part, block(md, kind), lambda _: fact)
        done.append(middle)
        return swap(part, r"[ \t]*" + block("dividers") + r"[ \t]*\r?\n?", "")

    done = []
    text = "".join(layout(p) for p in re.split(r"(?=<(?:customView|view) name=)", text))
    assert len(done) == 6, done
    # the plain grid has one of them, on the right; what it has for some systems is only its place
    grid = text.index('<view name="grid">')
    end = text.index("</view>", grid)
    part = text[grid:end]
    part = swap(part, r'<text name="md_publisher"( if="[^"]*")>', r'<text name="fact-publisher" extra="true"\1>')
    part = swap(
        part,
        r'<text name="md_publisher">',
        '<text name="md_publisher">\n\t\t<pos>-2 -2</pos>\n\t</text>\n\n\t<text name="fact-publisher" extra="true">\n\t\t<text>{game:publisher}</text>\n\t\t<visible>!empty({game:publisher})</visible>',
    )
    return text[:grid] + part + text[end:]


def system_page(text):
    """a console's own page: our shade lies over the theme's, under the words. Among them the name, for a list without a
    logo"""
    text = swap(text, r'(<text name="systemName" extra="true">(?:(?!<zIndex>).)*<zIndex>)31(?=<)', r"\g<1>32")
    return swap(
        text,
        r'(<image name="background2" extra="static">.*?</image>)',
        r"""\1

	<image name="forest-shade" extra="static">
		<path>./_inc/assets/forest-shade.png</path>
		<size>1 1</size>
		<pos>0 0</pos>
		<origin>0 0</origin>
		<zIndex>31</zIndex>
		<linearSmooth>true</linearSmooth>
	</image>""",
    )


def names(text):
    """a game without a logo has no name anywhere in the tiles: there, and above its description, it is written"""
    start = text.index('<customView name="Tiles"')
    end = text.index("</customView>", start)
    part = text[start:end]
    # the theme says first that the words are shown and then that they are not. The menu shows them only where there is
    # no logo
    part = swap(
        part,
        r"(<text name=\"gridtile\">\s*<visible>true</visible>(?:(?!</text>).)*?)\s*<visible>false</visible>(\s*</text>)",
        r"\1\2",
    )
    part = swap(
        part,
        r"(<text name=\"gridtile\">(?:(?!</text>).)*?)<pos>0 0</pos>\s*<size>1 1</size>",
        r"\1<pos>0.06 0.1</pos>\n\t\t<size>0.88 0.8</size>",
    )
    # a soft dark edge: the name is as pale as a bright picture under it
    part = swap(
        part,
        r"(<text name=\"gridtile\">(?:(?!</text>).)*?)<glowSize>3</glowSize>",
        r"\1<glowColor>0A0D0B60</glowColor>\n\t\t<glowSize>2</glowSize>",
    )
    part = swap(
        part,
        r'(<text name="md_name">\s*<pos>-2 -2</pos>\s*</text>)',
        r"""\1

	<text name="forest-name" extra="true">
		<text>{game:name}</text>
		<visible>empty({game:marquee})</visible>
		<origin>0.5 0.5</origin>
		<pos>0.5 0.162037037037037</pos>
		<size>0.5 0.16</size>
		<alignment>center</alignment>
		<color>%s</color>
		<fontSize>%s</fontSize>
		<lineSpacing>1.1</lineSpacing>
		<fontPath>./_inc/fonts/RedHatDisplay-Bold.ttf</fontPath>
		<zIndex>100</zIndex>
	</text>"""
        % (look.CREAM[1:], py(52)),
    )
    return text[:start] + part + text[end:]


def tiles(text):
    """the description over the tiles: larger, still three lines, and as far from the logo as from the facts. A scene of
    the game lies under its logo, where there is one (scenes.py): a cover has its title on it, and it would stand there
    twice"""
    start = text.index('<customView name="Tiles"')
    end = text.index("</customView>", start)
    part = text[start:end]
    part = swap(
        part,
        r'(<text name="md_description">(?:(?!</text>).)*?)<fontSize>[\d.]+</fontSize>',
        r"\g<1><fontSize>%s</fontSize>" % py(ABOUT),
    )
    part = swap(
        part,
        r"<size>0\.42 [\d.]+</size>(\s*)<pos>0\.29 0\.287037037037037</pos>",
        r"<size>%s %s</size>\1<pos>%s %s</pos>" % (px(900), py(ABOUT * 4.75), px(510), py(305 if BIG == 1 else 294)),
    )
    part = swap(
        part,
        "<imageSource>image</imageSource>",
        "<imageSource>%s</imageSource>\n\t\t\t\t<gameImage>./_inc/assets/forest-tile.png</gameImage>"
        % ("titleshot" if scenes.shown() else "image"),
    )
    # two rows are seen, and nothing said that there are more: a thin line at the side, which comes only then
    part = swap(
        part,
        r'(<imagegrid name="gamegrid">(?:(?!</imagegrid>).)*?<animateSelection>true</animateSelection>)',
        r"\1\n\t\t\t\t<scrollbarAlignment>right</scrollbarAlignment>\n\t\t\t\t<scrollbarColor>5F6260FF</scrollbarColor>"
        r"\n\t\t\t\t<scrollbarSize>%s</scrollbarSize>\n\t\t\t\t<scrollbarCorner>0.5</scrollbarCorner>" % px(4.02),
    )
    # it stands clear of the tiles, which stay as wide as they are
    part = swap(
        part,
        r"<size>0\.895833333333333 (0\.34\d+)</size>",
        r"<size>%s \1</size>\n\t\t\t\t<padding>0 0 %s 0</padding>" % (px(1720 + 14), px(14)),
    )
    # the logo stands out on a bright scene; the ring and the darker others say which one it is
    part = swap(part, r'(<gridtile name="selected">\s*<padding>4 4</padding>\s*<imageColor>)ffffffff', r"\g<1>D2D2D2FF")
    if scenes.shown():
        part = swap(
            part,
            r"(<showSnapshotDelay>true</showSnapshotDelay>)",
            r"\1\n\t\t\t\t<snapshotSource>titleshot</snapshotSource>",
        )
    return text[:start] + part + text[end:]


def theme(text):
    text = video(text)
    # names in the system list: all alike, over the shade that is darker at the top and bottom
    text = swap(
        text,
        r"<minLogoOpacity>0\.10</minLogoOpacity>(\s*)<zIndex>29</zIndex>",
        r"<minLogoOpacity>0.70</minLogoOpacity>\1<zIndex>32</zIndex>",
    )
    text = facts(hints(text))
    # the description: larger, its three lines as high as they were. Where all is larger still there are two: what is
    # below it stays where it is
    text = swap(
        text,
        r'(<text name="md_description">(?:(?!</text>).)*?)<fontSize>0\.016</fontSize>',
        r"\g<1><fontSize>%s</fontSize>\n\t\t<lineSpacing>1.3</lineSpacing>" % py(round(TEXT * BIG)),
        4,
    )
    text = swap(
        text,
        r"<size>0\.336458333333333 0\.094444444444444</size>(\s*)<pos>0\.332291666666667 0\.287037037037037</pos>",
        r"<size>0.42 0.094444444444444</size>\1<pos>0.29 0.287037037037037</pos>",
    )
    # its box ends right under the third line: 9 px more showed the tops of the letters of a fourth
    text = swap(
        text,
        r"(<size>[\d.]+) 0\.094444444444444</size>",
        r"\g<1> %s</size>" % py(95 if BIG == 1 else round(TEXT * BIG) * 3.1),
        4,
    )
    text = tiles(names(system_page(text)))
    text = swap(text, r"<fontSize>0\.015</fontSize>", "<fontSize>%s</fontSize>" % py(19), 2)
    text = swap(text, r"(<menuText name=\"menufooter\">(?:(?!</menuText>).)*<color>)777777FF", r"\g<1>" + DIM)
    text = swap(text, r"== 'solarus\">", "== 'solarus'\">")
    # one mark for each controller in the top left corner, 18 px wide: a smudge from the sofa. The quick panel lists
    # them
    if not settings.get("menu_pads"):
        text = swap(
            text,
            r"<color>FFFFFF90</color>(\s*)<activityColor>FFFFFF</activityColor>(\s*)<hotkeyColor>DEEC00</hotkeyColor>",
            r"<color>FFFFFF00</color>\1<activityColor>FFFFFF00</activityColor>\2<hotkeyColor>FFFFFF00</hotkeyColor>",
        )
    text = swap(
        text,
        r'(<menuBackground name="menubg">(?:(?!</menuBackground>).)*</menuBackground>)',
        r'\1\n\n\t<menuTextEdit name="menutextedit">\n\t\t<inactive>./_inc/assets/forest-field.png</inactive>\n'
        r"\t\t<active>./_inc/assets/forest-field-on.png</active>\n\t</menuTextEdit>",
    )
    if BIG > 1:
        text = re.sub(
            r"(<menu(?:TextSmall|Text|Group) name=(?:(?!</menu).)*?<fontSize>)([\d.]+)",
            lambda m: m[1] + n(float(m[2]) * BIG),
            text,
            flags=re.S,
        )
    small = [float(v) * 1080 for v in re.findall(r"<fontSize>([\d.]+)", text) if float(v) * 1080 < 18]
    assert not small, small
    return text.replace('"fade & slide"', '"fade &amp; slide"')
