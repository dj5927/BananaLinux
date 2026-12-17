# PPSSPP 2.0.1 in BananaOS

The newer EasyPSP engine shipped in BananaOS v0.8.0.7 incorporates the upstream
[PPSSPP 2.0.1 release](https://www.ppsspp.org/news/release-2.0.1/), commit
`267700baf996270cbc17dc8df31d6f817f6a25b2`. Its hardware integration is based on
EasyPSP 0.0.4, commit `afcdc93015a2febfa15733a5d658f6701043cbb0`, plus the
previously shipped BananaOS DRM pacing and launcher integration.

The update keeps the internal `easypsp_20` identifier, the on-disc directory and
the existing configuration, saved data and firmware paths. Explicit legacy and
per-game selections are unchanged. The public label is **EasyPSP 2.0.1**.
The updated emulator and relevant updated data files are bundled offline.
The corresponding complete source and build notes are attached to the 0.8.0.7
release separately and are not installed on the handheld.

This is a userspace update only: it does not change the kernel or any other
emulator. Official 2.0.1 performance fixes are included. Actual game-specific
performance and dual-screen presentation need on-device testing.
