"""How things were before a change, so that a change that fails, or a box that is switched off in the middle, ends where it began.
Everything the change may touch is copied first and written to the disk; only then does it begin. The copy is moved back, not copied:
a full disk is one of the things that go wrong."""

import json
import os
import shutil


def files_in(path):
    """the files under a folder, or the one file. No folder is followed through a link"""
    if os.path.islink(path) or os.path.isfile(path):
        return [path]
    return sorted(os.path.join(folder, name) for folder, _, names in os.walk(path) for name in names)


def tidy(folder, stop):
    """away with folders that are empty now, up to but not including `stop`"""
    while folder.startswith(stop + "/"):
        try:
            os.rmdir(folder)
        except FileNotFoundError:
            pass
        except OSError:
            return
        folder = os.path.dirname(folder)


def copy(source, path):
    """with its time and mode, as far as the drive knows such things: FAT does not"""
    shutil.copyfile(source, path)
    try:
        shutil.copystat(source, path)
    except OSError:
        pass


def sync():
    os.sync() if hasattr(os, "sync") else None


def move(source, path):
    """also to another drive: then copied beside the place and moved over it"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path)
    try:
        os.replace(source, path)
    except OSError:
        copy(source, path + ".new")
        os.replace(path + ".new", path)
        os.remove(source)


class Before:
    def __init__(self, folder, root=""):
        self.folder, self.root = folder, root  # root goes before every path; the tests use a folder

    def there(self):
        return os.path.isfile(self.folder + "/what.json")

    def said(self):
        with open(self.folder + "/what.json", encoding="utf-8", errors="surrogateescape") as f:
            return json.load(f)

    def take(self, paths, trees, **words):
        """paths: files that may change, appear or go. trees: folders that are put back whole. words: what else to
        remember"""
        new = self.folder + ".new"
        shutil.rmtree(new, ignore_errors=True)
        os.makedirs(new)
        trees = list(trees)
        every = dict.fromkeys([*paths, *(f[len(self.root) :] for t in trees for f in files_in(self.root + t))])
        rows = []
        for n, path in enumerate(every):
            # a link by where it leads: FAT holds none
            now = self.root + path
            rows.append([path, os.readlink(now) if os.path.islink(now) else os.path.isfile(now)])
            if rows[-1][1] is True:
                copy(self.root + path, "%s/%d" % (new, n))
        with open(new + "/what.json", "w", encoding="utf-8", errors="surrogateescape") as f:
            json.dump({**words, "files": rows, "trees": trees}, f)
        sync()
        self.drop()
        os.replace(new, self.folder)
        sync()

    def kept(self, n):
        """what was in the nth file, None when it was not there or was a link"""
        try:
            with open("%s/%d" % (self.folder, n), "rb") as f:
                return f.read()
        except OSError:
            return None

    def back(self, leave=(), others=()):
        """as it was, but for the files in `leave`, and in the trees the folders in `others`. Cut off in the middle, it
        goes on where it was when it is called again"""
        said = self.said()
        known = {path for path, _ in said["files"]}
        mine = lambda p: not p.startswith(tuple(x + "/" for x in others))
        for tree in said["trees"]:
            for f in files_in(self.root + tree):
                if f[len(self.root) :] not in known and mine(f[len(self.root) :]):
                    os.remove(f)
                    tidy(os.path.dirname(f), self.root + "/userdata/system")
        for n, (path, was) in enumerate(said["files"]):
            kept, now = "%s/%d" % (self.folder, n), self.root + path
            if path in leave:
                continue
            if was is True:
                os.path.lexists(kept) and move(kept, now)
            elif was:
                if not os.path.islink(now) or os.readlink(now) != was:
                    os.path.lexists(now) and os.remove(now)
                    os.makedirs(os.path.dirname(now), exist_ok=True)
                    os.symlink(was, now)
            elif os.path.lexists(now):
                os.remove(now)
                tidy(os.path.dirname(now), self.root + "/userdata")
            if os.path.lexists(now + ".new"):
                os.remove(now + ".new")
        sync()
        self.drop()
        return said

    def note(self, **words):
        """what is known only when the change is done"""
        with open(self.folder + "/what.new", "w", encoding="utf-8", errors="surrogateescape") as f:
            json.dump({**self.said(), **words}, f)
        os.replace(self.folder + "/what.new", self.folder + "/what.json")

    def drop(self):
        """forget it: the file that makes it count goes first"""
        if self.there():
            os.remove(self.folder + "/what.json")
        shutil.rmtree(self.folder, ignore_errors=True)

    def keep_as(self, folder):
        """the change is done; what was before it stays for "forest back" """
        old = Before(folder, self.root)
        old.drop()
        sync()
        os.replace(self.folder, folder)
        sync()
