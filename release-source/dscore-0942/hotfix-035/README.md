# BananaOS DSCore post-0.8.0.34 follow-up

The shipped ARM64 DSCore is built from the accompanying corresponding source.
The direct KMS fast-forward lane checks for a completed flip without waiting
and skips display work when no buffer is free. A timing probe records a
bounded set of phase durations; it does not capture button labels, game bytes,
or save data. Normal-speed settings and established hotkeys are unchanged.

The desktop synthetic test covers empty and ready DRM event queues and routes
an event for one panel when read from the other lane. An ARM64 SDL test covers
button transitions and menu opening and closure in unlimited and 2x fast-forward.
These do not establish real-panel latency.
