BananaOS 0.7.53 — Kyuhachi X 0.8.1 with the PCM86 FIFO status correction.
The exact 0.7.50 corresponding-source base is included here (build instructions: BUILD-0.8.1.txt).
The current PCM86 implementation is in dosbox-and-build-overlay.tgz, under
compat-linux/src/sound/pcm86io_K117-linux.cpp. The current MIDI implementation is
kyuhachi-x-0.8.1-linux/src/midi/kh_midi_fluid.cpp. See pcm86-midi-0753.patch for differences.
The launcher tells the Linux MIDI backend where to load user-supplied SoundFonts.
No new ROM, SoundFont, or commercial game audio is included.
