# RG DS / Plus 0.8.0.49
Exact .48 firmware baseline. Fix only two reported issues:
- Transient notices/volume banners were classified as blocking modal and revoked the active Tube session. Use existing temporary menu suspend/resume so notices remain visible, playback state/worker preserved. Actual quit/parental/lease loss still revoke.
- Native audio process can receive SIGSEGV (-11) during in-game playback. Underlying physical-device crash site unknown. One scoped recovery on the same selected source and current video clock, not media re-resolution, no retry on explicit access failure, no game restart. Diagnostics record numeric signal/mode/position only. Tube source commit 4567af1df7457e8c6059c27d0cf95a602af1699a.
- 48 Python regression tests; local HTTP to ARM64 fixture decoder and PCM credits with injected SIGSEGV, nonzero PCM before and after, one source selection. Native fixture only uses a locally generated tone. ARM64 notification ownership tests reproduce baseline close and pass corrected repeated suspend/resume at both 640x480 and 1024x768. Explicit pause and blocking modals preserved. Device audio and spontaneous crash still require real-device confirmation.

Packaged preview.py tested at playback clock 5.555s: 244320 PCM frames before injected SIGSEGV, 50640 after recovery, both nonzero, one source resolution.
