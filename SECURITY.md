# Security

## What you install into

Batocera is made for a living room, not for an open network:

- Everything on it runs as root, and so does Forest.
- As it comes, its folder `/userdata` is shared with the whole home network without a password, and `ssh` lets in `root` with the password `linux`. So everybody
  in your network can change what is on the box: games, settings, Batocera's own scripts, and Forest.
- They can also read what is kept there: the passwords in `batocera.conf`, and your RetroAchievements key if you use `achievement-sync`.

In a network with people or devices that you do not trust, switch on Batocera's own protection and choose a password: main menu > System Settings > Security.

## What Forest does

- Nothing of it listens on the network.
- It fetches only its own archive, from this repository over https. `setup.sh` knows the archive's checksum and unpacks nothing else. An update asks the
  branch `main` which version is the newest, and does not go back to an older one by itself.
- With a RetroAchievements key of your own, `achievement-sync` asks retroachievements.org. Nothing else is sent anywhere.
- `year-in-games` writes down what was played, when and for how long, in `/userdata/system/play-log`. It stays on the box, with what
  retroachievements.org said of the year; whoever gets into the shared folder can read it.
- Copies that it keeps of `batocera.conf` and of Steam's files can hold passwords or a sign-in. They are in `/userdata/system/chd`, `/userdata/system/rvz` and
  `/userdata/system/backups/steam-*.vdf`: leave them out when you give such a folder to somebody.

## Names of games

Batocera's menu starts scripts when a game is chosen, and passes the game's name through a shell without making it safe: a name with `$(...)` in it is run as a command,
as root. Without scripts nothing happens. `controls-card`, `steam-games` and `unlocked` need them, as do many other add-ons. We cannot repair that from outside of the
menu. So take games, and above all ready-made game lists (`gamelist.xml`), only from people whom you would also let install a program.

## You have found something

Please do not write it into a public issue: use **Security > Report a vulnerability** on this repository's page. The newest version is the one that gets repaired.
