"""The whole way once more on a system of its own (as root): every path is the real one, /userdata is a drive that can be full, FAT or read-only,
and a menu runs that has to close for the lists. Nothing of the computer it runs on is changed."""

import os, shutil, struct, subprocess, sys, tempfile, unittest

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOP, os.path.dirname(os.path.abspath(__file__))]
import install as i

READY = (
    os.name == "posix"
    and os.geteuid() == 0
    and all(shutil.which(x) for x in ("curl", "git", "unshare", "chroot", "mkfs.ext4"))
)
if READY:
    import standin

    READY = not subprocess.run(
        [
            "unshare",
            "-m",
            "sh",
            "-c",
            "mkdir -p $0/u $0/w $0/m && mount -t overlay overlay -o lowerdir=/,upperdir=$0/u,workdir=$0/w $0/m; e=$?; umount $0/m; rm -rf $0; exit $e",
            tempfile.mkdtemp(),
        ],
        stderr=subprocess.DEVNULL,
    ).returncode

SYS, SETUP = i.SYS, i.SYS + "/forest-setup"
MENU = """#!/bin/sh
# stands for Batocera's: the menu is a process of that name
case $1 in
start|resume) rm -f /tmp/suspend.please; echo "$1" >> /var/run/menu.log; setsid bash -c 'exec -a emulationstation sleep 60' < /dev/null > /dev/null 2>&1 & echo $! > /var/run/menu.pid; sleep .2 ;;
suspend|stop) touch /tmp/suspend.please; echo "$1" >> /var/run/menu.log; kill -9 "$(cat /var/run/menu.pid)" ;;
esac
"""


def fat(path, size):
    """an empty FAT16 drive with clusters of 4 KB"""
    sectors = size // 512
    table = (sectors // 8 * 2 + 511) // 512
    boot = (
        b"\xeb\x3c\x90MSDOS5.0"
        + struct.pack("<HBHBHHBHHHII", 512, 8, 1, 2, 512, 0, 0xF8, table, 63, 255, 0, sectors)
        + b"\x80\0\x29"
        + b"1234"
        + b"BOX        FAT16   "
    )
    with open(path, "wb") as f:
        f.truncate(size)
        f.write(boot.ljust(510, b"\0") + b"\x55\xaa")
        for n in (0, 1):
            f.seek((1 + n * table) * 512)
            f.write(b"\xf8\xff\xff\xff")


class System(standin.Folder if READY else object):
    def __init__(self, folder, kind="ext4", size=300 << 20):
        super().__init__(folder)
        self.drive, self.how = folder + "/drive", "loop"
        self.up = folder + "/up"
        if kind == "fat":
            fat(self.drive, size)
        else:
            with open(self.drive, "wb") as f:
                f.truncate(size)
            subprocess.run(["mkfs.ext4", "-q", "-m", "0", "-F", self.drive], check=True)
        packages = self.up + "/usr/lib/python3/dist-packages/"
        for name, text in standin.STUBS.items():
            standin.put(packages + name, text)
        for name, text in standin.TOOLS.items():
            standin.put(self.up + "/usr/bin/" + name, "#!/bin/sh\nON=/etc/services-on\n" + text + "\n", 0o755)
        shutil.copytree(self.root + "/usr/share/batocera", self.up + "/usr/share/batocera")
        standin.put(self.up + "/etc/services-on", "")
        standin.put(self.up + "/etc/init.d/S31emulationstation", MENU, 0o755)
        os.makedirs(self.up + "/userdata")
        os.makedirs(self.up + "/var")
        os.symlink("/run", self.up + "/var/run") if not os.path.islink("/var/run") else None
        self.env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "HOME")}
        self.env.update(HOME="/", BREAK="none", SSH_CONNECTION="x", FOREST_MENU_STARTS="0")
        self.inside("mkdir -p /userdata/system")
        self.env["HOME"] = SYS

    def run(self, command, env):
        import shlex

        command = [c.replace(self.root, "") for c in command]
        return super().run(
            [
                "unshare",
                "-m",
                "-p",
                "--fork",
                "sh",
                "-c",
                """set -e; cd "$0"; mkdir -p up work m; mount -t overlay overlay -o lowerdir=/,upperdir=up,workdir=work m; mount -t proc proc m/proc; mount --rbind /dev m/dev
mount -t tmpfs tmpfs m/tmp; mount -t tmpfs tmpfs m/run; mount -o %s drive m/userdata; c=0; chroot m sh -c %s || c=$?; exit $c"""
                % (self.how, shlex.quote("cd /; " + " ".join(map(shlex.quote, command)))),
                self.folder,
            ],
            env,
        )

    def inside(self, script):
        return self.run(["sh", "-c", script], self.env)


@unittest.skipUnless(READY, "needs root, and a kernel that mounts one folder over another")
class Box(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.top)
        cls.server = s = standin.Server(cls.top)
        cls.addClassCleanup(s.close)
        s.make("0.6.0")

    def box(self, *args):
        b = System(tempfile.mkdtemp(dir=self.top), *args)
        self.addCleanup(b.close)
        return b

    def ok(self, b):
        self.assertEqual(b.code, 0, b.out)

    LIST = "cd /userdata; find . -type f -not -path '*/lost+found*' | sort | xargs -d '\\n' sha256sum"

    def test_the_real_paths(self):
        """with a menu that runs, in one session: installed, used by name in a new shell, and gone again"""
        b = self.box()
        start = b.inside(self.LIST)
        line = "HOME=/ FOREST_FROM=%s bash -c 'curl -fsSL %s/setup.sh | bash -s -- --all'" % (
            self.server.at,
            self.server.at,
        )
        b.inside(
            "/etc/init.d/S31emulationstation start; %s; forest | sed 's/^/link: /'; bash -ic 'forest off song-card'; bash -lc 'forest | grep song-card'; cat /etc/services-on; cat /var/run/menu.log; pgrep -fc '^[^ ]*bash /userdata/system/services/[a-z_]* start$'; "
            "forest remove --yes || exit 9; pgrep -fc '^[^ ]*bash /userdata/system/services'; ls -A /userdata /userdata/system; kill $(cat /var/run/menu.pid)"
            % line
        )
        # all of it, and then the setting that song-card needed, when that is switched off
        self.assertRegex(b.out, r"link:   collections +on")
        self.assertRegex(b.out, r"\n  song-card +off")
        self.assertIn("song_card\nquick_panel\n", b.out)
        self.assertIn("start\n" + "suspend\nresume\n" * 2 + "2\n", b.out)
        self.assertIn("Removed: all of Forest", b.out)
        self.assertEqual(b.out.split("Removed")[1].count("forest"), 0, b.out)
        self.assertIn("\n0\n", b.out.split("Removed")[1])
        left = b.inside(self.LIST)
        keep = [x for x in left.split("\n") if x not in start]
        self.assertEqual([x.split("  ./")[1] for x in keep if x and "configs/" not in x and "ports/" not in x], [])

    THEME = "/userdata/themes/es-theme-retrofix"
    PUT = (
        "mkdir -p %s/snes %s/_inc/assets /userdata/system/configs/emulationstation; cd %s; printf 2F2F2F > theme.xml; printf red > snes/theme.xml; "
        """echo '<?xml version="1.0"?>\n<config>\n\t<string name="GameTransitionStyle" value="instant" />\n</config>' > /userdata/system/configs/emulationstation/es_settings.cfg; """
        "/etc/init.d/S31emulationstation start; "
    ) % (THEME, THEME, THEME)

    def with_menu(self, was, now, features):
        """a box with a theme and a menu that behaves otherwise; the line that installs these"""
        b = self.box()
        assert was in MENU
        standin.put(b.up + "/etc/init.d/S31emulationstation", MENU.replace(was, now), 0o755)
        return b, "HOME=/ FOREST_FROM=%s bash -c 'curl -fsSL %s/setup.sh | bash -s -- --features %s' || exit 8; " % (
            self.server.at,
            self.server.at,
            features,
        )

    def test_the_theme_that_the_menu_starts_with(self):
        """it reads the theme when it starts: ours has to be there by then, and gone by then when it is removed. Also when
        nothing else has to close the menu"""
        sees = "start|resume) cat %s/snes/theme.xml >> /run/menu.saw; echo >> /run/menu.saw; " % self.THEME
        for features, words in (("menu-theme,collections", ""), ("menu-theme,pads", "menu-theme"), ("menu-theme", "")):
            with self.subTest(features):
                b, line = self.with_menu("start|resume) ", sees, features)
                b.inside(
                    self.PUT + line + ": > /run/menu.saw; "
                    "forest remove %s --yes || exit 9; echo then $(cat /run/menu.saw); cat snes/theme.xml; kill $(cat /run/menu.pid)"
                    % words
                )
                self.assertRegex(b.out, r"\nthen red\nred")

    def test_a_menu_that_does_not_close(self):
        """all of it stays, and what the owner has edited in the theme stays where it is"""
        b, line = self.with_menu(
            '; kill -9 "$(cat /var/run/menu.pid)" ;;',
            '; [ -e /run/stays ] || kill -9 "$(cat /var/run/menu.pid)" ;;',
            "menu-theme,collections",
        )
        b.inside(
            self.PUT
            + line
            + "printf mine > snes/theme.xml; touch /run/stays; forest remove --yes; echo ended $?; cat snes/theme.xml; echo; "
            "ls /userdata/system/forest-yours/themes; forest; kill $(cat /run/menu.pid)"
        )
        self.assertIn("did not close", b.out)
        self.assertRegex(b.out, r"\nended 1\nmine\n")
        self.assertIn("No such file", b.out, "nothing has been put aside")
        self.assertRegex(b.out, r"menu-theme +on")

    def test_after_a_restart(self):
        """/usr is as Batocera made it: the command is found through the shell's files"""
        b = self.box()
        b.line(self.server, "--features", "pads")
        self.ok(b)
        os.remove(b.up + "/usr/bin/forest")
        self.assertRegex(b.inside("bash -ic forest"), r"pads +on")
        self.assertRegex(b.inside("bash -lc forest"), r"pads +on")

    def test_ctrl_c_while_the_menu_is_closed(self):
        """the program that has closed it opens it again"""
        b = self.box()
        slow = MENU.replace("suspend|stop) ", "suspend|stop) sleep 2; ")
        standin.put(b.up + "/etc/init.d/S31emulationstation", slow, 0o755)
        for command in (
            "FOREST_FROM=%s bash -c 'curl -fsSL %s/setup.sh | bash -s -- --features collections'"
            % (self.server.at, self.server.at),
            "/userdata/system/bin/forest remove collections --yes",
        ):
            b.inside(
                "/etc/init.d/S31emulationstation start; cat > /tmp/go.py <<'X'\nimport os, signal, subprocess, sys, time\np = subprocess.Popen(['bash', '-c', sys.argv[1]], start_new_session=True)\nwhile not subprocess.run(['pgrep', '-f', '^[^ ]*sh [^ ]*S31emulationstation suspen[d]'], stdout=-3).returncode == 0: time.sleep(.05)\nos.killpg(p.pid, signal.SIGINT); p.wait()\nX\n"
                "timeout 60 python3 /tmp/go.py %s; sleep 1; pgrep -x sleep > /dev/null; ls /tmp/suspend.please; pgrep -fc '^emulationstation'; cat /run/menu.log"
                % __import__("shlex").quote(command)
            )
            self.assertNotIn("Traceback", b.out)
            self.assertIn("\n1\nstart\nsuspend\nresume\n", b.out)

    def test_a_full_drive(self):
        """too full from the start, and full in the middle: a drive that says it has room and has not"""
        b = self.box("ext4", 60 << 20)
        b.line(self.server, "--all")
        self.assertNotEqual(b.code, 0)
        self.assertIn("MB free on /userdata", b.out)
        self.assertIn("Nothing was changed", b.out)
        self.assertEqual(b.inside(self.LIST).count("forest"), 0)
        b = self.box()
        b.line(self.server, "--features", "pads")
        self.ok(b)
        start = b.inside(self.LIST)
        b.inside(
            "fallocate -l $(( ($(df -k --output=avail /userdata | tail -n 1) - 200) * 1024 )) /userdata/big; forest add collections quick-panel --force"
        )
        self.assertIn("Everything is as it was before", b.out)
        b.inside("rm /userdata/big")
        self.assertEqual(b.inside(self.LIST), start)
        self.assertRegex(b.inside("bash -ic forest"), r"pads +on")

    def test_a_drive_that_cannot_be_written(self):
        b = self.box()
        b.how = "loop,ro"
        b.line(self.server, "--all")
        self.assertNotEqual(b.code, 0)
        self.assertIn("cannot be written to", b.out)

    def test_fat(self):
        """no modes, no links"""
        b = self.box("fat", 128 << 20)
        start = b.inside(self.LIST)
        b.line(self.server, "--all")
        self.ok(b)
        self.assertRegex(b.inside("bash -ic forest"), r"quick-panel +on")
        self.assertEqual(b.inside("bash -lc 'forest update --dry-run' | grep -c changes"), "0\n")
        b.inside("bash -lc 'forest remove --yes'")
        self.ok(b)
        self.assertEqual(
            [
                x
                for x in b.inside(self.LIST).split("\n")
                if x not in start and "configs/" not in x and "ports/" not in x
            ],
            [],
        )


if __name__ == "__main__":
    unittest.main()
