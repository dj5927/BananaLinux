# Pocket Native menu v51

The 3DS_NATIVE platform is unchanged. Its Pocket Native 0.6.5 runtime gains a Korean BananaOS-style upper menu and lower touch controls, FN+Start normal exit in game and settings, and the bananad system volume indicator. No title profiles, game saves, CPU/GPU defaults, or runtime shaders were changed.

Corresponding source: the release's banana-native3ds-0.5.3.6.51-sources.tar.gz. To reconstruct from the v50 corresponding source archive, apply system/native3ds/pocket-native-menu-v51.patch with patch -p1 and extract system/native3ds/menu-skin-v51.tar.gz at the source root. Use BUILD-BANANA.sh with the same Cortex-A55 SDK; the generator uses the versioned RndsRaster component and libfreetype.
