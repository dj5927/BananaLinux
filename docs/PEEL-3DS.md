# Peel 3DS on BananaOS
- From BananaOS 0.8.0.5, games on the Nintendo 3DS shelf use Peel 3DS unless you explicitly choose another emulator. **Apps → Peel 3DS (BananaOS)** opens its own library.
- The firmware includes the pinned v0.2.4 AArch64 package. The first start validates and extracts it locally; it does not require Wi-Fi.
- The normal BananaOS data resolver supplies `saves/3ds/azahar/nand` and `saves/3ds/azahar/sdmc`, using the legacy Azahar location when still authoritative. This is emulated 3DS NAND, not the handheld's OS storage. Peel shares only these two directories, inside a private mount namespace shared by the library, its management tools (including CIA installation), and its games. No copying or migration by this app; the existing 3DS session lock prevents overlapping writes.
- Peel's native preferences, mods, cache and save states remain in `peel/`. Do not carry save states between the emulators. Back up the shared in-game data before trial use.
- The integrated build is pinned by BananaOS, not Peel's in-app updater. A separately installed upstream copy and its tile are not replaced.
- RG DS Plus is the upstream target; ordinary RG DS remains experimental. [Official v0.2.4 release and corresponding source](https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.4).

- From the Nintendo 3DS game list, press **X → Emulator** to choose Lizahar3DSEN or Peel 3DS for that game. Change the default in **Other systems → Emulators → Nintendo 3DS**, which also opens each emulator’s own global settings. The 3DS X menu opens the selected emulator’s native game profile. Peel uses the same SD-card and relative-path profile as its app, including **F → R** Quick Settings on a direct launch. The Apps entry is built in and does not require boot-time Store registration.

Peel v0.2.4 bundles both r31 cores. GPU geometry shaders are on by default and can be turned off per game under Advanced. The library tile provides Peel-specific backup and plugin features.
