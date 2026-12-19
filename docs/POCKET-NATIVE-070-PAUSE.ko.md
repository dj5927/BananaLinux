# Pocket Native 0.7.0 — BananaOS pause menu
- 3DS Native uses the bundled 0.7.0 engine. There is no separate engine download.
- Put only the user-owned Linux ARM64 0.7.0 kit output in `roms/3ds/Pocket Native/`: title launcher `.sh`, `roms/<title-id>.3ds`, and `games/<title-id>/title.so`. Already built 0.7.0 kits do not need to be rebuilt.
- Legacy native directories and old kit links are no longer listed or launched. No ROM, compiled file, or save is deleted or migrated. New kits use `saves/<title-id>/`; the legacy save location is still present on the card.
- Home: select a 3DS Native game and press X for per-game and kit defaults. In game: press F to open the new pause menu. A selects, B goes back, L/R switch tabs, and left/right change values. On a supported dual-screen layout, the pause list is on the lower screen; a tap focuses a row and a second tap activates it. Single-screen fallback keeps the menu on the game panel.
- The performance and compatibility defaults are unchanged. The home menu's ALSA sounds are restored; the existing menu sound preference still applies.
- Engine code and font license notices come with the matching Pocket Native source archive. No proprietary game files are packaged.
