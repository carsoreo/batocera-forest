#!/usr/bin/env python3
"""The one archive that setup.sh fetches, from what is committed here:

  release.py --pin             write the version and the archive's checksum into setup.sh; then commit that, and tag it
  release.py --out <folder>    make the archive, its .sha256 and the setup.sh that belongs to it
  release.py --check v0.6.0    is setup.sh the one for this archive and this tag? (the workflow asks this)
  --as 0.6.0-trial             another version than the file VERSION says, for a trial

The archive is the same, byte for byte, on every computer: no dates, no owners, no compression. setup.sh is not in it, so its checksum
can stand in setup.sh before there is a release."""

import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# how names begin that the box has no use for
WITHOUT = ("setup.sh", "README.md", "CONTRIBUTING.md", ".git", "docs/", "tests/", "tools/")


def archive(version="", top=TOP):
    """(its version, its bytes)"""
    said = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "archive", "--format=tar", "HEAD"],
        cwd=top,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    out, files = io.BytesIO(), {}
    with tarfile.open(fileobj=io.BytesIO(said)) as tar:
        for m in tar:
            if m.isfile() and not m.name.startswith(WITHOUT):
                files[m.name] = tar.extractfile(m).read(), m.mode & 0o100
    if version:
        files["VERSION"] = (version + "\n").encode(), 0
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name in sorted(files):
            data, runs = files[name]
            m = tarfile.TarInfo(name)
            m.size, m.mode = len(data), 0o755 if runs else 0o644
            tar.addfile(m, io.BytesIO(data))
    return files["VERSION"][0].decode().strip(), out.getvalue()


def pinned(text, version, sha):
    for name, value in (("VERSION", version), ("SHA256", sha)):
        text, n = re.subn(r"(?m)^%s=\S*" % name, lambda m: ("%s=%s" % (name, value)).ljust(len(m.group())), text)
        if n != 1:
            sys.exit("setup.sh has no line %s=" % name)
    return text


def script():
    with open(TOP + "/setup.sh", encoding="utf-8", newline="") as f:
        return f.read()


def put(path, data):
    with open(path, "wb") as f:
        f.write(data)


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--as", dest="name", default="")
    p.add_argument("--pin", action="store_true")
    p.add_argument("--out")
    p.add_argument("--check", metavar="tag")
    a = p.parse_args(argv)
    if not (a.pin or a.out or a.check):
        p.error("what? --pin, --out or --check")
    version, data = archive(a.name)
    sha = hashlib.sha256(data).hexdigest()
    text = pinned(script(), version, sha)
    print(version, sha, "%d KB" % (len(data) >> 10))
    if a.check and a.check != "v" + version:
        sys.exit("the tag is %s, the version %s" % (a.check, version))
    if a.check and text != script():
        sys.exit("setup.sh is for another archive: tools/release.py --pin, commit, and tag that")
    if a.pin:
        put(TOP + "/setup.sh", text.encode())
    if a.out:
        name = "batocera-forest-%s.tar" % version
        os.makedirs(a.out, exist_ok=True)
        for file, content in (
            (name, data),
            (name + ".sha256", ("%s  %s\n" % (sha, name)).encode()),
            ("setup.sh", text.encode()),
        ):
            put(os.path.join(a.out, file), content)


if __name__ == "__main__":
    main(sys.argv[1:])
