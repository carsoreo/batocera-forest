"""Games menu (theme es-theme-retrofix) in the TV's Forest look: one accent (green, or your own: forest/accent.py), cream text, darker green-grey panels, Inter.
forest_es.py [fonts]: run on the box; the menu shows it after its next start. Works from an untouched copy of the theme (SRC),
so a second run gives the same result. After an update of the theme make a new copy first."""

import os, re, shutil, sys
import xml.etree.ElementTree as ET

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forest import accent, look
import choices, motion_es, polish_es, setup_es
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
NOTICES = "resources/ubuntu_condensed.ttf"  # the font of what the theme does not name one for
# the first is made by setup_es.py
SRC, DST = (
    accent.ROOT + p
    for p in ("/userdata/system/forest-originals/es-theme-retrofix", "/userdata/themes/es-theme-retrofix")
)
# the theme writes them without the #
GREEN, CREAM, DIM, PANEL, LINE = (c[1:] for c in (look.GREEN, look.CREAM, look.DIM, look.PANEL, look.LINE))
TEXTY = "text|textlist|menuText|menuTextSmall|menuGroup|helpsystem|datetime|clock"


def put(path, make):
    """make(<path>.new), then moved over the old one: the menu may be reading it"""
    make(path + ".new")
    os.replace(path + ".new", path)


def write(path, text):
    def make(new):
        with open(new, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    put(path, make)


def wrong(text):
    """what is not as XML has to be. Its comments have lines of dashes in them, which the menu does not mind"""
    bare = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    try:
        ET.fromstring(bare.encode("utf-8", "surrogateescape"))
    except ET.ParseError as e:
        return str(e)


def whole(text, own="<theme/>"):
    """with one sign in the wrong place the menu leaves out the whole theme, without a word, and looks like none. own: the
    untouched one. If something is odd in that already, the menu knows how to take it"""
    if (why := wrong(text)) and not wrong(own):
        raise AssertionError("theme.xml would be broken: " + why)
    return text


def save(im, path):
    put(path, lambda new: im.save(new, "PNG"))


def read(path):
    with open(path, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return f.read()


def cream(text):
    """white and light grey text -> cream, inside text elements only (an image's white is 'no tint')"""

    def block(m):
        b = re.sub(
            r"(<(?:color|textColor|selectedColor|primaryColor|secondaryColor)>)(?:ffffff|d9d9d9|dadada)((?:[0-9a-f]{2})?<)",
            r"\g<1>%s\2" % CREAM,
            m.group(0),
            flags=re.I,
        )
        return re.sub(r"(<(?:color|textColor)>)(?:B3B3B3)((?:[0-9a-f]{2})?<)", r"\g<1>%s\2" % DIM, b, flags=re.I)

    return re.sub(r"<(%s)\b[^>]*>.*?</\1>" % TEXTY, block, text, flags=re.S)


def system(text):
    """a system's own colour (its list selector, favourite mark, tile edge) -> the one accent"""
    m = re.search(r"<selectorColor>([0-9a-f]{6})", text, re.I)
    if m:
        text = re.sub(re.escape(m.group(1)), GREEN, text, flags=re.I)
    return re.sub(r"(<selectedColor>)ffffff", r"\g<1>" + CREAM, text, flags=re.I)


def root(text):
    text = re.sub("f11c00", GREEN, text, flags=re.I)
    text = re.sub(r"(<selectorColor(?:End)?>)4F4F4F", r"\g<1>" + GREEN, text, flags=re.I)
    text = re.sub(r"(<menuBackground name=\"menubg\">\s*<color>)2F2F2F", r"\g<1>" + PANEL, text, flags=re.I)
    text = re.sub(r"(<separatorColor>)3c3c3c", r"\g<1>" + LINE, text, flags=re.I)
    text = re.sub(r"(<menuText name=\"menutext\">.*?<color>)969696", r"\g<1>C9C7C0", text, count=1, flags=re.S | re.I)
    return cream(text)


def tone(g):
    g = g if g < 24 else g * 0.78
    return (round(g * 0.96), round(g * 1.04), round(g))


def panel(src, dst):
    """neutral greys -> the Forest's darker green-grey, alpha kept"""
    im = Image.open(src).convert("RGBA")
    points = list(im.getdata())
    new = {}
    for p in set(points):
        r, g, b, a = p
        new[p] = tone((r + g + b) / 3) + (a,) if a and max(r, g, b) - min(r, g, b) <= 6 and max(r, g, b) < 120 else p
    im.putdata([new[p] for p in points])
    save(im, dst)


def systems(src):
    """the folders whose theme.xml is the theme's: the copy may be older than a list of ours by the same name"""
    not_its = {os.path.dirname(n) for n in setup_es.taken()}
    return [n for n in sorted(os.listdir(src)) if os.path.isfile(src + "/" + n + "/theme.xml") and n not in not_its]


def build(src, dst, fonts):
    """src: the untouched theme, dst: the theme in use; gives the count of what was changed"""
    done = {"systems": 0, "markers": 0, "panels": 0}
    write(dst + "/_inc/system/storyboards.xml", motion_es.storyboards(read(src + "/_inc/system/storyboards.xml")))
    for name in systems(src):
        write(dst + "/" + name + "/theme.xml", polish_es.system(system(read(src + "/" + name + "/theme.xml"))))
        done["systems"] += 1
    for name in sorted(os.listdir(src)):
        inc = src + "/" + name + "/_inc" if name != "_inc" else None
        for f in os.listdir(inc) if inc and os.path.isdir(inc) else []:
            if re.fullmatch(r"marker.*\.png", f):
                im = Image.open(inc + "/" + f)
                save(Image.new("RGB", im.size, look.rgb(look.GREEN)), dst + "/" + name + "/_inc/" + f)
                done["markers"] += 1
    im = Image.open(src + "/_inc/assets/marker.png")
    save(Image.new("RGB", im.size, look.rgb(look.GREEN)), dst + "/_inc/assets/marker.png")
    for f in (
        "background.png",
        "detailed.png",
        "boxDetailOverlay.png",
        "gridoverlay.png",
        "tileoverlay.png",
        "menuBar.png",
        "markeroverlay.png",
        "overlay.png",
    ):
        panel(src + "/_inc/assets/" + f, dst + "/_inc/assets/" + f)
        done["panels"] += 1
    for red, forest in (
        ("RedHatDisplay-Regular.ttf", "ForestInter-Regular.ttf"),
        ("RedHatDisplay-Medium.ttf", "ForestInter-Regular.ttf"),
        ("RedHatDisplay-Bold.ttf", "ForestInter-Bold.ttf"),
    ):
        put(dst + "/_inc/fonts/" + red, lambda new: shutil.copyfile(fonts + "/" + forest, new))
    # what the theme does not name a font for, such as "controller connected": the menu looks into a theme's resources
    # first
    if not os.path.exists(src + "/" + NOTICES):
        os.makedirs(dst + "/resources", exist_ok=True)
        put(dst + "/" + NOTICES, lambda new: shutil.copyfile(fonts + "/ForestInter-Regular.ttf", new))
    # the loading screen has its own files: its red bar and marker to the accent, its line of text to cream
    s = read(src + "/splash.xml")
    assert "FF2222" in s
    write(
        dst + "/splash.xml",
        re.sub(r"(?i)<color>(ffffffff|d9d9d9)</color>", "<color>" + CREAM + "</color>", s.replace("FF2222", GREEN)),
    )
    s = read(src + "/_inc/assets/splashlogo.svg")
    assert "#FF0000" in s
    write(dst + "/_inc/assets/splashlogo.svg", s.replace("#FF0000", "#" + GREEN))
    # white: the bar's color is multiplied with this picture, and a green times its red gave brown
    im = Image.open(src + "/_inc/assets/progressbar.png").convert("RGBA")
    im.putdata([(255, 255, 255, a) for *_, a in im.getdata()])
    save(im, dst + "/_inc/assets/progressbar.png")
    for f in ("splashbg.png", "splashloading.png"):
        panel(src + "/_inc/assets/" + f, dst + "/_inc/assets/" + f)
    done["loading screen"] = 5
    # the button hints of every system without pictures of its own (Kodi, the collections): red to the accent, shading
    # kept
    green = look.rgb(look.GREEN)
    for f in ("a-button.png", "b-button.png", "x-button.png", "y-button.png"):
        im = Image.open(src + "/_inc/assets/" + f).convert("RGBA")
        im.putdata(
            [
                (*(min(255, c * r // 220) for c in green), a) if r > g + 70 and r > b + 70 else (r, g, b, a)
                for r, g, b, a in im.getdata()
            ]
        )
        save(im, dst + "/_inc/assets/" + f)
        done["buttons"] = done.get("buttons", 0) + 1
    # the button hints in one style, with the letters printed on the pad
    polish_es.pictures(dst + "/_inc/assets", fonts)
    for f in sorted(os.listdir(src + "/_inc/system")):
        m = re.fullmatch(r"(?:primary|secondary)-([abxy])\.xml", f)
        if m:
            write(dst + "/_inc/system/" + f, polish_es.button(read(src + "/_inc/system/" + f), m.group(1)))
            done["hints"] = done.get("hints", 0) + 1
    for style in choices.STYLES:
        os.makedirs(dst + "/_inc/sound/forest/" + style, exist_ok=True)
        for name in (*choices.OWN.values(), *(file for _, file in choices.ASKED)):
            put(
                "%s/_inc/sound/forest/%s/%s.wav" % (dst, style, name),
                lambda new: shutil.copyfile("%s/sounds/%s/%s.wav" % (HERE, style, name), new),
            )
    # last: it names the pictures made above
    own = read(src + "/theme.xml")
    write(dst + "/theme.xml", whole(choices.theme(polish_es.theme(motion_es.theme(root(own)))), own))
    return done


if __name__ == "__main__":
    if not os.path.isdir(SRC):
        sys.exit("no untouched copy of the theme in " + SRC)
    # first: from now on the menu may show it, and the quick panel looks for it
    accent.build(look.GREEN)
    print(build(SRC, DST, sys.argv[1] if len(sys.argv) > 1 else look.FONTS))
