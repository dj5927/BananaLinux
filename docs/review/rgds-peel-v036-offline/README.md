# Peel 3DS v0.3.6 RG DS / Plus (BananaOS 0.8.3.6)

- Source: https://github.com/ievy3/Peel/releases/tag/v0.3.6, commit `e594a0adfcc55c84c5d944321ec47571651196da`.
- Official RG DS ZIP: 68,608,890 bytes, SHA-256 `279d207f4253bab836f4d8d4fefed19b92bca05b7285358d9c9d522b5545e450`.
- Corresponding source: https://github.com/ievy3/Peel/releases/download/v0.3.6/Peel-3DS-v0.3.6-source.tar.gz, SHA-256 `9578969305b922a9405474280dd3d84b081910e97291ff3181ac46bb26d827e8`.
- Reproduce: `python3 pack-offline-peel.py OFFICIAL_ZIP rgds-opengl-0.3.6-files.json OUTPUT_ZIP`.
- Reviewed offline seed: 65224303 bytes SHA-256 `a101da286674262aa2a29d54acbb67e6476d3e6f955c1f6337d2652f532e8af1`. Same reviewed 47 upstream filenames, nine changed files, generated original BananaOS art and source notices.

The built-in RG DS/Plus offline integration remains OpenGL-only, with no proprietary Vulkan blob, driver module, CIA helper, stock art or user data. The independently installed official Store Peel package can use upstream's experimental Vulkan where its driver/kernel are compatible; this integration does not claim Vulkan testing or change GPU modules. The new v0.3.6 direct home menu path uses library --start to preserve per-game resume/cheats/profile, while integrated shared save namespace and explicit profile or prior version fallback remain.

Firmware version is 0.8.3.6 on RG DS/Plus only; artwork, Tube, MD Companion, Pocket Native, offline bundle staging and A/B OTA layout are retained. Previous Peel runtime v0.3.4 and user saves are retained when intact. Source archive accompanies release; this package is not an official Peel ZIP. Physical game performance remains unverified.

## 0.8.3.6 combined release: 2wist 0.1.9 (RG DS standard only)
- Official release https://github.com/ievy3/2wist/releases/tag/v0.1.9, commit 71fa1ee. Binary ZIP 24,082,619 bytes, SHA256 3c516681de958235086adf90c7332fe3ebba567a28877aa94fbc2576cccd2140. Full corresponding source 190,689,728 bytes SHA256 28ea727acc46dd19ba593ec4553182c64e9829041bbddcf8a5732625560526f5. Exact release files and Ed25519 signature separately verified.
- Standard-only offline manifest pin retains unchanged official UI/tile and runtime; v0.1.6 existing install updates via verified original updater unpack/validate/switch, lock and pending/ready/previous recovery. Save/BIOS/config paths preserved. Unknown or newer versions and an in-progress transaction are not overwritten.
- Tests on actual upstream 0.1.6/0.1.9 ZIPs: fresh, idempotence, pending, upgrade, rollback via original tile and no downgrade, user file sentinel preservation. ARM64 loader and headless menu update-test on RGDS userland passed. Real RGDS PS2 performance unverified.
- Peel 0.3.6 exact RG DS/Plus offline install, previous fallback and direct launch dispatch tests passed; ARM64 loader verified library, frontend and core for both boards.