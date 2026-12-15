<p align="center">
  <img src="docs/img/readme/banner.png" width="100%" alt="BananaOS running on an RG DS Plus">
</p>

# BananaOS Korean Edition

[한국어 (Korean)](README.md) · **English**

[Download an installation image](https://github.com/dj5927/BananaLinux/releases/latest) · [User guide](https://github.com/dj5927/BananaLinux/wiki/English-User-Guide) · [Report an issue](https://github.com/dj5927/BananaLinux/issues)

BananaOS Korean Edition is Linux-based custom firmware for the **Anbernic RG DS and RG DS Plus**. It builds on BananaOS, which was designed for these handhelds' two displays and lid, and adds a Korean interface, additional emulators, and file management features.

## Features

- **Dual-screen play:** Nintendo DS and 3DS games can use both panels. Other emulators can use the lower screen for save states, quick settings, and more. The available controls vary by emulator.
- **Game library:** Search games, save favorites, reorder systems, and choose emulator and display settings for individual games.
- **File management:** Copy and move files on the handheld, or connect to TeraBox and Naver MYBOX through FileHub.
- **Installation and maintenance:** Both models boot from SD; internal eMMC installation is available on the RG DS only. Supported versions can receive over-the-air (OTA) updates over Wi-Fi.

## Supported handhelds

| Anbernic model | Installation | Image filename |
| --- | --- | --- |
| **RG DS** | Boot from SD or install to internal eMMC | `banana-rgds-*.img.gz` |
| **RG DS Plus** | Boot from TF1; TF2 can hold a separate game card | `banana-rgds-plus-*.img.gz` |

## Supported systems and emulators

This list covers the [0.7.26 full image](https://github.com/dj5927/BananaLinux/releases/tag/v0.7.26) and the [0.7.41 test OTA](https://github.com/dj5927/BananaLinux/releases/tag/v0.7.41).

A **core** is a Libretro module loaded by BananaFront or RetroArch. **SA** (standalone) means the emulator or game engine runs as a separate program. **†** marks an option available only in the test OTA.

### Nintendo

| System | ROM folder | Core (Libretro) | Standalone (SA) |
| --- | --- | --- | --- |
| **Nintendo DS / DSi** | `roms/nds` | – | BananaDS · SuperDrastic · Nano DS |
| **Nintendo 3DS** | `roms/3ds` | – | Lizahar3DSEN · Peel 3DS |
| **Nintendo 64** | `roms/n64` | Mupen64Plus-Next | – |
| **Super Nintendo / Super Famicom** | `roms/snes` | Snes9x · BananaSNES | – |
| **NES / Famicom** | `roms/nes` | BananaNES · FCEUmm · Nestopia UE · Mesen | – |
| **Game Boy / Game Boy Color** | `roms/gb` · `roms/gbc` | Gambatte · mGBA | – |
| **Game Boy Advance** | `roms/gba` | BananaGBA · gpSP · mGBA | GBA DS |
| **Game & Watch** | `roms/gameandwatch` | – | MAME (Game & Watch) |

### PlayStation, Sega, and other consoles

| System | ROM folder | Core (Libretro) | Standalone (SA) |
| --- | --- | --- | --- |
| **PlayStation (PS1)** | `roms/psx` | PCSX ReARMed · SwanStation | DuckStation |
| **PlayStation Portable (PSP)** | `roms/psp` | – | EasyPSP Old (PPSSPP 1.x) · EasyPSP 2.0 (PPSSPP 2.0) |
| **Mega Drive / Genesis** | `roms/megadrive` | PicoDrive · Genesis Plus GX | – |
| **Sega Saturn** | `roms/saturn` | Yabadabadoo **†** | Yaba Sanshiro (Pirry) |
| **Dreamcast** | `roms/dreamcast` | – | EasyCast (Flycast) |
| **PC Engine / PC Engine CD** | `roms/pcengine` · `roms/pcenginecd` | Beetle PCE Fast | – |
| **WonderSwan / WonderSwan Color** | `roms/wonderswan` · `roms/wonderswancolor` | Beetle WonderSwan | – |
| **Neo Geo Pocket / Neo Geo Pocket Color** | `roms/ngp` · `roms/ngpc` | Beetle NeoPop | – |
| **Arcade (including Neo Geo and CPS)** | `roms/fbneo` | FinalBurn Neo (FBNeo) | – |

### Computers and game engines

| System | ROM folder | Core (Libretro) | Standalone (SA) |
| --- | --- | --- | --- |
| **MS-DOS** | `roms/dos` | DOSBox Pure | – |
| **NEC PC-98** | `roms/pc98` | Neko Project II kai · Kairo98 | – |
| **MSX** | `roms/msx` | blueMSX | – |
| **Commodore 64** | `roms/c64` | VICE x64sc | – |
| **ZX Spectrum** | `roms/zxspectrum` | Fuse | – |
| **PICO-8** | `roms/pico-8` | Fake-08 | Official PICO-8 (separate install) |
| **RPG Maker 2000 / 2003** | `roms/easyrpg` | – | EasyRPG Player |
| **RPG Maker XP / VX / VX Ace** | `roms/mkxp` | – | mkxp-z |
| **ScummVM adventures** | `roms/scummvm` | – | ScummVM |

**Notes**

- Pick system defaults under **Settings → Other systems → Emulators**. In the game library, press **X** to override the emulator for an individual game where supported.
- **DSi-only games** use BananaDS. The **DUAL** badge in the GBA library appears only for titles with GBA DS dual-screen support.
- **Peel 3DS** primarily targets the RG DS Plus. Support on the RG DS is experimental. The test OTA bundles the official package, so no separate download is needed on first launch.
- Some systems, including **PC Engine CD** and **Yabadabadoo**, require user-supplied BIOS files. Official PICO-8 uses a separately obtained ARM64 executable.
- Pocket Native under **3DS_NATIVE** (`roms/3DS_NATIVE`) and PortMaster under **Ports** (`roms/ports`) are separate launch environments, not standard 3DS emulators or Libretro cores.

<details>
<summary>Additional cores recognized when installed separately</summary>

These are not bundled. They appear when a compatible core is installed on the card.

- **Game Boy Advance:** VBA Next · VBA-M · Meteor
- **Game Boy / Game Boy Color:** Gearboy · TGB Dual
- **NES:** QuickNES
- **Super Nintendo:** Snes9x 2010 · Snes9x 2005 Plus · Snes9x 2005 · Snes9x 2002 · bsnes · bsnes-mercury · Mesen-S
- **Mega Drive / Genesis:** clownmdemu · BlastEm
- **Nintendo 64:** ParaLLEl N64
- **PlayStation:** Beetle PSX
- **Commodore 64:** VICE x64

</details>

## Getting started

1. Download the `.img.gz` [installation image](https://github.com/dj5927/BananaLinux/releases/latest) for your **RG DS** or **RG DS Plus**.
2. Back up the SD card before writing the image. **Writing the image erases the card.**
3. Boot from the SD card and complete setup. Copy your games into the appropriate system folders under `roms`.

See the [user guide](https://github.com/dj5927/BananaLinux/wiki/English-User-Guide) for [eMMC installation](https://github.com/dj5927/BananaLinux/wiki/English-User-Guide#09-install-to-emmc), per-game settings, FileHub, and updates.

## Credits and licenses

Based on BananaOS by JorreFog and the community. Thanks to the original project and its contributors. This project uses the [MIT license](LICENSE); see [THIRD_PARTY.md](THIRD_PARTY.md) for the licenses of bundled components.
