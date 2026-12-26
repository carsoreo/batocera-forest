<!-- head -->
<p><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/brand/batocera-forest-lockup-on-dark.svg"><img src="docs/img/brand/batocera-forest-lockup-on-light.svg" alt="batocera-forest" width="285" height="50"></picture></p>
<!-- /head -->

Add-ons for [Batocera](https://batocera.org), the system that turns a PC into a retro game console. Pause a game, see its controls while it
loads, and find something for a group.

[Install](#install) · [Every feature](docs/features.md) · [Changelog](CHANGELOG.md)

![The games menu with the lists Guitar, Online, Party Games, Surprise Me and Continue Playing](docs/img/hero.webp)

## What you get

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/pause.webp" alt="The quick panel of a paused game, and its sleep timer"><br>
      <b>Pause the game</b><br>Home + minus opens a panel and the game stops. Resume, save, load, volume, sleep timer, quit. When a controller goes off, the game waits.</td>
    <td width="50%" valign="top"><img src="docs/img/buttons.webp" alt="A drawn controller with the buttons of the Super Nintendo on it"><br>
      <b>Know the buttons</b><br>While a game loads, you see your controller with that console's buttons on it.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/controller.webp" alt="A picture that says Turn on a controller, press home"><br>
      <b>Controller check</b><br>If no controller is on, the box asks for one before the game starts.</td>
    <td width="50%" valign="top"><img src="docs/img/party.webp" alt="The list Party Games in the games menu, with four drawn controllers"><br>
      <b>Party Games</b><br>Games for three and four players in one list. 38 GameCube, Wii and N64 games start from it with everything unlocked, on a separate save.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/img/steam.webp" alt="The controls of a Steam game: crafting, menu, action, use tool"><br>
      <b>Steam games like the others</b><br>Each one you install gets a tile and a loading screen, and quitting leads back to the menu. 13 have a picture of their controls.</td>
    <td width="50%" valign="top"><img src="docs/img/colors.webp" alt="Pages of the games menu in blue, rose, violet and amber"><br>
      <b>Your color</b><br>Green, seven others, or your own. The menu, the lists and the panel follow.</td>
  </tr>
</table>

There is more: a show of your year in games, a screensaver made of your games' videos, achievements, the song that is playing, profiles for Wii games and guitar controllers,
and smaller disc files. The [feature reference](docs/features.md) has all of it.

## Install

On the box, in a terminal (F1, then Applications > xterm), or from another computer over `ssh`:

```sh
curl -fsSL https://raw.githubusercontent.com/carsoreo/batocera-forest/main/setup.sh | bash
```

Pick what you want from the list. Afterwards, `forest` shows what is installed, `forest update` gets the newest version, `forest color blue`
changes the color, `forest set` shows [what else you can choose](docs/features.md#settings), and `forest remove` uninstalls. Files it replaced come
back. More in the [installation guide](docs/install.md).

## What it needs

- **Box:** a PC (x86_64) with Batocera, the X11 image, and 60 MB free on `/userdata`
- **Batocera:** 42, in use every day. 44 was tried in a virtual machine, without a TV and real controllers. Its own Kodi, 21.3, now and then crashes at the start there, also without Forest; the second start works. 43 is written for, but not tried
- **Screen:** 1920×1080, up to 120 Hz. Other shapes, 4:3 to 21:9, are drawn and looked at, but not on such a TV. No upright screens
- **Controller:** any that Batocera knows. Used every day: 8BitDo Ultimate 2C, and a GameCube controller on a Mayflash adapter. The others were tried
  only with recorded ones
- **Menu theme:** [es-theme-retrofix](https://github.com/20GotoTen/es-theme-retrofix), "RetroFix" in the menu's own list, for the colors of the menu and for opening Kodi from the panel

## Good to know

- Party Games looks for games it knows and in your own lists named "Best of ...". Without such lists Surprise Me takes your favorites, or what is rated well.
- Games start unlocked only in the versions it knows, mostly the American ones. Achievements are off in those games.
- Steam, Moonlight, Flatpak programs and online games keep running under the panel. They cannot be paused.
- Save and Load appear only where the emulator has save states.
- The controls picture knows Xbox, PlayStation, Switch, 8BitDo, GameCube and N64 controllers. Another one is drawn plain, without letters.
- No games, no BIOS files and no online programs are included.
- Everything on a Batocera box runs as root, and as it comes the box is open to everybody in your home network: [SECURITY.md](SECURITY.md).

<!-- family -->
## One living room, one look

Each one works without the others.

<table>
  <tr>
    <td width="56" align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/brand/batocera-forest-on-dark.svg"><img src="docs/img/brand/batocera-forest-on-light.svg" alt="" width="32" height="32"></picture></td>
    <td width="840"><b>batocera-forest</b><br>Pause, controls, party games and one look for the games menu of Batocera. You are here.</td>
  </tr>
  <tr>
    <td width="56" align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/brand/kodi-forest-theme-on-dark.svg"><img src="docs/img/brand/kodi-forest-theme-on-light.svg" alt="" width="32" height="32"></picture></td>
    <td width="840"><a href="https://github.com/carsoreo/kodi-forest-theme"><b>kodi-forest-theme</b></a><br>The same look for Kodi, on the TV and on a mobile device.</td>
  </tr>
  <tr>
    <td width="56" align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/img/brand/batocera-phone-remote-on-dark.svg"><img src="docs/img/brand/batocera-phone-remote-on-light.svg" alt="" width="32" height="32"></picture></td>
    <td width="840"><a href="https://github.com/carsoreo/batocera-phone-remote"><b>batocera-phone-remote</b></a><br>A page for your phone that starts a game or a movie by name, and controls the TV.</td>
  </tr>
</table>
<!-- /family -->

For 8BitDo controllers in the empty slots of a GameCube adapter there is [gcfill](https://github.com/carsoreo/gcfill).

## License

[MIT](LICENSE). The font, a changed Inter, is under the [SIL OFL 1.1](forest/fonts/OFL.txt). The games in the documentation's pictures are free ones:
[µCity](https://github.com/AntonioND/ucity) and [Tobu Tobu Girl Deluxe](https://github.com/SimonLarsen/tobutobugirl-dx). All credits are in
[THIRD-PARTY.md](THIRD-PARTY.md). Not affiliated with Batocera, Valve or any maker of consoles or games. Want to add something? See
[Contributing](CONTRIBUTING.md).
