#!/bin/bash
# Batocera game hook: shows the controls card while a game loads.
#   pick <rom>   from EmulationStation's own game-start event (configs/emulationstation/scripts/game-start/controls-card.sh),
#                about four seconds before the rest: starts card.py and returns at once. With no controller awake it
#                waits until one is, a key is pressed or 20 seconds are over (players.py, the feature controller-check)
#   gameStart <system> <emulator> <core> <rom>   starts it if that has not happened; ends it if this emulator has no card
#   gameStop  <system> <emulator> <core> <rom>   removes the card if it is still up; also on EmulationStation's game-end,
#                which comes when a game did not start at all
# Off switches: create /userdata/system/controls-card.off, or controller-check.off for the question and the players
# card.py itself decides, before it loads Qt, whether the system has a card; for Steam it goes by the game, so it needs the <rom>
# (in mapping.json, "sure": true, same emulator).
# Batocera waits for this script, so nothing else here may block, and nothing may fail.

# From Batocera 44 on the launcher leaves copies of its pipes open in here, and waits until nobody has one: what is started here and stays must not keep them
for f in /proc/$$/fd/*; do f=${f##*/}; [ "$f" -lt 3 ] || [ "/proc/$$/fd/$f" -ef "$0" ] || eval "exec $f>&-"; done
DIR=${CONTROLS_CARD_DIR:-/userdata/system/controls-card}
OFF=${CONTROLS_CARD_OFF:-/userdata/system/controls-card.off}
PIDFILE=${CONTROLS_CARD_PID:-/var/run/controls-card.pid}
CARD=$DIR/card.py
CHECK_OFF=${CONTROLLER_CHECK_OFF:-/userdata/system/controller-check.off}
UDEV=${CONTROLLER_CHECK_UDEV:-/run/udev/data}
HELD=$PIDFILE.held      # card.py asks for a controller: the start waits
AGAIN=$PIDFILE.again    # card.py is having the game started a second time, now with its controller: the card stays

up() {                  # <system>: is its card up?
    pid=
    [ -f "$PIDFILE" ] && read -r pid < "$PIDFILE"
    case $pid in ''|*[!0-9]*) return 1 ;; esac
    case $(tr '\0' ' ' 2>/dev/null < "/proc/$pid/cmdline") in *" $CARD $1 "*) return 0 ;; esac
    return 1
}

asleep() {              # no controller at all? Only if that can be known, and the feature is there and on
    [ -f "$DIR/players.py" ] && [ ! -e "$CHECK_OFF" ] && [ ! -e "$OFF" ] || return 1
    set -- "$UDEV"/c13:*
    [ -e "$1" ] && ! grep -qs ID_INPUT_JOYSTICK=1 "$@"
}

ask_for_one() {         # <rom> <system>: comes back when card.py closes its output or ends, after 20 seconds at the latest
    CONTROLS_CARD_ROM=$1; export CONTROLS_CARD_ROM
    : > "$HELD"
    { setsid python3 "$CARD" "$2" --hold & echo $! > "$PIDFILE"; } | timeout -s KILL 20 cat
    rm -f "$HELD"
}

wait_for_it() {         # <system>: the menu does not wait for its game-start scripts, the launcher waits for this one
    n=0 waited=
    while [ -e "$HELD" ] && [ $n -lt 200 ] && up "$1"; do waited=1; sleep .1; n=$((n + 1)); done
}

again() {               # is that card really there?
    [ -f "$AGAIN" ] || return 1
    pid=
    read -r pid < "$AGAIN"
    case $pid in ''|*[!0-9]*) ;; *)
        case $(tr '\0' ' ' 2>/dev/null < "/proc/$pid/cmdline") in *" $CARD "*) return 0 ;; esac ;;
    esac
    rm -f "$AGAIN"
    return 1
}

start_card() {          # <rom> <system> [<emulator> <core>]
    CONTROLS_CARD_ROM=$1; export CONTROLS_CARD_ROM; shift
    if [ -n "$1" ] && [ "$1" != kodi ] && [ ! -e "$OFF" ] && [ -f "$CARD" ]; then
        setsid python3 "$CARD" "$@" &
        echo $! > "$PIDFILE"
    fi
}

stop_card() {
    [ -f "$PIDFILE" ] || return 0
    pid=
    read -r pid < "$PIDFILE"
    rm -f "$PIDFILE"
    case $pid in ''|*[!0-9]*) return 0 ;; esac
    # The number may belong to another program by now: look before killing.
    case $(tr '\0' ' ' 2>/dev/null < "/proc/$pid/cmdline") in
        *" $CARD "*) kill "$pid" ;;
    esac
}

{
    case $1 in
    pick)
        if again; then
            rm -f "$AGAIN"
        else
            stop_card
            rom=${2#/userdata/roms/}
            if [ "$rom" = "$2" ]; then :
            elif asleep; then ask_for_one "$2" "${rom%%/*}"
            else start_card "$2" "${rom%%/*}"
            fi
        fi
        ;;
    gameStart)
        wait_for_it "$2"
        if again; then :                                    # a controller woke: this start is about to be stopped for the next
        elif [ "$waited" ] && ! up "$2"; then :              # quit while it asked: no new card over the menu
        elif up "$2"; then
            CONTROLS_CARD_ROM=$5 setsid sh -c '[ "$(python3 "$1" --check "$2" "$3" "$4")" = card ] || kill "$5"' sh "$CARD" "$2" "$3" "$4" "$pid" &
        else
            stop_card
            start_card "$5" "$2" "$3" "$4"
        fi
        ;;
    gameStop)
        again || stop_card
        ;;
    esac
} < /dev/null > /dev/null 2>&1

exit 0
