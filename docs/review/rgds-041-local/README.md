# RG DS / RG DS Plus 0.8.0.41 local trial qualification

This is an OTA-only incremental build from the *published* v0.8.0.40 per-board artifacts, not a new factory SD image or a clean Buildroot build. Source implementation and tests are at e1e85518d6567ebda8ccc46ddc4154284bf6a6ce; the release commit changes VERSION to 0.8.0.41 and records qualification only.

## Inputs and reproducibility

- RG DS .40 asset SHA-256: f478eceb8d21190282ea91cc09c9a35031a97579c5ed05bc679adc1050ea9ef1
- RG DS Plus .40 asset SHA-256: 1691027a644ef8b3926e4ae16c196a67b0f5f00a27fbdc3f39ece72737c9f551
- Exact base source commit: 0f21e283e8273b6b252a1c05f1b72703c41034b2. Overlay source commit: e1e85518d6567ebda8ccc46ddc4154284bf6a6ce.
- banana-ui: local GNU AArch64 GCC/G++ 13.3.0 (Ubuntu 24.04), make -j3 CC=aarch64-linux-gnu-gcc CXX=aarch64-linux-gnu-g++ CFLAGS="-O2 -mcpu=cortex-a55" CXXFLAGS="-O2 -mcpu=cortex-a55" banana-ui; ARM pkg-config libs freetype2, libdrm, zlib, alsa. Stripped target SHA 2b1c83a76f3585e32a2d5a602f94aa4f365aa6d353f28cbe95c2b95d993db2cf.
- BananaFront: upstream pin 1e087ab262b0eacf093eb20a7061b620ce7d7e43, archive SHA 1a045224f69bf52d471e5d20f9647769524fc6201718b4de80dfa091e43a6ed1. Applied the 18 lexically ordered patches in buildroot/patches/bananafront, built device with AArch64 GCC 13.3, -mcpu=cortex-a55 -O2, ARM libdrm/ALSA/zlib, and VERSION set to the pin. Stripped target SHA 77f44191a5df2629d24b17237cf6d986600baff69dbb794d5894adc6bc6b59f9.
- NanoDS: repository banana-nanods-4.tar.gz SHA ecb3330fc65ab8bb3b5f4204cd458642a08dc9adc8a46ab585a4784d352230bd, applied package patches 0001–0004. CMake AArch64 cross-compiler GCC/G++13.3, Release, DSPERATE_TUNE=-mtune=cortex-a55, DSPERATE_VERSION=0.9.2-BananaOS, tests/headless/Wayland off, achievements/net/hardening on, Vulkan headers enabled (no libvulkan dependency), JIT/NEON default on. Stripped target SHA 449b185adcf0ead73d964676d2aed81411b7190bc7ec2ceb9235e92efbce8fce.
- FBNeo: source and build recipe under buildroot/package/libretro-fbneo, upstream low-spec pin 156ce7fea73a10b0baa808007e221856c7d36fc5, source archive SHA f880bbe78e3836a8df4997fadbe68ccbb7f8dfd25bb5d8c88b2e75e5aae11603. Bootlin GCC14.3 Cortex-A55, profile=performance, platform=unix, HAVE_NEON=0, USE_CYCLONE=0, 1234 objects. Prior ARM no-ROM ABI/init-deinit evidence on both stock board sysroots. The final verified core, hiscore.dat and all three notices are packaged together. License terms and corresponding source are pinned in the recipe.

Preserved each original kernel, DTB, sidecar, all unrelated filesystem bytes/metadata/symlinks, and the exact .40 offline Peel archive (SHA e939d57d941f164796292bbd3a03dfeb4d5c4167787f70469127b34d49fcae52) and the existing legacy Pocket Native executable (SHA e62f3259ff356d31b3d0978ae085818ee837b03d4bda88042e57526d89665e38).
Only 23 listed runtime/metadata paths changed (5 new), including version. Recompressed with zstd level 8, 262144 block size, all-root, and independently extracted and compared every file/mode. The 512 MiB slots are not resized.

## Outputs

- RG DS rootfs 503205888 bytes SHA b8d4158e013e72fde0ab1b6bd3f9e559488598e4274bd8692961075af4757dd3; OTA SHA acdb4f1f56cd1d73018ec80d871c59ef1618b4f7672ab64409964a16fe5c8a11, 11972 other files unchanged.
- RG DS Plus rootfs 503246848 bytes SHA d5b9429934cb8b0abef2d1f05f4045c6253bf70b7a181f72763783ba06c2294d; OTA SHA fb2e4df747bc3940922b849f2c56a5c93986328290c3fa997d13fb15bc3b7a91, 11965 other files unchanged.

## Verification

- Exact ARM loader dependency resolution of all four candidate binaries against both full packaged roots.
- 64 ARM standalone-style assertions per board (both 640x480 and 1024x768, both en and ko). Includes X/F+X settings roundtrip for EasyRPG/MKXP and reference/stock menu protections. NanoDS ARM startup help exercised.
- Actual shipped updater run with regular-file A/B slot models for both boards in both directions, verify kernel/DTB/rootfs writes, corrupt package rejection, timeout rollback, unchanged old slot and mock saves/settings/data. No actual device written.
- Both exact candidate kernels booted in QEMU virt over a private GPT SD file, two TCG CPUs, no network, verified slot A squashfs and observed rcS start/slot A/bananad ready. This is a synthetic virtual board, not physical U-Boot or handheld validation. The A/B test separately verifies both slots. Kernel smoke script SHA-256 a670fd77acb4353f96bae3ea48576457bcfd5f9eae10526012417f9cf8de7f99; A/B fixture harness SHA-256 55c0325a4ffe568bc4e295a7bc2af2ad249c122df788e502682fc374d45bcf05.
- Focused source-level raw save, pad input and route checks passed. Historical broad headless CI remains red (61 FAIL output lines on e1e8551, reduced from 109 on published baseline), so not claimed as a full green suite.
- No physical handheld boot, speed, game play, all-save compatibility or legacy save migration is claimed. Only compatible native save formats share safe locations; unsupported battery formats and instant states remain separate. This is a prerelease/trial, not a stable channel change.
