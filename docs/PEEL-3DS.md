# Peel 3DS on BananaOS (optional)
- Open **Apps → Peel 3DS (BananaOS)**. This is separate from the default Lizahar on the Nintendo 3DS shelf.
- The first launch installs the pinned original v0.1.4 package from the creator's GitHub release. Connect Wi-Fi, or place the unchanged `Peel-3DS-v0.1.4-BananaOS-aarch64.zip` in `banana/emulators/peel3ds/` on the data partition. The installer verifies size and SHA-256 before unpacking; later starts do not need Wi-Fi.
- The normal BananaOS data resolver supplies `saves/3ds/azahar/nand` and `saves/3ds/azahar/sdmc`, using the legacy Azahar location when still authoritative. This is emulated 3DS NAND, not the handheld's OS storage. Peel shares only these two directories, inside its game process's private mount namespace. No copying or migration by this app; the existing 3DS session lock prevents overlapping writes.
- Peel's native preferences, mods, cache and save states remain in `peel/`. Do not carry save states between the emulators. Back up the shared in-game data before trial use.
- The integrated build is pinned by BananaOS, not Peel's in-app updater. A separately installed upstream copy and its tile are not replaced.
- RG DS Plus is upstream's target; ordinary RG DS remains experimental. Source, descriptions and licenses: [official v0.1.4 release](https://github.com/ievy3/Peel-3DS/releases/tag/v0.1.4), [corresponding sources](https://github.com/ievy3/Peel-3DS/releases/download/v0.1.4/Peel-3DS-v0.1.4-source.tar.gz). The OTA ships the integration, not the upstream ZIP or its artwork.

- From the Nintendo 3DS game list, press **X → Emulator** to choose Lizahar3DSEN or Peel 3DS for that game. The inherited default is still Lizahar. The Apps entry is built in and does not require boot-time Store registration.
