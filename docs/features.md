# How each feature works

What a feature does exactly, its commands and its limits. What there is at a glance: the [README](../README.md).

- [Controls picture](#controls-picture): `controls-card`
- [Who plays](#who-plays): `controller-check`
- [The way in](#the-way-in): `game-start`
- [The way out](#the-way-out): `game-close`
- [Party Games, unlocked](#party-games-unlocked): `unlocked`
- [Achievements](#achievements): `achievement-card`
- [Achievements of more consoles](#achievements-of-more-consoles): `achievement-sync`
- [Now playing](#now-playing): `song-card`
- [Screensaver](#screensaver): `game-saver`
- [Your year in games](#your-year-in-games): `year-in-games`
- [Quick panel](#quick-panel): `quick-panel`
- [Steam games](#steam-games): `steam-games`
- [Sleep timer](#sleep-timer): `sleep-timer`
- [Menu colours](#menu-colours): `menu-theme`
- [Your colour](#your-colour)
- [Settings](#settings)
- [Pad profiles](#pad-profiles): `pads`, `guitar-pads`
- [Lists](#lists): `collections`
- [Online games](#online-games): `online`
- [Smaller discs: PS1 and PSP](#smaller-discs-ps1-and-psp): `chd`
- [Smaller discs: GameCube and Wii](#smaller-discs-gamecube-and-wii): `rvz`

## The command `forest`

It comes with the one-line install and works on the box, in any terminal. `forest help` lists what it can do.

- It lives in `/userdata/system/forest-setup`, with the version in use, the one before it, and `log`, what the last change copied. `/userdata/system/bin/forest` is the
  command, and two lines in `.bashrc` and `.profile` let the shell find it
- Before a change everything it may touch is copied; the copy is moved back when anything fails. `forest back` uses the same copy, once
- Your lists, settings of the menu and the theme are changed by the features' own programs, which have their own way back. When one of them cannot do its work now, `forest`
  names it and `forest update` tries again
- A box that was set up with `install.py` from a PC is taken over as it is; both ways can be used on the same box
- What stays after `forest remove`: saves of Party Games, your RetroAchievements key, discs that were converted, `forest-yours`. It names them

## Motion

Cards and the panel come in 0.2 seconds and leave in 0.15, both fast first; one that is turned round goes on from where it is.
The times are in `forest/motion.py`.

## Controls picture

`controls-card`

![The controls picture for GameCube: a controller with this console's buttons on it, and who is player 1](img/controls-card.jpg)

Starts when a game is picked and goes when the game's window is there, after 20 seconds at the latest.
No card for a system whose buttons are not known for sure (`"sure": false` in `mapping.json`), or when an emulator
runs it that is not in `mapping.json`: the buttons are those of Batocera's own choice of emulator, for N64 and DS also of a second one. A Steam game has an entry of its own, `steam/` and the name of its file, and its picture stays
for 10 seconds: Steam's own windows say nothing about when the game is there. Where each label comes from: [docs/mapping.md](mapping.md).

### Your controller

![Four of the drawings: Xbox, PlayStation, GameCube, and a plain one with places in place of letters](img/controllers.jpg)

The picture shows the controller of player 1, with what is printed on it, once the launcher has said who that is; until then the one that is awake, or the one that played last.
The quick panel shows the letters of the controller that opened it, and the games menu those of the one that was awake when its theme was made.

- **Drawn are** the kinds of Xbox, PlayStation, Nintendo Switch, 8BitDo, GameCube and Nintendo 64, a guitar for guitar games, and a plain one
- **Which one yours is** is told by its numbers on USB: some 470 are in a list that SDL and Steam use. Then by its name. One that speaks as an Xbox pad does counts as one
- **One that nobody knows for sure is drawn plain,** without letters: the row at the bottom then shows four dots with one of them full. The same goes for 8BitDo models that are sold with both ways of lettering
- **A controller that says it is another one** gets that one's letters: many clones call themselves an Xbox 360 pad. Set `pad` in the [settings](#settings) then, such as `forest set pad nintendo`
- **Which button does what** comes from Batocera's own table of controllers, as for the games. One that is not in it does nothing in games either, until it is set up in the menu (Start, then Controller settings)
- What a controller does not have is not named, and where Batocera puts it elsewhere the picture says so: on one without L2 and R2, Z of the Nintendo 64 is on L
- **With two or more players** the picture is that of player 1, or of the next one where player 1 has the guitar
- **On a GameCube controller** Z is Batocera's hotkey, and Z + Start quits the game. It opens no quick panel: Z and R are played with together

Used every day: 8BitDo Ultimate 2C, and a GameCube controller on a Mayflash adapter. All others were tried only with their recorded numbers, not in the hand. If yours is wrong, please say so in an issue, with its name and its numbers from `cat /proc/bus/input/devices`.

## Who plays

`controller-check`

Part of the controls picture, and needs it. The menu fixes the players before it runs any script, so a
controller that comes on later is not in the game. With none awake the start is held for up to 20 seconds; when one comes
on, the launcher is stopped before it has written any setting and the menu starts the game again, now with the controller. That
takes a few seconds more, under the picture. Any key goes on without. A game started from a chosen saved state, with
"New game" or online is not started again: the menu comes back. The players are read from the launcher's own command line, so the order is the true one.
Not asked for ports, Steam itself, Moonlight, the browser, Kodi, and what is played with a mouse (DOS, Windows, ScummVM); for a Steam game it is.

## The way in

`game-start`

When a game is picked its logo stands over a dark scene of it, with "Starting" in [moving letters](#starting-and-closing), and the game loads behind it. The scene is a moment of
the short video from the menu's scraper; a game without one has a plain page, and one without a logo its name. Entries of Ports stand over their picture if its file is called `tile.png`, or ends in `-tile.png`: such a
picture has no name on it. The page is there 0.2 seconds after the press and is seen for 2 seconds at least.
Then the [controls picture](#controls-picture) takes over, or the game itself, as soon as it has a window. Nothing waits for the page: the game loads as fast as without it. Where the controls picture
follows, a quick game is seen about half a second later than before, after 4.5 seconds. How long it is seen at least: `forest set starting 3`, or in Batocera's menu; `0` is off.

Steam games have [their own](#steam-games). When no controller is awake the question for one comes instead. Before Surprise Me and Your Year in Games it stays until the game that was picked, or the
show, is there.

## The way out

`game-close`

![The last picture of the game as a card, growing dark, with its logo, the word Closing, how long it was played and what time it is](img/game-close.jpg)

At the press that quits a game, its last picture shrinks to a card with the game's logo and "Closing", and grows dark while the
emulator saves and closes. Under it stand how long you have played, without the time in which the [quick panel](#quick-panel) held the game, and what time it is; the first only from one minute to six hours, as a game that runs longer was probably left on, and neither beside a long name that stands there in place of a logo. When the menu is there it goes out like an old TV: a line, a point, gone. Without a logo that can be read on the dark page it shows the name. It starts a few seconds after the game, sleeps until that
press and costs next to nothing while you play (some memory, and a look every 5 seconds). It listens to Batocera's own hotkeys, so it works with every emulator that quits by keys. A game that
quits another way, or right after its start, ends as before, unless it writes a file that is named in `/userdata/system/game-close/quit-files`. If the
game stays, for example because the emulator asks something, the picture grows back after 10 seconds. RetroArch can miss a quick press: if it still runs a moment later, the page presses the same keys once more (not with `quit_press_twice`).

### Starting and Closing

The word moves while a game starts, and has an ending of its own when it closes:

| | Starting | Closing |
| --- | --- | --- |
| `neon` | a sign that comes on, letter by letter | it burns out, and one letter comes loose |
| `hop` | the letters drop in and jump | they wilt, and one of them weeps |
| `reels` | a slot machine spins until the word stands | shutters come down |
| `snake` | blocks fall into place, and a snake eats its way through | they crumble into a heap |
| `fill` | the letters fill up while the game loads | they run empty and drip |

On some days there are others among them: snow from December 18, fireworks on New Year's Eve and New Year's Day, a pumpkin from October 15 to 31. `forest set season_letters off` keeps them away.

As it comes every start has another one, and Closing takes the ending that belongs to it: `forest set letters hop` keeps one. Starting is seen on [the way in](#the-way-in), in front of a
Steam game, and when the screensaver starts a game. Closing is seen on [the way out](#the-way-out) of every game. A picture of a word takes the processor about 1 ms, so nothing starts or ends later for it.

## Party Games, unlocked

`unlocked`

A GameCube, Wii or N64 game that is started from the list Party Games gets the codes of `unlocked/codes.json`, which
open what is locked, and saves to a memory card of its own. What they open differs from game to game: everything, or only points,
levels or medals. Achievements are off in these games. Started from its console it is the game as you left it. Nothing is
written into a save of yours: the settings are files that Dolphin and RetroArch read for one game, and they are put back when
the game ends, after a power cut at the next start. The codes of an N64 game are
written into the memory of the running game, four times a second, as a GameShark did: the port RetroArch listens on for that is closed
to other computers. `python3 unlocked/unlocked.py list` says which games have codes. Where a
code comes from the emulator's own list only its name is kept here. The codes are for the discs sold in the USA, but for Mario Kart: Double Dash, where it is the European
one; another version starts as it is. N64 needs RetroArch as its emulator (`n64.emulator=libretro` and `n64.core=mupen64plus-next` in `batocera.conf`): Batocera's own choice is another.

## Achievements

`achievement-card`

At the right edge, above the song card, for 3 seconds, when something was unlocked, and once a day for each game after its first run. RetroArch
shows both numbers; PCSX2 writes down only the new ones, so its card says "1 new today" without a bar. No card for Dolphin
(its log is off) and PPSSPP (no log). It reads the emulators' logs only: no login, no web.

## Achievements of more consoles

`achievement-sync`

The card above reads what an emulator writes down. This asks [RetroAchievements](https://retroachievements.org) itself after a game, at
most every ten minutes, so the [screensaver](#screensaver) can show "3 of 35 achievements" for GameCube, Wii, PS2, PSP and DS games too.
It uses the site's public API and needs your own key for it: "Web API Key" in your settings there, as the only line of
`/userdata/system/achievement-sync/key`. `sync.py check` tells whether it works. Everybody who can open the box's shared folder can read the key: see [SECURITY.md](../SECURITY.md). Without a key nothing is asked. Arcade games are not covered. Which game is which it knows from the fingerprint in the menu's game list, or from its name where the disc is a packed file.

## Now playing

`song-card`

Starts with the box, as the service `song_card`. Never over a game or Kodi. The menu's own notice (Sound settings > Display song titles) is switched off
by the installer, or there would be two, and comes back with `forest remove`. Installed from a PC: `python3 /userdata/system/forest/menu_set.py on`; `install.py --undo` puts it back.

## Screensaver

`game-saver`

![A game's video in a frame; beside it its logo, what it is about, the clock and the temperature; over it the controllers that are awake and the button that starts the game](img/game-saver.jpg)

The videos of your games, in the look of Kodi's screensaver in [kodi-forest-theme](https://github.com/carsoreo/kodi-forest-theme):
each up to 30 seconds in a frame, over a dark and blurred copy of itself, with the time and the date.

- **Start plays it:** the button starts the game that is shown; any other one only ends the screensaver, as ever. It does not have to be set up in the menu
- **Which controllers are awake,** over the picture: four places, those that are free are dim. With the battery, if the controller tells it
- **What the game is:** its logo, or its name if there is none that can be read on the dark page, its console and year, and its description, which scrolls slowly enough to read along
- **How far you are,** for games you have played for 10 minutes or more: the time played and when last, as the menu has written it down. With `achievement-card` also the
  achievements of games played in RetroArch, with `achievement-sync` those of more consoles
- **A line of your own** at the bottom, if you write one into `/userdata/screensaver/line.txt`: up to three parts with `|` between them, such as
  `Tonight|Movie night|Popcorn at eight`
- **Every shape of picture fills the screen:** the text reaches up to the frame and grows with the room beside it
- Every third game is one that you have played, if there are any. The others: a console first, then a game of it, so no console takes over
- From 23:00 to 7:00 the pictures are darker (`night` in the [settings](#settings)). Every ten games everything moves a little, so no letter stands in one place all night
- **It rests when nobody looks:** after four hours without a press there are no more videos, only the clock, dim, on black, and every five minutes in another place
  (`screensaver_rest` in the [settings](#settings)). With [batocera-phone-remote](https://github.com/carsoreo/batocera-phone-remote) 1.0.2 or newer, and a TV that it knows, also while the TV is
  off; the videos go on within a minute after it comes on. A box beside a TV that is off does next to nothing then
- The weather stands beside the date if a program of yours writes it into `/userdata/screensaver/weather.txt`, such as `65°F · Rain`: nothing here does. After three hours without news it goes
- No sound. Hidden games and consoles are left out. If no console that is shown has a video or a picture, as when you hide them all and show only lists, it shows the games of your lists

The menu's own screensaver starts and ends this one, and has to be on "black": the installer sets that and puts back what was there with `forest remove`; from a PC,
`python3 /userdata/system/forest/menu_set.py on`. "random video" and "slideshow" are left as they are and work too, but then two videos play at once; with those switch `ScreenSaverControls`
off in the menu, or Start is heard twice. It ends with any button, and leaves the screen to a game or Kodi. It needs the videos and descriptions that the
menu's scraper downloads; on a box without any video it shows the games' pictures.

## Steam games

`steam-games`

Needs Steam from Batocera's Flatpak store (F1 in the menu, then Applications), and your sign-in there.

- **Entries:** after you close Steam, every game that is installed there gets an entry: cover, logo, artwork and what the store says of it. A
  game that you uninstall takes its entry along. Entries that you made yourself stay as they are. `entries.py show` says what is new, and `entries.py remove`
  takes out all that it has added: run that before `--undo` (`forest remove steam-games` does it by itself). The games in Steam stay installed. The menu forgets
  how long you have played an entry that was taken out
- **Loading screen:** the game's artwork fills the screen in the dark and powers up like an old TV; light goes over it from left to
  right while the game loads. With `controls-card`, the question for a controller and the controls come first. When the game ends, the
  picture collapses to a line, and the menu is there
- **Steam's questions:** when Steam wants an answer (which version to start, which of two saves to keep), the loading screen steps
  aside at once. The left stick moves the pointer then, and A clicks; the same
  for the little window that some games show before they start. It also goes when nothing has come after 75 seconds, counted from when
  the game's program begins to run: the first start of a Windows version takes a minute more
- **Calling a start off:** the pad's hotkey to quit works while the game loads too: Steam ends, and the menu is there again
- **Windows or Linux version:** `config.py "The Binding of Isaac Rebirth" windows`, with Steam closed. Some Linux versions do not know every controller, and some keep
  saves of their own: Isaac's does not read those of Repentance
- **A controller that a game does not hear:** `config.py "Slay the Spire 2" input on` lets it hear it through Steam. Such a game gets Steam's overlay with it
- **Saves that are not synced:** now and then Steam starts a game before it has signed in, and then waits for ever. Steam is ended and the game started
  once more; if that fails too, the screen says "Steam is offline" and the menu is there again. No save is chosen for you
- **Updates:** while Steam fetches an update of the game the screen says "Updating". Steam sometimes forgets afterwards that it was to start the game; then it is
  started once more, but only once
- **Pointer:** hidden while a game runs. It comes back when a mouse is moved
- **A start that hangs:** when Steam ends without a game having run, Batocera's own launcher can wait for ever. That is ended here
- **Games that do not hear the quit key:** after 6 seconds the game is told to end, after 12 it is ended. Only the game: Steam still sends its saves.
  One whose window has gone already gets 20 seconds to save. One that asks whether you really want to quit is left alone as soon as you press a
  button for the answer; quit again to end it
- **Quiet:** `python3 /userdata/system/steam-games/config.py quiet`, run once with Steam closed, switches off the overlay, the notices of friends, and
  the preparing of shaders before a start, which takes minutes on a small box. For this computer only, and for games that you install later too. What the files
  were before is in `/userdata/system/backups`

Steam needs 20 to 35 seconds to start a game on a small PC. What the store says of a game is asked for in English. Quit with the pad's hotkey and let Steam end by itself: it
sends your saves to the cloud first.

## Your year in games

`year-in-games`

![Pages of the show, with free games: a racing game as number one on its road, the same game up close on road signs, a role-playing game up close on a scroll, a series as a train, the months as a city, and the kind of player](img/year.jpg)

An entry in Ports. It opens a show of about 90 seconds over the menu, whose music goes on; with little to tell it is shorter. In January it still shows the last year. A day ends at 6 in the morning, and a year too.

- **The number one in its own world:** a road for a racing game, a ring for a fighting game, a castle for role-playing and adventure, a stadium, steps to a flag, space, a puzzle, a stage; one for all others. The colours come from the game's cover
- **That game up close, whatever it is:** when you played it and on how many days, your usual day or hour, the longest sitting, with whom, its share of your time, how old it is. Three or four of these, on road signs, a scroll, a scoreboard or what else goes with its kind.
  A second game that is not far behind can have such a page too
- **Each year another show:** how many games and how long, the number one, that game up close, the kind of player and the high scores are always there. For the other places there are more pages than fit, and those that say the most of this year come: the five most played, the kind of game, a series that you kept coming back to (found in the names), new finds and old loves, the oldest and the newest, the months, the big day, days in a row, the longest sitting, the latest night, a game that was away for months, who played along, the console of the year, what you played on the go. The same year always gives the same show
- **28 kinds of players,** each true by the numbers

- **The controller:** right and left turn the pages (LB and RB too), A holds, B leaves; on a keyboard the arrows, Enter and Escape, and S for the picture. The menu hears none of it. On the last page X saves it as a picture, beside your screenshots, as
  `year-in-games-2027.png`
- **A page that there is not enough for is left out.** With fewer than three games in a year the show is about all of your games so far
- **Some games write down more** than how long they were on, such as scores or results. If yours is one of the most played, that comes first on its page. There are files for Clone Hero and Slippi, and one for RetroAchievements, which knows many games
  (it needs `achievement-sync` and its key). You can [write another one](#a-page-for-another-game)
- **What kind of game it is** comes from the genre in the menu's lists, in English, French, German, Spanish, Italian or Portuguese. Scrape your games, and the show knows more. The table is `genres.py`
- **The play log:** from the day of the install, each game is a line in `/userdata/system/play-log/plays.jsonl`: which, when, how many minutes, how many controllers.
  It stays on the box: nothing sends it anywhere. Every 20 seconds it looks whether a controller, keyboard or mouse was touched, and sleeps in between. Fifteen minutes without
  a touch do not count, and a game that is left on ends with the last touch. A game that takes the controllers to itself, as one with a GameCube adapter can, counts as played, for an unknown time. `python3 /userdata/system/year-in-games/playlog.py` shows the last plays
- **Before the log** there are only the menu's totals: how often, how long in all, and when last. A total says nothing of when. So a game's time counts for a year only where it must have been in
  it: it was played once, the game and its pictures came that year to a box that was there before, or an old copy of the list says how much was there before. Of the others only that they were played counts, and the show says "at least"
- **Only what is sure:** for each game the show works out how much longer it can have been: plays from before the log, plays while the log was off, evenings that nobody could see. "Most of your time", "console of the year"
  or "the big month" is said only if it is still true with all of that; otherwise the page stays away. A test compares it with thousands of made-up years of which everything is known
- **What is no play:** starts that took less than 5 minutes on average, in the time before the log; two minutes in the log. An average of more than 6 hours is a game that was left on:
  its starts count, its time does not
- **Old copies of the lists** make the first year better. Those beside the lists (`gamelist.xml.bak` and the like) are read by themselves, with the first game that is played. For others:
  `python3 /userdata/system/year-in-games/playlog.py learn <folder>`. What they say of a game that was played since the log began is left out
- **Is it right?** `python3 /userdata/system/year-in-games/year.py --text` says it in words, with how much of it is sure. `year.py 2026` shows another year, `year.py all` everything, `year.py --png <folder>` makes pictures
- **A mobile device:** what was played there comes in when something puts it into `/userdata/system/play-log/devices/<name>.json`. Nothing here does. The form is at the top of `playlog.py`. Syncthing can bring it; the copies that it makes in a conflict are left out
- With `motion` on `less` each page stands still and the next one is there at once; with `text` on `large` the small words grow. See the [settings](#settings)
- `forest off year-in-games` stops the log too. `forest remove` leaves the log where it is

### A page for another game

Every game has its page up close, with what the box knows of it. A game that writes down more itself can have that on its page too: put a file into `/userdata/system/year-in-games/extras`, such as `chess.py`.
It is a Python program that runs as root, as all on the box: only put files there that you trust. Updates leave it alone. `NAME` and `facts` are a must, the rest is not:

```python
"""Chess: how many games were won."""

import playlog

NAME = "chess"


# what this game's own file says of y.number, or of all years when y.whole. None: nothing of it is shown
def facts(y, begun):
    said = playlog.load("/userdata/system/chess/scores.json")
    return said.get(str(y.number)) if isinstance(said, dict) and not y.whole else None


# is it this one? Then it has the page, when it is one of the most played
def game(g):
    return g.name == "Chess"


# one or two things that stand first on it: large, and the line under it
def rows(y):
    return [("%d WINS" % y.extras[NAME], "against the computer")]


# what is drawn there in place of the cover: x from 0 to 880, y to 1080. t: seconds since the page came
def picture(y):
    from kit import C, R

    def draw(p, t):
        for i in range(64):
            p.fillRect(R(60 + i % 8 * 100, 140 + i // 8 * 100, 100, 100), C(("#F0D9B5", "#B58863")[(i + i // 8) % 2]))

    return draw


# a kind of player: a name and a line, or None
def kind(y):
    return ("Grandmaster", "%d games won" % y.extras[NAME]) if y.extras[NAME] >= 100 else None


# for the high scores: large and small
def tile(y):
    return str(y.extras[NAME]), "games won"


# a line for  year.py --text
def words(y):
    return "chess: %d won" % y.extras[NAME]
```

- `begin(year)` runs before the show is made: what takes long can start there, in a thread. `facts` gets what it returns as `begun`
- What is about no single game, such as achievements, can bring pages of its own: `pages()` in `extras/retroachievements.py` shows how
- `year.py --png <folder>` draws the pages without a screen. What breaks is left out, and the show goes on; what was wrong stands in the output of `year.py --text`

## Quick panel

`quick-panel`

![µCity stands still behind the panel at the right: Resume, Save, Controls, Volume, Sleep Timer, Load, Quit Game](img/quick-panel.jpg)

Home + minus opens and closes it. Home + RB shows the controls of the game straight away, unless Batocera's translation of games is on, which has that button.
Which button is which it knows from Batocera's own tables, for every controller that has been set up in the menu. Where the hotkey is Select, as on
many a pad without a home button, Select + R1 opens the panel, and the controls are a row in it; the game hears that Select too. A pad with neither
cannot open it, but every pad works in it.
A game stands still without sound while it is open; the pads' presses go to the panel only. Save and Load are there when the
emulator has save states. Load and Quit Game ask first. Moonlight, Steam,
Flatpak programs and games over the network are not paused. Over the games of the list Online the panel has only the volume,
Sleep Timer, Controllers and Quit Game: they go on, with sound, and have saved states of their own. The volume is the box's own in the menu and in
games, and Kodi's own over Kodi. Over Kodi, Sleep Timer opens the one of the add-on Fen Light and is not there without it. Games Menu closes Kodi. If the panel ends or hangs, the game goes on
within 5 seconds. Kodi in the panel opens it through the menu's own main menu; a page with Kodi's name covers the way
there. Kodi is chosen only when the main menu is seen, by the lit line that `menu-theme` colours: without that feature, or with `kodi.enabled=0`, the row is not there.

### When a controller goes off

![µCity stands still twice: the panel says Controller 2 is off, and it has the row Restart with 2 Players](img/controllers-in-a-game.jpg)

An empty battery, a cable, or a controller that went to sleep: the game stands still, and the panel says "Controller 2 is off". Turn it on again, or another one of the same kind, and choose Resume.
Whoever still has one can go on without; so does any key of a keyboard. Presses count once the controller was left alone for a second: they were meant for the game.

- Only for controllers that are in the game, and only if somebody has touched them in the last 4 minutes. One that lies on the table goes to sleep, and nothing happens
- The last one counts always, but not when somebody plays with the keyboard, and in Ports, DOS, Windows and ScummVM only for a game with a number of players in the menu's list. So a game also waits when the TV was switched off and the box was not
- Not where the panel cannot hold a game (Steam, Moonlight, games over the network), not in the first 20 seconds, and not for an adapter for GameCube controllers, which a game may take to itself
- RetroArch, PCSX2, PPSSPP and Dolphin take the controller back by themselves. `forest set controller_off "play on"` leaves the game alone

### When somebody is late

The emulators are told who plays when the game starts, and a controller that comes on later does nothing in it. If the game is for more players than there are, a notice says "Controller 2 can join", and the
panel has a row for it: Restart with 2 Players. Opened with that controller, it is chosen already. The game quits and starts again with everybody, after 4 seconds or so on a small PC.

- Where quitting saves by itself (RetroArch, with `autosave` on for that console), it continues from the same spot. Otherwise it starts anew, and the panel says so before
- A game of the list Party Games stays [unlocked](#party-games-unlocked)
- How many can play is what the menu's scraper has found; without that it counts as 4
- Not for Steam, Moonlight and games over the network, in Ports, DOS, Windows and ScummVM only with a number of players in the menu's list, and not for a game that was started without a controller, from a chosen saved state or with "New game"

## Sleep timer

`sleep-timer`

A notice comes one minute before the end; any button adds 15 minutes. The state is
saved only in RetroArch, where that makes a new slot or quitting saves by itself; the notice says so. Other emulators would
write over the chosen slot, so there the game just quits. The box stays on, unless `sleep_then` in the [settings](#settings) says otherwise. Needs
`quick-panel`.

## Menu colours

`menu-theme`

Needs the theme es-theme-retrofix: main menu > Updates & Downloads > Themes > RetroFix (not RetroFix-Mini), and then User Interface Settings > Theme Set > RetroFix. `forest` does the rest; installed from a PC, run on the box:

```sh
python3 /userdata/system/menu-theme/setup_es.py on       # keeps an untouched copy of what changes, then changes it
python3 /userdata/system/forest/menu_set.py on           # games start without the menu's zoom; closes the menu for some seconds
```

It is seen after the next start of the menu. An update of the theme undoes it: run `setup_es.py on` again (or `forest update`). A version of the
theme that it does not know is left as it is. Before `--undo menu-theme` run `scenes.py remove`, if you have used it, and `setup_es.py off`: they put back your lists and the theme.
The marks for controllers in the menu's corner can be hidden: `menu_pads` in the [settings](#settings).

- A soft shade lies under the words on a console's page, so they can be read on bright artwork too
- A game without a logo shows its name, and one without any picture is a plain tile with its name
- Batocera's own notices, such as "controller connected", are written in the same font

### Sounds

Six kinds of quiet sounds for moving, starting a game, going back and opening options: Mist, Wood, Dew, Felt, Reed and Chip. Main menu > User Interface Settings >
Theme Configuration > Sounds, or `forest set sounds mist`, heard after the menu's next start. As it comes the menu has the two ticks of its theme. They are heard only with "Enable navigation sounds" on, in
the Sound Settings. The menu plays them with the music, a tenth of a second late: Batocera 44 is quicker.

### A scene behind the logo

The scraper's pictures are covers as a rule. In the tiles a cover is cut off, and its title stands there twice: on the cover, and as the logo over it. This makes a picture of the game itself
for each game that has a video, and the menu shows that one under the logo. It is not on by itself:

```sh
python3 /userdata/system/menu-theme/scenes.py make      # about 90 games a minute, beside everything else; what is there is not made again
python3 /userdata/system/menu-theme/scenes.py on        # shows them; the menu closes for some seconds
python3 /userdata/system/menu-theme/scenes.py off       # the covers again; "remove" also deletes the pictures
```

- Of five moments of the video it takes the one with the most to see. About 50 KB a game, in the folder `images/forest-scenes` of its console
- In the lists it is the game's "title shot"; one that you have set yourself stays. The cover stays the game's picture everywhere else
- New games: `make` and `on` once more. A game without a video keeps its cover

## Your colour

One setting for everything that is green as it comes: `forest colour blue`, from the PC `install.py --accent blue`, or by hand on the box:

```sh
python3 /userdata/system/forest/accent.py blue          # forest, teal, blue, violet, rose, red, amber, slate
python3 /userdata/system/forest/accent.py "#2A5FB0"     # your own
python3 /userdata/system/forest/accent.py show          # what is set, and the colours that come of it
python3 /userdata/system/forest/accent.py again         # the theme and the lists' pictures once more
```

![The controls picture, the quick panel and the song card in the eight colours](img/accents.jpg)

- It is kept in `/userdata/system/forest.json`: `{"accent": "blue"}`. Without the file, or with something else in it, all is green.
- Hue and strength are yours, how light it is is not: the words on a button have to be read, and the button has to be seen on the
  dark page. A light yellow becomes a dark gold, with a yellow for lines and focus.
- The command redoes the menu's theme and the pictures of the lists, if `menu-theme` and `collections` are installed. That takes
  some seconds; the menu shows it after its next start. The quick panel and the song card take it the next time they come up.
- A file of the theme or a picture that you have changed by hand is copied to `/userdata/system/forest-yours` first.
- Pictures are always made from the green ones in `/userdata/system/collections/art`, so nothing wears out.
- What has a colour of its own keeps it: the frets of the guitar, the players in the logo of Party Games, a battery that is low.
- Folders that you have added to the theme yourself keep their colours, unless they are in its untouched copy too.

## Settings

`forest set` lists them with what they are and can be; `forest set clock 24` changes one, and `forest set clock default` takes it back. From a PC: `install.py --set clock 24`.

With `menu-theme` most of them are in Batocera's own menu too, without a keyboard: main menu > User Interface Settings > Theme Configuration. What is chosen there counts at once; color, text size, motion, controller and marks show in the menu itself after its next start. The rest is for the terminal: `night`, `lists`, `continue_playing`, `surprise_from`, `rvz_free`. Batocera has switches of its own for two of these: Game Collection Settings for the lists, and "Start on system".

| | As it comes | |
|---|---|---|
| `clock` | `auto` | `12` or `24` hours. auto: as the games menu has it |
| `date` | `auto` | `month first` (December 24) or `day first` (24 December). auto: by Batocera's language |
| `temperature` | `auto` | `F` or `C`, where there is weather. auto: as it comes |
| `pad` | `auto` | the controller that is drawn, and the letters of the hints: `xbox`, `playstation`, `nintendo`, `8bitdo`, `gamecube`, `n64` or `plain`. auto: that of player 1. See [Your controller](#your-controller) |
| `motion` | `full` | `less`: cards and pages are there at once, the light in front of a Steam game goes on in steps, the letters stand still, the text of the screensaver turns page by page, and so does the year in games |
| `text` | `normal` | `large`: about a fifth larger are the panel, the notices in the corner, the screensaver, the small words of the year in games, and in the menu the descriptions and the menus themselves. The controls picture fills the screen as it is |
| `sounds` | `off` | the sounds of the games menu: `mist`, `wood`, `dew`, `felt`, `reed` or `chip`; `off`: the two ticks that its theme has. Only with `menu-theme`. The Forest theme for Kodi goes by it too |
| `letters` | `random` | how "Starting" and "Closing" are written: `neon`, `hop`, `reels`, `snake`, `fill`, or `random`: another one with every start. See [Starting and Closing](#starting-and-closing) |
| `starting` | `2` | the seconds for which the page with Starting is seen at least when a game starts; `0`: no such page. See [The way in](#the-way-in) |
| `season_letters` | `on` | snow around Christmas, fireworks at New Year and a pumpkin in October among the `random` letters, or `off` |
| `controls_button` | `auto` | does home + RB show the controls? `on` or `off`. auto: not when Batocera's translation of games is on |
| `controller_off` | `pause` | when a controller goes off in a game: `pause` it, or `play on`. See [Quick panel](#quick-panel) |
| `sleep_then` | `stay` | when the sleep timer ends the box stays on, in the menu, or turns `off` |
| `night` | `23-7` | the hours in which the screensaver's pictures are darker, or `none` |
| `screensaver_rest` | `4` | the hours without a press after which the [screensaver](#screensaver) shows no more videos, only the time: `1`, `2`, `3`, `4`, `6`, `8`, `12`, or `never`: then only while the TV is off, where something on the box can tell |
| `menu_pads` | `on` | a mark in the menu's corner for each controller, or `off`; only with `menu-theme` |
| `lists` | all four | any of `party`, `guitar`, `surprise`, `online` |
| `continue_playing` | `shown` | the menu's list of your last games: `start` (the menu opens on it), `shown`, or `no`: as it is |
| `surprise_from` | `auto` | where Surprise Me picks from: `best of`, `favorites`, `rated` or `all`. See [Lists](#lists) |
| `rvz_free` | `15` | GB that have to stay free while discs are converted |

- They are in one file with [your colour](#your-colour), `/userdata/system/forest.json`, and only what you have changed: `{"accent": "blue", "clock": "24", "games": {"night": "none"}}`. The first
  ones, up to `temperature`, are read by all projects of Forest on the box; the others stand under `games`
- A value that makes no sense counts as the one that it comes with, and is never an error. `forest remove` leaves the file where it is
- The words on the screen are English, the names of days and months too. The letters are there for Latin, Greek, Cyrillic and Vietnamese; the
  names of games in other scripts are shown in whatever font the box has

## Pad profiles

`pads`, `guitar-pads`

See [docs/pads.md](pads.md).

## Lists

`collections`

After the install, on the box:

```sh
python3 /userdata/system/collections/lists.py check     # what is in the lists; changes nothing
python3 /userdata/system/collections/lists.py on        # make or renew them; the menu closes for some seconds
python3 /userdata/system/collections/lists.py off       # out of the menu
python3 /userdata/system/collections/lists.py remove    # and deleted, but for your own games: before install.py --undo collections
/userdata/system/bin/surprise                           # a random game; "surprise else": end this one, start another
```

- Each list by itself: `forest set lists party surprise`. One that goes leaves the games that you have added to it
- Continue Playing: the menu's own list of the last games. The theme es-theme-retrofix calls it so; other themes say "Last Played". It, All Games, Favorites and Ports have logos in the lettering of our lists. The menu opens on it if you want: `forest set continue_playing start`
- The good games, for Surprise Me and Party Games, are those in your own lists whose names begin with "Best of". Without such a list your favourites count, from ten on; else what is
  rated 0.75 or better; else all of them. `surprise_from` in the [settings](#settings) fixes one of these. Ports and Steam are left out
- Party Games: the good games for 3 or more players, and those named in `party.json`, best rating first, 60 at most.
  Only systems where four pads work; on the Wii only games with a pad layout (see `pads`), unless you play with real Remotes (`wii.emulatedwiimotes=0`)
- `party.json` is a choice made by hand: party games of N64, GameCube, Wii and Super Nintendo that are in whether they are in a list of yours or not, and some that
  never are. Yours goes into `/userdata/system/collections/party-own.json`, with any of the same parts: `systems`, `most`, `always`, `never`. A part that is there counts in place of ours, and no update touches it
- What you add or take out in the menu stays that way.
- Surprise Me never picks a hidden game or one of the last 20 played. Quit the game and choose it again for something else.
- A list with no game in it is not shown.
- PS2 games are left out: they need the multitap, per game: `ps2["<file>"].pcsx2_multitap=4` in `batocera.conf`.
- If the box opens Kodi at the start, Kodi opens after `on` and `off` too.

## Online games

`online`

Entries in Ports, with pictures, and a list for Slippi, 20XX and Project+ (Brawl Online, Brawlback, and one without the internet). **Only the entries are here.** The
programs are yours to get and to put on the box, each with a script that starts it; an entry without its program is not installed:

| Entry | Starts | Is there when there is |
|---|---|---|
| Slippi | `/userdata/system/slippi/play.sh melee` | that script |
| 20XX | `/userdata/system/slippi/play.sh 20xx` | `/userdata/system/slippi/games/20XX.iso` |
| Project+ (Brawl Online) | `/userdata/system/pplus/brawlonline.sh` | that script |
| Project+ (Brawlback) | `/userdata/system/pplus/brawlback.sh` | that script |
| Project+ | `/userdata/system/pplus/offline.sh` | that script. It is the first of the party games, on top of the 60, and not in the list Online |

When a program has come or gone, run `forest update`, or `install.py online` from a PC, and then `lists.py on`. The entries become favourites once: take the mark away and it stays away. A file of yours in Ports with one of
these names is left alone, unless you install `online` with its program there: then ours takes its place, and yours comes back when `online` goes.

## Smaller discs: PS1 and PSP

`chd`

On the box:

```sh
cd /userdata/system/chd
python3 chd2_final.py psx convert      # psx or psp; waits while a game or a video runs
python3 chd2_final.py psx switch       # the menu starts the .chd files; the originals move aside
python3 chd2_final.py psx undo         # back to the originals
python3 chd2_final.py psx delete       # checks both again, then removes the originals. No undo after this
```

`convert` stops before less than 5 GB would be free. Then switch, try some, delete, and go on.

PS2 has a program of its own, `chd.py`, for `.iso` files: `chd.py convert` and `chd.py switch`. **It has no undo:** `switch` checks the new file again, and then deletes the `.iso`. The plain image
can be made from it again: `chdman extractdvd`.

## Smaller discs: GameCube and Wii

`rvz`

Needs Dolphin's own converter: put `DolphinTool.exe` and its folder `Sys`, from Dolphin for Windows (x64), in
`/userdata/system/dolphintool`. It runs under the Wine of the box. On the box:

```sh
cd /userdata/system/rvz
python3 rvz.py wii status              # gamecube or wii; also names the discs that are kept as they are
python3 rvz.py wii convert 40          # the next 40, or name the files; waits while a game or a video runs
python3 rvz.py wii switch              # the menu starts the .rvz files; the originals move to /userdata/rvz-originals
python3 rvz.py wii undo                # back to the originals
python3 rvz.py wii delete              # reads both again in full, then removes the originals. No undo after this
python3 rvz.py wii all 40              # all of that for one disc after the other, delete too. No undo
```

- **Discs to keep as they are** are in `rvz/keep.txt`, a name or pattern a line. It is made at the first run, with Melee, 20XX, Brawl
  and whatever is named Slippi or Patched: netplay and mods need the plain image. For a disc that is switched already: put it on the list,
  `undo`, `switch`. `status` names the discs it keeps and every
  line that fits no disc; look at it before the first `convert`. `delete` and `all` stop for a line of yours that fits none.
- An `.rvz` must give the SHA1 of the whole disc. A `.wbfs` or `.ciso` leaves out empty blocks, so it is unpacked first, which takes up to
  8.5 GB for a moment, and the `.rvz` is compared with that.
- `convert` stops before less than 15 GB would be free (`rvz_free` in the [settings](#settings)). Then switch, try some, delete, and go on.
- Two discs that would get the same name are left alone. A disc that fails is tried again after all others; `gamecube/failed.json` and
  `wii/failed.json` say why.
- After a cut of power, run the same step again. Do not run it together with `chd`.
- Nothing is lost: `DolphinTool convert -f iso` makes the plain image again.

## Faster game starts

Not a feature here, but worth setting on the box. Before each game Batocera puts the screen back to
"auto" and then into its own mode, so a 4K TV goes black twice. Name the mode the menu runs in and it does not switch: `batocera-resolution currentMode` says which, and
`batocera-settings-set global.videomode <that mode>` sets it. For example `1920x1080.120.00` on a TV with 120 Hz; do not copy that for another screen. On one box a Super
Nintendo game started in 8 seconds instead of 15.
