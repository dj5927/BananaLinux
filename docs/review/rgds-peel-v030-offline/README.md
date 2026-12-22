# Peel 3DS v0.3.0 offline RG DS / RG DS Plus trial

This review targets v0.8.0.40. The published v0.8.0.39 tag, release and feed
are not part of the change. The package uses Panfrost OpenGL and the official
v0.3.0 OpenGL frontend/core bytes; no original Peel artwork, Vulkan blobs,
separate title-import helper, official whole ZIP, third-party ROM/BIOS or
bundled keys. The author-provided input probe is GPL homebrew built from
published source. OpenDSP is a BSD-licensed replacement.

Only the bundled offline seed is installed. There is no downloader or
external package import. When the seed is invalid or missing, the launcher
only reuses an already validated install. Existing user saves and old slot
remain untouched.

The JSON lock lists each unmodified file with dimensions/size, SHA-256
and reviewed terms, with three original BananaOS pictograms and two additional
notices generated from source. The release must provide no-charge access to
all matching corresponding source, notices and the exact integration commit:
- Official Peel v0.3.0 commit bd43ac7abb739ad0d6fd209972f8c581490348d3 and
  matching download Peel-3DS-v0.3.0-source.tar.gz (81,830,106 bytes,
  303c66e3338fe23d584dd3a5107d1940c7a215b4247d03b459fa83937156268d).
- OpenGL Mesa additionally pins its upstream tree and patches in the source
  archive's standalone/mesa/sources.lock. OpenDSP uses its separate BSD terms.
- The upstream source archive remains at origin, not mirrored with its artwork.
- Arm's Mali EULA conditionally allows redistribution; this RG-only first
  bundle omits Vulkan pending matching kernel ABI and physical GPU validation.

Deterministic cleaned seed: 64,810,398 bytes, SHA-256
e939d57d941f164796292bbd3a03dfeb4d5c4167787f70469127b34d49fcae52.
Use pack-offline-peel.py with the official pinned ZIP, the JSON lock and new
output path. RG Actions downloads it as build input only, never on the console.
The full output is validated with the existing updater on file-backed A/B
slots and an independent rootfs/launcher and seed re-read; this does not prove
physical rendering or gameplay.
