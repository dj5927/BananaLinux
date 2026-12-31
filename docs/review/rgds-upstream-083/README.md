# RG DS / RG DS Plus 본가 0.8.3 선별 통합

기준: 한국판 0.8.0.55 (3075b709d914492825c349a01b6bdd14857a4b21).
본가: Bananalinux/BananaLinux main f93a917747c7 (2026-12-31 UTC, #697 0.8.3 + #631).
본가 통째 병합 금지: 기존 사용자 설정, ROM/세이브, 512MiB A/B, Tube AIO, 2wist, 에뮬레이터 및 한글 UI 유지.
Duo 저장소/빌드/피드 변경 없음.

## 반영
| 본가 커밋 | 내용 |
|---|---|
| 5290c0c, b5708f0 | 게임 PID가 init/daemon을 가리키는 경우 및 잘못된 프로세스 그룹 신호 차단. |
| 58b2afe, e166eff, 43d6b94 | 비활성 슬롯의 DTB부터 카드 읽기 검증 후 이름 공개, Image 최종 배치. 마지막 줄 개행이 없어도 checksum 확인. 기존 boot-trial/rollback/slot 검증 유지. |
| 92fd685 | 실제 exFAT 데이터 파티션 dirty flag가 설정된 경우 mount 전 안전 fsck(-p). 기존 A/B와 mount fallback 유지. |
| d309ca1, a2e4845 | 부팅 ID 로그 및 종료 중 flight recorder의 마지막 기록 유지. |
| 005848a | 연속 절전 시 Wi-Fi 및 Bluetooth 헤드폰 상태 복구, Bluetooth 보존 파일 동기화. |
| 7610805 | 게임 중 전원 종료도 정상 종료 애니메이션 출력. |
| 409e02b | 테마 메뉴 값에 accent 값 혼용하지 않음. |
| d9d0c33, 12e03f7 | 3DS, Dreamcast libretro 아트워크 대상 추가. |
| 29a4fb3, 7ebe832 | 스크래퍼 TwilightBoxart 일시 실패를 영구 누락으로 기록하지 않고 한 게임에서 한 번만 문의. |
| a43e0db | 정상 ZIP 마지막 출력 버퍼 처리. |
| 722732d, 44c7adf, 4ed1545 | Bshare 병합 시스템 목록 라우팅, 파일 공유/다운로드·이어받기·압축 해제 내구성 및 이미지 쓰기 오류 처리. |
| 6717aca, da22d22 | Store 릴리스 캐시(ETag, 304, 429/403 backoff), 마지막 정상 응답/카탈로그 보존, 응답 유효성 검사. 기존 PSP 펌웨어 관리 및 한글 UI 상태 유지. |
| cf37a0b | 패키지 내부 app.json root "." 처리. 독립 합성 패키지 테스트, 기존 Balatro 앱과 무관. |
| f6a008e | 이미 탑재된 앱의 전체 버전 번호 판정. |

## 그대로 둔 기존 구현 / 별도 검증 필요
- aba0abc, f417ace, f4ed97c: 게임 시작 메모리 반환, 테마 캐시 해제, 사운드 장치 종료는 이미 .55에 존재.
- ac9e5b0: 기존 Tube AIO 알림 세션 유지와 충돌하는 본가 알림 라우팅은 제외.
- 80063d4, 1935ec5, #631, #674~#690: EasyPSP/EasyCast 내장 전환, BananaDS 버전 핀, Pocket Native, Balatro 및 PokeDaisy 목록 정책은 자체 버전/설치/구동 구조와 겹쳐 제외. 기존 PPSSPP 2.0.2, 3DS 런처, 2wist, 경량화와 앱 핀 유지.
- f6fa977, d07f9a3, aa981c6, 03485a3, 6bc9eec, 114a978: 자체 커널·조이스틱 캘리브레이션·DTB·GPU/충전/OTG 동작과 연동된 패치 묶음은 이번에 일괄 적용하지 않음. 별도의 전체 커널 빌드 및 실기 검증 필요.
- 42b8751, e01a14e, e1384c0, a235307, ffb817f, ce0d805: 자체 RetroArch/BananaFront 런처 및 설정 리셋 범위가 다름; 원본 파일 교체하지 않음.
- 10399b8, 5f3ff75, b1698cc, 2ccb0e2, a5d46ab, 55588d6: ROM 폴더·라이브러리 정렬/즐겨찾기·게임 감지와 컴패니언은 자체 기능/지원 시스템과 겹치는 부분 제외.
- 221879d, 1a29bad: 파일 전송 중 iw로 절전 제어하는 변경은 기존 Wi-Fi 관리 및 iw 미탑재로 별도 전체 패키지 빌드/실기 확인이 필요해 보류.
- 5dbf55b, d3e389e, 31d878c, 4bea1ee: 기존 커스텀 boot-trial, 슬롯 레이아웃, SD 마운트와 업데이트 피드 정책 유지. 위의 독립적 카드 읽기 검증만 이식.
- da22d22의 Store C UI 신규 UNKNOWN 상태는 한글 UI와 겹쳐 제외, 캐시 backend만 반영.
- upstream 문서/버전/빌드 CI/Theme Studio 웹 엔진 및 릴리스 피드는 그대로 덮지 않음.

## 검증
- Windows 체크아웃에서 본가 patch 및 역적용 검사, 실제 0.8.0.55 rootfs Store CLI에 3개 패치 fuzz 0 적용/py_compile.
- 기존 Store 스위트의 Poketool/PokeDaisy 13개 실패는 .55 원본에서도 동일. 새 캐시 회귀 11개 및 합성 app.json root 2개 통과. PSP 양 기종 펌웨어 관리 테스트 유지.
- 스크래퍼 기존 호스트 테스트 통과. 별도 합성 검증 4개 (dirty exFAT, boot file 읽기 검증, PID guard, 여러 자리 버전) 통과.
- ARM64 UI, bananad, banana-bshare, banana-scrape, banana-fetch 빌드. 실제 보드 물리 테스트 및 공개 OTA는 별도.

## 0.8.0.56 개인 테스트 패키지 준비
- 실제 공개 .55 squashfs와 Git 소스를 다시 비교해, rcK의 Tube 런타임 해제와 메뉴 시작 시 비동기 마운트 훅을 Git에 복원했다. 이 두 훅은 .55 펌웨어에 이미 실제 탑재되어 있었으므로 변경·삭제하지 않는다.
- .56에서도 동일한 해시의 Tube/Peel/2wist/Pocket Native/MD Companion 오프라인 런타임을 사용할 수 있도록 버전 허용 범위 및 번들 매니페스트를 조정했다. 기존 Pocket Native/MD의 .54/.55 버전 허용 누락도 함께 수정했다. 런타임과 커널 내용은 교체하지 않는다.
- RGDS, Plus ARM64 headless 메뉴 1024×768·640×480 통과. 실제 .55 사용자 공간에서 Fetch 62개, Bshare 두 모델 각각 수신 67·송신 23개, 스크래퍼 전부 통과. 7z/RAR 테스트는 7zz 미설치로 생략.
- Boot guard 합성 13개 전체 통과 (성공, 시간초과, interrupted, 잘못된 UUID/clone, 복구 슬롯 등).
- repackage: `repack-test.py`; SHA-256 확인된 .55 OTA로부터 512MiB 시험판을 구성하며 물리 디스크, 실제 SD/eMMC 및 공개 피드를 변경하지 않는다.

## 최종 로컬 테스트 결과
- RG DS 900,771,840 bytes / 135.95 MiB 슬롯 여유, SHA-256 bff538fc3f1fffa656d9963ea5adc8fc030120501d19e81d9ff4bbb9f26bcfbf.
- RG DS Plus 876,748,800 bytes / 135.91 MiB 슬롯 여유, SHA-256 14851d1a9a7da8497c620aeb5283638451a8155ec71437bb2a0a2b9a1639890f.
- 최종 tar의 전 구성 파일과 rootfs 변경 파일 재읽기 해시 검증. 기존 kernel, DTB, 오프라인 에뮬레이터, 2wist (RG DS 전용), Tube image/verity, RPG/Pocket Native/MD runtime 해시 동일. .56 패키지의 ARM64 프로그램 5개 동적 로더 및 양 기종 메뉴 실행 검증 완료.
- 실제 .55 업데이트 스크립트 및 새 .56 스크립트로 두 기종 A→B/B→A 설치와 이전 슬롯 복귀를 각각 시험(4/4), 대상 rootfs 전체 읽기 SHA 및 DTB/Image 비교, 원래 슬롯과 합성 사용자 저장 보존 확인.
- 두 기종에서 .56으로 새 오프라인 번들, Tube 이미지/verity 해시, Pocket Native 및 MD Companion 첫 준비/재사용 성공.
- 실제 기기 테스트 전, 공개 OTA 피드 및 기존 .55 릴리스 변경 없음.

## 2027-01-01 06:13 KST 공개 OTA 배포
- 사용자 승인으로 [v0.8.0.56 시험판](https://github.com/dj5927/BananaLinux/releases/tag/v0.8.0.56) 공개. 위 개인 시험 패키지를 수정하지 않고 업로드했으며 5개 GitHub 첨부의 원격 SHA-256·크기가 로컬과 일치한다.
- 512MiB 전용 OTA 피드 커밋 2752196a0359853a06eaf1c6e95c2de689c8f724. 이전 183개 항목 그대로 유지, 184개 중 최초 항목 .56. 기본 raw 공개 피드 및 각 기종 체크섬 실수신 검증.
- 실제 .55 업데이터 양 기종 최신 .56 검사, 올바른 기종별 패키지 선택, .56 업데이터 현재 버전 상태 및 시험판 OFF 기존 정식 채널 유지 확인. 듀오 변경 없음. 실기 사용 확인은 아직 필요하다.
