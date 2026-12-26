#!/bin/bash
# Batocera game hook: writes down what was played and for how long, for the year in games.
#   gameStart|gameStop <system> <emulator> <core> <rom>
# Off switch: create /userdata/system/year-in-games.off
# Batocera waits for this script, so nothing here may block, and nothing may fail.
# From Batocera 44 on the launcher leaves copies of its pipes open in here, and waits until nobody has one: what is started here and stays must not keep them
for f in /proc/$$/fd/*; do f=${f##*/}; [ "$f" -lt 3 ] || [ "/proc/$$/fd/$f" -ef "$0" ] || eval "exec $f>&-"; done
LOG=${PLAY_LOG:-/userdata/system/year-in-games/playlog.py}
OFF=${PLAY_LOG_OFF:-/userdata/system/year-in-games.off}
PIDFILE=${PLAY_LOG_PID:-/var/run/play-log.pid}

end_it() {              # it writes its line and ends
    [ -f "$PIDFILE" ] || return 0
    pid=
    read -r pid < "$PIDFILE"
    rm -f "$PIDFILE"
    case $pid in ''|*[!0-9]*) return 0 ;; esac
    # The number may belong to another program by now: look first. One that still sleeps before its start has nothing to write.
    case $(tr '\0' ' ' 2>/dev/null < "/proc/$pid/cmdline") in *"$LOG "*) kill "$pid" ;; esac
}

{
    case $1 in
    gameStart)
        end_it
        [ "$2" != kodi ] && [ "$3" != kodi ] && [ ! -e "$OFF" ] && [ -f "$LOG" ] || exit 0
        # after the game has loaded: the start is the busiest time. It looks every 20 seconds, and sleeps in between
        launcher=$PPID
        # the controllers that are awake now: a game may take one to itself, and then nobody can tell whether it is touched
        PLAY_LOG_HAD=$(grep -ls ID_INPUT_JOYSTICK=1 "${PLAY_LOG_UDEV:-/run/udev/data}"/c13:* | tr '\n' ' '); export PLAY_LOG_HAD
        setsid sh -c 'sleep "${PLAY_LOG_WAIT:-6}"; exec nice -n 10 python3 "$1" watch "$2" "$3" "$4"' sh "$LOG" "$launcher" "$2" "$5" &
        echo $! > "$PIDFILE"
        ;;
    gameStop)
        end_it
        ;;
    esac
} < /dev/null > /dev/null 2>&1

exit 0
