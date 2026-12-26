# Where the labels of the controls picture come from

Read from the configuration and the code of Batocera 42 and of the emulators. Paths starting `generators/` are under
`/usr/lib/python3.12/site-packages/configgen/`. In `mapping.json` a button is named by its place: `south`
`east` `west` `north`, `l1` `r1` `l2` `r2`, `l3` `r3` for a pressed stick, `select` `start` `home`, `dpad` `lstick` `rstick`. What is printed there on each controller is in `forest/families.py`.
"Printed" in the table below means an Xbox pad or an 8BitDo Ultimate 2C.

## The pad
In `es_input.cfg`: a = east, b = south, x = north, y = west, pageup = l1, pagedown = r1, l2, r2, l3, r3, select, start, hotkey = home.

Beside `buttons` an entry may have: `also`, for another emulator or core; `with`, for the console's own controller, on which every button is what it is there; `without`, for a controller that lacks a button: where
Batocera puts it then (`dolphinControllers.py`: L2 and R2 on L and R; `libretroControllers.py`: Z of the Nintendo 64 on L).

## Evidence by emulator
| Systems | Where | Notes |
|---|---|---|
| All libretro | `generators/libretro/libretroControllers.py:112-168` | RetroPad A/B/X/Y = printed B/A/Y/X, same for every player. Left stick doubles as d-pad (`:194-202`) except n64, dreamcast, 3ds. `common.rmp` has no button remaps |
| megadrive, megacd | `libretroConfig.py:374-375` device 513; core `libretro.c` DEVICE_PAD6B | 6-button pad |
| mastersystem, gamegear | `libretroConfig.py:422-423` device 769 | A=1, B=2 |
| snes | `libretroConfig.py:308-326` | More than 2 pads: port 2 becomes a multitap (257) by itself |
| dreamcast | `libretroConfig.py:363-366` | Standard pad on 4 ports |
| psx | `libretroConfig.py:343-359` | Device 1, digital pad. 517 = DualShock |
| c64 | `libretroOptions.py:127-205` | "jump": printed B is up. Esc = Run/Stop, PageUp = Restore |
| amiga500 | `libretroOptions.py:382-425,497` | Right stick is the mouse; left stick is also analog mouse/joystick ("both"), so it is left off the card |
| n64, RetroArch | core `emulate_game_controller_via_libretro.c`; core options file line 181 (alt-map False) | Printed B and Y do nothing alone; RT held turns A/X/B/Y into C buttons |
| n64, Mupen64Plus | `/usr/share/batocera/datainit/system/configs/mupen64/input.xml`, `defaultInputList` | Batocera's own choice. Printed B is C right and Y is C up; all four are on the right stick |
| others libretro | input descriptors in each core's public source | nes, gb, gba, snes, atari*, lynx, pce, picodrive, prboom |
| gamecube | `generators/dolphin/dolphinControllers.py:196-245` | LB and RB both = Z |
| wii | `dolphinControllers.py:59-77` | No Nunchuk, no shake by default |
| ps2 | `generators/pcsx2/pcsx2Generator.py:606-725` | Home alone = Analog button (`:704`) |
| psp | `generators/ppsspp/ppssppControllers.py:106` | LT, RT nothing |
| 3ds | `generators/azahar/azaharGenerator.py:27-81`; `/usr/share/evmapy/3ds.azahar.keys` | Right stick = stylus (and C-Stick at the same time), R3 = tap |
| nds, melonDS | `generators/melonds/melondsGenerator.py` (joynum `:53`) | Player 1 only. Left stick, right stick, LT, RT, L3, R3 nothing |
| nds, core `melonds` | its `input.cpp` and `libretro.cpp`: `desc`; `melonds_touch_mode` Joystick (`libretroOptions.py:1058`) | What Batocera 44 takes. Right stick is the stylus, R3 taps, RT changes the screens, LT is noise for the microphone, L3 the lid |
| nds, core `desmume` | its `libretro.cpp`: `desc`; `libretroOptions.py:1021` | What Batocera 42 takes. Right stick is the stylus, RT taps, R3 changes the screens, L3 is noise for the microphone, LT the lid |
| jaguar | `generators/bigpemu/bigpemuGenerator.py:43-97` | LT+R3/X/Y/B/LB/A/RB = 0/1/2/3/7/8/9 |

Core maps come from the cores' public source, not from the exact builds in Batocera.

## Hotkeys
`/usr/share/evmapy/hotkeys.keys`, player 1's pad only. "home" is what `es_input.cfg` calls `hotkey`; on many a pad that is Select.
home+plus quit, +A menu, +X save state, +Y load state, +B reset, +up/down slot, +left rewind, +right fast forward,
+minus quick panel, +RB controls (both from `quick-panel`; RB is Translate for Batocera, if its `ai_service_enabled` is on),
+LB screenshot, +LT swap screens, +RT screen layout, +L3 next disc, +R3 hide bezel.

| Emulator | Works |
|---|---|
| RetroArch | quit, menu, save, load, slot, fast forward, reset, screenshot. Rewind only where `rewind=1` is set for the console, and never on n64, psx, dreamcast, sega32x (`libretroConfig.py:76`). No next disc |
| Dolphin | quit, save, load, slot |
| PCSX2 | quit, menu, save, load, slot. No fast forward or reset |
| PPSSPP | quit, menu, save, load, slot, fast forward, rewind |
| Azahar | quit, menu, reset, screen layout, swap screens. No save states |
| melonDS | quit only |
| Mupen64Plus | quit, pause (its "menu"), save, load (`generators/mupen/mupenGenerator.py:20-24`) |
| BigPEmu | quit, menu, save, load; RT+Y fast forward |
| Others | quit (sdlpop also menu, save, load, reset) |

Screenshot is a system one, so it works in every emulator.

## Worth knowing
- **Wii games need a layout for a pad.** Without one a pad is a bare Remote: no Nunchuk, no shake, and in games that are held sideways the d-pad points
  the wrong way. `pads/wii_games.py` sets one per game: [pads.md](pads.md). "Sideway + Nunchuk" (`in`) also turns the Remote sideways. `.ni.` in the
  name of a file gives the Nunchuk too, but no shake (`dolphinControllers.py:116-142`). Games with Classic Controller support: `controller_mode=cc`. Games
  that need real motion stay poor on a pad. The picture for the Wii is that of the game's layout
- **DS in melonDS has no touch on a pad.** Batocera has no `nds` file in `/usr/share/evmapy`. One of your own, `/userdata/system/configs/evmapy/nds.keys`,
  with the content of `/usr/share/evmapy/3ds.azahar.keys`, puts the stylus on the right stick and a tap on R3; the picture shows both only with that file. In RetroArch the core itself has them
- **The players are fixed before a game starts**, from the controllers that are awake then. `controller-check` asks for one and starts the game with it
- **GameCube:** the big A is on printed B, and B on printed A. `gamecube.alt_mappings_1=1` (to `_4`) in `batocera.conf` turns that round
  (`dolphinControllers.py:408-422`); the picture does not know of it
- **PlayStation:** the digital pad. For a game that needs sticks: `psx["<file>"].controller1_pcsx=517`
- **PS2:** two players. `ps2["<file>"].pcsx2_multitap=4` for more. Home alone is the Analog button, so a combination with home may change that
- NES, GB, GBA, SNES, DS and 3DS follow Nintendo's places: printed A is the console's B, right for the thumb and opposite to the print. On a Nintendo pad both are the same
- PC Engine III to VI appear only in the 6-button mode, so the picture shows I and II. Atari 5200: Fire 1 is on B. Doom: Fire is on Y

## Four pads
- Each emulator loops over the pads with the same map, so players 2 to 4 match player 1; not on DS and PSP, which have one player. Hotkeys: player 1 only
- Pads of the same name do not clash: RetroArch and PCSX2 use the pad's number, Dolphin counts equal names (`dolphinControllers.py:434-439`)
- GameCube, Wii, N64, Dreamcast: 4 players. SNES: a multitap by itself with three pads or more
- The order is the menu's: a slot saved in its controller settings, else the order in which the pads woke up. The menu writes it into the command line of the
  launcher (`-p1index`, `-p1name`, `-p1devicepath` ...) before its game-start scripts run, and every generator loops over the players in that order

## Not sure, and so without a picture
`"sure": false` in `mapping.json`: Doom, Mr.Boom, Steam itself, Moonlight, ports. The Steam games (`steam/<name>`) show the games' published layouts for an Xbox pad.
