#!/usr/bin/env python3
"""Stands in for DolphinTool under Wine: fakedolphintool.py <the .exe> verify|convert ... An .rvz is RVZ\\1 and the packed image,
a .gcz is FGCZ and the packed image. A file beside the .exe asks for trouble: hang, lie (another disc comes out), mixup (the same, but only with small blocks), problem"""

import hashlib, os, subprocess, sys, time, zlib

exe, what = sys.argv[1:3]
g = lambda k: sys.argv[sys.argv.index(k) + 1]
trouble = lambda k: os.path.exists(os.path.join(os.path.dirname(exe), k))
assert "DISPLAY" not in os.environ and "/" not in g("-i") and os.path.isdir(os.environ["WINEPREFIX"])
raw = open(g("-i"), "rb").read()
magic = raw[:4]
if trouble("hang") or what == "convert" and magic == b"WBFS":
    # Wine's helpers are in a session of their own
    subprocess.Popen(["sleep", "300"], start_new_session=True)
    time.sleep(300)
try:
    disc = zlib.decompress(raw[4:]) if magic in (b"RVZ\1", b"FGCZ") else raw
except zlib.error:
    print("Error: damaged")
    sys.exit(1)
if not disc:
    print("Error: Unable to open input file")
    sys.exit(1)
if what == "convert":
    if trouble("lie") or trouble("mixup") and g("-b") == "131072":
        disc += b"?"
    open(g("-o"), "wb").write(b"RVZ\1" + zlib.compress(disc))
else:
    bad = (
        ["The update partition is missing."]
        + ["The format does not store the size."] * (magic in (b"WBFS", b"CISO"))
        + ["Errors were found."] * (magic == b"RVZ\1" and trouble("problem"))
    )
    out = "CRC32: 0\nMD5 not computed\nSHA1: %s\nProblems Found: Yes\n" % hashlib.sha1(disc).hexdigest() + "".join(
        "\nSeverity: Low\nSummary: %s\n\n" % b for b in bad
    )
    sys.stdout.write(out.replace("\n", "\r\n"))
