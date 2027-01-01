# Third-party parts

Banana's own code (ui/src, system/, buildroot/package, tools/) is under the MIT license in LICENSE. It also carries:

| What | Where | From | License |
|---|---|---|---|
| ROCKNIXDS Pixel's engine (RndsRaster, RndsUI) and its theme assets (icons, sounds, Pixelify Sans) | ui/rnds, ui/assets/rnds | [ROCKNIXDS](https://github.com/JorreFog/ROCKNIXDS), imported by tools/import-rnds.sh | MIT; Pixelify Sans: SIL OFL 1.1 (fonts/OFL.txt), modified for Banana: Cyrillic О and П mapped to its O and Π glyphs (it had no others for them); console icons: BenJelter's Console Icon Pack (see systems.cfg) |
| M PLUS Rounded 1c Medium, the Store's typeface in its 3DS and DSi styles | buildroot/patches/rocknixds-store/0007 (src/nfont_data.h) | [google/fonts](https://github.com/google/fonts/tree/main/ofl/mplusrounded1c), baked by the patch's tools/make-nfont.py | SIL OFL 1.1 (src/OFL-MPLUSRounded.txt in the patch) |
| Inter (the Carts theme's typeface) | ui/assets/banana/fonts | [rsms/inter](https://github.com/rsms/inter) v4.1 | SIL OFL 1.1 (fonts/Inter-LICENSE.txt) |
| The Glass themes' console icons (Canvas's system icons, trimmed and resized to 192 px PNGs; the others in that folder are Banana's own drawings) | system/rootfs/usr/share/banana/themes/glass/icons (nds, gba, gbc, gb, nes, snes, megadrive, psx, n64, gameandwatch, psp, arcade, neogeo, cps1, cps2, cps3, ports, pico-8) | [Canvas](https://github.com/Siddy212/canvas-es) by Siddy212, _inc/systems/carousel-icons-icons | CC0 1.0 |
| The Plaza themes' system icons: RetroArch's monochrome system shapes, cleaned to plain white shapes (tools/plaza-theme/ra) and drawn on Plaza's coloured tiles (tools/plaza-theme/make.py) | system/rootfs/usr/share/banana/themes/plaza/icons (all but storeapps, rocknixdsstore, activity, favorites, recently-played, search, together, files, downloads: Banana's own), tools/plaza-theme/ra | [libretro/retroarch-assets](https://github.com/libretro/retroarch-assets) src/xmb/monochrome | CC BY 4.0 (credited in Settings > System > Credits) |
| Nunito (the Plaza themes' typeface), its variable font made into four static weights and cut to Latin | system/rootfs/usr/share/banana/themes/plaza/fonts | [googlefonts/nunito](https://github.com/googlefonts/nunito) (Google Fonts' ofl/nunito) | SIL OFL 1.1 (fonts/OFL.txt) |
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

Optional core choices include [Nestopia UE](https://github.com/libretro/nestopia) and
[Mesen](https://github.com/libretro/Mesen) for NES, and [Genesis Plus GX](https://github.com/libretro/Genesis-Plus-GX)
for Mega Drive. Genesis Plus GX is non-commercial and its upstream license notices must be kept.
The corresponding sources, licenses and build parameters are pinned under `buildroot/package/libretro-*`.

The additional libretro system cores use [Beetle PCE Fast](https://github.com/libretro/beetle-pce-fast-libretro),
[Beetle WonderSwan](https://github.com/libretro/beetle-wswan-libretro) and [Beetle NeoPop](https://github.com/libretro/beetle-ngp-libretro)
(GPL-2.0; see each COPYING), plus [blueMSX](https://github.com/libretro/blueMSX-libretro) (BSD-like and GPL components;
see license.txt). Only the BSD-licensed C-BIOS and media databases ship from the blueMSX machine data.
Our Buildroot recipes pin the corresponding source in `buildroot/package/libretro-{beetle-pce-fast,beetle-wswan,beetle-ngp,bluemsx}`.

## Pocket Native (3DS_NATIVE)

Legacy compiled game folders use Pocket Native 0.6.5 with the BananaOS Korean frontend
(upstream commit `39b1661cfc82b41a9ce2635dbde834823c7930ec`, MIT).
The runtime archive is pinned by `buildroot/package/banana-native3ds`.
The frontend patches, build recipe and font assets are documented in `system/native3ds`;
the [complete corresponding source archive](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.56/banana-native3ds-0.5.3.6.56-sources.tar.gz)
and license notices are available. No games, console system data or official logo assets are included.

DSCore is GPL-3.0-or-later; the pinned [RG DS Core source](https://github.com/kleinrein/rgds-core/tree/a9691b9e4408518594adfe07211cd716f000f9b6/dscore) and the BananaOS changes in buildroot/package/banana-dscore are its corresponding source inputs. No BIOS dump is packaged.

**DOSBox Pure** is built as a libretro core from the pinned source in
[libretro/dosbox-pure](https://github.com/libretro/dosbox-pure) (GPL-2.0-or-later).
The AArch64 Buildroot recipe follows [RG DS Core](https://github.com/kleinrein/rgds-core).
No DOS software or firmware is bundled with the core.

**ScummVM (standalone)** is [ScummVM 2.9.1](https://www.scummvm.org/downloads/) (GPL-3.0-or-later).
The original source archive, its hash, and BananaOS SDL input/control patch are referenced by
`buildroot/package/banana-scummvm`. Engine data, GUI themes and font/format notices come from
that release; no adventure game files are distributed.
Pocket Native 0.6.1 (both images: `buildroot/package/pocket-native`, for compiled kit launchers; MIT, by whovian64 and fearkov, with the
third-party licences its build lists in THIRD_PARTY_LICENSES.txt) is downloaded as a prebuilt zip made by
`tools/pocket-native/make-runtime.sh` from its release tag; it holds no game code or data. PokeDaisy (GPL-3.0) is not
in the image: the Store downloads its release from pokedaisy.com.

### DuckStation SA

The bundled standalone NoGUI build is the legacy GPLv3 DuckStation build
carried forward unchanged from the BananaOS v0.5.3.6.105 images; the runtime
directory also contains its license and resource notices.
[Modified DuckStation source](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.27/banana-duckstation-0.5.3.6.27-sources.tar.gz)
and [Banana SA integration overlays](https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.31/banana-sa-quick-0.5.3.6.31-sources.tar.gz)
are available separately. The repository's `system/duckstation` directory
contains build instructions and the Banana-specific changes.

Randomizer uses Pixelify Sans glyphs (SIL OFL 1.1) and stb_image (public domain / MIT); see store/apps/randomizer/README.md.

### 2wist (RG DS standard only)

The 0.8.0.55 candidate includes the exact upstream [2wist v0.1.6 release](https://github.com/ievy3/2wist/releases/tag/v0.1.6), by ievy3 (GPL-3.0; bundled component notices remain intact). The native menus, assets, core and private graphics stack are not modified. The [complete corresponding source archive](https://github.com/ievy3/2wist/releases/download/v0.1.6/2wist-v0.1.6-source.tar.xz) is provided by upstream; its verified SHA-256 and the binary pin are documented in [the RG DS integration notes](docs/review/rgds-055-2wist/README.md). No PS2 BIOS or game images are included.
For RG DS standard in 0.8.3.6, the exact upstream [2wist v0.1.9](https://github.com/ievy3/2wist/releases/tag/v0.1.9) is used. The bundled UI, core and graphics dependencies are unchanged upstream bytes. Its [complete corresponding source](https://github.com/ievy3/2wist/releases/download/v0.1.9/2wist-v0.1.9-source.tar.xz) (SHA-256 `28ea727acc46dd19ba593ec4553182c64e9829041bbddcf8a5732625560526f5`) accompanies the release. Upgrade uses the original verified offline transaction and original recovery tile; no BIOS or games are included, and Plus is excluded.

The RG DS/Plus integrated Peel 0.3.6 seed retains the verified OpenGL subset of the official release (GPL with original notices and exact corresponding source). See [the Peel 0.3.6 review](docs/review/rgds-peel-v036-offline/README.md).
