# Changelog

## 0.7.1 (2026-12-27)

- `menu-theme`: what you type in the menu can be read: the search, a new name, the password of the Wi-Fi. It was cream on white
- `menu-theme`: a thin line at the side of a list shows how far down you are, and goes when you rest. The name on a tile without a logo can be read on a bright picture too
- `collections`: Surprise Me has a sharp picture of its own over its entry, and the dice on its tile no longer touch the words
- `quick-panel`: a controller that was awake while another one was set up in the menu could hear nothing in the next game after the panel had been open
- `quick-panel`: the last step of the volume arrives also when the sound server is slow; the last minute of the sleep timer is seen over an open panel; "Controller 2 can join" also comes when one game follows another at once; with large text nothing runs into the hints
- `quick-panel`: over Kodi, Kodi's own panel no longer opens behind it. Home alone still opens that one
- `collections`: a game that you took out of a list stays out after `forest remove` and `forest back` too, and while its list is not chosen. The star that you took from an online game stays away as well
- `collections`, `game-saver`, `achievement-sync`: one sign that does not belong into a console's list, such as a bare "&", no longer takes the whole console out of the lists, the screensaver and the achievements
- `collections`: with many thousand games the menu is closed for a shorter time when the lists change
- `game-saver`: a box on which no video can be used shows the pictures, and does not ask for the videos all night. Descriptions in Japanese, Chinese and Thai go on in the next line
- `game-start`, `game-close`, `quick-panel`: a very long name is written smaller before it is shortened, and one in Japanese, Chinese or Thai goes on in the next line. Until now some were cut through, in `steam-games` too
- `steam-games`: a game with a name of more than 200 letters no longer keeps those after it out of the menu
- `controls-card`: a Wii game with `#` or `=` in its name gets the picture of its own layout
- Your year in games: all large numbers are written alike, the scales of new and old games no longer stand in their own words, and an evening counts although the disk was full for a while
- `chd` (PS2): games stay in the collections and keep their entry and their play time when the menu saves its list late; no .iso is deleted when a game begins meanwhile; a full disk no longer cuts settings short; only one copy runs at a time
- `chd` (PS1, PSP), `rvz`: a disc whose converted file has gone, or that was replaced before the switch, is done again and not passed over for ever

## 0.7.0 (2026-12-26)

- `quick-panel`: a controller that goes off in a game pauses it, and the panel says whose. It counts only if somebody plays with it, or if it is the last one. `forest set controller_off "play on"` leaves the game alone
- `quick-panel`: who switches a controller on after the start gets a word for it, and "Restart with 2 Players" starts the game again with everybody, from the same spot where quitting saves
- `game-close`: the page says how long you have played, and what time it is
- `game-saver`: rests when nobody looks. After four hours without a press, or with `batocera-phone-remote` 1.0.2 or newer while the TV is off, there are no more videos, only a dim clock on black that moves from place to place. Until now it played all night (`forest set screensaver_rest`)
- `quick-panel`, `chd`, `rvz`: ask Kodi on one line that stays open between their questions. Kodi 21 can crash when a program connects or hangs up in the moment it announces something: the panel did both with every step of the volume, the converters every five seconds
- `quick-panel`: a second entry beside an online game, such as "Slippi Skins", counts as one too and is not held
- `quick-panel`: a stick of a PlayStation controller that trembles at rest no longer counts as moved, which could keep home + minus from opening the panel
- A battery that is low is amber on the controls picture and in the panel too

## 0.6.1 (2026-12-26)

- `forest remove`: the menu comes back with the theme's own look. Until now it kept ours until its next start; only the logos of four lists still do
- `forest remove`, typed while the menu's file manager was open and never carried out because the box went off, is forgotten with the next change. Until now that could still remove all of Forest later
- `forest` says what it waits for. "Not done yet" sounded as if something had gone wrong
- `quick-panel` and `song-card` start also when their log cannot be written, on a full disk for instance
- Your year in games: at some screen sizes the last column of points kept a trace of what was there before
- The guide: how to leave the menu's settings, and how to take everything off in one line

## 0.6.0 (2026-12-25)

- **Your year in games:** a show in full-screen pages, in Ports: how much you played, the most played, the big day, what kind of player you are. A log on the box writes down from now on what is really played; of the time before only what is sure is shown. The number one stands in a world of its own kind, in the colours of its cover, and then comes up close, with what the box knows of it, whatever game it is; of the other pages those that say the most of the year are picked. A game that writes down more can add to its page (`extras/`)
- **Installing without a PC:** one line in a terminal on the box, with a list to choose from. The new command `forest` says what is on, updates, adds, removes and goes back; a change that is cut off is undone
- `menu-theme`: `setup_es.py on` keeps an untouched copy of the theme by itself, and `off` puts it back. Folders of your own in the theme come back too, also after an update of the theme
- **Your settings:** 12 or 24 hours, the order of a date, the letters on the controls picture, each list by itself, where the menu opens, darker hours and more, all in one file: `forest set`
- Every controller that Batocera knows: which button is which comes from its own tables. Where the hotkey is Select, Select + R1 opens the quick panel
- **The controller that you hold:** the controls picture draws an Xbox, PlayStation, Switch, 8BitDo, GameCube or N64 controller, that of player 1, with what is printed on it. One that nobody knows for sure is drawn plain, with places in place of letters. The quick panel's and the menu's hints follow. `forest set pad` chooses another
- `controls-card`: N64 and DS with the emulators that Batocera itself takes
- `menu-theme`: the words on a console's page can be read on any artwork; games and lists without a logo show their name; a larger description, more room for the facts, a brighter ring round the chosen tile; Batocera's notices in the same font
- `menu-theme`: `scenes.py` puts a scene of each game behind its logo, in place of a cover on which the title stands already
- `menu-theme`: the video behind the list of consoles keeps its shape: a wide one was a quarter too narrow
- `menu-theme`: "Video off" and the other delays hold for the Nintendo DS too: the theme had one of its own for a few consoles
- `collections`: All Games, Favorites and Ports in the lettering of our lists. Continue Playing and All Games no longer show their name in plain letters behind the logo
- **Starting and Closing:** five kinds of letters that move while a game starts, each with an ending of its own when it closes; one of them, or another one each time: `forest set letters`. Around Christmas, at New Year and in October there are letters for the season
- `game-start`: a page for every game while it loads, with its logo over a dark scene of it. Nothing loads later for it. The online games, Surprise Me and Your Year in Games stand over their own pictures
- `game-close`: a long name has two lines. RetroArch misses a quick press of the quit buttons now and then: the page presses them once more, where the game stayed before
- `controls-card`: the hotkeys show the buttons as they look on the controller, and the picture comes softly over the page before it
- One size for all small text, 26 px at 1080p, and nothing on a page is smaller
- **Settings in Batocera's own menu:** color, text size, motion, letters, sounds, clock and more under User Interface Settings > Theme Configuration, without a keyboard
- **Sounds for the games menu:** six quiet kinds to choose from, off as it comes: `forest set sounds mist`
- **Less motion, larger text:** `forest set motion less` stops all that slides, bounces and goes round; `forest set text large` makes the panel, the notices, the screensaver and the menus a fifth larger
- `controller-check`: asks in every console, also in those without a picture
- `SECURITY.md`: what a Batocera box lets everybody in the network do, and what Forest does. An update no longer goes back to an older version, or over a line that anybody can change
- `collections`: without lists named "Best of ..." Surprise Me and Party Games take your favourites, else what is rated well, else all. Party games of your own go into `party-own.json`. The menu opens on the last games only if you want
- `online` and `guitar-pads` are features of their own. A file of yours in Ports with the name of one of our entries is left alone
- `game-saver`, `song-card`, `menu-theme`: the setting of the menu that each needs is set by the installer and comes back when it goes. `menu-theme` no longer needs `collections`
- `game-saver`: shows pictures on a box that has no videos, and the games of your lists when all consoles are hidden
- `quick-panel`: home and Start quit a game again after the first controller went off and came back. Batocera no longer hears it then; now any controller can
- `quick-panel`: finds Kodi in the main menu on screens of any shape; over Kodi it shows only what is there: no sleep timer without Fen Light
- `pads`: a Wii profile for every controller with two sticks and four shoulder buttons
- `achievement-sync`: 30 more consoles
- `install.py`: without a name only what is on the box, or on a new one what is recommended; `--all` for all
- **Your colour:** the green of everything can be another: `install.py --accent blue`, seven presets or your own. Cards, panel, screensaver, the menu's theme and the pictures of the lists follow
- `THIRD-PARTY.md` lists what others made, with its licence; forms for reports and ideas; the pictures of the documentation are new and show free games
- `game-saver`: comes also after the box's clock was put back
- `forest.json`: two programs that write at the same moment no longer lose each other's change, and a damaged file costs no setting: it is kept as `forest.json.broken`
- `unlocked`: a GameCube or Wii game started from Party Games keeps its saves on its own card, as was always meant. Until now Dolphin passed over that line, and what a party unlocked could end up in your own saves
- A DualShock 4 is called "PlayStation" on the controls picture, no longer "Controller"
- `game-saver`: the line at the bottom is your own: up to three parts in `/userdata/screensaver/line.txt`
- Other screens: the screensaver keeps its shape on every one, from 4:3 to 21:9, and uses the room that is left; the artwork of a Steam game is no longer stretched. At 1920×1080 all is as before
- `steam-games`: Steam games as entries of their own, added and taken out by themselves, with a loading screen over Steam's windows
- `steam-games`: the loading screen ended itself now and then, when any program on the box ended just as it looked. Steam's windows were to be seen then, and a quit was lost
- `rvz`: discs whose unused parts were taken out no longer end in "the bytes differ": they are packed again with larger blocks
- `menu-theme`: no slices of a fourth line under a game's description
- `game-close`: the page shows the game's logo and "Closing". The picture grows dark while the emulator closes, and goes out like an old TV when the menu is there. A name such as "Last Story, The" is written as one says it
- Made for Batocera 43 and 44 too; 44 was tried in a virtual machine. The panel and the song card come up there, a game with a hook of ours starts, a held game is not black behind the panel; a game is seen under the launcher's new name, the keys that quit it are found in their new file, and
  `achievement-card` writes down itself which game it was
- `quick-panel`, `song-card`: started as services, which Batocera's menu can switch, and no longer from `custom.sh`, which Batocera 43 does not read any more. An update takes the old lines out
- `controls-card`: a picture for each of 13 Steam games, by the name of the entry; two more wait for the rest of their buttons
- `controller-check`: asks for a controller for Steam games too
- `quick-panel`: shows the controls of a Steam game
- `game-saver`: Start on a controller starts the game that is shown
- `game-saver`: shows which controllers are awake, with the battery of those that tell it
- `game-saver`: the game's logo in place of its name, where there is one that can be read on the dark page
- `game-saver`: between two videos the screen is empty: the shadow of the frame comes and goes with the picture, where an empty box jumped from one shape to the next, and the player's logo stays away
- `game-saver`: a video whose sound is longer than its picture fades out too, instead of ending at once
- `chd` (PS2): an `.iso` that was replaced after it was converted is kept, and none is deleted before its `.chd` was read again and is on the disk: a cut of power could cost both
- `chd`: stops before less than 5 GB would be free; one odd `.cue` or name no longer ends the run for all other discs
- `chd`, `rvz`, `collections`, `menu-theme`: wait for each other before they change the menu's lists
- `collections`, `menu-theme`: the menu comes back even when the program is killed while it is closed
- What has to change in the menu is done while it is closed once, and a menu that has only just started is waited for: it did not hear the word to close, and the change was left undone
- `unlocked`: the Wii of the party games is made only where 1 GB stays free, so that games can save; N64 games start as they are when the port of the codes cannot be closed to the network
- `quick-panel`: a panel that hangs gives the controllers back, also in the menu and over Kodi; buttons let go while the sticks moved no longer count as held; the clock follows a new time zone
- `achievement-sync`: goes on after the clock of the box was wrong
- `pads`, `collections`: Wii games with `=` or `#` in their name

## 0.5.0 (2026-12-23)

- README with a feature list and pictures; how each feature works moved to `docs/features.md`
- `game-close`: quitting a game shrinks its last picture to a card with its name, and slides back to the menu when that is there
- `game-saver`: a screensaver in the look of Kodi's: a game's video in a frame, its description, how far you are, the time, how warm it is, and a line of your own
- `achievement-sync`: how many achievements you have in each game, from RetroAchievements itself, also for GameCube, Wii, PS2, PSP and DS
- `collections`: Continue Playing, the menu's list of your last games with a name and logo of its own; the menu opens on it
- `achievement-card`: remembers how many achievements each game has, for the screensaver
- `unlocked`: games started from Party Games have everything unlocked, with a save of their own
- `collections`: Project+ as an entry of its own, without the internet, with its own pictures and first in Party Games
- `collections`: Party Games keeps its games when the consoles' folders are missing for once
- `quick-panel`: the sound of a game that runs in a space of its own stops too while the panel is open

## 0.4.0 (2026-12-22)

- `collections`: a fourth list, Online: Slippi, Project+ with Brawl Online or Brawlback, and 20XX, with their own pictures. They are favourites from the start
- `quick-panel`: over those games it does not hold or mute anything, and has no Save and Load
- `collections`: a list with no game in it is not shown
- `collections`: `remove` keeps what the owner had written about the online games
- `quick-panel`: Kodi opens from the list of consoles too, where B opens a window; no press goes out once a game has started

## 0.3.0 (2026-12-22)

- `rvz`: GameCube and Wii discs to `.rvz`, in rounds or one after the other, with a list of discs to keep as they are
- `chd` and `rvz`: also change what Party Games, Guitar and Surprise Me remember, and collection lines that start with `./roms/`
- `chd`: only the ending of a path changes in the game list, also in names with `&apos;`
- `chd` and `rvz`: `delete` keeps an original that a list still names; a game list that is only half written is not touched; a game's own `.keys` and `.cfg` go along; `switch` fails when the menu did not reload

## 0.2.1 (2026-12-22)

- everything that moves goes at the pace of the screen (120 pictures a second on this TV), and leaves fast first, as in Kodi
- `menu-theme`: the system list moves in 250 ms instead of 500
- `menu-theme`: `launch_es.py on` starts games without the menu's zoom, which held each start for 0.75 seconds and each return for 0.6
- `quick-panel`: the controls picture fades in and out, and is drawn before it is asked for; after it a held game is seen again beside the panel
- `quick-panel`: a page with Kodi's name while the menu backs out of everything, and Kodi is chosen only when the main menu is there
- `sleep-timer`: the notice slides in and out like the song card
- `achievement-card` comes in from the right edge and no longer crosses the song card
- `song-card`, `achievement-card`: no look at what runs while the card moves
- the controls picture takes the place of "Turn on a controller" at once; the two pages lay over each other for a moment

## 0.2.0 (2026-12-22)

- `controller-check`: a game that starts with no controller awake asks for one, and then starts with it
- the controls picture shows who is player 1 to 4, and warns when the guitar is player 1 in another game
- `achievement-card`: how many achievements the last game has, and how many are new today
- `collections`: Party Games, Guitar and Surprise Me in the system list, and the command `surprise`
- `menu.ask` sends a game's path as plain text, also with odd characters
- `quick-panel`: home + minus opens a panel in games, in the games menu and over Kodi; home + RB shows a game's controls
- `sleep-timer`: 15, 30 or 60 minutes, with a notice one minute before; then the game quits and the box stays on
- `install.py --undo` ends the running program of `quick-panel` and `song-card`

## 0.1.0 (2026-12-22)

First version. The add-ons that were on the box as loose scripts, in one place:

- `controls-card`, `song-card`, `menu-theme`, `pads` and `chd`
- a shared module for colours, fonts, timing, windows and what runs
- `install.py` with `--check`, `--undo`, `--off` and `--on`
- `song-card` has an off switch
- `controls-card` no longer needs the Games add-on of Kodi
