#!/bin/sh
# EmulationStation runs this when a game has ended, also one that did not start at all: then the page is still there.
# "leads": the entry has only started something else, and the page stays until that is there.
read -r pid said < /var/run/forest-start.pid 2> /dev/null || exit 0
[ "$said" != leads ] || exit 0
rm -f /var/run/forest-start.pid
case $pid in ''|*[!0-9]*) exit 0 ;; esac
case $(tr '\0' ' ' 2> /dev/null < "/proc/$pid/cmdline") in *"/game-start/start.py "*) kill "$pid" ;; esac
exit 0
