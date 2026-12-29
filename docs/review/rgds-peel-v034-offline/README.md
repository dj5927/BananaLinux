# Peel 3DS v0.3.4 RG DS / Plus offline update

- Upstream: https://github.com/ievy3/Peel/releases/tag/v0.3.4
- Source tag commit: `6d6c287dc6d681b3c6b9cb9fb841316dd3a97c99`
- Official RG DS ZIP: 62,966,630 bytes, SHA-256 `dcaaf342717c7c0079db459213073347f37f652bf3ab19d861d978fb97135c87`.
- Corresponding source: https://github.com/ievy3/Peel/releases/download/v0.3.4/Peel-3DS-v0.3.4-source.tar.gz (SHA-256 `bfcb61fe0f257174a094a63b86297ed5fa4718ee68c18a17105890f633343302`).
- Reproduce with `python3 pack-offline-peel.py OFFICIAL_ZIP rgds-opengl-0.3.4-files.json OUTPUT_ZIP`.
- Expected reviewed seed: 64,953,943 bytes, SHA-256 `9df806ee31782846d50404c2cced61b0da0dff56182d263521244b0d9007358a`.

The allowlist has the same 47 official file paths as v0.3.3; nine changed payloads. The integrated build preserves
the existing RG DS OpenGL selection, generated OS artwork, source notices, shared game-save paths, font choice,
and offline installer. The previous verified v0.3.3 runtime is a fallback if the new seed is damaged or absent.
The distinct Duo Lite download is not used. Proprietary Vulkan blobs, CIA helper and original artwork are not
packaged. Keep the source archive and original notice files available for redistribution.

Upstream reports loading/deadlock fixes, lower normal-start memory use, faster emergency saves and better
save-failure reporting. These are upstream results, not our measurements. The upstream menu and per-game
settings are retained. Actual RG DS/Plus game performance and sleep/restore still need physical testing.

Both board offline installation and fallback tests passed with the exact official release ZIP and clean repack,
including rejection of an incorrect seed, preservation of the previous runtime and shared in-game saves,
and no network access during provisioning. This seed is not the whole OS update.
