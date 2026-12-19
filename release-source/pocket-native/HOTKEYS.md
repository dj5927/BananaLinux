# Pocket Native 0.7.1, BananaOS shoulder hotkeys

This patch is based on the complete v0.8.0.25 release source archive named
Pocket-Native-0.7.1-BananaOS-source.tar.gz, SHA-256
0d63e7b1b340780c36dea5ed42aaab313fdcca88245e3d67decdabc11cc5a86e.
Apply from the archive root and reproduce its offline ARM64 build.
Use the published patch and unchanged release dependency lockfile.

Stock BananaOS bindings use F + L1 load, F + L2 toggle FPS, F + R1 save,
and F + R2 toggle fast-forward. Explicit custom bindings retain precedence.
Screen swap and single-screen actions remain on L3 + L1 and L3 + R1;
plain L2 and the existing menu entry remain available.

Quick states from the hotkey build and the stock release use different
filenames. Only a missing new slot can fall back to the exact compatible
BananaOS v0.8.0.25 ARM64 predecessor. The older state file is never
overwritten by the new build; format, game identity and device checks remain.
Regular game saves retain their path.
