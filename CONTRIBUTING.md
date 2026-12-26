# Contributing

## Layout

| Path | Contents |
|---|---|
| `forest/` | Shared module, with the fonts. On the box: `/userdata/system/forest` |
| `controls-card/`, `game-close/`, `game-saver/`, `unlocked/`, `achievement-card/`, `achievement-sync/`, `song-card/`, `quick-panel/`, `sleep-timer/`, `menu-theme/`, `pads/`, `collections/`, `steam-games/`, `year-in-games/`, `chd/`, `rvz/` | One folder per feature |
| `install.py`, `VERSION` | Installer with the table of files; version |
| `setup.sh`, `setup/` | The install without a PC: `setup.sh` checks the box and fetches the archive, `manage.py` is the command `forest`, `before.py` the way back, `choose.py` the list |
| `tools/release.py` | Makes that archive |
| `tools/families.py`, `tools/signs.py` | Make `forest/families.json` from SDL's list, and the four signs in our fonts |
| `tools/year_art.py` | Makes the tile and the logo of the entry "Your Year in Games" |
| `tests/` | Unit tests; `fakechdman.py` stands in for `chdman`, `fakedolphintool.py` for `DolphinTool` |
| `docs/` | How each feature works, where the button labels come from, pad profiles, pictures in `docs/img/` |

## Shared module

Nothing loads Qt or asks X on import, so a program with nothing to do ends at once.

| Module | Gives |
|---|---|
| `look` | `BG PANEL LINE CREAM DIM`, `font_file(kind)`, `rgb(colour, alpha)` for Pillow. The accent, whatever its hue: `GREEN` an area, `RING` a thin line or focus, `PRESSED`, `LOGO`, `SAVER`, and for light `GLOW`, `LIGHT`, `FLASH`. A program that runs for days calls `refresh()` before it draws and uses `look.GREEN`, not a copy |
| `accent` | What the owner chose, the colours that come of it, and the command. `build(colour)` and `built()`: what the menu's theme was made with |
| `motion` | `IN` `OUT` in seconds, `frame(rate)` ms between two pictures on this screen, `ease(x)`, `leave(x)`, `fade(t, end)` for a page, `tube(x)` for an old TV that goes on or off, `Slide(stay)` for a card |
| `qt` | `screen()` or `offscreen()` before Qt loads, `window(click_through)` a class that never takes the focus, `font(px, bold, hinting)` |
| `x11` | `Screen().windows(w, h)` the programs' windows that fill the screen, `.names(id)`, `.cover(colour)` a window for another program to draw in, `.blank(id)`, `.hidden(id)`, `wait()` until the screen is up |
| `logo` | `load(path or bytes, w, h)` a game's logo without its empty edge, or None when it cannot be read on a dark page |
| `settings` | What the owner has chosen, all in one table: `get(name)`, `clock(when)`, `date(when)`, `at_night(hour)`, and the command. `tests/settings.json` says how the shared ones are read, for every project of Forest |
| `families` | `KINDS` each kind of controller: its drawing and what is printed on it, by place; `of(name, maker, product)` which one it is |
| `pads` | `kind()` the controller that pictures and hints are drawn for. `codes(device)` which button is which on this kind of controller, from Batocera's tables: no number of a button is written anywhere else. `awake()` the controllers with name and battery, `Presses().start()` was Start pressed. Neither takes a controller; `Presses().keep()` does |
| `process` | `busy()` a game or Kodi runs, `is_game(pid)`, `hotkeys()` what they do in the game that runs, `menu()` the menu's pid, `off(feature)`, `only_copy(path)`, `time_limit(seconds)`, `leave()` |
| `online` | `FILES` the ports of the list Online, `is_one(system, rom)`. `collections` and `quick-panel` read them here |
| `menu` | The menu's web API: `ask(path, data)`, `running()`, `reload()`. OSError when it does not answer. `setting(name)` one of its own settings, `conf(name)` a line of `batocera.conf` |
| `menu_files` | `read`, `write` and `closed(work)`: the menu's files are changed while it is closed. One program at a time |
| `menu_set` | The menu's own settings that a feature needs: a line in `NEEDS`. Set once, and given back |

A program finds it with `sys.path.append(<the folder above its own>)`: the repository here, `/userdata/system` on the box.

## Adding a feature

1. A folder with the program. Colours, fonts and timing come from `forest`; a test fails on a colour written by hand, and on any green.
   A picture for the menu with green in it goes into `PAINTED` in `install.py`: `collections/paint.py` gives it the chosen colour.
2. A line in `FEATURES` in `install.py`: files in the order they are copied, what starts the others last. `switch=True` when
   the program looks at `process.off("<feature>")`.
3. Started at boot: a `service.sh` in the feature's folder, which goes to `/userdata/system/services/<name>`, and `service="<name>"` (letters,
   digits and `_` only). It takes `start`, `stop` and `status`, and `start` returns at once and lets go of its output.
   Why a program ended is in `/tmp/<name>.log`.
   Not `custom.sh`: Batocera 43 makes a service of it, once, and reads it no more.
4. A line in `MORE` in `setup/manage.py`: the words in the list, what it needs, what its programs write and what is the owner's. What has to be run
   beside copying goes into `START` and `END` there; such a program has a word for each way, says "nothing to do" when that is so, and ends with another code than 0 when it could not.
5. `tests/test_<feature>.py`, a row in `docs/install.md`, a line in the changelog.

**What is a matter of taste is a setting,** with a default that suits somebody who has just installed it: a line in `ALL` in `forest/settings.py` and a row in
`docs/features.md`. What only one box has (a program, a folder, a kind of controller) is looked for, and what needs it is not there without it.

A window over the TV needs `process.time_limit()`, or a clock of its own that takes it away, and one copy at a time.
On-screen text is a label, not a sentence. Sizes are px at 1080p, nothing under 18, scaled by screen height / 1080.
A file of the box is written to `<name>.new` and moved over the old one, never in place.

## Other screens

`python tests/screens.py <folder>` draws every page at seven sizes, without a screen or a box. A page has px of a 1080p page and never less than
1920 × 1080 of them (`saver.page()`), or its size goes by the height and it is in a corner. `tests/test_screens.py` says what is cut off.

## Test

```sh
python -m unittest discover -s tests -v
```

Tests that need Linux, PyQt5 or Pillow are skipped without them. GitHub Actions has all three. The controls card's take about 45
seconds, the controller check's 40 and the converters' 35 and 60, because they wait for real clocks.

`test_setup.py` installs from a web server onto a folder. `test_setup_box.py` does it on a whole system of its own, with real paths, a full drive and a FAT one:
it needs root and is skipped otherwise. Test files that run side by side see each other's stand-in launchers and stop each other's programs. Give each
processes of its own: `unshare -p --fork --mount-proc sh -c 'python3 -m unittest tests.test_setup; exit $?'`.
In WSL, from Git Bash, on a copy of the tree under `/tmp`: `MSYS_NO_PATHCONV=1 wsl -e python3 -m unittest tests.test_setup_box`.

**A trial on a real box, before there is a release:** commit, then

```sh
python tools/release.py --out dist --as 0.6.0-trial
python -m http.server 8000 --directory dist
```

and on the box `export FOREST_FROM=http://<the PC>:8000; curl -fsSL $FOREST_FROM/setup.sh | bash -s -- --dry-run`. Without `--dry-run` it installs; `forest back` undoes that.

## Testing on the box

Someone uses it. Look before a test (`curl localhost:1234/runningGame`), put a time limit on every command, and leave
things as they were. Pictures can be drawn without the screen: `card.py snes --png /tmp/a.png`.

## Platform notes

- Python 3.12, PyQt5, Pillow, evdev and numpy; no pip. Pillow reads and writes PNG only.
- X11 on `:0`. Up to Batocera 43 without a compositor: a window cannot be see-through. Cut corners with a mask; fade over the window's own colour. From 44 on picom runs, and what lies under a window of ours is drawn no more while it stands still: `x11.composited()`.
- `localhost:1234/restart` restarts the whole box, not the menu. The API is silent while Kodi is open from the boot.
- A pad grabbed with `EVIOCGRAB` is silent for all others, and they do not learn what was released meanwhile: `pads.py` tells
  them. Reading the pad's state (`EVIOCGKEY`) drops the presses that wait to be read.
- The menu, the window manager and the emulator are in one process group: stop the launcher's children, never the group.
- `/var/run/hotkeygen.context` lists the hotkeys of the emulator that runs; `hotkeygen --send save_state` presses one.
- The sound server brings back mute with a program's next start: what mutes a stream has to remember it until it is undone.
- The menu keeps play data in memory: reload it first, then edit a `gamelist.xml`, then reload again.
- The Python code is formatted with `ruff format` (settings in `ruff.toml`); comments say why, not what.
- The menu hands a game's path to its scripts with a backslash before odd characters.
- A window must not lie over Kodi when it starts to draw: it froze once. Take it away before Kodi is asked for.
- `es_settings.cfg` and `gamelist.xml` belong to the menu while it is open. `closed()` in `collections/lists.py` changes them
  with the menu closed, the way Batocera makes room for Kodi.
- A new list needs `custom-<name>.cfg`, its name in `CollectionSystemsCustom`, and a folder `<name>` in the theme.
- A game or port that ends with another code than 0 is not counted as played.
- Batocera waits for the scripts in `/userdata/system/scripts`: they must return at once.
- The menu writes the players into the launcher's command line before its game-start scripts run, and waits for those. A script
  can hold a start, but not add a controller to it; `controls-card/players.py` has the game started a second time.
- `rvz.py` uses the steps of `chd2.py`: `setup()` says which system, endings and folder. On the box each has its own copy.
- `POST /launch` with a game's path starts it, as picking it in the menu does. The menu keeps what it cannot start at once, for example while its
  own main menu is open, and starts it later: never ask twice.
- `batocera-steam` ends Steam when Steam's log says that a game has ended. When none has run, its `tail -f` stays behind and the launcher waits for ever.
- The keys that quit a Steam game are left Alt + F4 for the window with the focus. Under a page of ours that is the menu, which does not answer while a game is on,
  and Openbox offers to end it. `windows.py` in `steam-games/` holds the keyboard on X for that time. Openbox's question is closed with `_NET_CLOSE_WINDOW`: that is Cancel.
- Openbox makes every window of a program full screen, also Steam's shop behind a game.
- What an emulator said is in `logs/es_launch_stderr.log` when it has ended; of `es_launch_stdout.log` only the first 300 lines are kept.

## Version and changelog

Every change a user can notice goes under **Unreleased** in the changelog. For a release: a version with the date, the same
number in `VERSION`, a tag. Last number for fixes, middle one for features, first one when the box needs work by hand.

The box fetches one archive from the release, and `setup.sh` on `main` names its version and its checksum. So:

1. On a branch: the version and the date in the changelog, the same number in `VERSION`. Commit.
2. `python tools/release.py --pin` writes both into `setup.sh`. Commit that alone. The archive has no dates in it and `setup.sh` is not part of it, so it is the same
   byte for byte wherever it is made.
3. Tag that commit `v<version>` and push the tag. The workflow `release` makes the archive again, compares it with `setup.sh`, runs the tests and puts it into a release.
4. When the release is there, merge the branch into `main`: from then on the line in the README installs it. Anything that is changed after step 2 needs step 2 again.
