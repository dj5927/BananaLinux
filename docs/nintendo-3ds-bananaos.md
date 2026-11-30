# Nintendo 3DS on BananaOS

The **Nintendo 3DS** shelf launches the standalone Azahar build with both handheld panels. Copy 3DS ROMs to `roms/3ds` on the active ROM medium. Compiled Pocket Native titles still use the separate **3DS_NATIVE** shelf. New runtime binaries live under `/data/banana/emulators/nintendo-3ds/`; old experimental installations are not deleted.

The save path `/data/saves/3ds/SkullAzaharSA-b2/` intentionally remains stable. The setup creates data directories before use. Existing saves, per-game options and user-provided fonts are kept. If moving from the private SKULL test launcher, recognized local fonts can be copied forward without overwriting any saved font. The supplied shared system font is the default and the supplied BX/UX font is available under per-game font settings. The installer does not overwrite any user font. No ROMs, BIOS, encryption keys or NAND images are included. Use the emulator's existing user-data structure for your own system files.

Settings → System → Gamepad Test shows input from the built-in pad. Let go of the sticks for center measurement, then sweep both sticks through their full travel. Set the left and right deadzones independently and save. Updates are applied at the built-in input device, not separately in each emulator. Emulator-specific deadzone or response curves may still apply on top. External gamepads keep their own configuration. Factory reset restores the stock intake and does not modify emulator settings.

The r17 engine and the PanVK stack have separate corresponding-source assets on the same GitHub release. The engine path in the release is verified using the reference firmware SDK; the root filesystem and built-in gamepad Driver can be rebuilt from the firmware source and kernel configuration.
