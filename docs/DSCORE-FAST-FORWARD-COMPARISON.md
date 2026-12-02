# DSCORE fast-forward: BananaOS versus source baseline

The v98 release uses the single executable extracted from both public v91 OTA
images. Its SHA-256 is 82a3934826b72f8f4aa452811e7253a486e892439c11418c833136f471bd166e.
The bundled source starts with kleinrein/rgds-core a9691b9e4408518594adfe07211cd716f000f9b6.
In the v91-derived BananaOS build, SDL audio.cpp and audio.h are unchanged
from that upstream revision, including upstream's fast-forward audio discard.
Rolling back the audio changes does not roll back BananaOS output changes.

* Upstream RG DS configuration disables vsync and exports SDL_RENDER_VSYNC=0.
  BananaOS uses video.vsync=true unless another profile changes it. This matters
  for SDL/KMS fallback; a hardware log from that route shows both panels
  running with vsync on. It is not evidence of a wait in direct RGA.
* The BananaOS 2x Vulkan + RGA + sharp-bilinear route carries enhanced frames
  for both panels through Display::draw_async. Its caller can wait for the
  prior presentation and staging work before the next input poll and audio
  push. It then copies the enhanced frames for the asynchronous output worker.
  This is the strongest port-specific candidate for 3D input latency with RGA.
* The upstream profile uses uncapped fast-forward with ff_skip=3; BananaOS
  defaults to a cap of 2x. Match the cap before comparing results.

Use the same scene, renderer, 1x/2x, cap and filter. First compare RGA on and
off. Then with RGA off compare SDL VSync off and on. Record the active output
route, timing, actual running speed and input response. 1x alone does not
eliminate the waits. No claim of hardware reproduction is made here. A v99 candidate targets only waiting to present while already presenting in fast-forward. Keep the normal-speed presentation and prior audio policy on the v91 baseline.

More exact isolation: in BananaOS, frontend/sdl/video/present_rga.cpp
passes Sharp Bilinear through shader_scale_.draw on the CPU before RGA.
Both panels are staged on the same worker in frontend/sdl/display.cpp; the
next draw waits for that worker, whose work may include previous DRM
page-flip/free-buffer and synchronous V4L2 waits. The upstream RG DS launcher
instead uses the SDL/GPU path when a post-processing filter is selected.
Compare RGA + Sharp Bilinear, RGA with shader Off, and RGA Off + VSync Off,
with renderer, resolution, cap and scene unchanged. Capture display path and
cadence (DS_FPS, DS_CADENCE_LOG, DS_AUDIO_QUEUE and DS_PRESENT_PROFILE);
turning off SDL VSync alone does not remove waits in the direct RGA path.
