# DSCore fast-forward direction edges

If a direction was last sampled down and both release and a new press have
since arrived, preserve a released sample in fast-forward. A completed new
tap can be retained for one subsequent sample. No input waits are introduced.
Opposite directions are not synthesized by the delayed sample. Direction
latching at normal speed, hotkeys, touch, and kernel behavior are unchanged.

The isolated SDL injection test uses an ARM64 build of the real frontend. It
exercises clustered and separate direction transitions at 2x and unlimited
with both responsive and stock-like display pacing settings. It does not
test the hardware GPIO/ADC path or real LCD latency.
