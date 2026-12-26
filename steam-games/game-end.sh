#!/bin/sh
# EmulationStation runs this when a game has ended: a game that was installed or uninstalled in Steam meanwhile comes into the menu or goes.
APPS=/userdata/saves/flatpak/data/.var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps
DONE=/userdata/system/steam-games/entries.json.time        # when it last looked, unless something is still missing
[ -d "$APPS" ] && [ ! -e /userdata/system/steam-games.off ] || exit 0
changed() {
    [ ! -e "$DONE" ] || [ "$APPS" -nt "$DONE" ] && return 0
    # the other disks that Steam keeps games on
    sed -n 's/^[[:space:]]*"path"[[:space:]]*"\(.*\)"[[:space:]]*$/\1/p' "$APPS/libraryfolders.vdf" 2>/dev/null | { while IFS= read -r disk; do [ "$disk/steamapps" -nt "$DONE" ] && exit 0; done; exit 1; }
}
changed || exit 0
setsid nice -n 10 python3 /userdata/system/steam-games/entries.py </dev/null >/dev/null 2>&1 &
exit 0
