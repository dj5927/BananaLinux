# Nintendo 3DS on BananaOS

The **Nintendo 3DS** shelf launches the standalone Azahar build with both handheld panels. Copy 3DS ROMs to `roms/3ds` on the active ROM medium. Compiled Pocket Native titles still use the separate **3DS_NATIVE** shelf. New runtime binaries live under `/data/banana/emulators/nintendo-3ds/`; old experimental installations are not deleted.

The save path `/data/saves/3ds/SkullAzaharSA-b2/` intentionally remains stable. The setup creates data directories before use. Existing saves, per-game options and user-provided fonts are kept. If moving from the private SKULL test launcher, recognized local fonts can be copied forward without overwriting any saved font. The supplied shared system font is the default and the supplied BX/UX font is available under per-game font settings. The installer does not overwrite any user font. No ROMs, BIOS, encryption keys or NAND images are included. Use the emulator's existing user-data structure for your own system files.

Settings → System → Gamepad Test shows input from the built-in pad. Let go of the sticks for center measurement, then sweep both sticks through their full travel. Set the left and right deadzones independently and save. Updates are applied at the built-in input device, not separately in each emulator. Emulator-specific deadzone or response curves may still apply on top. External gamepads keep their own configuration. Factory reset restores the stock intake and does not modify emulator settings.

The r17 engine and the PanVK stack have separate corresponding-source assets on the same GitHub release. The engine path in the release is verified using the reference firmware SDK; the root filesystem and built-in gamepad Driver can be rebuilt from the firmware source and kernel configuration.

### Required settings by title (r18)

The firmware-pinned runtime includes `title-overrides.ini`. It is selected by the
exact ROM title ID before launch. Listed options take priority over saved values,
are marked as locked in the menu and cannot be changed there. Unlisted settings
and the original saved values are retained. Standalone Nintendo 3DS only.

Eight IDs are included initially: Korean Fire Emblem if and US Fire Emblem Fates
Special Edition use full stereo rendering (right-eye omission disabled); Japanese,
US and European Xenoblade Chronicles 3D and Fire Emblem Warriors require New 3DS mode.
These compatibility rules do not guarantee graphics accuracy or full speed.

## 게임별 업데이트·DLC 설치

1. 내장 저장소 또는 ROM용 SD의 `roms/3ds/updata_dlc`에 설치할 CIA를 복사합니다. 이 폴더는 새 저장소 준비 시 생성되며 게임 목록에 나오지 않습니다.
2. 바나나OS의 **Nintendo 3DS** 게임 목록에서 해당 게임을 선택하고 **X → 업데이트·DLC**를 엽니다.
3. **설치 가능**이 표시되면 **A**로 이 게임의 업데이트와 DLC만 설치합니다. 설치됨, 진행률, 완료 또는 실패 사유는 같은 화면에서 확인합니다.

파일명이 아닌 CIA의 타이틀 ID로 게임과 지역판을 맞춥니다. 원본 CIA, 게임 ROM, 세이브와 설정은 그대로 남습니다. 암호화된 CIA, 다른 지역판, 게임 실행 중 설치, 전체 일괄 설치는 지원하지 않습니다. 동일하거나 더 최신인 콘텐츠는 일반적으로 다시 설치하지 않습니다. 기존 DLC 일부가 사라지는 부분 패키지는 덮어쓰지 않습니다.
