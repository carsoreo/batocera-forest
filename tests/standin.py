"""A Batocera box to install on: a folder, or (as root) a whole system of its own in which every path is the real one.
And a release server with several versions of this repository."""

import functools, http.server, os, shutil, signal, subprocess, sys, tempfile, threading, time

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOP + "/tools")
import release

SYS = "/userdata/system"
TOOLS = {
    "batocera-settings-get": '[ "$1" = system.services ] && cat "$ON"',
    "batocera-services": """[ "$1 $2" != "enable $BREAK" ] || exit 1
case $1 in enable) grep -qx "$2" "$ON" || echo "$2" >> "$ON" ;; disable) grep -vx "$2" "$ON" > "$ON.new"; mv "$ON.new" "$ON" ;; *) exit 1 ;; esac""",
}
STUBS = {
    "PyQt5/__init__.py": "",
    "PyQt5/QtCore.py": "Qt = None\n",
    "PyQt5/QtGui.py": "",
    "PyQt5/QtWidgets.py": "class QApplication:\n    instance = staticmethod(lambda: None)\n    def __init__(self, *_): pass\n",
    "evdev.py": "",
    "PIL/__init__.py": "",
    "PIL/Image.py": "",
}
THEME = "/userdata/themes/es-theme-retrofix"
# stands for forest_es.py, whose work has tests of its own: changes one file, adds one, and writes theme.xml last
THEMER = """import os, sys
D = os.environ.get("FOREST_ROOT", "") + "/userdata/themes/es-theme-retrofix"
open(D + "/snes/theme.xml", "w").write("green")
open(D + "/_inc/assets/forest-a.png", "w").write("a")
if os.path.exists(D + "/strange"): sys.exit("AssertionError: 0 times: x")
open(D + "/theme.xml", "w").write("171918")
"""


def put(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode())
    os.chmod(path, mode)


def take(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def git(top, *args):
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=t",
            "-c",
            "user.email=t",
            "-c",
            "core.autocrlf=false",
            "-c",
            "safe.directory=*",
            *args,
        ],
        cwd=top,
        check=True,
        stdout=subprocess.DEVNULL,
    )


class Server:
    """gives setup.sh and the archives. use(name): which version setup.sh is for"""

    def __init__(self, folder):
        self.folder, self.repo, self.scripts = folder + "/web", folder + "/repo", {}
        os.makedirs(self.folder)
        shutil.copytree(
            TOP, self.repo, ignore=shutil.ignore_patterns(".git", "__pycache__", "docs", "tests", ".github")
        )
        git(self.repo, "init", "-q")
        put(self.repo + "/menu-theme/forest_es.py", THEMER)
        paint = take(self.repo + "/collections/paint.py")
        drawn = paint.replace(
            '(painter.tile if file.endswith(".png") else painter.background)(path, to + ".new")',
            'open(to + ".new", "w").write(look.GREEN + file)',
        )
        assert paint != drawn
        # all but the drawing itself, which needs Qt and Pillow and has tests of its own
        put(self.repo + "/collections/paint.py", drawn)

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *_):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=self.folder))
        self.at = "http://127.0.0.1:%d" % self.http.server_port
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def make(self, version, **files):
        """a version with these files changed; None: gone. Names with __ for / and _DOT_ for a dot"""
        for name, text in files.items():
            path = "%s/%s" % (self.repo, name.replace("__", "/").replace("_DOT_", ".").replace("_DASH_", "-"))
            os.remove(path) if text is None else put(path, text)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", version, "--allow-empty")
        import hashlib

        name, data = release.archive(version, self.repo)
        put("%s/batocera-forest-%s.tar" % (self.folder, name), data)
        self.scripts[version] = release.pinned(take(TOP + "/setup.sh"), version, hashlib.sha256(data).hexdigest())
        self.use(version)

    def use(self, version):
        put(self.folder + "/setup.sh", self.scripts[version])

    def close(self):
        self.http.shutdown()
        self.http.server_close()


class Folder:
    """the box as a folder"""

    def __init__(self, folder, version="42 2025/10/12 09:32"):
        self.root, self.tools, self.stubs = folder + "/box", folder + "/tools", folder + "/stubs"
        self.on = self.tools + "/on"
        os.makedirs(self.root + "/usr/bin")
        for name, text in TOOLS.items():
            put(self.tools + "/" + name, "#!/bin/sh\n" + text + "\n", 0o755)
        put(self.on, "")
        for name, text in STUBS.items():
            put(self.stubs + "/" + name, text)
        put(self.root + "/usr/share/batocera/batocera.version", version + "\n")
        put(self.root + "/usr/share/batocera/batocera.arch", "x86_64")
        put(self.root + SYS + "/batocera.conf", "# mine\n")
        put(
            self.root + SYS + "/configs/emulationstation/es_settings.cfg",
            '<?xml version="1.0"?>\n<config>\n\t<bool name="VSync" value="true" />\n</config>\n',
        )
        # what the services start here
        self.sleeper = folder + "/sleeper.py"
        put(self.sleeper, "import time; time.sleep(120)\n")
        put(folder + "/sleeper2.py", "import time; time.sleep(120)\n")
        # where the services write their log. On the box that is /var/run, which only root may do
        os.makedirs(folder + "/log", exist_ok=True)
        self.env = {
            **os.environ,
            "TMPDIR": folder + "/log",
            "ON": self.on,
            "PATH": "%s:%s" % (self.tools, os.environ["PATH"]),
            "PYTHONPATH": self.stubs,
            "FOREST_ROOT": self.root,
            "SONG_CARD": self.sleeper,
            "QUICK_PANEL": folder + "/sleeper2.py",
            "BREAK": "none",
            "SSH_CONNECTION": "x",
        }
        self.folder = folder

    def line(self, server, *args, env=(), shell=None):
        """the line of the README"""
        env = {**self.env, "FOREST_FROM": server.at, **dict(env)}
        return self.run(["bash", "-c", shell or 'curl -fsSL "$0/setup.sh" | bash -s -- "$@"', server.at, *args], env)

    def forest(self, *args, env=()):
        return self.run([self.root + SYS + "/bin/forest", *args], {**self.env, **dict(env)})

    def run(self, command, env):
        # a session of its own: no terminal
        done = subprocess.run(
            command,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            timeout=120,
        )
        self.code, self.out = done.returncode, done.stdout.decode("utf-8", "replace")
        return self.out

    def everything(self, *without):
        found = {}
        for folder, _, names in os.walk(self.root):
            for n in names:
                p = os.path.join(folder, n)
                rel = p[len(self.root) :]
                if "/__pycache__/" in rel or rel.startswith("/var/run/") or any(rel.startswith(w) for w in without):
                    continue
                if os.path.islink(p):
                    found[rel] = os.readlink(p)
                    continue
                with open(p, "rb") as f:
                    found[rel] = f.read(), os.stat(p).st_mode & 0o777
        return found

    def read(self, path):
        return take(self.root + path)

    def put(self, path, text, mode=0o644):
        put(self.root + path, text, mode)

    def there(self, path):
        return os.path.lexists(self.root + path)

    def services(self):
        return take(self.on).split()

    def runs(self, program="sleeper.py"):
        return subprocess.run(
            ["pgrep", "-f", "^[^ ]*python3 -I %s/%s" % (self.folder, program)], stdout=subprocess.PIPE
        ).stdout.split()

    def games(self):
        self.put(
            "/userdata/roms/nes/gamelist.xml", "<gameList><game><path>./A.zip</path><name>A</name></game></gameList>"
        )
        self.put("/userdata/roms/nes/A.zip", "")

    def theme(self):
        for name, text in (
            ("theme.xml", "2F2F2F"),
            ("snes/theme.xml", "red"),
            ("nes/theme.xml", "red"),
            ("_inc/assets/marker.png", "m"),
            ("snes/_inc/big.jpg", "j"),
        ):
            self.put(THEME + "/" + name, text)

    def close(self):
        subprocess.run(["pkill", "-9", "-f", self.folder])
