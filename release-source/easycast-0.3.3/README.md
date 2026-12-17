# EasyCast 0.3.3 offline BananaOS trial app

Apps > EasyCast 0.3.3 (BananaOS OTA). The firmware-owned tile disappears on
rollback but its data remains under /data/banana/easycast-ota/userdata.
The integrated Dreamcast 0.3.2 runtime and an independently installed EasyCast
Store app keep their own entry points and data. No BIOS, games or saves ship.

- Upstream release, compatibility, performance and notices:
  https://github.com/artmanul7/easycast/releases/tag/v0.3.3
- Source commit: b6ae933549ea1b6d91a37a828fe60f971552a838 .
- Matching source archive: easycast-0.3.3-gpl-sources.tar.gz,
  SHA256 290194a5c07080b0c96b101b475ab784a2c816af8a51381142ad9b54fb2e24ee .
- Original official binary archive shipped byte-for-byte as the OTA sidecar,
  SHA256 ac587b90ab92d553258f411127b017aee26f0effc7246aae06133b01e92a6335 .
  Flycast ELF SHA256: 8f34bc1f3a49b95eeaaa3862c9c940439e97ec6e63c345940daaf42a3ae36bfb .
- Retain official runtime licenses/notices. The staging wrapper leaves the
  optional Store updater out of the isolated installed tree; the stock ARM64
  emulator, graphics, media and input files are kept intact.
- Apply system/rootfs and install ui/assets/rnds/systems.cfg. On both device
  update packages include banana-easycast-0.3.3-bananaos-aarch64.tar.gz in the
  manifest and keep the prior 0.3.2 auxiliary archive. Boot only provisions
  data; no GPU module is loaded until the user starts the app.
