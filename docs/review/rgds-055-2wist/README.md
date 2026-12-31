# RG DS 0.8.0.55 - system-slot slimming and 2wist

This RG DS / RG DS Plus feature patch is built from the checksum-verified actual
0.8.0.54 OTA (not a version tag alone). Duo firmware is not modified.

- Removed built-in Kairo98, SwanStation, Mesen/Mesen-S choices and binaries.
  Legacy settings fall back to Neko Project II Kai, PCSX ReARMed, FCEUmm or
  Snes9x as appropriate. Existing user files are not deleted.
- PPSSPP 2.0.2 is the only PSP launch route. Old PSP overrides are ignored;
  shared EasyEmu assets and Dreamcast stay intact. The old executable is not
  extracted on fresh installs; previously installed data remains for rollback.
- Five exact offline installer archives move to /data/banana/offline-bundles.
  Their previous rootfs paths are symlinks so existing installers work offline.
  SHA-256 pins, first-install and rollback-safe staging preserve existing data. Peel uses the direct data paths for its runtime and separate font seed, preserving its strict no-symlink storage checks.
- Standard RG DS only: original 2wist v0.1.6 is staged, including its native
  dual-screen UI, assets, private graphics libraries, and original Store tile.
  Its upstream release explicitly targets the standard RG DS; Plus installation
  is not enabled without hardware evidence. No changes to system graphics drivers.
- The first screen uses the upstream app. ROM location: roms/ps2; BIOS:
  roms/ps2/bios. BIOS and game data must be supplied by the owner. No ROM or BIOS
  is included.

## Inputs and reproducibility

Use the original RG DS and Plus 0.8.0.54 OTA tar files and their receipt JSON,
the upstream 2wist ZIP, and a target-AArch64 banana-ui built from this branch.
Run tools/rgds055-package.py ota with --base, --work, --output, --upstream,
--ui and --board (rgds or rgds-plus). A new scratch directory is required.
The packer verifies every baseline asset and retains the exact kernel, DTB,
and 0.8.0.54 Tube runtime + verity payload. The rootfs must fit 512 MiB.

For clean full-image builds, provision the pinned offline input directory
(BANANA_RGDS_OFFLINE_DIR); the post-image hook seeds the empty B-slot region,
not the user data volume. The current candidate is an OTA patch, not a tested
new full SD image.

## Third-party source

2wist v0.1.6: https://github.com/ievy3/2wist/releases/tag/v0.1.6
Source tag commit: 2c37844911ec4d69c9377e4a688c66eec32277f0.
Official binary ZIP SHA-256:
caba23c31e2fb705d3b39d3e016443015663dcaf4a12f1ca59899d44ba9492bf
Official corresponding-source archive:
https://github.com/ievy3/2wist/releases/download/v0.1.6/2wist-v0.1.6-source.tar.xz
SHA-256: 9d54c444d33a97f6bdc835ed5059576e5620609d729e194c67705680ddd93010
Original GPLv3 and third-party notices remain in the package.
Do not distribute commercial firmware/BIOS or ROMs.

## Verification scope

Both board variants: staged every pinned file through an OTA tar fixture;
simulated empty B-slot first boot; confirmed retired cores are absent and
fallbacks exist. Standard RG DS: all official 2wist package bytes verified,
ARM64 menu --update-test passed in target userspace, existing synthetic
BIOS/save fixtures retained. BananaPlayer and GBA DS fresh offline seeds
passed, and EasyEmu fresh offline extraction retains Dreamcast and the shared
PSP controls template without unpacking PSP Old. The 2.0.2 binary is exact
to 0.8.0.54. Real RG DS graphics, controller, audio and game performance still
require hardware testing. No public OTA deployment is performed by this patch.