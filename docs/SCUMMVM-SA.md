# ScummVM (standalone)

1. Copy the game's original data files to their own directory under `roms/scummvm`.
2. In that same directory create an empty file named for the title, ending in
   `.scummvm` (for example, `Beneath a Steel Sky.scummvm`). Refresh the library.
3. Select the title in ScummVM. The launcher automatically detects the game from
   the directory. To select a specific game instead, write one ScummVM game ID
   (such as `sky:sky`) on the descriptor's first line.

The game uses the upper screen and BananaOS controls use the lower
touchscreen. Select the keyboard or mouse tile to switch input modes. The
mouse area behaves as a touchpad: move by dragging; tap to left click; use
the left/right buttons for explicit clicks. Use Save/Load for the game's
native dialogs (when supported), Menu for ScummVM's menu, or F+Start to exit.

Configuration: `/data/banana/scummvm/scummvm.ini`. Saves:
`/data/saves/scummvm`. Startup/runtime log: `/data/banana/logs/scummvm.log`.
The emulator ships without game files.
