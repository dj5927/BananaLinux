# RG DS / RG DS Plus 0.8.0.51 Pocket Native refresh

Base firmware: verified v0.8.0.50 (00e38d9e9f820a9f498e9741b0cc7696ce45bb82).
Only Pocket Native and its integration, plus the existing Tube runtime version guard,
are changed. No Retroid Duo firmware changes.

* Upstream Pocket Native v0.7.5 tag commit d16a3f8f55dfe152a1a78537603d355c67436b19.
  Preserve the 0.7.1 Korean in-game pause, F shoulder hotkeys, optional shared
  font logic, and existing save/config paths. New 0.7.5 state namespace is
  deliberately isolated; no older state is overwritten or loaded into 0.7.5.
* Existing launcher and the new PC-kit bash launcher are recognized as metadata
  only; card shell scripts are not executed. A separate app opens the manager
  explicitly. Old engine/game folders are never migrated or replaced on launch.
  The new manager retains its upstream interface (not fully Korean-translated).
* The 116,970,326-byte runtime is kept off the 512MiB A/B system partition,
  provisioned from a SHA256-pinned 41,491,706-byte extra in the OTA, with a
  boot-local receipt and metadata checks. Older .7.1 engine is retained as a
  fallback if the new runtime is unavailable, not retried after a failed game.
* Runtime archive: banana-pocket-native-0.7.5-bananaos-aarch64.tar.gz
  SHA256 24a7ffd750e13b9ff10b7552011f87adab61e3b6499fe59d352845c40e1d68fa.
  New native ARM64 engine SHA256 d37b84c02a4b78b4774c15f6d25d876401efc2b290f7e6fe09d12699697a13f9.
  New native ARM64 recompiler SHA256 e821bde78d4157ccd1a6180e9c8ff95e46d0a2e8049f2ff6ce9c33d6e50108e3.
* Corresponding source: Pocket-Native-0.7.5-BananaOS-source.tar.gz
  SHA256 36b8a1d1e23de623afef3a815089c757e965b056db0df2980d0fa2445e86d78b
  (locked dependencies, vendor, build instructions and project licenses).
  Original handheld ZIP SHA256 14a610d716b0715a8cc83f6c03976ceeba80160dcc9fc4d31c11d0a29871c9f1;
  carried Mesa drivers and LLVM tool preserved as distributed (LLVM decompressed).
  See upstream kit/build-panfrost.sh (Mesa 25.0.7), kit/build-panvk.sh
  (mali-panvk 58f2c55854bd48b18df756edb11f187af9cd2fde),
  kit/build-llvm.sh (LLVM 18.1.8) and CREDITS.md for source, patches, notices
  and the open shared-font replacement. No user ROMs, saves or console keys.
* ARM64 CLI and LLVM freestanding C compile/link under QEMU against each
  actual .50 root passed. Synthetic runtime cache, tamper refusal, old/new
  launchers, manager play/return, old save preservation, prior launcher/settings
  regression and isolated state slot test passed. Tube seed/reuse .49, .50 and
  .51 both boards passed. Physical graphics, game performance, all game
  compatibility and user-input behavior require real-device confirmation.

Use an ordinary in-game save before updating; rolling back the OS does not
roll back the common data partition. Existing game-code libraries need not
all be rebuilt merely to update; new shaders may be prepared once.

## Final package QA

- RG DS: 807966720-byte OTA SHA256 `a7a3e6adadb2109c314fd836b7efd06485d2a27d1bebde6b1e6360001b4eef1e`; root 518692864 bytes.
- RG DS Plus: 807997440-byte OTA SHA256 `bfec8d5334a971cfea6a6c480fc317b1d58d96ee0595827c0a4827cbfd53b9dc`; root 518729728 bytes.
- Both boards' regular-file update, corrupted hash rejection, boot trial and rollback tests passed in both slot directions. All pre-existing non-rootfs payloads retained byte-for-byte; only the verified Pocket Native runtime extra was added.
- Real release OTA runtime provision and hash verification passed for both boards in isolated fixtures (14.12s and 13.39s, respectively, on the build computer; not measured handheld performance). Reuse after OTA deletion passed via a boot-local metadata receipt (0.044s and 0.031s). Actual 3DS shelf scan test: 17 cases passed including the new script form. Normal save preservation and manager play/return in synthetic tests passed; actual hardware game performance and manager input remain unverified.
