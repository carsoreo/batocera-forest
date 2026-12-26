#!/bin/sh
# EmulationStation runs this when its screensaver starts: screensaver-start <kind>. "black" is the kind for it: then only one of the two plays videos. "dim" and
# "suspend" are left alone.
[ -e /userdata/system/game-saver.off ] && exit 0
case $1 in black|"random video"|slideshow) ;; *) exit 0 ;; esac
: > "${GAME_SAVER_SHOWN:-/var/run/forest-saver}"
python3 -I "${GAME_SAVER:-/userdata/system/game-saver/saver.py}" </dev/null >/dev/null 2>&1 &
