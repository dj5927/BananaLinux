# Peel 3DS offline seed
The optional offline payload is the unmodified official Peel 3DS v0.1.10 BananaOS
ZIP. The corresponding source is published by Peel upstream alongside the
binary, including build scripts and licenses:
https://github.com/ievy3/Peel-3DS/releases/tag/v0.1.10

For release staging, pass the downloaded ZIP to
`python3 tools/stage-peel-offline.py ROOTFS_STAGING_DIRECTORY /path/to/official.zip`.
Buildroot release builds can also set `BANANA_PEEL_OFFLINE_ZIP` to that file.
The script verifies the archive using the exact integration launcher's size and
checksum, then installs it read-only beneath `/usr/share/banana/peel3ds/`.
On first launch the existing installer verifies and atomically extracts it to
the data partition, preserving shared NAND/SDMC and private settings. Do not
add the ZIP to Git; include the upstream corresponding-source link in releases.
