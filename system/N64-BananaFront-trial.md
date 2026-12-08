# BananaFront GLES Nintendo 64 trial

Settings → Other systems → Emulators → Nintendo 64 → Frontend.
RetroArch is the default. The BananaFront GLES test selection only detours
the included Mupen64Plus-Next core with an inherited game-panel lease. Missing
leases, other cores, and detected Hardcore mode keep the RetroArch route.
GLES3/Panfrost support is opt-in; it does not use a CPU renderer workaround.

Both frontends use the same flat in-game SRAM save path and exact bundled
Mupen64Plus-Next data layout. Existing non-regular, unreadable or size-mismatched
files are not overwritten in the trial frontend. Automatic restore of RetroArch
save states is not used by the trial. Manual trial states have a separate root,
and RetroArch states are kept unchanged.

The archive BananaFront-N64-0.6.0.30.9-source.tar.xz contains the exact
BananaFront sources and build instructions for /usr/libexec/banana/bananafront-n64.
Install the archive's compiled executable there; keep /usr/bin/bananafront
for the normal software-frontend path. The bundled RetroArch/libretro core,
system runtime and 3DS binaries are unchanged from v0.6.0.30.8.
