# Installation

- [On the box](#on-the-box)
- [The command `forest`](#the-command-forest)
- [What you can count on](#what-you-can-count-on)
- [From a PC](#from-a-pc)
- [All features](#all-features)

## On the box

Open a terminal: press F1 on a keyboard, then Applications > xterm. Or sign in from another computer with
`ssh -l root batocera.local`. Batocera's password is `linux`, unless you have changed it. What that means for the box, and for Forest, is in [SECURITY.md](../SECURITY.md).

```sh
curl -fsSL https://raw.githubusercontent.com/carsoreo/batocera-forest/main/setup.sh | bash
```

It checks whether the box is one it knows, then shows a list. Pick what you want with the keyboard or, on the box itself, with a controller. Nothing has to be restarted.

You need a PC (x86_64) with Batocera 42, 43 or 44, the image that uses X11, and 60 MB on `/userdata`. If something is missing it says so and
changes nothing.

Without questions: `... | bash -s -- --features quick-panel,controls-card`, or `--all`. `--dry-run` only says what would happen.

Some features need something more:

| Feature | Needs |
|---|---|
| `menu-theme` | The theme RetroFix (es-theme-retrofix), from the menu: Updates & Downloads > Themes. It has to be chosen too: User Interface Settings > Theme Set |
| `steam-games` | Steam, from Batocera's Flatpak store |
| `achievement-sync` | A RetroAchievements key of your own |
| `rvz` | Dolphin's converter |
| `online` | Slippi, Project+ or 20XX, which you put on the box yourself |
| `game-saver` | Videos or pictures, and descriptions, from the menu's scraper |
| `pads` | A line for each Wii game, from `wii_games.py`: see [pad profiles](pads.md) |

The list has ticks at what works on every box: `quick-panel`, `sleep-timer`, `controls-card`, `controller-check`, `game-start`, `game-close`, `achievement-card`,
`song-card` and `game-saver`.

`collections`, `menu-theme`, `song-card`, `game-saver` and `year-in-games` close the games menu for some seconds. When you type in the box's own terminal, that happens
once you have closed the terminal and the file manager. They change a setting of the menu, which comes back with `forest remove`.

In the menu's own settings, such as Theme Configuration, leave with B: START drops the choice.

## The command `forest`

| | |
|---|---|
| `forest` | What is installed, and what is on |
| `forest update` | The newest version. The line above does the same. Your features, switches and color stay |
| `forest add`, `forest remove quick-panel` | More, or less. `forest remove` alone takes everything off and names what is yours and stays |
| `forest off song-card`, `forest on song-card` | Off, but still installed |
| `forest color blue`, `forest set` | [Your color](features.md#your-colour) and [your settings](features.md#settings) |
| `forest back` | Undoes the last install, update or removal, once. Not after everything was removed |

From a PC in one line it needs its whole path: `ssh root@batocera /userdata/system/bin/forest`. Nobody can answer a question there, so to take everything off: `ssh root@batocera /userdata/system/bin/forest remove --yes`.

## What you can count on

- **Your files are safe.** What a file replaces is kept, and comes back with `forest remove`. A file of ours that you have changed stays as
  you made it. When the new version has another one, yours is copied to `/userdata/system/forest-yours`. What you write into `custom.sh` or
  `.bashrc` is never undone.
- **Three things are not put back:** Steam's settings changed with `config.py`, the lines for Wii controllers in `batocera.conf`, and the time played of
  Steam entries.
- **All or nothing.** If the download breaks off, the drive is full or the box is switched off in the middle, the state from before is put
  back, at the latest when you run the line again.
- **After an update of Batocera** nothing has to be done again. `forest` says whether the new version is one it knows.

## From a PC

This way is for work on the add-ons. You need Python 3 and `ssh` on the PC, and a key that signs in on the
box as `root`. The box is `root@batocera.local`; `--host` takes another address or a name from `~/.ssh/config`, and a file `.host` beside
`install.py` with that name in it does so for good.

```sh
git clone https://github.com/carsoreo/batocera-forest.git
cd batocera-forest
python install.py --check        # compare the box with this folder; changes nothing
python install.py                # the features that are on the box, or on a new one the recommended ones; or name them
```

| | |
|---|---|
| `install.py --off song-card` | Off, but still installed; `--on` switches it on again |
| `install.py --accent blue` | [Your color](features.md#your-colour); `--accent list` names the presets |
| `install.py --set clock 24` | [Your settings](features.md#settings); `--set` alone lists them |
| `install.py --undo song-card` | Puts back what was there before the first install |
| `/userdata/system/<feature>.off` | The same switch, on the box |

- Only files that differ are copied. The shared module `forest/` always goes along.
- Nothing is restarted: `install.py` says what is left to do, where `forest` does it. `--undo` ends the feature's program if one runs.
- What runs all the time is a service, which Batocera's menu can switch too: `quick_panel` and `song_card`. Up to 0.5 they were lines in
  `custom.sh`; an update takes those out.
- What a file replaces is kept in `/userdata/system/forest-backup/<feature>`.
- These have an off switch: `controls-card`, `controller-check`, `game-start`, `game-close`, `unlocked`, `achievement-card`, `achievement-sync`, `song-card`,
  `game-saver`, `quick-panel`, `sleep-timer`, `steam-games` and `year-in-games`.

## All features

| Feature | What it does |
|---|---|
| [`quick-panel`](features.md#quick-panel) | Pause, save, load, volume, quit; also in the games menu and over Kodi |
| [`controls-card`](features.md#controls-picture) | The controller with this console's buttons, while a game loads |
| [`controller-check`](features.md#who-plays) | Asks for a controller, shows players 1 to 4, and warns when the guitar is player 1 in another game |
| [`game-start`](features.md#the-way-in) | The game's logo and a scene of it while it loads |
| [`game-close`](features.md#the-way-out) | The way out of a game |
| [`unlocked`](features.md#party-games-unlocked) | Party games with their extras open and a save of their own |
| [`steam-games`](features.md#steam-games) | Steam games as entries of their own, with a loading screen over Steam |
| [`collections`](features.md#lists) | The lists Party Games, Guitar, Surprise Me and Continue Playing, each by itself |
| [`online`](features.md#online-games) | Entries and a list for Slippi and Project+, if you have them on the box |
| [`sleep-timer`](features.md#sleep-timer) | Quits the game after 15, 30 or 60 minutes |
| [`achievement-card`](features.md#achievements) | How many achievements a game has, and what is new |
| [`achievement-sync`](features.md#achievements-of-more-consoles) | Achievements of more consoles, for the screensaver |
| [`song-card`](features.md#now-playing) | The song that plays in the games menu |
| [`game-saver`](features.md#screensaver) | The games menu's screensaver |
| [`year-in-games`](features.md#your-year-in-games) | A show of what you played this year, and the play log for it |
| [`menu-theme`](features.md#menu-colours) | Colors, readable names and button hints of the menu, and no blinking |
| [`pads`](pads.md) and [`guitar-pads`](pads.md#guitar) | Wii Remote with Nunchuk on a controller; a guitar for Guitar Hero |
| [`chd`](features.md#smaller-discs-ps1-and-psp) and [`rvz`](features.md#smaller-discs-gamecube-and-wii) | Smaller discs |
