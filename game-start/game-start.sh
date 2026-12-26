#!/bin/sh
# EmulationStation runs this when a game is picked: game-start <rom> <name> ...  It does not wait for it, and neither does the game.
# Off switch: create /userdata/system/game-start.off
[ ! -e /userdata/system/game-start.off ] || exit 0
setsid python3 -I /userdata/system/game-start/start.py "$1" < /dev/null > /dev/null 2>&1 &
echo $! > /var/run/forest-start.pid
exit 0
