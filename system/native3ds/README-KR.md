# BananaOS 0.5.3.6.50 — 3DS_NATIVE 시험 기능

Pocket Native 0.6.5 기반의 별도 플랫폼입니다. SKULL/SA와 별개로 동작합니다.

1. 50 버전으로 업데이트하고 재부팅합니다.
2. PC의 공식 Pocket Native 0.6.5 키트에서 자기 게임을 Linux ARM64용으로 변환합니다.
3. SD의 `roms/3DS_NATIVE/게임 이름/`에 변환된 **게임 폴더 전체**를 복사합니다. 최소 `game.3ds`와 `title.so`가 필요하며, `sysdata`, `vertex` 등 함께 나온 파일도 유지하세요.
4. 바나나OS의 `3DS_NATIVE`에서 게임을 선택합니다. 실행용 `.sh`를 만들 필요가 없습니다. 키트의 `Pocket Native/pocket-native/games/타이틀ID` 구조 전체를 넣어도 검색합니다.

일반 ROM 파일을 넣는 것만으로 기기에서 변환하지는 않습니다. 컴파일되지 않은 ROM은 기존 SA 방식으로 실행해야 합니다. 이전 키트로 변환한 게임은 0.6.5에서 다시 변환해 주세요. 코드 로드에 실패하면 오류를 알리며 느린 인터프리터로 조용히 대체하지 않습니다.

F: 한국어 메뉴 · B: 뒤로/게임 복귀 · F+Start: 종료 · L2: 상하 화면 교체. 그래픽·성능·조작·게임별 고급 설정이 있으며, 재시작이 필요한 항목은 메뉴에 표시됩니다. 바나나OS 기본 색상에 맞춘 노란 선택 강조를 사용합니다.

저장 위치:

| 항목 | 위치 |
| --- | --- |
| 게임·컴파일 코드·함께 생성된 시스템 자료 | 각 게임 폴더 |
| 게임 저장·게임별 설정·셰이더·실행 로그 | 각 게임 폴더의 `data/` |
| 화면·조작 등 공통 설정 | `3DS_NATIVE/.banana/config/` |
| 실행 프로그램·기본 게임 프로필·내장 메뉴 폰트 | OS 내부 |

최초 셰이더 생성 중에는 느리거나 끊길 수 있습니다. 기본 프레임 제한은 게임에 따라 30일 수 있습니다. FPS 숫자와 실제 게임 속도를 구분해 주세요. 이 플랫폼에 일반 에뮬레이터의 즉시 저장/불러오기 기능을 추가한 것은 아닙니다. 게임 자체 저장을 사용합니다. 게임마다 호환성이 다르며 SA와 저장 데이터가 자동 호환된다고 가정하지 마세요.

검증: ARM64 런타임과 UI 빌드, 실제 타깃 사용자 공간에서 버전·메뉴 출력, 두 해상도 UI 목록, 폴더 스캔 및 실행 제어 시험, Rust 회귀 시험. 실제 RG DS/Plus의 GPU·터치·소리·상용 게임 FPS는 별도 실기 확인이 필요합니다. 60 FPS나 전 게임 호환을 보장하지 않습니다.

업데이트는 기존 49 버전의 저장장치·NTFS·eMMC 코드와 사용자 설정을 유지합니다. 이번 릴리스는 시험용 OTA이며 새 SD 전체 이미지를 다시 만드는 작업은 포함하지 않습니다. 새 SD 설치는 v49 전체 이미지에서 시작해 OTA하면 됩니다. 기존 사용자는 시험 업데이트로 50을 받을 수 있습니다.

문제 시 게임 폴더의 `data/log.txt`와 기기 종류, 게임 버전, 변환한 Pocket Native 키트 버전을 함께 확인해 주세요. `NATIVE_AOT_READY=true`는 컴파일된 코드가 로드되었다는 기록이며 모든 실행 구간이 변환되었다는 뜻은 아닙니다.

공식 키트: https://github.com/whovian64/pocket-native/releases/tag/v0.6.5

Pocket Native의 MIT 코드와 관련 고지를 유지하며 공식 로고 대신 자체 텍스트 표식을 사용합니다. ROM·BIOS·3DS 시스템 자료는 이 배포물에 포함하지 않습니다.

빌드 안내: 공식 Pocket Native v0.6.5 (39b1661c) 소스에 pocket-native-banana-b1.patch를 적용하고 menu-assets.tar.gz를 해당 소스 루트에 풀면 됩니다. Rust 1.95.0과 aarch64-unknown-linux-gnu 표준 라이브러리, BananaOS ARM64 GNU SDK를 사용하여 build-runtime.sh 소스경로 크로스gcc 출력경로를 실행합니다. 재배포 런타임 번들과 소스 번들은 릴리스 자산에 함께 있습니다. Buildroot 패키지는 해시가 고정된 해당 런타임 번들을 설치합니다. 폰트 재생성은 requirements-font.txt 설치 후 bake-menu-font.py 폰트ttf 출력폴더로 실행할 수 있습니다.

### 기존 한글 런타임의 BX/UX 게임 글꼴

기존 `roms/3DS_NATIVE` 게임 폴더는 0.6.5 한글 런타임을 사용합니다. 공식 배포 키트의
실행 파일은 0.6.1 경로를 유지합니다. 기존 게임 폴더의 세이브·설정·캐시는 이동하거나
초기화하지 않습니다.

0.6.5의 **게임 글꼴 → 한글 글꼴**에서 타이틀에 유효한 `sysdata/patch_font.bin`이
있으면 이전처럼 이를 우선 사용합니다. 그 외에는 현재 3DS SA BX/UX 모드와 같은
글꼴 리소스를 사용합니다. **기본 글꼴**과 메뉴 자체 글꼴은 이 변경의 영향을 받지 않습니다.

재현하려면 공개 v56의 Pocket Native 대응 소스 아카이브를 새 작업 폴더에 풀고,
기존 3DS SA r19 배포 런타임을 입력으로 지정합니다. APT 로더 패치와 글꼴 자산을
적용하고, 설정·메뉴 소스는 그대로 둡니다.

```sh
patch -d "$LEGACY_SOURCE" -p1 < system/native3ds/pocket-native-bx-loader-fix.patch
python3 system/native3ds/prepare-bx-shared-font.py "$SA_R19_TAR" --source "$LEGACY_SOURCE"
system/native3ds/build-runtime.sh "$LEGACY_SOURCE" "$ARM64_GCC" "$OUTPUT"
python3 system/native3ds/prepare-bx-shared-font.py "$SA_R19_TAR" \
  --check-binary "$OUTPUT/usr/lib/banana/3ds-native/pocket-native"
```

SA 아카이브의 `fonts/bx.bin` (SHA-256
`e4994bf84a4e073b02531c291afee5c526e2313ef8c044e5dda923b5c3f5a72e`)은
CFNT 래퍼/섹션/포인터 검사를 통과한 원본 바이트 그대로 포함됩니다.
3DS 앱에 글꼴 공유 메모리를 넘길 때만 원래 3DS처럼 CFNU로 표시합니다. BX/UX의
문자 맵, 폭, 글리프 텍스처와 게임별 파일은 수정하지 않습니다. 기존 CFNU 게임별
글꼴도 계속 사용할 수 있습니다.

이 실행 파일 경로를 Buildroot의 `BANANA_NATIVE3DS_BX_BIN`으로 넘깁니다. 이미지 빌드는
정확한 BX/UX 자산이 없거나 다른 실행 파일이면 중단하며, 기존 프로필·전원 스크립트·고지
파일은 v56 아카이브에서 그대로 설치합니다.
