# RG DS / RG DS Plus: opt-in console raw saves

This is a review/QA opt-in, not an on-card migration. With no setting the
launchers behave as before. Set `console_raw_saves = on` once in
`/data/banana/settings.conf` on a **test card**. Remove the line to return to
the prior mode for titles with no scoped progress; that does not move or
delete any files. On an unpaired card, turning it off does not make already
created saves disappear: an unambiguous ROM with identical bytes and an
existing scoped save still uses that folder. If a title has scoped progress,
subsequently pairing the card, creating a conflicting flat copy, or changing
its path/overrides so it cannot safely be opened triggers an explicit launch
error rather than silently showing a blank flat save. Restore the verified
ROM and settings. Home sync itself does not honor this experimental guard;
do not pair a test card with scoped progress until sync lookup is validated.

| System | Only bundled core | Only native ROM files | Shared path |
|---|---|---|---|
| NES | BananaNES | `.nes` | `/data/saves/nes/<ROM stem>.srm` |
| SNES | Snes9x | `.sfc`, `.smc` | `/data/saves/snes/<ROM stem>.srm` |
| Mega Drive | PicoDrive | `.md`, `.gen` | `/data/saves/megadrive/<ROM stem>.srm` |

BananaFront receives the same directory as RetroArch's per-run append option.
The core may also use its raw RTC `.rtc` file there. No conversion, transfer or
sharing of different cores' savestates is attempted. GB/GBC, GBA, DS and every
other platform/alternate core continue their existing behavior; ZIP/7z media
is not admitted. Existing flat raw files take precedence regardless of size or
age. The opt-in routes skip `saves-flat` so a newer old core-directory file
cannot replace a flat save when launching. If only an old core-directory file
is present, the opt-in refuses the launch rather than guessing or writing a
new conflicting save; the prior layout is still available without the opt-in.

The selector needs an unambiguous case-insensitive basename in its system
per both visible cards. It puts a local ROM SHA256 receipt in
`/data/banana/raw-console-saves/`, not in the syncable saves tree. That receipt
keeps a newly inserted different SD2's same-named ROM from claiming a
previously reserved path. It will not adopt a hand-copied namespaced raw save
with no receipt. An ambiguous title remains on the prior flat lookup; files
are not copied or merged. Unsafe links in a selected write path block launch.
The per-launch journal only recovers the exact scoped save directory key;
the user's unrelated configuration and all state paths are left alone.

Manual RetroArch save paths, extra sorting, content-directory preferences
and custom save-path overrides are not replaced by the new scope. Paired
Home-server configurations stay on the prior path while lookup is coordinated:
the card's `/data/banana/romsync.json` is considered paired when it has both
nonempty `server` and `token` values (matching banana-sync). The backend name
is not assumed; malformed/unsafe pairing records also disable grouping. RomM
currently downloads most systems to flat paths. Romhost can transfer the
nested path, but not the local ROM-identity receipt. No sync code is changed.

Tests: run `python3 -B system/tests/raw-console-saves-test.py` and
`python3 -B system/tests/raw-console-save-launchers-test.py`. The latter
executes both real shell launchers with isolated data and recording emulator
stubs; it does not run a real game or prove physical save interoperability.
