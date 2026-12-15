<p align="center">
  <img src="docs/img/readme/banner.png" width="100%" alt="RG DS Plus에서 실행 중인 BananaOS">
</p>

# BananaOS 한국어판

**한국어** · [English](README.en.md)

[설치 이미지 다운로드](https://github.com/dj5927/BananaLinux/releases/latest) · [사용 설명서](https://github.com/dj5927/BananaLinux/wiki) · [문제 제보](https://github.com/dj5927/BananaLinux/issues)

BananaOS 한국어판은 **Anbernic RG DS와 RG DS Plus**를 위한 리눅스 기반 커스텀 펌웨어입니다. 두 화면과 덮개가 있는 기기에 맞춰 설계한 BananaOS를 바탕으로, 한국어 메뉴와 에뮬레이터, 파일 관리 기능을 추가했습니다.

## 주요 기능

- **듀얼 화면:** Nintendo DS와 3DS는 각 패널에 게임 화면을 표시할 수 있습니다. 다른 에뮬레이터는 하단 화면에서 저장, 불러오기, 빠른 설정 등을 조작할 수 있습니다. 지원 항목은 에뮬레이터마다 다릅니다.
- **게임 라이브러리:** 게임 검색, 즐겨찾기, 게임기 순서 변경, 게임별 에뮬레이터 및 화면 설정을 지원합니다.
- **파일 관리:** 기기에서 파일을 복사·이동하고, 파일허브로 TeraBox와 네이버 MYBOX에 연결할 수 있습니다.
- **설치 및 유지 관리:** 두 기기 모두 SD 카드로 부팅하며, 내장 eMMC 설치는 RG DS에서만 지원합니다. 지원 버전에서는 기기에서 Wi-Fi로 OTA 업데이트를 받을 수 있습니다.

## 지원 기기

| Anbernic 기기 | 설치 방식 | 다운로드 파일 |
| --- | --- | --- |
| **RG DS** | SD 부팅 또는 내장 eMMC 설치 | `banana-rgds-*.img.gz` |
| **RG DS Plus** | TF1에서 SD 부팅 · TF2에 게임 카드 사용 가능 | `banana-rgds-plus-*.img.gz` |

## 지원 게임기와 에뮬레이터

[정식 풀 이미지 0.7.26](https://github.com/dj5927/BananaLinux/releases/tag/v0.7.26)와 [시험 OTA 0.7.41](https://github.com/dj5927/BananaLinux/releases/tag/v0.7.41) 기준입니다.

**코어**는 BananaFront 또는 RetroArch에서 불러오는 Libretro 모듈, **SA**는 별도 프로그램으로 실행되는 에뮬레이터 또는 게임 엔진입니다. **†**는 시험 OTA에서만 제공됩니다.

### Nintendo

| 기종 | ROM 폴더 | 코어 (Libretro) | 독립 실행 (SA) |
| --- | --- | --- | --- |
| **Nintendo DS / DSi** | `roms/nds` | – | BananaDS · SuperDrastic · Nano DS |
| **Nintendo 3DS** | `roms/3ds` | – | Lizahar3DSEN · Peel 3DS |
| **Nintendo 64** | `roms/n64` | Mupen64Plus-Next | – |
| **Super Nintendo / Super Famicom** | `roms/snes` | Snes9x · BananaSNES | – |
| **NES / Famicom** | `roms/nes` | BananaNES · FCEUmm · Nestopia UE · Mesen | – |
| **Game Boy / Game Boy Color** | `roms/gb` · `roms/gbc` | Gambatte · mGBA | – |
| **Game Boy Advance** | `roms/gba` | BananaGBA · gpSP · mGBA | GBA DS |
| **Game & Watch** | `roms/gameandwatch` | – | MAME (Game & Watch) |

### PlayStation · Sega · 기타 콘솔

| 기종 | ROM 폴더 | 코어 (Libretro) | 독립 실행 (SA) |
| --- | --- | --- | --- |
| **PlayStation (PS1)** | `roms/psx` | PCSX ReARMed · SwanStation | DuckStation |
| **PlayStation Portable (PSP)** | `roms/psp` | – | EasyPSP Old (PPSSPP 1.x) · EasyPSP 2.0 (PPSSPP 2.0) |
| **Mega Drive / Genesis** | `roms/megadrive` | PicoDrive · Genesis Plus GX | – |
| **Sega Saturn** | `roms/saturn` | Yabadabadoo **†** | Yaba Sanshiro (Pirry) |
| **Dreamcast** | `roms/dreamcast` | – | EasyCast (Flycast) |
| **PC Engine / PC Engine CD** | `roms/pcengine` · `roms/pcenginecd` | Beetle PCE Fast | – |
| **WonderSwan / WonderSwan Color** | `roms/wonderswan` · `roms/wonderswancolor` | Beetle WonderSwan | – |
| **Neo Geo Pocket / Neo Geo Pocket Color** | `roms/ngp` · `roms/ngpc` | Beetle NeoPop | – |
| **아케이드 (Neo Geo·CPS 포함)** | `roms/fbneo` | FinalBurn Neo (FBNeo) | – |

### 컴퓨터 · 게임 엔진

| 기종 | ROM 폴더 | 코어 (Libretro) | 독립 실행 (SA) |
| --- | --- | --- | --- |
| **MS-DOS** | `roms/dos` | DOSBox Pure | – |
| **NEC PC-98** | `roms/pc98` | Neko Project II kai · Kairo98 | – |
| **MSX** | `roms/msx` | blueMSX | – |
| **Commodore 64** | `roms/c64` | VICE x64sc | – |
| **ZX Spectrum** | `roms/zxspectrum` | Fuse | – |
| **PICO-8** | `roms/pico-8` | Fake-08 | 공식 PICO-8 (별도 설치) |
| **RPG Maker 2000 / 2003** | `roms/easyrpg` | – | EasyRPG Player |
| **RPG Maker XP / VX / VX Ace** | `roms/mkxp` | – | mkxp-z |
| **ScummVM 어드벤처** | `roms/scummvm` | – | ScummVM |

**사용 팁**

- 에뮬레이터가 여러 개면 **설정 → 기타 게임기 → 에뮬레이터**에서 기종별 기본값을, 게임 목록에서 **X**를 눌러 게임별 구동 에뮬레이터를 고를 수 있습니다.
- **DSi 전용 게임**은 BananaDS로 실행됩니다. GBA DS의 **DUAL** 표시는 두 화면을 쓰는 지원작에만 붙습니다.
- **Peel 3DS**는 RG DS Plus가 주 대상이며, RG DS는 실험 지원입니다. 시험 OTA에는 공식 설치 파일도 포함되어 첫 실행에 별도 다운로드가 필요 없습니다.
- **PC Engine CD·Yabadabadoo** 등 일부 시스템은 사용자가 준비한 BIOS가 필요합니다. 공식 PICO-8은 별도로 구한 ARM64 실행 파일을 사용합니다.
- **3DS_NATIVE** (`roms/3DS_NATIVE`)의 Pocket Native와 **Ports** (`roms/ports`)의 PortMaster는 별도 실행 환경입니다. 일반 3DS 에뮬레이터나 Libretro 코어가 아닙니다.

<details>
<summary>별도 설치 시 메뉴에서 선택할 수 있는 코어</summary>

아래 코어는 기본으로 들어 있지 않습니다. 호환되는 코어를 카드에 설치한 경우에만 메뉴에 표시됩니다.

- **Game Boy Advance:** VBA Next · VBA-M · Meteor
- **Game Boy / Game Boy Color:** Gearboy · TGB Dual
- **NES:** QuickNES
- **Super Nintendo:** Snes9x 2010 · Snes9x 2005 Plus · Snes9x 2005 · Snes9x 2002 · bsnes · bsnes-mercury · Mesen-S
- **Mega Drive / Genesis:** clownmdemu · BlastEm
- **Nintendo 64:** ParaLLEl N64
- **PlayStation:** Beetle PSX
- **Commodore 64:** VICE x64

</details>

## 시작하기

1. [설치 이미지](https://github.com/dj5927/BananaLinux/releases/latest)에서 **RG DS** 또는 **RG DS Plus**에 맞는 `.img.gz` 파일을 받으세요.
2. SD 카드의 파일을 백업한 뒤 이미지를 기록하세요. **이미지를 기록하면 SD 카드의 기존 내용이 지워집니다.**
3. SD 카드로 부팅하고 초기 설정을 마치세요. 이후 게임 파일을 `roms` 아래 기종별 폴더에 넣으면 됩니다.

[eMMC 설치](https://github.com/dj5927/BananaLinux/wiki#09-emmc에-설치), 게임별 설정, 파일허브, 업데이트 방법은 [사용 설명서](https://github.com/dj5927/BananaLinux/wiki)에 정리해 뒀습니다.

## 출처 및 라이선스

JorreFog와 커뮤니티가 만든 BananaOS를 기반으로 합니다. 원본과 기여자에 감사드립니다. 프로젝트는 [MIT 라이선스](LICENSE)를 따르며, 함께 배포되는 구성 요소의 라이선스는 [THIRD_PARTY.md](THIRD_PARTY.md)를 참고하세요.
