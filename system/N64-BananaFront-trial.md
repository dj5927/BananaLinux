# BananaFront GLES Nintendo 64

Settings → Other systems → Emulators → Nintendo 64 → Frontend.
Auto uses BananaFront for the included ParaLLEl N64 GLES core on a leased
game panel; Mupen64Plus-Next retains its existing explicit test route. Missing
leases, unsupported cores/plugins, early GPU startup failures and Hardcore
mode keep RetroArch. The RetroArch selection always opts out.

ParaLLEl GLES defaults to Glide64 and a 320×240 output to
reduce GPU work; the display still fits the panel. Existing per-core and
per-game options override these defaults. The bundled GLES2 build does not
include GLideN64 or the Vulkan renderer; stale values for those plugins are
handled as Glide64 at launch without changing saved configuration.
The launch-local profile is prepared even for cards without BananaOS
settings. This frontend also normalizes those two stale values in memory
after loading the final overrides, before attempting the core's renderer.
The included front uses GLES3 for presentation, including the GLES2 libretro
renderer when requested by the bundled ParaLLEl core.

Both frontends use the same flat in-game SRAM save path and exact bundled
memory data layout from the chosen core. Existing non-regular, unreadable or size-mismatched
files are not overwritten in the trial frontend. Automatic restore of RetroArch
save states is not used by the trial. Manual trial states have a separate root,
per core, and RetroArch states are kept unchanged. Do not exchange snapshots between cores.

Corresponding frontend source and ARM64 build instructions are published with
the release as BananaFront-N64-0.8.0.25-source.tar.xz.
