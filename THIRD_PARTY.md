# Third-party parts

BananaOS's original code is under the MIT license in [LICENSE](LICENSE), except where a file or component specifies separate terms. Third-party components and downstream changes to those components retain their applicable licenses.


## BananaOS 한국어판 배포 고지 / Korean Edition distribution notices

이 문서는 구성 요소의 출처와 소스를 찾기 위한 안내입니다. BananaOS 자체 코드의 MIT 라이선스가 함께 배포하는 에뮬레이터, 드라이버, 폰트에 적용되는 것은 아닙니다. 각 구성 요소의 원래 조건이 적용되며, 아래의 확인되지 않은 항목은 재배포 허가나 소스 제공이 확인됐다는 뜻이 아닙니다.

This section indexes the provenance and source locations for the Korean Edition. Each bundled component retains its own terms. An upstream or base source link is not a substitute for the source corresponding to a modified binary.

### 공개 릴리스 및 확인 범위 / Releases and verification scope

- [v0.5.3.6.83 정식판 / stable release](https://github.com/dj5927/BananaLinux/releases/tag/v0.5.3.6.83) · [v0.5.3.6.93 시험판 / test release](https://github.com/dj5927/BananaLinux/releases/tag/v0.5.3.6.93)
- 두 버전의 소스 태그와 런타임 매니페스트를 확인했습니다. 아래의 3DS 및 EasyEmu 아카이브는 SHA-256을 매니페스트와 대조한 뒤 파일 목록과 포함된 고지를 확인했습니다. 이 확인은 모든 기종의 풀 이미지나 OTA 전체에 대한 검증은 아닙니다.
- The runtime archives below were hash-checked against their tagged manifests and inspected for file names and bundled notices. This is not an audit of every file in every device image or OTA package.

### 에뮬레이터 및 그래픽 런타임 / Emulators and graphics runtimes

| 구성 요소 / Component | 출처·라이선스·소스 / Origin, license and source |
|---|---|
| **Nintendo 3DS: Azahar SA (Citra/Azahar contributors)** | [Azahar, GPLv3](https://github.com/azahar-emu/azahar/blob/master/LICENSE.txt). The stable v83 manifest selects the published [r19 runtime](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.65/banana-nintendo-3ds-r19.tar.gz); see the [r19 source archive](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.65/banana-nintendo-3ds-r19-corresponding-source.tar.gz). The v93 test distribution uses a different runtime, also named r19. Its [BananaOS patches](https://github.com/dj5927/BananaLinux/tree/v0.5.3.6.93/system/nintendo-3ds/patches) include save-state menu behavior and headless CIA installation. The old r19 archive is **base source only for v93**, not the complete source of the newer binary. |
| **Mesa PanVK and support libraries** | The inspected r19 archives include Mesa license notices (`panvk/MESA-LICENSE.txt`, MIT and SGI-B notices), plus separate copyright files for libcap, libudev and the Vulkan loader. See the [published PanVK 26.3.1 source archive](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.65/banana-nintendo-3ds-panvk-26.3.1-driver-source.tar). |
| **PSP: PPSSPP 1.20.4 / EasyPSP** | Henrik Rydgård and PPSSPP contributors; the EasyPSP integration is by artmanul7. GPL v2 or later per the runtime notice. See [EasyPSP source branch](https://github.com/artmanul7/easypsp/tree/easypsp) and the [upstream source and license assets](https://github.com/artmanul7/easypsp/releases/tag/v0.0.1). The inspected EasyEmu archive includes `licenses/psp/PPSSPP-LICENSE.txt` and its third-party notice. The upstream links here record provenance; we have not verified that they reconstruct every downstream PSP binary in the published images. |
| **Dreamcast: Flycast / EasyCast** | flyinghead and Flycast contributors; EasyCast integration by artmanul7. GPL v2 or later per the runtime notice. The BananaOS build applies the [EasyCast CHD fix](https://github.com/artmanul7/easycast/commit/2ccc6d3a99ace1df382b19d735861bc290e91faf); see the [published corresponding-source archive](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.77/banana-easycast-chd-v77-corresponding-source.tar.gz). The EasyEmu archive includes `licenses/dreamcast/Flycast-GPL-2.0.txt` and third-party notices. |
| **EasyEmu graphics stack** | The [EasyEmu 0.5.3.6.39 archive](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.77/banana-easyemu-0.5.3.6.39.tar.gz) contains patched SDL 2.32.10 (zlib license), Vulkan loader 1.4.359 (see the included loader notice), the Mali kernel module based on [mali_kbase](https://github.com/ROCKNIX/mali_kbase/commit/39da994bb6fc8819e5e8c1873907dd21d17e53c1) (GPL-2.0), and the proprietary Arm Mali g29p1 userspace driver from [ROCKNIX/libmali](https://github.com/ROCKNIX/libmali). The archive carries Arm's `Mali-EULA.txt` and copyright notices in the PSP and Dreamcast notice directories. Retain those notices and the EULA with any permitted redistribution; the driver is not covered by BananaOS's MIT license. |
| **Nintendo DS: DSCore** | GPL-3.0-or-later. See the [pinned RG DS Core source](https://github.com/kleinrein/rgds-core/tree/a9691b9e4408518594adfe07211cd716f000f9b6/dscore) and [BananaOS recipe and patches](https://github.com/dj5927/BananaLinux/tree/v0.5.3.6.93/buildroot/package/banana-dscore). |
| **PlayStation: DuckStation SA** | See the [legacy upstream revision](https://github.com/stenzek/duckstation/tree/bfa792ddbff11c102521124f235ccb310cac6e6a) and the [BananaOS port notes and build inputs](https://github.com/dj5927/BananaLinux/tree/v0.5.3.6.93/system/duckstation). The port notes identify this base as GPLv3; use the license of that revision, not the current upstream branch. The linked repository directory alone is not a verified source bundle for each distributed binary. |
| **Arcade: FinalBurn Neo** | The [v93 recipe](https://github.com/dj5927/BananaLinux/tree/v0.5.3.6.93/buildroot/package/libretro-fbneo) pins [aleksei74/FBNeo at 0b3e902](https://github.com/aleksei74/FBNeo/tree/0b3e902f9bde356d2651e27d21017f07921d854f), identifies the non-commercial FBNeo terms and installs the original license notices under `/usr/share/licenses/fbneo`. Do not assume MIT or commercial redistribution rights. |
| **DOS, ScummVM, and additional libretro cores** | See the [v93 source notices](https://github.com/dj5927/BananaLinux/blob/v0.5.3.6.93/THIRD_PARTY.md) for DOSBox Pure, standalone ScummVM, Beetle PCE Fast, Beetle WonderSwan, Beetle NeoPop and blueMSX. That file lists the licenses and recipe locations for these components. |

### 3DS 폰트 및 재배포 점검 / 3DS fonts and redistribution checks

- 두 3DS 런타임 모두 `fonts/shared_font.bin`과 `fonts/bx.bin`을 포함합니다. 아카이브에서 이 두 파일에 대응하는 출처·저작권 고지·재배포 허가를 확인하지 못했습니다. 제공받거나 내려받을 수 있다는 사실만으로 재배포 권한을 판단하지 않습니다.
- Both inspected 3DS archives contain these font files and do not identify their redistribution terms. They also do not contain a standalone Azahar GPL license text. This does not establish what other notices may be present elsewhere in a full image.
- 배포 전에는 **풀 이미지와 OTA별**로 구성 요소 목록, 라이선스 원문·저작권 고지, 해당 빌드의 소스와 패치·빌드 스크립트 제공 경로를 확인해야 합니다. 3DS 폰트는 권리와 고지 조건을 확인하거나, 재배포 가능한 대체 글꼴 또는 사용자가 직접 제공하는 방식으로 처리하기 전에는 새 배포에 포함하지 않는 것이 기준입니다.
- Before publishing a new build, verify notices and matching source for each image and OTA, including the complete modified Azahar build inputs and any redistributed runtime components. Do not carry forward the two 3DS font files without documented redistribution permission; use an appropriately licensed replacement or user-provided files instead.

## Original BananaOS component notices

The following inherited inventory describes the upstream source and build. For Korean Edition runtime packages, see the entries above.

| What | Where | From | License |
|---|---|---|---|
| ROCKNIXDS Pixel's engine (RndsRaster, RndsUI) and its theme assets (icons, sounds, Pixelify Sans) | ui/rnds, ui/assets/rnds | [ROCKNIXDS](https://github.com/JorreFog/ROCKNIXDS), imported by tools/import-rnds.sh | MIT; Pixelify Sans: SIL OFL 1.1 (fonts/OFL.txt), modified for Banana: Cyrillic О and П mapped to its O and Π glyphs (it had no others for them); console icons: BenJelter's Console Icon Pack (see systems.cfg) |
| Inter (the Carts theme's typeface) | ui/assets/banana/fonts | [rsms/inter](https://github.com/rsms/inter) v4.1 | SIL OFL 1.1 (fonts/Inter-LICENSE.txt) |
| Fusion Pixel Font 12px, proportional, zh_hans (the CJK characters of the menu's languages), unmodified | ui/assets/rnds/fonts/fusion-pixel-12px-proportional-zh_hans.ttf | [TakWolf/fusion-pixel-font](https://github.com/TakWolf/fusion-pixel-font) 2026.10.16 | SIL OFL 1.1 (fonts/fusion-pixel-licenses/: its own, and those of Ark Pixel Font, Cubic 11 and Galmuri, which it merges) |
| The Simplified Chinese translation | ui/assets/lang/zh-cn.tsv | by Majirefy | given to BananaOS by its translator |
| The Russian translation | ui/assets/lang/ru.tsv | by Vladislav (LVD) and Ruslan (Nestrahoff) | given to BananaOS by its translator |
| The Italian translation | ui/assets/lang/it.tsv | by Olympicus | given to BananaOS by its translator |
| The Finnish translation | ui/assets/lang/fi.tsv | by HANHITSI | given to BananaOS by its translator |
| The Spanish translation | ui/assets/lang/es.tsv | by Pixelado Dev | given to BananaOS by its translator |
| The BananaUI banana mark (redrawn as pixel art by tools/make-pixel-banana.py) | ui/assets/banana, the logo and boot animation | [JorreFog/helios](https://github.com/JorreFog/helios) app/src/main/res/drawable-nodpi/banana_mark.png | the same author's |
| DraStic settings and button map for the RG DS | buildroot/board/rgds/drastic.cfg | ROCKNIX drastic-sa (config/RK3566/drastic.cfg.rgds) | GPL-2.0 (ROCKNIX) |
| stb_image, stb_image_write | ui/third_party | [nothings/stb](https://github.com/nothings/stb) | public domain / MIT |
| rcheevos' rhash (identifies a game's file for the Achievements page), unmodified, only the hashing parts | ui/third_party/rcheevos | [RetroAchievements/rcheevos](https://github.com/RetroAchievements/rcheevos) v12.5.0 | MIT (rcheevos/LICENSE); its md5.c: zlib-style licence (L. Peter Deutsch, Aladdin Enterprises, in the file); its aes.c: tiny-AES-c, the Unlicense |
| Kernel patches, RG DS and RG DS Plus device trees, kernel config, U-Boot patches | buildroot/board/rgds | [ROCKNIX](https://github.com/ROCKNIX/distribution), pinned in board/rgds/ROCKNIX | GPL-2.0 |
| Generic DSI panel driver | buildroot/board/rgds/kernel/panel-generic-dsi.c | ROCKNIX (stolen/overlay_server) | GPL-2.0 |
| ROCKNIX joypad driver | buildroot/board/rgds/kernel/rocknix-* | [hackbar/rocknix-joypad](https://github.com/hackbar/rocknix-joypad) | GPL-2.0-or-later |
| RK3568 TF-A (BL31) | buildroot/board/rgds/rkbin | [rockchip-linux/rkbin](https://github.com/rockchip-linux/rkbin) | Rockchip's binary license (rkbin/LICENSE) |
| Nintendo DS cheat files (Action Replay codes, for BananaDS) | buildroot/package/libretro-cheats-nds (tarball) | [libretro/libretro-database](https://github.com/libretro/libretro-database) cht/Nintendo - Nintendo DS at 12c21cf | CC BY-SA 4.0 |

Bshare (`ui/src/bshare.cpp`, `ui/src/settings_bshare.cpp`) is Banana's own code: it speaks the open protocol of
[LocalSend](https://localsend.org), the free and open-source app by Tien Do Nam and its contributors, as documented in
[localsend/protocol](https://github.com/localsend/protocol), so that LocalSend's apps and the handheld can send each
other files. No LocalSend code, name or logo is included; Bshare's icon is Banana's own pixel drawing of the common
share symbol.

RetroArch's joypad map for the RG DS (`buildroot/package/retroarch/retrogame_joypad.cfg`) is ROCKNIX's (GPL-2.0).

BananaNES (the NES core: a fork of libretro-fceumm by CaH4e3 and the FCEUmm / libretro developers, GPL-2.0, with BananaOS' optimisations; its repo keeps the upstream history, licence and Authors file) is built from its own repo (buildroot/package/libretro-banananes).

Downloaded at build time, not kept here: RetroArch (GPL-3.0) and its cores (gpSP, Gambatte, FCEUmm, PCSX ReARMed and
Mupen64Plus-Next: GPL-2.0; mGBA: MPL-2.0; libretro's GLSL shaders: per shader, mostly GPL/public domain; RGUI's bitmap fonts from libretro/retroarch-assets rgui/font (CC BY 4.0; the Chinese/Japanese ones from PixelMPlus, free licence; the Korean one Galmuri, SIL OFL 1.1); Snes9x and PicoDrive: non-commercial licences), MAME 0.289 built with only its Game & Watch driver (mame-gnw: GPL-2.0+; Banana's patches to it in buildroot/patches/mame-gnw under the same licence), libudev-zero (ISC), for Files' servers libsmb2 (LGPL-2.1+), libssh2 (BSD-3-Clause), libcurl (curl) and 7-Zip's 7zz (LGPL-2.1+ with the unRAR restriction for its RAR codecs; BSD for its LZFSE, Zstandard and xxHash parts, see its DOC/License.txt), Linux, U-Boot, Buildroot and its packages, SuperDrastic (MIT) and DraStic
(proprietary freeware by Exophase, the build ROCKNIX packages; not redistributed by this repository).
