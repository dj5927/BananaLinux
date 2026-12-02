# DSCore fast-forward audio/input work

## 2026-12-02 [30%]

- Baseline: BananaLinux feature/dscore-rga, feb95baf09b7e23b888de8a451bfc60f5057522d, VERSION 0.5.3.6.91. Firmware checkout clean apart from existing Ninja logs.
- Active engine: /home/banana-builder/banana-dscore-upstream/dscore; many existing Banana patches and untracked helpers. Preserve them; do not reset/clean or replace with upstream.
- v91 removed patches 0015, 0017, 0018; live audio.cpp/audio.h equal upstream queued-device implementation. Previous 85ms fast-rate estimator, callback ring and paired RGA busy-drop are not currently active.
- Upstream audio.push drops whole PCM frames at target depth during FF. Linear interpolation uses a signed 32-bit difference-times-fraction which can overflow on full-scale edges.
- Display::draw_async waits on the previous paired RGA job before staging the next image. Input polling is once per emulated frame; those waits delay the next poll.
- Proposed scope: FF-only continuous sample conversion, stable rate accounting, paired RGA busy-drop before any presenter access. Preserve ordinary timing, emulation, settings, save paths, graphics/filters/menus. No OTA/release upload requested.
- Next: implement, reproduce old audio discontinuity with actual audio.cpp, verify normal output equivalence, blocked presenter/input behavior, host+ARM builds and both-board runtime tests. Hardware results must not be claimed.

## 2026-12-02 [100%] local fix1 completed

- Fixed capped FF with continuous PCM at the faster clock; measured clock uses 500-ms windows, a reached-cap deadband and bounded slew instead of the old 85-ms pitch changes. Uncapped playback retains upstream's bounded drop policy.
- SDL output consumes a bounded SPSC queue. The emulation producer does not acquire the output device's queue locks. Queue-full returns immediately. Full-scale interpolation now uses a safe 64-bit product.
- Busy paired RGA updates return before sync/fit/layout/staging during FF only. Both panels keep one immutable snapshot; normal play, held menus and screenshots retain the existing wait contract.
- Engine changes are limited to audio.h/.cpp, display.h/.cpp, main.cpp and the two new banana_ff_* helpers. Emulator core, renderer/filter implementation, platform paths, user settings and saves are preserved. No firmware version bump, GitHub push, OTA publication or device install performed.
- Fresh source: upstream a9691b9e4408518594adfe07211cd716f000f9b6 plus all existing patches and 0017 reproduces the seven changed engine files byte-for-byte. Existing 0009-0014 patch headers mixed src/ and dscore/src/; only those header paths were normalized, with unchanged patch payloads.
- Actual audio.cpp deterministic sink: normal 12-second PCM byte-identical to upstream; 2x and jittered 2x yield about 878 Hz from 440 Hz, with maximum adjacent-sample step 2069 instead of 23467. A 1.35x workload under a 2x cap yields about 592 Hz with step1397 instead of18823. No dropped blocks in these FF tests. These are synthetic waveform tests, not physical sound recordings.
- Actual draw_async harness: 10000 busy submissions preserve input-loop progress and staged pixels; dual-panel snapshot/lane completion and normal waiting behavior pass. Host and ARM64 queue concurrency (300000 frames), saturation, interpolation, ASan/UBSan pass.
- ARM64 build and QEMU cortex-a55 using both RGDS/Plus v91 roots: normal/FF, button press and release while SDL output is stalled260ms, autosave, exit pass. Autosave tests correctly create the launcher-owned states directory and run separately from recording, where upstream intentionally disallows saving.
- Runtime scripts tested with temporary files/mock mounts: install, rollback, running-game refusal and invalid checksum rejection. ZIP CRC and binary SHA verified. Final hashes are in asset-manifest.json beside the ZIPs.
- Delivery: D:\GPT\3ds skull\BananaOS-DSCore-FF-fix\release-assets\BananaOS-DSCore-FF-fix1-v91.zip. ZIP root dscore-ff-fix; copy to /data/store/ and run sh /data/store/dscore-ff-fix/apply.sh with NDS closed. It binds the existing /usr/bin/banana-dscore for this boot only. Reboot or restore.sh returns to the installed engine. No new platform or user-data migration.
- Remaining: physical RG DS/Plus audio/panel timing/game responsiveness confirmation; OTA requested separately if the candidate is accepted. All jobs completed before handoff.

## 2026-12-02 v92 테스트 OTA 공개 및 원격 검증 완료 [100%]
- 배포: https://github.com/dj5927/BananaLinux/releases/tag/v0.5.3.6.92 (release465675158, prerelease=true, 정식 latest83 유지). 소스6230df065546f84d0e3b06028c2147adce9fd270, OTA 피드56db415. 본문은 실제 개선사항 세 줄만 작성.
- 한 일: 두 모델의 공개91 원본 SHA 확인→DSCore와 두 버전 파일만 교체→내부 전체 해시 및512MiB 크기 확인→실제91 업데이터 적용/원복/설정 보존→원격 첨부4개 크기/서버 SHA 확인→공개 및512 OTA 피드 갱신 완료.
- 원격 검증: 실제91 업데이트 스크립트에서 두 모델 모두 시험판 ON이면92 newer, OFF이면83 current 확인. GitHub 공개 OTA를 각각 끝까지 다운로드하여 원본과 크기·SHA 일치 및 ready 상태 확인.
- RG DS: 478607360 bytes, SHA256 ea380ddf5f6b22fd0a0cbcfa5d0d9aba70cde30bebb581424ba0d93dd503df39. Plus:478709760 bytes, SHA256 4de0efebe0a74e866b02b350a2c2a133ee5b8dd1fbd2e2e86cea5459f3cb8c9f.
- 위치: D:\GPT\3ds skull\BananaOS-DSCore-FF-fix\ota92, /home/banana-builder/dscore-arm64/v92-stage/{READY.json,PUBLISHED.json,REMOTE-ASSETS-VERIFIED.json,LIVE-VERIFIED.json}. 정상 배포 저장소는 /home/banana-builder/banana-dscore-v92-release 사용. 이전 banana-dscore-work는 일부 Git 객체 오류가 있으므로 새 배포를 그곳에서 push하지 말 것.
- 남은 일: 사용자의 실기2배속 소리·입력 테스트. 배포/원격 검증 작업 모두 완료, 활성 백그라운드 작업 없음.
