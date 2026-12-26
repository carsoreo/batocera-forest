#!/bin/sh
# EmulationStation runs this when it ends, and waits for it. What was set outside of the menu meanwhile stands in its settings when it starts again.
timeout 5 python3 -I /userdata/system/menu-theme/choices.py write < /dev/null > /dev/null 2>&1
setsid python3 -I /userdata/system/menu-theme/choices.py after < /dev/null > /dev/null 2>&1 &
exit 0
