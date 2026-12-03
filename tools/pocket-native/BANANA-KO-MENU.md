# Korean BananaOS menu on Pocket Native 0.6.1
The normal Buildroot package still installs the official 0.6.1 ZIP as-is.
Korean release builders additionally extract `banana-menu-0.6.1-source-overlay.tar.xz`
and follow its README/BUILD.sh against the pinned upstream source.
Pass the absolute path to the locally rebuilt `pocket-native` as
`POCKET_NATIVE_BANANA_MENU_BIN` when running Buildroot.
The post-install hook installs a parallel frontend and links the official
title profiles and power helper; it does not modify the official executable.
The Korean shelf runs the branded frontend. It never silently runs an
external wrapper if the menu frontend is absent or a kit is incompatible.
Keep standard Nintendo 3DS ROMs on Azahar; do not combine the two save roots.
