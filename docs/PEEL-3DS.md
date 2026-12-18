# Peel 3DS on BananaOS
- From BananaOS 0.8.0.5, games on the Nintendo 3DS shelf use Peel 3DS unless you explicitly choose another emulator. **Apps → Peel 3DS (BananaOS)** opens its own library.
- The firmware includes the pinned v0.2.10 AArch64 package. The first start validates and extracts it locally; it does not require Wi-Fi.
- The normal BananaOS data resolver supplies `saves/3ds/azahar/nand` and `saves/3ds/azahar/sdmc`, using the legacy Azahar location when still authoritative. This is emulated 3DS NAND, not the handheld's OS storage. Peel shares only these two directories, inside a private mount namespace shared by the library, its management tools (including CIA installation), and its games. No copying or migration by this app; the existing 3DS session lock prevents overlapping writes.
- Peel's native preferences, mods, cache and save states remain in `peel/`. Do not carry save states between the emulators. Back up the shared in-game data before trial use.
- The integrated build is pinned by BananaOS, not Peel's in-app updater. A separately installed upstream copy and its tile are not replaced.
- RG DS Plus is the upstream target; ordinary RG DS remains experimental. [Official v0.2.10 release and corresponding source](https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.10).

- From the Nintendo 3DS game list, press **X → Emulator** to choose Lizahar3DSEN or Peel 3DS for that game. Change the default in **Other systems → Emulators → Nintendo 3DS**, which also opens each emulator’s own global settings. The 3DS X menu opens the selected emulator’s native game profile. Peel uses the same SD-card and relative-path profile as its app, including **F → R** Quick Settings on a direct launch. The Apps entry is built in and does not require boot-time Store registration.

Peel v0.2.10 bundles the r35net.1-0210 cores. GPU geometry shaders are on by default and can be turned off per game under Advanced. The library tile provides Peel-specific backup and plugin features.

## Upstream 0.2.10

Includes the offline Sharkive cheat database (disabled by default), download resumption, save recovery and geometry fallback changes. Older 0.2.9 treats active built-in codes as ordinary codes; disable them before downgrading. Mesa, save-state and shader-cache formats are unchanged.

## Upstream 0.2.9

Both cores compile GPU geometry shaders in the background and use CPU geometry while a shader is not ready. The packaged pixel-art app artwork replaces the default upstream artwork; separately installed apps and custom tiles are left alone. The Mesa driver, shader-cache and save-state formats are unchanged.

## Upstream 0.2.8

Local wireless, independent per-screen brightness, borders and media plus fewer cutscene texture copies. The upstream author tested wireless on RG DS Plus; RG DS and multiplayer across physical handhelds are not validated by this integration.

## Previous 0.2.7 notes

- Fast-forward retains video clock control. The selected multiplier is a ceiling, not a guarantee.
- **X → Controls → Fast-forward audio → Normal speed** is experimental and requires restarting the game. Use **Y** for a per-game choice. The existing default follows emulation speed.
- **F → Y → Performance Advice** in the Peel library reviews frame gaps, audio interruptions and temperatures after a run of at least one minute at normal speed and fixed resolution. The optional GitHub QR previews a short issue draft; it does not submit it.
- Standalone right-stick arbitration, stylus handoff, menu sound fades and decrypted CIA error reporting are updated. Ordinary RG DS physical behavior remains unverified.
- As in 0.8.0.8, the integrated wrapper leaves the original launch routes and profiles intact and does not enable the stock menu-memory trimming helper on the fork.
