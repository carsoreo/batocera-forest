#!/bin/sh
# EmulationStation runs this when a game has ended or did not start, and waits for it: the card goes its own way.
# Off switch: create /userdata/system/achievement-card.off
CARD=/userdata/system/achievement-card/achievements.py
[ -e /userdata/system/achievement-card.off ] || [ ! -f "$CARD" ] || { setsid python3 "$CARD" & } < /dev/null > /dev/null 2>&1
exit 0
