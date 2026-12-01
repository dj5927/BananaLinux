# eMMC installation (experimental)

Based on v0.5.3.6.40. RG DS and RG DS Plus only.

The compiled firmware DTBs enable the non-removable 8-bit eMMC controller.
The shipped Rockchip loader contains SD then eMMC SPL boot order and
`boot_targets=mmc1 mmc0 ...`. No loader/DTB changes are needed for this candidate.
Software tests do not prove physical eMMC startup or every controller timing.

## 512 MiB system slots

New SD full images reserve 512 MiB per A/B system slot. From SD, Settings >
System > Install to eMMC creates the same 512 MiB layout whether the SD
was freshly imaged or is running this release through OTA on 256 MiB slots.
This also applies if BananaOS was already on eMMC. It is a full installation:
back up internal data first, as it erases the eMMC. A same-version repair
launched while booted from eMMC cannot resize the partitions. Standard OTA
still works in a 256 MiB slot, without repartitioning or changing user data.

## Use

1. Boot this version from a BananaOS SD card. Save anything needed from internal
   storage elsewhere before starting. Installation erases the existing internal
   operating system and all its files. Automatic recovery metadata is only a
   boot-area/GPT backup, not a full backup of the old internal contents.
2. Settings > System > Install to eMMC. Read the warning and confirm twice.
3. Wait for completion. Shut down. Remove the BananaOS boot SD, insert a FAT32 or
   exFAT data SD, and power on. Do not leave the BananaOS boot SD inserted when
   testing internal boot, because the loader tries that SD first.
4. Missing folders are created without formatting the SD. Place games in
   `roms/<system>` and BIOS files in `bios/`. BIOS files are not distributed.

Settings, accounts, emulator options and downloaded emulator runtimes stay on
eMMC. The selected SD supplies `roms`, `bios`, `saves`, `states`, `screenshots`
and `store`. Native DraStic, DuckStation, PSP and Dreamcast save paths are mapped
to these SD folders; their configuration files remain internal. Legacy native
data on the same SD is copied into the standard locations only where files are
missing. Existing destination files win. Per-game custom absolute paths in an
emulator's own configuration retain their existing meaning.

FAT/exFAT mounts grant root read/write/execute access and use UTF-8 names. exFAT
is needed for individual files larger than FAT32's 4 GiB limit. The RG DS Plus
uses the first detected non-system SD. Change cards with the handheld shut down.
Live insertion is detected and the game library is rescanned; removal during
gameplay cannot preserve files that were still being written.

The installer discovers one internal MMC device; the CLI accepts no target
path. It rejects mounted, read-only or busy internal storage, a non-SD source,
unavailable source mounts and unknown partition layouts. It backs up boot/GPT
metadata, creates fresh partition UUIDs, copies the loader and both system slots,
reads those bytes back for SHA-256 verification, copies internal settings, and
rewrites extlinux roots to the new UUIDs. The running root partition identifies
slot A/B even after switching from PARTLABEL to PARTUUID. OTA continues to write
the inactive slot on the system disk and preserves UUID arguments and settings.
eMMC hardware boot partitions and their enablement are not modified.

The copied inactive SD slot may hold older firmware that does not identify
PARTUUID roots correctly. Its boot kernel is invalidated on the eMMC copy;
the first subsequent OTA populates that slot safely. Previous version is
therefore unavailable immediately after installation. The original SD slots
and their kernels are retained unchanged.

## Validation boundaries

Tests use sparse loop disks rather than real hardware: GPT/bootloader/root
copy, readback, UUID uniqueness, extlinux A/B selection, settings preservation,
FAT32/exFAT folder creation and native save routing. The actual packaged ARM64
Python imports and boot configuration logic are also tested. Physical boot,
power interruption and the user's current eMMC boot-selection state still need
device verification. Until then this is a prerelease, and stable v40 remains
available.


## v42 consent screens

Installation now has two distinct modal warning screens. The first explains
full internal-storage erasure, installation/power-loss risks, backup and user
responsibility for all problems. The second repeats user responsibility,
including data loss, boot failure and recovery costs, and explicitly asks for
final installation consent. Both screens default to Cancel. Select Agree and
confirm separately on each screen; B cancels before installation begins.
A repeated from the first screen cannot accept the second screen's default.
The wording is a product warning; no legal-enforceability claim is made.

## v43 preflight on kernels without swap

The shipped kernel disables CONFIG_SWAP, which legitimately omits /proc/swaps.
The preflight now accepts that absent optional file. Other read failures remain
fatal, and an existing swaps table containing the target still blocks install.
Regression fixtures cover both boards with the file absent, active target swap,
read errors, mounted aliases and the existing unsafe-target rejections. The same
fixtures also run under the packaged ARM64 Python against the packaged helper.

## v45 operation startup and diagnostics

Storage locking waits up to three seconds for a transient holder, while retaining
mutual exclusion with OTA, SD formatting and another eMMC operation. A continuing
conflict is reported as busy without starting storage writes. Duplicate callers
preserve another running install's progress. The UI clears the old probe status
and treats installation as a separate phase; a stale ready response cannot
reopen consent or allow another request during slow helper startup.

Only Popen creation is retried on EAGAIN. A tool that started, exited with an
error or may have written is never automatically replayed. Stage transitions,
tool-start resource failures and tracebacks are recorded in
`/data/banana/logs/emmc-install.log` and `/run/banana/emmc-install.log`.
Tests reproduce v44's immediate lock EAGAIN and duplicate dispatch under a stale
ready response, validate bounded exclusion/cleanup and run real loop-disk copies.
These reproductions identify code paths compatible with the photo, not the exact
syscall on the unconnected physical device. Physical boot remains unverified.

## v46 completion and current boot storage

The user subsequently confirmed that their device boots internal v45 with the
OS SD removed. An OS SD can select the older SD system at power-on; this is
separate from whether installation or OTA to the internal system succeeded.
The UI now shows the running version, storage type and system disk under
System > Current system, and warns about an inserted BananaOS SD during eMMC
boot. The internal game card row is informational because SD media routing is
automatic; it no longer presents an unrelated second-card toggle.

A read-only installer preview recognizes the actual root mounted from the
internal MMC and displays Already installed on eMMC. It never offers consent
or dispatches installation in that state. Direct CLI installation continues
to require a validated SD root; mismatched runtime disk/root identity fails.

Only after partition and bootloader readback, boot configuration, checked
unmounts and final synchronization succeed does the installer publish its
completion status and atomic /run/banana/emmc-result receipt. Optional JSON
history and backup completion receipts cannot turn verified success into a
failure if the source data partition is full. A fresh install clears the old
runtime receipt while holding the storage lock. The UI keeps verified success
visible even if a stale error arrives, and continues polling an open failed
install view so a delayed verified receipt can recover the display.

The completed screen shows 100%, a separate Y shutdown action, and these steps:
shut down, remove the OS SD, power on without SD, then insert the card after
eMMC boots and optionally choose Format SD card. No SD is erased automatically.
New installations name internal root partitions banana-emmc-a/b and retain
unique PARTUUID boot arguments, preventing shadowing of legacy SD root labels.
Existing installations are not repartitioned by OTA and need no reinstall.

Regression tests cover both boards and display sizes, delayed/stale errors,
internal preview with repeated inputs, root identity, full-SD receipt failures,
negative partition/loader readback and unmount paths, and real disposable loop
installation with preserved source labels/settings. New v46 installation and
power interruption have not been tested on physical hardware. NTFS is pending.
