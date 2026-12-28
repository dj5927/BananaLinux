# RG DS / RG DS Plus FBNeo dual display trial

Baseline: firmware 0.8.0.42 (dcc9728), BananaFront upstream
1e087ab262b0eacf093eb20a7061b620ce7d7e43 and patches 0001?0018.
No FBNeo engine, save/state paths, menus, kernel, or other emulators changed.
This branch is a trial; no physical speed/quality claim or stable OTA change.

## Changes
- The old dual scaler copied repeated rows **from the DRM scanout mapping**.
  It is write-combined memory, not normal cached RAM. Keep one expanded row
  in ordinary memory and write it to both panels. The software output
  remains bit-exact for RGB565 and XRGB8888.
- The optional native path copies the rotated original frame once into a
  native-sized framebuffer and uses two separate plane source crops, sharing
  the same framebuffer. Integer split and equal width required, and the
  actual joint atomic TEST_ONLY check is mandatory on each geometry/format.
  If unavailable, retain the improved nearest CPU path. VOP2 filtering is
  bilinear: actual panel appearance and performance must be compared.
- The trial launcher attempts native first only for FBNeo dual mode. An
  optional file on the BANANA SD data partition,
  banana/fbneo-dual-scaler, containing exactly cpu or plane overrides it
  for easy A/B. Restart the game after changing the file.
- Keep both flip completions before reusing the shared FB, record 600-pair
  gap statistics, count a completed pair once, and include dual commit work
  in the existing CPU clock policy. No display timing or governor limits
  changed.

## Verification
Apply these firmware patches in numerical order to the exact upstream
commit. Tests in system/tests/fbneo-dual include 32 pixel and stride cases
plus six crop cases on both host and AArch64 QEMU. The KMS mock exercises
native probe/commit, different event orders, duplicate frame, canvas restore,
grab, rejected probe and rejected real commit with CPU fallback. The real
ARM64 binary loads using both exact 0.8.0.42 rootfs libraries.
These tests do not emulate the physical DRM driver. Compare the same stage
of one vertical FBNeo game with cpu vs plane for at least thirty seconds.
The log is /data/banana/logs/bananafront.log. Check native acceptance,
dual flip gap, fps/vblank/commit time, handoff, menu, audio, and image seam.
No hardware acceptance is claimed until observed on each device. If CPU mode
is desired, set the file to cpu; if native is rejected, automatic CPU fallback.

Local trial version is 0.8.0.42.1, using the standard .42 A/B updater
format, with three changed rootfs paths only: the frontend, launcher
and /etc/banana/version. Original kernel, DTBs, boot confirmation,
runtime archives, 512 MiB slots, and every other rootfs entry matched
the existing per-board .42 package. Both reconstructed root filesystems
were independently extracted, hashed and checked against the expected
inventory. The two per-board receipts and reproduction helper are in
docs/review/rgds-fbneo-dual-trial/. No public OTA feed was changed.
