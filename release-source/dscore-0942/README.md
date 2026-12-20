# DSCore 0.9.4.2: BananaOS trial integration

This update builds on BananaOS 0.8.0.32. The exact edited engine source and cross-build instructions are in the companion source archive of this release. The underlying DSCore commit is kleinrein/rgds-core 787ed820367073970283552255ba72a5d5e0ed5b (v0.9.4.2). SHA256SUMS pins the stripped engine and UI outputs as checked before OTA packaging.

Build the Banana UI using the normal AArch64 UI Makefile and ALSA=1. The standalone engine and its headless companion sit next to one another as usr/libexec/banana/dscore/dsperate and usr/libexec/banana/dscore/rgds-twin, respectively. The run-nds/run-dscore launcher and settings helper use the existing BananaOS emulation and settings routes. The code is not a libretro plugin. The optional third-party analog cheat catalogue is not redistributed, and no user ROM, state or save is included.

Rewind capture is disabled for the trial to reduce memory and avoid background snapshot work during fast-forward.

The old DSCore registry key remains retired; the new opt-in token is dscorelatest. This maintains legacy migration behavior while preserving old files. The kernel, partition layout, battery settings, default NDS engine and stable OTA selection are unchanged.
