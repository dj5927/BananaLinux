# BananaOS 0.8.0.25 핫키 전수 조사

기준: [0.8.0.25 시험판](https://github.com/dj5927/BananaLinux/releases/tag/v0.8.0.25), 소스 [4fc0d0b](https://github.com/dj5927/BananaLinux/commit/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1). RG DS와 RG DS Plus의 배포 이미지에서 플랫폼/앱 목록 설정 **41개 섹션**과 **libretro 코어 27개**가 일치했다. 41개는 에뮬레이터 41종이라는 뜻이 아니며, 도구·독립 실행기·동일 코어를 공유하는 플랫폼도 포함한다. 두 이미지의 시스템 목록, 공통 설정 템플릿, RetroArch 설정 템플릿이 각각 바이트 단위로 일치했다.

**표는 기본 내장 패드에서 F를 누른 채 해당 버튼을 눌렀을 때**를 뜻한다. 일반 게임 저장과 에뮬레이터 즉시저장을 구분했다. ‘없음’은 해당 조합에 기본 명령이 없다는 뜻이고, ‘미확인’은 배포 파일로 확정할 수 없다는 뜻이다. 게임별 설정, 외부 패드, 개별 앱·포트의 변경은 달라질 수 있다. 실기에서 모든 타이틀을 실행한 결과는 아니다.

## 확인된 불일치

1. **공통 네이티브 메뉴가 L1/L2를 같은 이름으로 처리한다.** UI의 `mapKey`는 L1/L2 모두를 `Key::L`로, R1/R2 모두를 `Key::R`로 변환한다. PSP·DuckStation·Dreamcast의 공통 경로는 R2만 먼저 물리 코드로 가르고 L2는 가르지 않아 L1/L2 둘 다 불러오기가 된다. 물리 입력 구분 자체는 가능하므로 적어도 이 부분은 드라이버 한계가 아니다.
2. **같은 플랫폼에서도 엔진을 갈아타면 위치가 바뀐다.** Saturn Yabadabadoo는 F+R1 저장·F+R2 빨리감기, Pirry/Yaba Sanshiro는 F+R2 저장이다. RG DS·Plus 해상도의 배포 ARM64 UI에서 세 경로(Yabadabadoo/Pirry/PSP) × 네 버튼 × 두 해상도, **24개 입력의 명령**을 가상 입력으로 재현했다. 실제 코어의 실행 시간·저장 결과는 이 테스트의 범위가 아니다.
3. **F+L2는 이미 여러 의미로 쓰인다.** RetroArch는 되감기(초기값 꺼짐), BananaFront는 무지정, Kyuhachi·Yabadabadoo는 FPS, BananaDS·Game & Watch는 스크린샷이다. RetroArch/BananaFront의 FPS는 F+Y다.
4. **F 조합과 단독 L2/R2는 다른 층이다.** bananad는 F를 누르지 않았을 때만 L2/R2의 단독 RetroArch 명령을 보낸다. 2D F+R2와 R2 단독이 모두 빨리감기인 경로도 있고, N64나 대체 엔진에서는 R2 단독이 게임 조작일 수 있다.

## 실제 기본키 표

| 실행 경로 | F+L1 | F+L2 | F+R1 | F+R2 | FPS / 빨리감기 / 메뉴 추가 정보 |
|---|---|---|---|---|---|
| RetroArch, 내장 패드 | 불러오기 | 되감기 할당(초기값 꺼짐) | 저장 | 빨리감기 전환 | F+Y FPS, F+X RetroArch 메뉴. 코어 및 Hardcore 제한은 별도. |
| BananaFront 공통 및 N64 전용 | 불러오기 | 없음 | 저장 | 빨리감기 전환 | F+Y FPS, F+X 메뉴. N64가 RetroArch로 복귀하면 위 행. |
| SwanStation + Banana 보조 화면 | 불러오기 | 되감기 할당(초기값 꺼짐) | 저장 | 빨리감기 전환 | F+Y FPS. F+X는 Banana 메뉴가 담당, 직접 RetroArch 메뉴는 막음. |
| 새턴 Yabadabadoo + Banana 패널 | 불러오기 | FPS | 저장 | 빨리감기 | F만 눌렀다 떼면 메뉴. |
| 새턴 Pirry / Yaba Sanshiro + Banana 패널(새 카드 기본) | FPS | 불러오기 | 없음 | 저장 | F+R2는 빨리감기가 아니다. |
| PSP PPSSPP(2.0.1·구형) / DuckStation / Dreamcast EasyCast(기본·Duo)의 Banana 공통 경로 | 불러오기 | 불러오기 | 저장 | 빨리감기 | 이 공통 처리에는 FPS 조합이 없음. F+X 또는 F 탭 메뉴는 패널 구성에 따라 Banana 메뉴 또는 엔진 메뉴. |
| PC-98 Kyuhachi X + Banana 패널 | 불러오기 | FPS | 저장 | 빨리감기 | F만 눌렀다 떼면 메뉴. F+X는 별도 기본 명령이 없음. Kairo98 libretro와 다른 경로. |
| ScummVM 독립 실행기 | 없음 | 없음 | 없음 | 없음 | F 탭/F+X 메뉴. 지원하는 엔진의 일반 저장/불러오기 대화상자 사용. 공통 FPS/FF 없음. |
| EasyRPG / MKXP 독립 실행기 | 없음 | 없음 | 없음 | 없음 | F 탭/F+X 메뉴, F+A 일시정지. 일반 게임 저장을 사용; 이 네 F 조합을 공통 즉시저장으로 처리하지 않음. |
| Game & Watch (MAME) | 없음 | 스크린샷 | 없음 | 없음 | F 탭 MAME 메뉴, L2 단독은 패널 전환. |
| Ports / PortMaster | 포트별 | 포트별 | 포트별 | 포트별 | 공통 어깨 조합 없음. BananaOS 공통: F+A 일시정지, F+Select 재시작, F+Start 종료. 앱에 따라 별도 매핑. |
| 정품 PICO-8 / Döda Kvarter / 설치 앱 | 앱별 | 앱별 | 앱별 | 앱별 | 공통 에뮬레이터 조합 없음. Fake-08는 RetroArch 대체 경로. |
| Apps의 별도 EasyCast 0.3.3 | 공통 할당 없음 | 공통 할당 없음 | 공통 할당 없음 | 공통 할당 없음 | F 탭 Flycast 메뉴. Dreamcast 게임 목록의 EasyCast Duo 경로와 다름. |
| BananaDS (DS 새 카드 기본) | 1번 슬롯 불러오기 | 스크린샷 | 1번 슬롯 저장 | 별도 동작 없음 | F+X 빠르게 재생 전환. FPS는 메뉴 설정. F 없이 L2 화면 전환 / R2 빨리감기(출시 런처 기본). |
| SuperDrastic (DraStic) | 불러오기 | 화면 전환(단독 입력이 그대로 동작) | 저장 | 빨리감기(단독 입력이 그대로 동작) | F만 누르면 일시정지 메뉴. 그 메뉴 안 X는 핫키 목록. FPS는 이 네 조합 아님. |
| NanoDS | FPS | 불러오기 | 빨리감기 전환 | 저장 | `banana.ini`의 F=SDL Guide. 트리거 축 조합도 실제 파서에서 유효. |
| GBA DS 1.9.1 (GBA의 별도 엔진) | 불러오기 | 누르는 동안 되감기 | 저장 | 누르는 동안 빨리감기 | L2/R2 단독도 각각 홀드 방식. F+X는 FPS가 보이는 퀵바, 별도 FPS HUD 기본 끔. gpSP/BananaGBA libretro와 다른 경로. |
| Nintendo 3DS Peel 0.2.10 (새 카드 기본) | 선택 슬롯 불러오기 | 카메라 PNG 순환 | 선택 슬롯 저장 | 빨리감기 전환 | F+Y FPS/상세 오버레이, F 단독 일시정지. F+Select 스크린샷. F+X 별도 기본 조합은 확인되지 않음. |
| Nintendo 3DS Lizahar | 불러오기 | 기본 지정 없음 | 저장 | 빨리감기 | F+X는 화면 전환. FPS는 `show_fps` 설정. |
| Pocket Native 0.7.1 | 화면 전환 | 기본 동작 없음 | 한 화면 켜기/끄기 | 기본 동작 없음 | L2 단독은 화면 전환, L3+R2는 별도 메뉴 조합. F 단독 메뉴에서 상태 저장/로드. FPS/FF는 할당 가능하나 기본 F 조합은 없음. |

휴대기 계열도 F+L2가 스크린샷, 화면 전환, 되감기, 카메라 이미지 전환으로 나뉜다. **Peel의 F+L2는 FPS가 아니고**, **Pocket Native의 F+L1/F+R1은 불러오기/저장이 아니다.** 화면 기능은 통일 작업 중에도 조용히 없애지 말고 메뉴나 다른 조합으로 옮겨야 한다. DS는 게임별 엔진 설정이 전역 설정보다 우선하며, 별도 설정 없는 새 카드는 BananaDS를 사용한다. DSi 타이틀과 NanoDS가 빠진 경우에도 BananaDS로 간다. NanoDS는 기존 ini가 있으면 유지한다. Plus에서 없는 물리 입력(예: R3)을 사용하는 별도 설정은 다른 버튼과 같은 취급을 하지 않았다. 0.6.6/0.7.0 Pocket 런타임 파일이 이미지에 남아 있지만 이 표는 현재 Pocket Native 게임 목록이 우선 선택하는 **0.7.1** 기준이다. 구형 키트 및 별도로 설치한 에뮬레이터에는 이 표를 적용하지 않는다.

휴대기 근거: 양쪽 rootfs의 `nds-buttons`, `run-bananads`, `run-drastic`, `nanods-runtime`, NanoDS `banana.ini`, Lizahar `a3ds.ini`, SuperDrastic 초기 패드 설정, [Peel v0.2.10](https://github.com/ievy3/Peel-3DS/releases/tag/v0.2.10) 대응 소스의 `standalone/play-card/test-pause.c`, `peel-devices.h`, `media-menu.h` 및 배포 ELF, [Pocket Native v0.7.1](https://github.com/whovian64/pocket-native/releases/tag/v0.7.1)의 .25 대응 소스, .25에 실린 GBA DS 1.9.1 런처 및 내장 패드 매핑.
## 설치된 libretro 코어 27개 (두 기종 동일)

‘BF’는 BananaFront. 아래는 새 카드의 Auto 경로다. 사용자가 고른 프런트엔드, DRM 리스, 코어 가용성, RetroAchievements Hardcore에 따라 RetroArch로 달라질 수 있다. **표의 코어들은 각각 앞의 RetroArch/BananaFront 핫키 표를 공유**하므로 동일 조합을 임의로 27번 추정하지 않았다.

| 플랫폼 | 실제 설치 코어 (선택 포함) | Auto의 분기 |
|---|---|---|
| GBA | gpSP, mGBA, BananaGBA(libretro) | BF 우선. GBA DS 네이티브(별도)를 선택하면 다른 핫키. |
| GB/GBC | Gambatte | BF 우선 |
| NES | BananaNES, FCEUmm, Mesen, Nestopia | BF 우선 |
| SNES | Snes9x, BananaSNES | BF 우선 |
| Mega Drive | PicoDrive, Genesis Plus GX | BF 우선 |
| DOS | DOSBox Pure | BF 우선. RetroArch 시 키보드 단축키를 DOS 입력용으로 비우지만 패드/FIFO는 별도. |
| Commodore 64 | VICE x64sc | RetroArch 기본 |
| PC Engine / CD | Beetle PCE FAST(`mednafen_pce_fast`) | BF 우선 |
| PC-98 | Neko Project II Kai, Kairo98(libretro) | BF 우선. Kyuhachi X 네이티브는 별도 표. |
| WonderSwan / Color | `mednafen_wswan` | BF 우선 |
| MSX | blueMSX | BF 우선 |
| Neo Geo Pocket / Color | `mednafen_ngp` | BF 우선 |
| ZX Spectrum | Fuse | RetroArch 기본 |
| PlayStation | PCSX-ReARMed, SwanStation | RetroArch. 새 카드의 PS1 기본은 표 밖의 DuckStation 독립 실행기. |
| N64 | Mupen64Plus-Next, ParaLLEl N64 | Mupen 기본 RetroArch, 명시적 BF 선택 시 가능. ParaLLEl Auto는 자격 충족 시 BF, 실패하면 RetroArch. |
| Arcade | FBNeo | BF 우선 |
| PICO-8 대체 | Fake-08 | BF 우선. 정품 PICO-8은 별도 경로. |

**저장 지원 확인:** 27개 ARM64 ELF의 직렬화 진입점을 조사했다. **Kairo98 libretro는 크기 0·저장/로드 실패를 반환하는 스텁**이므로 F+R1/L1 명령을 받아도 libretro 즉시저장은 되지 않는다. 나머지 26개는 실제 직렬화 함수가 있는 것을 확인했지만, 모든 ROM이 동일하게 저장·복구된다는 실기 검증은 아니다. 일반 게임 저장과 SRAM에는 이 판정을 적용하지 않는다.

- **R2 단독 빨리감기 기본:** GBA/GB/GBC/NES/SNES/Mega Drive/Neo Geo Pocket/Color/PC Engine/CD/C64/ZX Spectrum, 12개 시스템 설정. 나머지는 게임에 남긴다. N64의 R2 단독은 게임 입력(C 버튼 조합 등)과 구분해야 한다.
- **SwanStation에서 확인된 별개 오류:** 순정 Banana 패널의 ‘어깨 단독 → 메뉴’를 게임별로만 설정하면 실행기는 RetroArch의 메뉴 열기를 억제하지만, Banana UI는 시스템 설정만 조회한다. 게임별로만 지정된 키가 메뉴를 못 여는 경우가 생긴다. F+X는 별개로 Banana 메뉴를 연다.
- **기타 게임기·앱:** Bshare, Store, Activity, Randomizer, Files는 이 네 가지 에뮬레이터 핫키와 관계없는 앱·도구다. RetroArch 앱은 코어를 직접 선택하는 진입점이다. 포트·Store 설치 앱의 개별 핫키는 펌웨어 목록만으로 확정할 수 없으므로 공통 핫키와 분리했다. EasyRPG/MKXP 및 일부 Dreamcast 경로는 별도 런타임이 준비되어야 실행된다.

## 통일 권장안 (미적용)

| 조합 | 권장 공통 기능 |
|---|---|
| **F+L1** | 즉시 불러오기 |
| **F+L2** | FPS 표시 |
| **F+R1** | 즉시 저장 |
| **F+R2** | 빨리감기 |

이미 Kyuhachi X와 Yabadabadoo가 쓰는 배열이라 기준으로 삼기 좋다. F+Y FPS는 충돌 없는 경로에서만 기존 키로 유지하고, F+L2에 있던 스크린샷/되감기는 메뉴 또는 별도 지정으로 옮기기 전에 안내한다. 즉시저장이 없는 코어에는 기능을 허위로 표시하지 않는다. 구현은 UI의 `Key::L/R`가 아니라 실제 `BTN_TL/TL2/TR/TR2`를 구분하고, **F를 누른 조합이 처리되면 단독 버튼 동작을 중복 발행하지 않도록** 각 엔진·버튼 매핑·메뉴의 설명을 함께 맞추는 것이 핵심이다. 사용자 게임별 매핑과 기존 상태 슬롯은 덮어쓰지 않는다.

## 주요 근거

- [물리 키 → UI 입력](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/ui/src/input.cpp#L38-L73), [Swan 메뉴 키](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/ui/src/settings_gamepanel.cpp#L1556-L1581), [독립 실행기 어깨 처리](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/ui/src/settings_gamepanel.cpp#L1732-L1784), [Kyuhachi·포트·게임 UI 명령](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/ui/src/main.cpp#L3923-L3993).
- [RetroArch 기본 패드](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/buildroot/package/retroarch/retrogame_joypad.cfg) 및 **실제 양쪽 이미지**의 `usr/share/libretro/autoconfig/udev/retrogame_joypad.cfg`와 `autoconfig-one-stick`의 동일 F 조합; [run-retroarch](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/system/rootfs/usr/libexec/banana/run-retroarch), [시스템과 런처 목록](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/system/rootfs/etc/banana/systems.conf).
- [bananad 단독 어깨 처리](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/system/bananad/bananad.c#L2295-L2302), [Game & Watch 핫키](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/buildroot/package/mame-gnw/gw-hotkeys.c), [Saturn 실제 실행기](https://github.com/dj5927/BananaLinux/blob/4fc0d0be1c7f2a32efeaab9ee40755c81a6fc7f1/system/rootfs/usr/libexec/banana/saturn-supervisor.py), [별도 EasyCast 0.3.3](https://github.com/artmanul7/easycast/tree/v0.3.3).
