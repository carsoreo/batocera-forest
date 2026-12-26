"""The entries of Ports for games with a program of their own that is not part of Forest: you put it on the box, and the entry starts it.
Those of the list Online play over the network. They must not stand still, and their pads and saved states are that program's matter."""

import os

SYS = "/userdata/system"
# what has to be there for each
PROGRAMS = {
    "Slippi.sh": SYS + "/slippi/play.sh",
    "Brawl Online.sh": SYS + "/pplus/brawlonline.sh",
    "Brawlback.sh": SYS + "/pplus/brawlback.sh",
    "20XX.sh": SYS + "/slippi/games/20XX.iso",
    "Project+.sh": SYS + "/pplus/offline.sh",
}
# how their pictures' names start
ART = {
    "Slippi.sh": "slippi",
    "Brawl Online.sh": "brawlonline",
    "Brawlback.sh": "brawlback",
    "20XX.sh": "20xx",
    "Project+.sh": "projectplus",
}
SLIPPI, BRAWL_ONLINE, BRAWLBACK, PACK, COUCH = PROGRAMS
# in the order of the list; the last of them all plays without the network
FILES = SLIPPI, BRAWL_ONLINE, BRAWLBACK, PACK


def is_one(system, rom):
    """also a second entry of your own beside it, such as "Slippi Skins.sh" """
    return system == "ports" and os.path.basename(rom).startswith(tuple(f[:-3] for f in FILES))
