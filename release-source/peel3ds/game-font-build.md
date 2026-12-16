# Peel 3DS v0.2.0 · BananaOS game-specific shared font
The stock v0.2.0 binaries and driver remain untouched. Only a game with the UX/BX choice uses the opt-in r29 core pair.
The current font is reused from the already installed BananaOS archive and validated against its existing pinned digest.
No font ROM or new font asset is included in this source patch.

1. Obtain the matching [Peel 3DS v0.2.0 corresponding source](https://github.com/ievy3/Peel-3DS/releases/download/v0.2.0/Peel-3DS-v0.2.0-source.tar.gz).
2. Use its documented Ubuntu AArch64 build. In a fresh tree, set PEEL_PGO=1 and PEEL_CONFIGURE_ONLY=1 when invoking standalone/state/build-core.sh.
3. In the generated core-src tree apply banana-game-font-r29.patch with patch -p1.
4. Build the azahar_libretro CMake target. Retain this fixed library, then apply standalone/r25.2/dynamic-core-r25.patch and copy standalone/play-card/peel_dynamic.h into src/video_core/ before building the second variant, as in the upstream script.
5. The BananaOS wrapper supplies the private shared-font path only when a validated UX/BX selection is active. With no override, the regional NAND and legacy shared-font lookup remain unchanged.
