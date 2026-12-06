# 롬 폴더 기능

- `_`로 시작하는 폴더를 탐색 가능한 폴더로 표시합니다.
- 표시 이름에서는 맨 앞의 `_` 하나만 숨깁니다.
- A 또는 터치로 열고, B로 상위 폴더로 돌아갑니다.
- 폴더 안에 같은 이름의 PNG를 넣으면 폴더 아이콘으로 사용합니다.
- PNG가 없거나 읽을 수 없으면 기본 폴더 아이콘을 표시합니다.
- 일반 폴더는 기존처럼 게임 목록에 합쳐 표시합니다.

| 실제 경로 | 메뉴 동작 |
|---|---|
| `roms/nes/_액션` | `액션` 폴더로 표시 |
| `roms/nes/_액션/_액션.png` | `액션` 폴더의 아이콘 |
| `roms/nes/_액션/_고전` | `액션` 안의 `고전` 폴더 |
| `roms/nes/일반정리/게임.nes` | NES 목록에 게임을 바로 표시 |

즐겨찾기·최근 실행·전체 검색에서는 폴더 안의 게임도 기존처럼 직접 표시합니다.

## Sega Saturn

Keep a multi-disc game’s .m3u playlist at the Saturn root or directly in an underscore-prefixed category. Its disc files may live in an ordinary subfolder next to the playlist; those files are not listed separately. For example, put Game.m3u beside Game/Disc 1.chd and put Game/Disc 1.chd on the first line of the playlist. Standalone disc files at the root or directly in underscore-prefixed categories are still listed.
