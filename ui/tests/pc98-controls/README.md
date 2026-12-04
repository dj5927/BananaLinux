# PC-98 bottom control-panel preview

Existing BananaOS NP2kai and BIOS profile are retained. No Kyuhachi X code/assets are included.
The panel starts on the lower touch screen when both virtual devices initialize; Menu returns to the standard tiles.
The relative trackpad is calibrated to 120% of 640x400, with a drag threshold and clamped endpoints.
This is a host-side gain, not absolute guest cursor synchronization; the game/driver can apply its own gain.
NP2kai requires its mouse option (on by default) and may override keyboard polling in certain keyboard-mapped joypad modes.
No release or changes to the running handheld are made.

Run geometry.cpp with a C++17 compiler and -Iui/src. Compile frontend-input.c with the source directory of a patched
BananaFront in the include path. It feeds evdev-shaped records into the actual BananaFront input implementation.
An ARM UI build also supports `computerpanel pc98 pc98; computerassert pc98-controls; gshot pc98` in its headless script.
Real uinput/game and touchscreen testing is still required.
