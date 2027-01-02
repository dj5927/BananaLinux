## RG DS / RG DS Plus 0.8.3.7

### 변경 사항

- **FinalBurn Neo 아케이드 기본 게임명 DB 추가:** 17,484개의 ROM 세트 ID와 게임명을 내장했습니다. `mslug.zip`처럼 축약된 ROM 파일명도 목록에서 정식 게임명으로 표시됩니다. 지역판과 리비전 표기는 유지합니다. 검색 및 정렬에도 적용됩니다.
- 이름 우선순위는 **사용자 직접 지정 이름 → gamelist.xml의 이름 → 내장 DB → 기존 파일명**입니다. DB에 없는 이름은 기존과 동일하게 표시합니다. SD2 및 하위 폴더를 지원하며, 기존 ROM·세이브·커버·gamelist.xml·즐겨찾기·플레이 기록은 변경하지 않습니다.
- **Nintendo 3DS 표지 검색 개선:** `n3ds` 선반의 올바른 표지 컬렉션을 참조하도록 수정했습니다. 기존 3DS 별칭과 Pocket Native 선반은 유지합니다.
- **2wist 0.1.9 롤백 수정 (RG DS 일반 모델만):** 사용자가 앱 롤백을 선택한 경우 다음 부팅에서 거부한 버전을 자동 재설치하지 않도록 개선했습니다. 수동 업데이트·복원, 세이브·BIOS·설정은 유지합니다. Plus에는 2wist를 추가하지 않았습니다.
- Peel 3DS 0.3.6(OpenGL), PPSSPP 2.0.2, Tube AIO, MD Companion, Pocket Native 및 기존 에뮬레이터 설정을 유지합니다. Kairo98, SwanStation, Mesen, PSP Old는 이전 버전에서 제거되었으며 다시 추가하지 않았습니다.

### 업데이트 방법

기존 BananaOS RG DS / Plus 사용자는 설정의 시스템 업데이트에서 시험판 업데이트를 사용해 해당 모델의 OTA를 설치하세요. 이 릴리즈는 OTA 전용이며 신규 설치 이미지가 아닙니다. 전용 Duo 펌웨어에는 적용하지 마세요.

커널·DTB·A/B 슬롯 구성과 오프라인 앱 페이로드는 유지합니다. 게임 ROM·BIOS·사용자 데이터는 포함하지 않습니다. 실제 기기에서의 동작은 업데이트 후 확인이 필요합니다.

### 원본 프로젝트 및 소스

- [Peel 3DS v0.3.6](https://github.com/ievy3/Peel/releases/tag/v0.3.6)
- [2wist v0.1.9](https://github.com/ievy3/2wist/releases/tag/v0.1.9)
- 해당 버전의 대응 소스 아카이브는 릴리즈 자산에 함께 제공합니다.
