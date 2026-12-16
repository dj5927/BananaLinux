# Peel 3DS 0.2.3 integration

The BananaOS 0.7.54 test images embed the unmodified [upstream AArch64 ZIP](https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.3).
Install it with `tools/stage-peel-offline.py ROOTFS ZIP`; remove the older 0.2.0 ZIP and obsolete Banana-specific `font-core-r29/` from the staged rootfs. The versioned old user runtime on /data is left untouched. The unmodified corresponding upstream sources and SHA-256 list are attached to the release.

BananaOS X > 게임 폰트 > UX/BX selects the previous verified bytes through the official r29 shared-font loader. The launcher stages those bytes once under Peel's private sysdata/fonts; it rejects a conflicting reserved name instead of replacing it. Only the current game's launch is overridden. Default delegates to Peel's native per-game selection, which is never edited by this launcher. Lizahar3DSEN and shared NAND/SDMC are unchanged. Use a cold launch after changing the font; savestates can restore earlier font state.
