# v97 stability and game settings follow-up

[10%] 2026-12-02. User requests: review 3DS opt1 regressions (some games now crash at particular scenes); stage RetroArch option edits and validate/save only on final exit; add game-settings-only reset in every platform X menu, including standalone emulators. Preserve ROMs, saves, title/art metadata, global defaults, and the v96 DSCore candidate currently being tested.

Baseline: deployed96 firmware/history161136a31e9eacf781d2de5c188f584c9be11dd3. New firmware worktree /home/banana-builder/banana-v97-work, branch fix/v97-stability-settings. Prior96 source, binaries and OTA remain intact. 3DS opt1 source7bf9556fe26936d8f3be5e566da8e55af342ae2f, baseline93 tag1f9a6d132e7962ceeeed0b91b2de5de166aa68be. New engine worktree /home/banana-builder/banana-3ds-v97-source checkout process3af155239e6f48a79d397d57bcb50c06; monitor until finished.

Confirmed UI delay: each key edit calls a new Python helper set/unset, validates metadata, writes profile and rereads all options. Plan one staged UI edit set, one atomic backend batch on exit with errors retained for retry. Reset must bypass core probing so a broken option/profile cannot block recovery. Enumerating actual launch paths for RA, DSCore, SA, RPG and legacy DS overrides. Asked user for 3DS crashing titles/scenes; reply pending. No claimed physical crash reproduction yet. No device data or live96 changed.

Resumed on published v96 (feed and exact firmware checkout checked). DSCORE is
now the same label for inherited and directly selected emulators. The user
asked to restore original DSCore fast-forward behavior; target is the exact
published v91 executable from both model OTAs, SHA256
82a3934826b72f8f4aa452811e7253a486e892439c11418c833136f471bd166e.
The two post-v91 fast-forward patches are inactive, earlier patches stay.
Reset is scoped to BananaOS profiles and identified native libretro
overrides. Ambiguous legacy basename/title-code settings are preserved with
a notice; unrelated games, saves, files and global settings are not reset.
