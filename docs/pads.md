# Pad profiles

## Wii games on a pad

`pads`

Set per game in `batocera.conf`; run on the box, with the controller awake and the name of the game's file:

```sh
python3 /userdata/system/pads/wii_games.py nunchuk "Super Mario Galaxy.wbfs"
python3 /userdata/system/pads/wii_games.py side "New Super Mario Bros.wbfs"
```

| Layout | Pad |
|---|---|
| `nunchuk` | Left stick moves, right stick points, RB shakes, LT is C, RT is Z |
| `side` | Remote held sideways, the d-pad turned to match |

`side` works with every controller. `nunchuk` uses a profile that Dolphin finds by the controller's name. `8BitDo Nunchuk.ini` comes along, for the 8BitDo Ultimate 2C; for every other
controller that is awake at that moment `wii_games.py nunchuk` makes one, from Batocera's table of its buttons: Xbox, PlayStation, Switch and the like. With a new controller run it once more while that one is awake, or it joins as a Remote without Nunchuk. It names those that have too few buttons for it (two sticks and two pairs of
shoulder buttons), or that Batocera does not know. Apart from the one that comes along they were tried only with recorded controllers. To make or change one yourself: Dolphin's own window (F1 in the menu, then Applications: Controllers > Emulated Wii Remote > Extension: Nunchuk) and save it.

Undo: delete the game's line in `batocera.conf`.

## Guitar

`guitar-pads`

For a guitar that shows up as "RedOctane Guitar Hero X-plorer". It has to be player 1: other pads off, guitar on before the
game starts.

| Game | Files |
|---|---|
| Guitar Hero II (PS2) | `pads/pcsx2/Guitar.ini`, and `SLUS-21447_2A6C845B.ini`, which uses it for this game alone, in the version sold in the USA |
| Guitar Hero 3 (Wii) | `pads/dolphin/Guitar.ini`, and one line in `batocera.conf`: `wii["<file name>"].use_pad_profiles=1` |

Star power: raise the neck, or the button across from the whammy bar. Frets, strum and Start were tried in both games with
a virtual guitar; no song has been played through yet. A guitar with another name: change `Device` in `Guitar.ini`. The list of guitar games is a part of `collections`.
