# RG DS / RG DS Plus emulator refresh 0.8.0.50

Based on firmware v0.8.0.49. The assembled OTA candidates passed both board A/B update and rollback validation. The source and assets are prepared for v0.8.0.50.
Retain existing launchers, two-panel display, menu, save directories and kernel.

Initial cross-build: 12 updated libretro packages plus Snes9x, mGBA and both N64 cores compiled for AArch64 / Cortex-A55.
The candidate objects were loaded via QEMU against both v0.8.0.49 board root filesystems;
25 mandatory libretro symbols, API version, name and extensions available for all 16.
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
N64 Mupen64Plus-Next (8623e490a8773fcb6c10f424cebbdb0ac44e88ea) and ParaLLEl (0df2a09102b143a6863ae433ef0d1229426ae255) built and passed both board ABI checks with the existing GLES runtime. The Mupen64Plus-Next archive SHA-256 is 8a1221f45668effab37a0d1cf70585e8eb5b0402637c1dafbed9b6893f0c3533; ParaLLEl is 82abb35d6413c6218c2a8d4560fbf49cc3bf927b6c29775f9bb1ffbfe8309cd0. Physical GPU rendering, frame pacing and old N64 state loading remain unverified.

mGBA: 0756cfb071bf1031b60777cfa02efa360a015c32; fixed audio DMA offset.
The source archive SHA-256 is c4364e8f998c265d6af75362185ffb55cd2903aa2b951d86e2bee8b0d21034f8.

ARM64 ROM test on the exact .49 RG DS root: BananaNES, FCEUmm, Nestopia, gpSP, and mGBA
all loaded the repository stress ROMs and ran 180 frames with video/audio. Each candidate loaded
its own core's .49 state and completed a new state round-trip. FCEUmm's state grew from 13,837 to
25,351 bytes; backwards loading by the former binary was not claimed. In-game save paths are unchanged.
These are synthetic homebrew tests, not a broad commercial game compatibility or performance guarantee.

Never infer release readiness from a version or symbol check. Test existing
in-game save paths, old states (when the engine supports them), input, rendering and
audio; keep proven previous binaries available for rollback.

The additional QA-only AArch64 PPSSPPHeadless executable (SHA-256 343715f8965aefec7948061dd18f055659d4886f33654b991c22d2da34bf1333) passed cpu_alu, branch_link_ra and allegrex_encodings expected-output tests on both board root filesystems under QEMU (six passes, zero failed or missing). A QA-only ARM64 FriBidi link dependency was isolated from production, not packaged. These CPU checks are not a physical GPU or game-performance test.
Firmware rollback switches the OS slot, not shared save data. Prefer normal in-game saves before updates and rollback; reverse save-state compatibility is not guaranteed.
