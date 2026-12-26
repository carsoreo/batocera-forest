#!/bin/sh
# EmulationStation runs this when it has saved its settings. What was chosen of Forest's own goes where Forest keeps it.
setsid python3 -I /userdata/system/menu-theme/choices.py changed < /dev/null > /dev/null 2>&1 &
exit 0
