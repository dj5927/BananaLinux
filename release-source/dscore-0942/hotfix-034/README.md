# DSCore 0.9.4.2 trial hotfix (.34)

Applies to the exact .33 patched engine tree, in the order numbered here.
The .34 companion GPL source archive already includes these changes, so do not reapply them there.
Only the packaged standalone DSCore executable is replaced; the headless companion, launchers, UI, settings paths and defaults are unchanged.

- Paused BananaOS menus present independently of any saved gameplay frame, including software 1x. Hardware composition receives bounds for painted overlay pixels.
- Fast-forward attempts to present recent frames without queuing stale ones behind busy graphics work and prioritizes input-triggered redraws. The normal-speed path and the common F chords are retained. For a temporary benchmark against the old cadence set BANANA_DSCORE_FF_RESPONSIVE=0 in the emulator environment.
- A/B install and boot checks are virtual, and do not measure real RG DS display, audio or controller-to-panel latency.

The capped audio playback rate stays the same as .33 to avoid queue starvation on slower devices; only the audio queue is reset on fast-forward entry/exit.
