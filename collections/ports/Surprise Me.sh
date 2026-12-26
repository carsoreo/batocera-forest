#!/bin/bash
# The entry in the menu. The game starts once this has ended, so that the menu starts it like any other.
# It ends with 1 so that the menu does not count this entry as a game that was played.
setsid /userdata/system/bin/surprise --after < /dev/null > /dev/null 2>&1 &
exit 1
