#!/bin/sh
# EmulationStation runs this when a list or console is chosen: system-selected <name>. unlocked.sh reads it when a game starts.
printf '%s\n' "$1" > /var/run/forest-list 2>/dev/null
exit 0
