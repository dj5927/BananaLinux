# RG DS / RG DS Plus emulator refresh candidates

Based on firmware v0.8.0.49. This branch is work in progress, not an OTA release.
Retain existing launchers, two-panel display, menu, save directories and kernel.

Initial cross-build: 12 updated libretro packages plus Snes9x compiled for AArch64 / Cortex-A55.
The candidate objects were loaded via QEMU against both v0.8.0.49 board root filesystems;
25 mandatory libretro symbols, API version, name and extensions available for all 13.
That is an ABI check, not an assurance of game compatibility or frame rate.
The version pins and archive hash changes are in this branch; the three pre-existing
license-file hashes for Genesis Plus GX, Nestopia and SwanStation are unchanged.

Peel v0.3.4 offline repack and provisioning tests passed (see separate v034 review).
FBNeo low-spec remains pinned at 156ce7fea73a10b0baa808007e221856c7d36fc5, the latest
official low-spec release libretro-20261220; the default master branch is 59 commits
behind this pin. Switching to master would remove the established performance fork.
BananaSNES's new main branch commits are documentation/test harness only.
BananaDS and SuperDrastic's upstream firmware pins match our own; repository default
branch is older, not a valid update. RetroArch 1.22.2 and ScummVM 2026.4.0 are current
official releases. NP2kai, Beetle PCE Fast, Beetle NeoPop, blueMSX, DOSBox Pure,
BananaGBA and Mesen currently match their selected branch.
Other candidates including mGBA and N64 are still in build/validation.

Never infer release readiness from a version or symbol check. Test existing
in-game save paths, old states (when the engine supports them), input, rendering and
audio; keep proven previous binaries available for rollback.
