"""The guard of a game that stands still: watch.py <panel> <process,process> <stream,stream>
The panel writes a dot every second and an x when all is well. When neither comes for LATE seconds, or the panel ends, the
game goes on, with its sound; the panel's next start takes what is remembered off the disk. A panel that hangs is ended, so its window goes too. Loads almost nothing: it starts in the
moment before the game is held."""

import os
import select
import signal
import sys

LATE = 5


def main(panel, pids, streams):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    os.write(1, b"ready\n")
    while True:
        said = select.select([0], [], [], LATE)[0]
        data = os.read(0, 64) if said else b""
        if b"x" in data:
            return
        if data:
            continue
        if not said:
            try:
                os.kill(panel, signal.SIGKILL)
            except OSError:
                pass
        for pid in pids:
            try:
                os.kill(pid, signal.SIGCONT)
            except OSError:
                pass
        for i in streams:
            os.spawnlp(os.P_WAIT, "pactl", "pactl", "set-sink-input-mute", i, "0")
        return


if __name__ == "__main__":
    main(int(sys.argv[1]), [int(p) for p in sys.argv[2].split(",") if p], [s for s in sys.argv[3].split(",") if s])
