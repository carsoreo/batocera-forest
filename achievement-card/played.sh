#!/bin/sh
# Batocera's launcher runs this: <gameStart|gameStop> <system> <emulator> <core> <rom>. It writes down what was played, for the card that
# comes when the menu is back: from Batocera 44 on the launcher's log does not say it.
note=${FOREST_PLAYED:-/var/run/forest-played}
case $1 in
gameStart) rm -f "$note" ;;             # should this one break, the one before is not taken for it
gameStop) printf '%s\n' "$2" "$3" "$5" > "$note" ;;
esac 2>/dev/null
exit 0
