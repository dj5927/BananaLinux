# RG DS / Plus 0.8.3.7 OTA verification

Release tag `v0.8.3.7`: `67a060240b76a12f3d1e75d9bbf307949f995ab9`.
The 512 MiB test OTA feed was updated on `feature/dscore-rga` in commit
`7ac50bf6276f84d7a93a5c84a774a63171846002`. Existing tags, stable channel,
Duo firmware, kernels, board DTBs and all non-root OTA payloads were retained.

- Both exact 0.8.3.6 OTA base archives and constituent files verified against published receipts. New rootfs differences are limited to the twelve enumerated paths; final archives verified member-by-member.
- Both packaged ARM64 menu binaries and arcade name tables tested at 640x480 and 1024x768: complete default titles, case-insensitive set lookup, user and gamelist precedence, unknown names and search. Separate production Library regression tests cover SD2, nested paths, reset and unchanged data.
- Both packaged ARM64 `banana-scrape` binaries passed the 3DS collection lookup regression. Existing SD2 art, ROMs and save sentinel were preserved.
- Disposable fresh seed fixtures on both models verified offline bundle hashes, Tube verity pair, Pocket Native and MD Companion repeat provision. 2wist payload stayed standard RG DS only; updated rollback guard passed explicit restore/retry, repeated boot and no-downgrade fixtures.
- Actual new rootfs payloads passed all four simulated A/B update/rollback cases, including save and previous-slot retention. This is not physical-device testing.
- All six release assets were verified against GitHub asset SHA-256 and sizes before publication. The public raw OTA JSON was retrieved independently on Windows; the unchanged production updater selected each model's 0.8.3.7 archive and checksum from those exact bytes via a local HTTP fixture because WSL's outbound raw GitHub connection timed out. The stable setting did not select 0.8.3.7.

Packages and hashes are recorded in the accompanying board receipts.
