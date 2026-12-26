#!/usr/bin/env python3
import sys, re, os, json, hashlib

a = sys.argv
c = a[1]
g = lambda k: a[a.index(k) + 1] if k in a else None


def rd(p):
    raw = open(p, "rb").read()
    assert raw[:4] == b"FCHD"
    h, b = raw[4:].split(b"\n", 1)
    h = json.loads(h)
    return h, b


if c == "createcd":
    d = os.path.dirname(g("-i"))
    base = 0
    prev = 0
    tr = []
    data = b""
    for l in open(g("-i"), encoding="utf-8"):
        if m := re.match(r'\s*FILE "(.+)" BINARY', l):
            base = len(data) // 2352
            data += open(os.path.join(d, m[1]), "rb").read()
        elif m := re.match(r"\s*TRACK \d+ (\S+)", l):
            k = m[1]
        elif m := re.match(r"\s*INDEX 01 (\d+):(\d+):(\d+)", l):
            tr.append((k, base + (int(m[1]) * 60 + int(m[2])) * 75 + int(m[3])))
elif c == "createdvd":
    data = open(g("-i"), "rb").read()
    tr = []
if c.startswith("create"):
    if os.path.exists(g("-o")):
        sys.exit(1)
    open(g("-o"), "wb").write(
        b"FCHD" + json.dumps({"sha": hashlib.sha1(data).hexdigest(), "tr": tr}).encode() + b"\n" + data
    )
else:
    h, b = rd(g("-i"))
    if hashlib.sha1(b).hexdigest() != h["sha"]:
        print("bad")
        sys.exit(1)
    if c == "info":
        print("Data SHA1:    " + h["sha"])
    if c == "extractcd":
        open(g("-ob"), "wb").write(b)
        with open(g("-o"), "w") as f:
            f.write('FILE "back.bin" BINARY\n')
            for i, (k, s) in enumerate(h["tr"], 1):
                f.write("  TRACK %02d %s\n    INDEX 01 %02d:%02d:%02d\n" % (i, k, s // 4500, s // 75 % 60, s % 75))
