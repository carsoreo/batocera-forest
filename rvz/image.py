"""A .wbfs or .ciso as a plain disc image. DolphinTool hangs when it converts a .wbfs, and makes a 68 GB disc of a .ciso.
Blocks the file does not hold become zeros. Whatever is not exactly as expected raises ValueError."""

import os
import struct

ONE, TWO, CUBE = 4699979776, 8511160320, 1459978240  # Wii disc with one layer, with two; GameCube disc


def kind(path):
    """b"WBFS", b"CISO", or something else that DolphinTool reads itself. By content, not by name"""
    with open(path, "rb") as f:
        return f.read(4)


def wbfs(f):
    """(block size, where each block is in the file or None, size of the disc)"""
    f.seek(0)
    head = f.read(512)
    sector, block = 1 << head[8], 1 << head[9]
    if sector < 512 or block < 1 << 15:
        raise ValueError("odd block sizes in the .wbfs")
    if not head[12] or any(head[13:]):
        raise ValueError("not exactly one disc in the .wbfs")
    count = -(-TWO // block)
    f.seek(sector + 256)
    table = f.read(2 * count)
    if len(table) != 2 * count:
        raise ValueError("the .wbfs is too short")
    table = struct.unpack(">%dH" % count, table)
    return block, [n * block if n else None for n in table], TWO if any(table[-(-ONE // block) :]) else ONE


def ciso(f):
    f.seek(4)
    block = struct.unpack("<I", f.read(4))[0]
    used = f.read(0x8000 - 8)
    if block < 1 << 15 or len(used) != 0x8000 - 8 or set(used) - {0, 1} or not used[0]:
        raise ValueError("not a .ciso as expected")
    f.seek(0x8000 + 0x18)
    wii, cube = struct.unpack(">II", f.read(8))
    where, at = [], 0x8000
    for u in used:
        where.append(at if u else None)
        at += block * u
    end = used.rindex(1) * block  # where the last block starts
    disc = CUBE if cube == 0xC2339F3D else 0 if wii != 0x5D1C9EA3 else ONE if end < ONE else TWO
    if end >= disc:
        raise ValueError("not a GameCube or Wii disc in the .ciso")
    return block, where, disc


def unpack(src, dst, rest=lambda: None):
    """write the plain image; rest is called often, and may wait. Gives the size"""
    if os.path.exists(os.path.splitext(src)[0] + ".wbf1"):
        raise ValueError("the .wbfs has a second part, .wbf1")
    with open(src, "rb") as f, open(dst, "wb") as out:
        block, where, disc = {b"WBFS": wbfs, b"CISO": ciso}[f.read(4)](f)
        for i, at in enumerate(where):
            if at is None:
                continue
            want = max(0, min(block, disc - i * block))
            f.seek(at)
            data = f.read(block)
            if len(data) < want:
                raise ValueError("the file ends in the middle of the disc")
            if data[want:].strip(b"\0"):
                raise ValueError("there is data after the end of the disc")
            out.seek(i * block)
            out.write(data[:want])
            rest()
        out.truncate(disc)
    return disc
