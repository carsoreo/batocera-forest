#!/bin/bash
# The entry in the menu. The show comes once this has ended, over the menu, whose music goes on.
# It ends with 1 so that the menu does not count this entry as a game that was played.
setsid python3 /userdata/system/year-in-games/year.py --after < /dev/null > /dev/null 2>&1 &
exit 1
