#!/bin/sh
# EmulationStation runs this when its screensaver ends: saver.py looks for this file 30 times a second.
f=${GAME_SAVER_SHOWN:-/var/run/forest-saver}
: > "$f.ended"
rm -f "$f"
