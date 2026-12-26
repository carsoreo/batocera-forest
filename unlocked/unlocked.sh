#!/bin/bash
# Batocera game hook for unlocked.py. gameStart|gameStop <system> <emulator> <core> <rom>. It has to be done before the emulator starts.
# Off switch: create /userdata/system/unlocked.off
# From Batocera 44 on the launcher leaves copies of its pipes open in here, and waits until nobody has one: what is started here and stays must not keep them
for f in /proc/$$/fd/*; do f=${f##*/}; [ "$f" -lt 3 ] || [ "/proc/$$/fd/$f" -ef "$0" ] || eval "exec $f>&-"; done
DIR=${UNLOCKED_DIR:-/userdata/system/unlocked}
OFF=${UNLOCKED_OFF:-/userdata/system/unlocked.off}
PICKED=${UNLOCKED_PICKED:-/var/run/forest-list}
NOW=$DIR/now.json
{
    case $1 in
    gameStart)
        # python only when there is something to do: every game passes here
        list=
        [ -f "$PICKED" ] && read -r list < "$PICKED"
        if [ -e "$NOW" ]; then timeout 10 python3 "$DIR/unlocked.py" stop; fi
        [ "$list" = "Party Games" ] && [ ! -e "$OFF" ] || exit 0
        timeout 25 python3 "$DIR/unlocked.py" start "$2" "$3" "$4" "$5"
        if [ "$2" = n64 ] && [ -e "$NOW" ]; then
            iptables -C INPUT -p udp --dport 55355 ! -i lo -j DROP || iptables -I INPUT -p udp --dport 55355 ! -i lo -j DROP ||
                { timeout 10 python3 "$DIR/unlocked.py" stop; exit 0; }      # the port would be open to the whole network
            setsid python3 "$DIR/unlocked.py" feed "$5" &
        fi
        ;;
    gameStop) [ -e "$NOW" ] && timeout 10 python3 "$DIR/unlocked.py" stop ;;
    esac
} < /dev/null > /dev/null 2>&1
exit 0
