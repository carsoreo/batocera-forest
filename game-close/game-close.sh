#!/bin/bash
# Batocera game hook: starts close.py with a game; it waits for the press that quits.
#   gameStart|gameStop <system> <emulator> <core> <rom>
# Off switch: create /userdata/system/game-close.off
# Batocera waits for this script, so nothing here may block, and nothing may fail.
# From Batocera 44 on the launcher leaves copies of its pipes open in here, and waits until nobody has one: what is started here and stays must not keep them
for f in /proc/$$/fd/*; do f=${f##*/}; [ "$f" -lt 3 ] || [ "/proc/$$/fd/$f" -ef "$0" ] || eval "exec $f>&-"; done
DIR=${GAME_CLOSE_DIR:-/userdata/system/game-close}
OFF=${GAME_CLOSE_OFF:-/userdata/system/game-close.off}
PIDFILE=${GAME_CLOSE_PID:-/var/run/game-close.pid}

end_it() {              # the one of the game before, or of a start that was broken off
    [ -f "$PIDFILE" ] || return 0
    pid=
    read -r pid < "$PIDFILE"
    rm -f "$PIDFILE"
    case $pid in ''|*[!0-9]*) return 0 ;; esac
    # The number may belong to another program by now: look first. In its sleep it ends; later it ends too, unless its page is up.
    case $(tr '\0' ' ' 2>/dev/null < "/proc/$pid/cmdline") in
        *"sh -c sleep"*"$DIR/close.py "*) kill "$pid" ;;
        *" $DIR/close.py "*) kill -USR1 "$pid" ;;
    esac
}

{
    case $1 in
    gameStart)
        end_it
        [ "$2" != kodi ] && [ "$3" != kodi ] && [ ! -e "$OFF" ] && [ -f "$DIR/close.py" ] || exit 0
        # after the game has loaded: it is not needed before, and the start is the busiest time
        launcher=$PPID
        setsid sh -c 'sleep "${GAME_CLOSE_WAIT:-4}"; exec nice -n 5 python3 "$1" "$2" "$3"' sh "$DIR/close.py" "$launcher" "$5" &
        echo $! > "$PIDFILE"
        ;;
    gameStop)
        end_it
        ;;
    esac
} < /dev/null > /dev/null 2>&1

exit 0
