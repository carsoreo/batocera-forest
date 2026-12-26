#!/bin/sh
# EmulationStation runs this when a game is picked: the loading screen of a Steam game, over Steam's own windows. See steam-games/cover.py
# Off switch: create /userdata/system/steam-games.off
case $1 in
*/roms/steam/Steam.steam) ;;
*/roms/steam/*.steam)
    if [ ! -e /userdata/system/steam-games.off ]; then setsid python3 /userdata/system/steam-games/cover.py "$1" </dev/null >/dev/null 2>&1 & fi ;;
esac
exit 0
