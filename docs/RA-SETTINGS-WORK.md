# BananaOS native libretro settings v95

Game-list X retains existing rows and adds game-specific settings for libretro engines. Other systems > Emulators exposes the same native page for platform/core defaults. Standalone DuckStation and official PICO-8 keep their existing settings. No RetroArch menu is started.

The six tabs cover picture, sound, controls, startup, installed-core options, and reset. Core categories/values come from the installed library (V0/V1/V2 and localized variants). Older FCEUmm/FBNeo require a private synthetic/empty content metadata load; no user game is loaded and no frame is executed. Metadata runs in a time-limited child and is cached by core build/language.

Defaults use /data/banana/ra-settings/defaults/<system>/<core>.json; game overrides use the normalized full ROM path hash under games/<system>/<core>/. Explicit game values win over defaults. Existing platform frontend defaults remain synchronized. Unedited scopes keep the original launch path. Launch overlays are private /run files; manual cfg/opt/rmp and save files remain intact. A failed multi-file default edit restores prior contents.

Validation: installed option catalogs from 21 ARM64 cores; backend behavior and real-launcher integration; native UI on host and ARM64 at 640x480 and 1024x768. Only the emulator/hardware boundary is stubbed in launcher integration. Physical handheld gameplay is not part of automated validation. Package validation covers exact v94 updater apply/switch on both slots and boards, compressed root hashes, userdata preservation, and ARM loader.

Rollback: v94 full OTA and baseline sources are retained. This release includes a reverse source patch and baseline-root-files.tar.gz for the changed preexisting root files. To publish a forward rollback, restore those six files from the chosen board baseline, omit the three new helper/build-info files, set a higher version, and repack through the existing OTA pipeline. Existing native profiles can remain in /data; v94 launchers ignore them. The v94 3DS runtime, DLC helper, DSCore, kernel/DTBs, and RPG addon are unchanged.

[88%] Implementation and final native builds validated. Preparing v95 OTA from exact v94 assets; publication/live checks remain.
