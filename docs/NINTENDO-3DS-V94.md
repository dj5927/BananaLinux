# Nintendo 3DS v94 opt1

The exact tested ARM64 binary is used. The runtime differs from v93 only in azahar; drivers, fonts and title overrides are unchanged. The published corresponding-source archive contains the assembled RF source, local overlays, vendored dependencies, tests and SDL headers.

Engine source commit: 7bf9556fe26936d8f3be5e566da8e55af342ae2f. Baseline tag v93-before-opt1: 1f9a6d132e7962ceeeed0b91b2de5de166aa68be. Existing CST revision identity is retained for bidirectional v93 state compatibility; actual new provenance is stored in BUILD-INFO and release metadata.

Rollback is selective: use the preserved v93 azahar or the original v93 runtime with the current UI/DLC/DSCore and a newer firmware version. Do not overwrite user settings or saves. pack-cia-runtime.py verifies the baseline93 runtime. Supply azahar-v93 instead of the opt1 binary to build the replacement runtime; the rollback proof reproduces every original runtime member. The reverse source patch is beside the forward patch. Release93 remains available. Reboot alone does not undo an OTA.

Build source: use a matching Buildroot AArch64 Cortex-A55 SDK from this firmware. CMake flags and target-library dependencies are recorded in tests/banana-opt1/configure-build.py. Configure ENABLE_SKULL_SA with the corresponding SDL2/SDL2_ttf/libdrm target libraries and native-headers/SDL2; build target skull-sa with Ninja. Full source retains GIT-COMMIT archive metadata and licenses.

Runtime validation: eight QEMU cases with original93 cross-load in both directions, native CIA update/DLC regression,52 generated shader modules, sanitizer DRM/stream tests. Device FPS, physical panel presentation and game-specific visual behavior remain to be measured.
