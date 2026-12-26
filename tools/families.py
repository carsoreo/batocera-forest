#!/usr/bin/env python3
"""Makes forest/families.json: which controllers have the buttons of an Xbox, a PlayStation or a Switch controller, by their numbers
on USB. The list is Valve's, as SDL keeps it; its licence is in THIRD-PARTY.md.

  families.py <controller_list.h> <commit>     src/joystick/controller_list.h of github.com/libsdl-org/SDL, and which commit it is from"""

import json
import os
import re
import sys

TO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "forest", "families.json")
ROW = re.compile(r"(?m)^\s*\{ MAKE_CONTROLLER_ID\( 0x(\w+), 0x(\w+) \), k_eControllerType_(\w+),[^/\n]*(?://(.*))?")
FAMILY = {
    "XBox360Controller": "xbox",
    "XBoxOneController": "xbox",
    "XBoxEliteController": "xbox",
    "SteamController": "xbox",
    "SteamControllerV2": "xbox",
    "SteamControllerNeptune": "xbox",
    "SteamControllerTriton": "xbox",
    "HoriSteamController": "xbox",
    "PS3Controller": "playstation",
    "PS4Controller": "playstation",
    "PS5Controller": "playstation",
    "PS5EdgeController": "playstation",
    "XInputPS4Controller": "playstation",
    "SwitchProController": "nintendo",
    "Switch2ProController": "nintendo",
    "SwitchInputOnlyController": "nintendo",
    "Switch2InputOnlyController": "nintendo",
    "XInputSwitchController": "nintendo",
    "SwitchJoyConPair": "nintendo",
}
# what has no such buttons, and what families.py tells better by the name
# The kind "PS3" there is also for many that only number their buttons so: it counts where the list says that it is one
# for a PlayStation
SURE = re.compile(r"PS ?[2345]|sony|hori|qanba|playstation", re.I)
NOT = re.compile(r"guitar|drum|keyboard|wheel|dance ?pad|8bitdo|N64|genesis|midi", re.I)


def families(text):
    out = {}
    for maker, product, kind, about in ROW.findall(text):
        if kind in FAMILY and not NOT.search(about) and (kind != "PS3Controller" or SURE.search(about)):
            out.setdefault(FAMILY[kind], set()).add("%04x:%04x" % (int(maker, 16), int(product, 16)))
    # one number for two kinds says nothing
    twice = {one for ids in out.values() for one in ids if sum(one in other for other in out.values()) > 1}
    return {name: " ".join(sorted(ids - twice)) for name, ids in sorted(out.items())}


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    with open(argv[0], encoding="utf-8") as f:
        found = families(f.read())
    with open(TO, "w", encoding="utf-8", newline="\n") as f:
        json.dump(
            {
                "from": "controller_list.h of SDL, commit %s, Copyright (C) Valve Corporation, zlib licence; put in another form by tools/families.py"
                % argv[1],
                **found,
            },
            f,
            indent=1,
        )
        f.write("\n")
    print({name: len(ids.split()) for name, ids in found.items()})


if __name__ == "__main__":
    main(sys.argv[1:])
