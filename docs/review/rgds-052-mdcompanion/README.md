# RG DS / RG DS Plus ? MD Companion 0.71 Korean integration

- Upstream: https://github.com/MDCompanion/md-companion/releases/tag/v0.71
- Exact source: c1d8febddb533263c611ef526bc58881ff707be0, GPL-3.0-only.
- The upstream release lists experimental BananaOS ARM64 support and enhancements for 104 games. Support depends on the game and ROM edition; the additional panel is not guaranteed for every ROM. Upstream documented only simulated RG DS/Plus testing.
- New optional MD Companion (SA) choice for Mega Drive global and per-ROM settings; the existing default stays PicoDrive. The native dual-panel owner takes both panels without a BananaFront/RetroArch lease. Native F/Select and F+Start are preserved.
- Apps -> MD Companion (BananaOS) opens its own library. It reads /data/roms/megadrive and the optional SD2 megadrive directory. A selected MD shelf ROM uses existing native app Opened event with the exact file descriptor.
- Korean common menu and settings labels use the built-in display translation table and Pretendard OFL fallback for Korean glyphs. Some game-specific content and hints remain English. This does not translate the original games.
- Save root: /data/saves/megadrive/mdcompanion (saves and own subdirectories). Separate emulator-native format; no auto migration or conversion of existing .srm or state files. Old versions ignore the missing SA core and retain their existing default core.
- Native runtime pinned archive is on /data/banana/runtimes/mdcompanion-071-kr, provisioned from verified .52 OTA extra, offline. Keep the downloaded OTA until first app launch succeeds. Existing .51 Pocket Native and Tube runtime payloads unchanged with .52 version gate reuse.
- Native binary and source: release asset banana-mdcompanion-0.71-kr-aarch64.tar.gz and MDCompanion-0.71-KR-BananaOS-source.tar.gz. The latter includes the complete modified upstream source, locked vendored Cargo dependencies, font/OFL and original license/notices.
- Exact ARM64 program: 0f83713e210faf9f5ab3859deda713b9dd01008bbcdab1501399266d628098ee. Separate rootfs package 512 MiB A/B layout and existing non-root assets retained. Physical game/input/audio/dual-panel performance remains unverified.

## Verification
- Native release build succeeded, ARM64 binary loaded with the exact .51 userspace for each board.
- Banana UI global and X per-ROM MD SA choice persisted in both 640x480 and 1024x768 headless ARM64 fixtures.
- Tube .49-.52 fresh provisioning and cache reuse passed eight board/version fixtures.
- Both ROM launch tests on actual target ARM64 userspaces passed: two dimensions, UTF-8 file name with spaces and quotes, 120 frames, unchanged synthetic ROM.
- 26 native menu images rendered across 640x480 and 1024x768; sample game and display panels visually inspected for Korean glyphs and layout. Dynamic slot/date labels and some game-specific text may remain English.
- Both board MD and Pocket Native 0.7.5 fresh OTA provision and cached reuse passed.
- All four regular-file A/B apply, corruption rejection and trial rollback directions passed; both rootfs images fit 512 MiB. Physical hardware has not been tested.
- All dynamic library relocations also passed with LD_BIND_NOW=1 in both exact target userspaces.
- Source bundle SHA-256: defa69981ea9d8cbfa46ae9e101fbc5f4045dded1456592a75929a36cd838c3f.
- Runtime bundle SHA-256: ef80e556fccb4ab9426989c552126708690edb81218a1949745d467feb96f17a.
