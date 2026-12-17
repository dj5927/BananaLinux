# Peel 3DS v0.2.7 integration

- [Official 0.2.7 prerelease and corresponding source](https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.7), tag commit cc38f16.
- AArch64 ZIP SHA-256: `17a9050e8e9f8296cdf883971c2d8561265156f2ef5e67c7f71c4850ae0df578`.
- Matching source tar.gz SHA-256: `06589fcba70d182fdda1c72f8befecc327a0136cb102764265188ff83e623b24`.
- Stage unchanged official ZIP with `tools/stage-peel-offline.py ROOTFS ZIP` after installing the updated integration wrapper. Do not ship the superseded v0.2.4 ZIP in the new rootfs; an existing v0.2.4 under /data is retained, verified and still qualifies for the offline fallback.
- Preserve official notices and use the matching complete source archive with a binary release. Neither boot image nor device data is modified by the standalone overlay.
- Official r34 fixed/dynamic cores keep the old save-state format, per-game UX/BX, and only the specified NAND/SDMC directories are privately mounted. Stock/fork launcher choices, emulator selection, and existing user files remain as before.
