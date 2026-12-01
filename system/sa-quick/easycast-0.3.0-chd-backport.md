# BananaOS EasyCast CHD backport (EasyEmu 0.5.3.6.39)

Apply the adjacent patch with git apply to the BananaOS Flycast tree used
for EasyEmu 0.5.3.6.38. The .38 binary SHA-256 was
feb76a6935668832c1d25e37a0415caa4b100f330edc52c1003a756531786a4b.
The older BananaOS engine already had both 640x480 and 1024x768 panel modes,
the functional v0.2.9 video change. Keep those and all BananaOS integration.

Only artmanul7's disc reader change at
https://github.com/artmanul7/easycast/commit/2ccc6d3a99ace1df382b19d735861bc290e91faf
is backported; it includes two corresponding unit tests. Do not apply the
upstream v0.3.0 installer or replace the shared launcher, drivers, or PSP.
Build the flycast target with the existing BananaOS ARM64 Buildroot
toolchain and unchanged Vulkan/SDL/DRM configuration.
