#!/bin/sh
# EmulationStation runs this when it has started: what stands in its settings now is what it has in its memory.
setsid python3 -I /userdata/system/menu-theme/choices.py started < /dev/null > /dev/null 2>&1 &
exit 0
