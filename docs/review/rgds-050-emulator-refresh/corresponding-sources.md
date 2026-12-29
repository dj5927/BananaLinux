# Corresponding source assets prepared for RG DS / Plus 0.8.0.50

These are the verified corresponding source assets for v0.8.0.50. All listed archives were prepared from pinned source and checksummed before packaging. No Retroid Duo firmware changes.

| Asset | SHA-256 |
| --- | --- |
| banana-rgds-050-libretro-corresponding-sources.tar | ca1c620640dd3474ea757c85121243d76cfe5d3aecb3cab0809c831b4cde77b6 |
| Kyuhachi-X-0.8.2-BananaOS-rgds-corresponding-source.tar.gz | 08702683bb55c59b782f7b7946905f99ea2f3fd880ef31e1fab60c37b5cf4868 |
| Peel-3DS-v0.3.4-source.tar.gz | bfcb61fe0f257174a094a63b86297ed5fa4718ee68c18a17105890f633343302 |
| banana-nanods-5.tar.gz | fd08968dfb1fc11015dedb04428d86923f683661fde32cbe1d64d74320665680 |
| gba-ds-1.9.6-banana-corresponding-source.tar.gz | 91601c470d43d3afd873231ac2c17c92e41254bf754d43d39142491afe586ee5 |
| easypsp-0.0.5-ppsspp-2.0.2-banana-corresponding-source.tar.gz | ae72449b990bbfc41ee2ff74c7eb5f31d06f9fd8095d266fdab5fc599f4be9f5 |

The 16-core bundle contains the pinned upstream archives and two Git snapshots (including exact submodules) and the build recipes. Each project retains its own license and notices, including non-GPL notices for the freely redistributable Spectrum ROMs in Fuse. The GBA DS patched binary applies the same F-key controls and its two launch routes are tested for both exact 1.9.1 and 1.9.6 stock pairs. The 149 entries represent companion displays, not a limit on runnable GBA games. NanoDS keeps the existing raw-save sharing gate. Test games or user save files are not part of the firmware update.

PPSSPP's source merge incorporates official v2.0.2 (facf1f401c5fe1cf56c66463352c80ec1f2f7419) into our previous EasyPSP 0.0.5 / PPSSPP v2.0.1 corresponding source. Preserves the BananaOS integration and leaves firmware auto-upgrade disabled. Native ARM64 binary and both board versions passed. The source archive contains the headless-only debug scale type corrections; packaged SDL executable is unchanged. Both boards' regular-file A/B updater tests passed. The additional QA-only AArch64 PPSSPPHeadless executable (SHA-256 343715f8965aefec7948061dd18f055659d4886f33654b991c22d2da34bf1333) passed cpu_alu, branch_link_ra and allegrex_encodings expected-output tests on both board root filesystems under QEMU (six passes, zero failed or missing). A QA-only ARM64 FriBidi link dependency was isolated from production, not packaged. These CPU checks are not a physical GPU or game-performance test.
