# GBA DS 1.9.6 RG DS / Plus update candidate

Upstream v1.9.6: https://github.com/kyannon/gba-ds/releases/tag/v1.9.6
commit 340da4873f0ede03f943a937a79f63cc8465ac1e; stock package SHA-256
5b13bb7c0f1548773a4deb2188f0ad5c201ce585d750d724aba516dbcea8f75a.
Upstream reports 149 supported games with second-screen data. This does not imply
that all language variants are supported. No commercial game or BIOS is packaged.

The existing release-source/gbads/banana-standard-hotkeys-191.patch applies cleanly.
It was applied in the exact new source before compiling against upstream's mGBA
pin 143adf5aa2a60c6036810b0cd72445e13d74b0e6 with its documented speed patches.
Use upstream scripts/mgba-options.sh (MGBA_OPTS and mgba_patch) and a cross
AArch64 CMake configuration, then make CROSS=<toolchain-prefix> MGBA_SRC=<source>
MGBA_BUILD=<static-build> SDL_PREFIX=<target-SDL2> OUT=<build-output>
OPTFLAGS="-O2 -mcpu=cortex-a55". For runtime, use the supplied Debian/Buildroot
compatible SDL2 headers and the exact BananaOS RG DS .49 SDL2 shared library.
The byte-stripped candidate SHA-256 is
dd0fa2637c7fefddbd8039d406826d7c1d41f822eb3b17c5e6d86e47a5eb3e57.

Both prior board rootfs QEMU invocations report GBA DS 1.9.6; the repository GBA
stress ROM reached 180 frames with SDL dummy audio/video and the patched hotkey
mapping (`fps l2`, `fast_forward_toggle r2`, `save_state r`, `load_state l`).
This is not a physical dual-screen performance test.

The firmware matches exact stock launch script and binary digests for both 1.9.1
and 1.9.6 before using a corresponding patched firmware binary. Modified/newer
apps use the normal Store launcher. Offline seeding updates a stock 1.9.1 app
transactionally only when user modifications will not be overwritten, retains
custom states, preferences, patches, overlays and unknown files, and preserves a
pre-upgrade snapshot in Store data `.gbads-before-1.9.6`. It never reinstalls an
intentionally removed app, and recovers an interrupted directory swap. In-game
saves stay in their existing locations. The snapshot is not a live save directory.
Both official ZIP fixture tests and exact hotkey-pair tests pass.
