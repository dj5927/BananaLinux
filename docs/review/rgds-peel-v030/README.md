# RG DS family Peel 0.3.0 trial, artifact-only
Source parent 760dc2ac87b16a6bfc1c7bbf57b1f8f165b02a32 is the exact
published 0.8.0.38 tag. The deployed root's version is 0.8.0.38 even
though source VERSION says 0.8.0.33. No source VERSION or feed change.

Official Peel Beta v0.3.0 bd43ac7abb739ad0d6fd209972f8c581490348d3:
https://github.com/ievy3/Peel-3DS/releases/tag/v0.3.0
Official origin ZIP is 63483678 bytes, SHA256
d0a2a8aeb5392bee83d35950750ac6df9e4e7ca2312047ad4e3738ec8423d389;
corresponding source SHA256
303c66e3338fe23d584dd3a5107d1940c7a215b4247d03b459fa83937156268d.
Do not redistribute the Peel ZIP, artwork or Mali blob in .39.
Origin-only download is verified. The integrated install excludes
Vulkan driver, module, core and helper. RG DS launches Panfrost
OpenGL. Other emulator GPU paths and the kernel stay intact.

The installed old app remains usable on origin error; the previous
.38 slot and original embedded .10 seed still permit offline rollback.
Fresh .39 without an old app needs first official download or a
locally supplied exact verified ZIP. Keep normal in-game saves
and back up; no physical game, save-state or controller proof.

Local proof: real official ZIP on both board mock labels; same
runtime reused; actual unmodified .38 .10 seed falls back. The .38
source updater mock chose its .39 board, rejected wrong board/oversize,
applied inactive slot and rolled back without touching a real card.

Workflow draft stays dormant. One separately approved exact branch and
path can trigger it. It builds no firmware image: reuses current .38
whole board OTA by hash and only replaces the active-system file and
updates version/checksums. It preserves kernel, DTB, boot confirmation,
and other firmware payload hashes. Enforces 512 MiB root slot size.
Only review tar/checksum artifacts, no release token, tag, feed or stable
change. Wait for both real artifact jobs and final readback pre-release.
