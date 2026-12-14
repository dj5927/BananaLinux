# Yabadabadoo for BananaOS, ARM hard-float

This separate ARM32 libretro and BananaFront runtime does not replace the normal ARM64 frontends. No BIOS is provided. The launcher accepts user-provided Saturn BIOS files in the SD/data BIOS folders; saves and states are deliberately separate from Pirry. The legacy Pirry remains the default.

* Yabadabadoo upstream commit: https://github.com/ProRapSuperstarOriginalMaster/Yabadabadoo/tree/953bca61e7d211bdc0428c3cbbebe184a92eb8ea
* BananaFront begins with the source pin and Buildroot patch series from this tag. Apply the extra `bananafront-armhf.patch` to the resulting source. The release's standalone source archive contains the final BananaFront and Yabadabadoo source trees used for the binaries.
* Use an Ubuntu Noble ARM hard-float GCC 13 cross toolchain with matching ARMHF development libraries (libdrm, ALSA, zlib and glibc). For Yabadabadoo run `make -C yabause/src/libretro platform=miyoomini` with the ARM hard-float compiler commands on the path. This enables the ARMv7 SH-2 dynamic recompiler.
* For BananaFront run `make device` with ARM hard-float `CC` and `AR`, set `A55_CFLAGS="-mcpu=cortex-a55 -marm -O2 -D_TIME_BITS=64 -D_FILE_OFFSET_BITS=64"` (plus the sysroot include paths), and point `A55_DRM_CFLAGS` to the ARMHF libdrm headers. Use the corresponding ARMHF runtime libs, plus the ARMHF loader. No system-wide driver or libretro ABI change is needed.
* Ubuntu source package and version records are included separately with the bundled runtime for glibc, GCC runtime, libdrm, ALSA and zlib. Source archives are hosted on Ubuntu's official package archive.
