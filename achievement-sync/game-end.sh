#!/bin/sh
# EmulationStation runs this when a game has ended, and waits for it: the question to the site goes its own way.
# Off switch: create /userdata/system/achievement-sync.off
SYNC=/userdata/system/achievement-sync/sync.py
[ -e /userdata/system/achievement-sync.off ] || [ ! -f "$SYNC" ] || { setsid python3 -I "$SYNC" last & } < /dev/null > /dev/null 2>&1
exit 0
