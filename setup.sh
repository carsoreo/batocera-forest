#!/bin/bash
# Forest: add-ons for a Batocera game box. In a terminal on the box (F1, then Applications > xterm; or ssh as root):
#
#   curl -fsSL https://raw.githubusercontent.com/carsoreo/batocera-forest/main/setup.sh | bash
#
# It asks what you want. The same line again brings the newest version. Without questions, behind "bash -s --":
#   --features quick-panel,controls-card    these, and what they need
#   --all                                   everything that works on this box
#   --dry-run                               only say what would happen
#   --yes, --force                          ask nothing; go on where a check says no
# "forest remove" takes it off again. This file only checks the box and fetches one archive; setup/manage.py in it does the rest.

REPO=carsoreo/batocera-forest               # where all of it comes from: the only place in the program that says so
VERSION=0.6.0                               # tools/release.py writes these two
SHA256=4611794e91b68cff7ef933d3c7270306b1f3a5ee90bd15a0ef9ce235466b29bf

SCRIPT=https://raw.githubusercontent.com/$REPO/main/setup.sh
ARCHIVE=https://github.com/$REPO/releases/download/v$VERSION/batocera-forest-$VERSION.tar
if [ -n "${FOREST_FROM:-}" ]; then          # another server that has both files in one folder, for a trial
    SCRIPT=$FOREST_FROM/setup.sh ARCHIVE=$FOREST_FROM/batocera-forest-$VERSION.tar
fi
BOX=${FOREST_ROOT:-}                        # goes before every path; the tests use a folder
SETUP=$BOX/userdata/system/forest-setup
MB=30                                       # for the archive and what is in it

stop() { printf '%s\n' "$@" >&2; exit 1; }

check() {       # a line for each thing that is missing
    local bad=() free
    [ -r "$BOX/usr/share/batocera/batocera.version" ] || stop "This is not a Batocera box. Nothing was changed."
    [ "$(id -u)" = 0 ] || [ -n "$BOX" ] || bad+=("- not signed in as root")
    [ "$(uname -m)" = x86_64 ] || bad+=("- this box is $(uname -m): Forest needs a PC (x86_64)")
    for tool in python3 curl tar sha256sum; do
        command -v "$tool" > /dev/null || bad+=("- there is no $tool")
    done
    if ! { mkdir -p "$SETUP" && : > "$SETUP/.try"; } 2> /dev/null; then
        bad+=("- /userdata cannot be written to: is the drive full, or read-only?")
    else
        rm -f "$SETUP/.try"
        free=$(df -k --output=avail "$SETUP" 2> /dev/null | tail -n 1 | tr -d ' ')
        case $free in ''|*[!0-9]*) ;; *) [ "$free" -ge $((MB * 1024)) ] || bad+=("- $((free / 1024)) MB free on /userdata: the download needs $MB") ;; esac
    fi
    [ ${#bad[@]} = 0 ] || stop "${bad[@]}" "Nothing was changed."
}

fetch() {       # <address> <file>
    local code=0
    curl -fsSL --connect-timeout 15 --retry 2 --speed-limit 500 --speed-time 30 -o "$2" "$1" || code=$?
    case $code in
    0) return ;;
    5|6|7|28|35) stop "No answer from ${1%%/releases/*}. Is the box on the internet? Nothing was changed." ;;
    22) stop "There is no $1. Nothing was changed." ;;
    23) stop "The download could not be written: is /userdata full? Nothing was changed." ;;
    60) stop "The certificate of the server is not accepted. Is the box's date right ($(date +%F))? Nothing was changed." ;;
    *) stop "The download broke off (curl says $code). Nothing was changed." ;;
    esac
}

clean() {       # whatever happens: nothing half stays, and no empty folder
    rm -rf "$NEW.tar" "$NEW.part"
    [ "$(cat "$SETUP/current" 2> /dev/null)" = "${NEW##*/}" ] || rm -rf "$NEW"
    rmdir "$SETUP" 2> /dev/null
}

main() {
    case " $* " in *" --help "*|*" -h "*) printf '%s\n' "Installs Forest on a Batocera box: --features a,b  --all  --dry-run  --yes  --force" "Address: $SCRIPT"; exit ;; esac
    [ -n "$SHA256" ] || stop "There is no release yet."
    umask 022
    NEW=$SETUP/$VERSION-${SHA256:0:8}-$$
    trap clean EXIT
    trap 'exit 1' INT TERM HUP
    check
    echo "Fetching Forest $VERSION"
    fetch "$ARCHIVE" "$NEW.tar"
    [ "$(sha256sum < "$NEW.tar" | cut -d' ' -f1)" = "$SHA256" ] || stop "The archive is not the one it has to be (its checksum differs). Try again later. Nothing was changed."
    mkdir "$NEW.part" && tar -xf "$NEW.tar" -C "$NEW.part" --no-same-owner --no-same-permissions || stop "The archive could not be unpacked: is /userdata full? Nothing was changed."
    rm -rf "$NEW" "$NEW.tar"; mv "$NEW.part" "$NEW"
    # behind "curl |" the questions cannot come from standard input: that is this file
    local code=0 from=/dev/null
    { : < /dev/tty; } 2> /dev/null && from=/dev/tty
    python3 -I -B "$NEW/setup/manage.py" setup --from "$SCRIPT" --server "${FOREST_FROM:-}" "$@" < $from || code=$?
    exit $code
}

main "$@"
