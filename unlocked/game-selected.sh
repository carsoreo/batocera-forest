#!/bin/sh
# EmulationStation runs this for the game under the cursor: game-selected <system> <path> <name>. unlocked.py compares it with the game
# that starts. The menu does not say when L and R lead from one list to the next: a game that is not in Party Games gives that away.
printf '%s\n' "$2" > /var/run/forest-game 2>/dev/null
list=
[ -f /var/run/forest-list ] && read -r list < /var/run/forest-list
[ "$list" = "Party Games" ] || exit 0
grep -qxF "./roms/${2#/userdata/roms/}" "/userdata/system/configs/emulationstation/collections/custom-Party Games.cfg" 2>/dev/null ||
    grep -qxF "$2" "/userdata/system/configs/emulationstation/collections/custom-Party Games.cfg" 2>/dev/null || echo other > /var/run/forest-list
exit 0
