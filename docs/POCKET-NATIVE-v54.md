# Pocket Native v54
The full corresponding source is the v54 source archive in the release. To reproduce on the exact v53 Pocket Native source release, apply the native source patch and unpack the companion font assets archive at its root:
`patch -p1 < pocket-native-defaults-font-v54.patch`; `tar -xzf font-assets-v54.tar.gz`. Build with `BUILD-BANANA.sh` and the same Cortex-A55 SDK.

BananaOS defaults are Korean game language, Korea console region, and no frame skipping. Established explicit per-game settings are not overwritten by OTA. The Advanced defaults command resets these values on request. Existing Europe-only title detection remains. The Pocket Native menu uses a consistent antialiased Noto Sans KR in both settings font sizes; in-game fonts and save data are unchanged.

No Zelda trial or diagnostic is included. The runtime remains based on upstream Pocket Native 0.6.5. Both existing OTA images retain their kernel, DTB, FBNeo and EasyEmu runtime. The package audit, CPU-side previews, and OTA discovery do not replace physical handheld gameplay testing.
