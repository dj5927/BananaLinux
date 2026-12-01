# DSCore's experimental RGA 2D output

RG DS and RG DS Plus use the Rockchip V4L2 memory-to-memory RGA module
included in a **matching new BananaOS kernel build**, not the Mali GPU.
In F > Quick settings > DSCore full settings > Screen/GPU, enable
**RGA 2D scaling** (기본값: 끄기) and restart the game. Software 3D or
Vulkan 3D at 1× is supported. Higher Vulkan render scales stay on SDL
to preserve the enhanced image. The hardware scaler uses bilinear
filtering. Rotated or unsupported scanout also stays on SDL.

Both panels must open RGA over KMS; otherwise the game opens with the
existing two SDL windows. On an RGA job failure mid-game, both panels
switch to CPU scanline scaling on the same KMS session. A failed buffer
is not flipped. The same BananaOS pause menu, touch route, volume and
notification UI work on both output paths. The title bar displays the
active 2D output as well as the configured 3D backend.

The native 256×192 image is copied into a source DMA buffer. RGA scales
straight into the final KMS DMA buffer; there is no extra panel-sized
SDL texture upload. Normal gameplay does not construct an overlay
renderer unless a notification, volume bar, fast-forward marker or FPS
counter is visible. The launcher never overwrites old saves or profiles
to enable the option.

## Testing

- The application log is '/data/banana/logs/dscore/dscore.log'. Look for
  'RGA 2D active on both panels', 'RGA unavailable for both panels',
  or 'RGA lost'. With 'DS_PRESENT_PROFILE=1' in the launcher environment,
  clean exit reports RGA job times per panel.
- Test a homebrew ROM on both models with RGA on and off: upper/lower
  mapping and lower touch, F menu/restart, save/load, volume, repeated
  exit and re-entry, sleep/wake, and both supported 3D modes. For latency,
  record the button and panel together at high frame rate under the
  same game, settings and refresh rate. V4L2 job time alone is not
  input-to-photon latency.
- Host regression without hardware ('SRC' is the patched dscore/src):

      g++ -std=c++17 $(pkg-config --cflags sdl2) -I"$SRC" \
        system/tests/dscore-rga-mock.cpp "$SRC/frontend/sdl/video/present_rga.cpp" \
        -Wl,--wrap=open,--wrap=ioctl,--wrap=poll $(pkg-config --libs sdl2) -ldl -pthread -o /tmp/rga-mock
      /tmp/rga-mock

The host mock exercises buffer flow, overlay cleanup and an injected V4L2
error at both resolutions. It does not emulate the real RGA hardware,
KMS scanout timing or the panel.
