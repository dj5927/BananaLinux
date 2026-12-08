# Lizahar3DSEN integration for BananaOS 0.6.0.30.8

This changes the 3DS gameplay launcher, not the transactional CIA importer.
The active NAND/SD/saves retain their locations, including legacy profiles.
Lizahar uses a separate save-state directory; use its in-game settings menu.

The accompanying corresponding-source archive contains Lizahar3DSEN revision
9d320b9a2958035ee4a82b8b0a31284bd2f30faf (Azahar RF submodule
3e4efb50bc30920249fc48a54153785b3f701d3b), pinned recursive dependency source
and build scripts. Follow BANANA-BUILD.txt. Install the three compiled ARM
files under usr/lib/banana/lizahar3dsen/bin. The engine uses LTO but no PGO
profile. The original menu and licensed fonts are included.

PanVK is Mesa 26.3.1; its exact upstream source tarball accompanies the OTA.
The loader is Ubuntu arm64 libvulkan1 1.3.275.0-1build1 with its notice.
Lizahar uses its own driver directories, not a system-wide driver update.
