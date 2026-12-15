# Yabadabadoo for BananaOS, ARM hard-float

This separate ARM32 libretro and BananaFront runtime does not replace the normal ARM64 frontends. No BIOS is provided. The launcher accepts user-provided Saturn BIOS files in the SD/data BIOS folders; saves and states are deliberately separate from Pirry. The legacy Pirry remains the default.

* Yabadabadoo upstream commit: https://github.com/ProRapSuperstarOriginalMaster/Yabadabadoo/tree/953bca61e7d211bdc0428c3cbbebe184a92eb8ea
* BananaFront begins with the source pin and Buildroot patch series from this tag. Apply the extra `bananafront-armhf.patch` to the resulting source. The release's standalone source archive contains the final BananaFront and Yabadabadoo source trees used for the binaries.
* Use an Ubuntu Noble ARM hard-float GCC 13 cross toolchain with matching ARMHF development libraries (libdrm, ALSA, zlib and glibc). For Yabadabadoo run `make -C yabause/src/libretro platform=miyoomini` with the ARM hard-float compiler commands on the path. This enables the ARMv7 SH-2 dynamic recompiler.
* For BananaFront run `make device` with ARM hard-float `CC` and `AR`, set `A55_CFLAGS="-mcpu=cortex-a55 -marm -O2 -D_TIME_BITS=64 -D_FILE_OFFSET_BITS=64"` (plus the sysroot include paths), and point `A55_DRM_CFLAGS` to the ARMHF libdrm headers. Use the corresponding ARMHF runtime libs, plus the ARMHF loader. No system-wide driver or libretro ABI change is needed.
* Ubuntu source package and version records are included separately with the bundled runtime for glibc, GCC runtime, libdrm, ALSA and zlib. Source archives are hosted on Ubuntu's official package archive.

Build the ARM hard-float speaker EQ plugin from this tag's `ui/src/eq/pcm_banana_eq.c` and `eq.h` using the same ARMHF sysroot: `arm-linux-gnueabihf-gcc -O2 -DPIC -fPIC -shared -Wl,-z,defs -o libasound_module_pcm_banana_eq.so pcm_banana_eq.c -lasound -lm`. Install it under the private runtime's `lib/alsa-lib/`. The two ALSA configuration files are used only by the ARM32 launcher. They keep the standard ALSA routing and change the EQ plugin to the matching architecture. This does not change Bluetooth support.

For 0.7.32, also apply `bananafront-armhf-options.patch` **after** `bananafront-armhf.patch`. It adds the private host's audio buffer callback, up to 12 libretro input ports with Saturn multitap enabled, host menu routing and state notifications. The SH-2 interpreter-only time slice, disabled HLE BIOS and CPU engine controls, and developer-only controls are not exposed in this build.

For 0.7.33, apply `banana-scsp-dsp.patch` to the pinned Yabadabadoo source. It routes the existing SCSP DSP interpreter into the existing fast-mixer sound engine only if the experimental option is on and the game has written an active DSP program. The unchanged default is off. DSP-enabled states use a separate subdirectory and preserve interpreter data in SCSP chunk version 5. In-game saves remain shared between DSP modes.

0.7.35 also converts the legacy mixer’s byte-addressed RBP to the DSP interpreter’s seven-bit page index. The exact on-device test core was reused; no temporary launcher or forced DSP selection ships.

In 0.7.36 also apply `bananafront-armhf-hotkeys.patch` after the two private frontend patches. Controls when BananaOS owns the menu, and the private frontend fallback otherwise, use F+R1/L1 for state save/load and F+L2/R2 for the FPS display and fast-forward.

For 0.7.38 apply banana-vdp1-framebuffer-state.patch after the audio
patch. It saves both logical VDP1 framebuffers in an optional V1FB
state-tail chunk. Older snapshots are still readable, but cannot
recreate framebuffer contents that were never serialized.

For 0.7.40, apply `banana-vdp2-cram-mode0.patch` after the VDP1
patch. It mirrors palette writes to both physical banks in VDP2 CRAM
mode 0, retaining the values after a mode switch, and marks both banks
dirty. Modes 1/2 and the save-state format are unchanged.
