#!/bin/bash
# Batocera service: the quick panel, home with minus on the pad.  start | stop | status
P=${QUICK_PANEL:-/userdata/system/quick-panel/panel.py}
runs() { pgrep -f "^[^ ]*python3 -I $P" >/dev/null; }
case $1 in
# 3: another copy has it. 143: it was told to end. What it says of an error is kept until its next start
start) if ! runs; then ( while :; do python3 -I "$P" 2> "${TMPDIR:-/var/run}/${0##*/}.log"; case $? in 3|143) break ;; esac; sleep 5; done ) </dev/null >/dev/null 2>&1 & fi ;;
stop)   # first what starts it again
    pkill -f "^[^ ]*bash $0 start\$"
    pkill -f "^[^ ]*python3 -I $P" ;;
status) runs && echo started || echo stopped ;;
esac
exit 0
