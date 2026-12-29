# Kyuhachi X v0.8.2 RG DS native port candidate

The upstream release is [v0.8.2](https://github.com/ataho99/kyuhachi-x/releases/tag/v0.8.2),
commit 160bdd6fb8b495a315ee611459953db4d9035d63. Its published binaries are Android/Windows,
not drop-in RG DS Linux binaries.

Prepare from:
- [Previous RG DS v0.8.1 corresponding source](https://github.com/dj5927/BananaLinux/releases/download/v0.7.53/Kyuhachi-X-0.8.1-BananaOS-0.7.53-corresponding-source.tar.gz).
- [Pinned upstream source tarball](https://codeload.github.com/ataho99/kyuhachi-x/tar.gz/160bdd6fb8b495a315ee611459953db4d9035d63).

`python3 prepare-082.py OLD_PORT.tar.gz UPSTREAM.tar.gz NEW_WORK_DIRECTORY` validates both inputs
before extraction, reproduces the three-way merge over the previous Linux changes and resolves
three overlapping source changes. Keep the previous direct disk selection, global/per-game
render controls, MIDI program-preserving pause, PCM86 correction and existing native Linux host.
Explicitly merge upstream CD-DA/CCD track fix and ADPCM direct-output changes into the
actual Linux core overlay; the Android-only dual-screen Java helper remains Android-only.
The user's custom database directory under its writable configuration home has last precedence.

The resulting source also contains the new upstream Korean game description database.
When packaging, include its notices and keep the bundled database separate from user-provided
`db/*.ini`; do not include game images, BIOS, proprietary samples or SoundFonts.
The Linux native runtime must be rebuilt and tested with original game/save paths, touch/dual panel,
MIDI/CD-DA, custom DB, and Korean title discovery. ARM64 build completed (325 objects; strict link 320 included objects, no undefined references).
The stripped candidate SHA-256 is `b9134d92ca9d12bbba84e647d1b46dea210692eac3b01c3bbdc89ca5ac573f78`. Both exact RG DS / Plus 0.8.0.49 roots booted a synthetic PC98 disk, loaded 275 Korean game descriptions and exited normally (560 / 547 frames with dummy SDL). Hardware MIDI/CD and physical display/touch performance remain unverified; no OTA has been published.
