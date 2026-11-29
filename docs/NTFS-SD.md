# NTFS game/data SD cards (v48)

The game/data SD supports FAT32, exFAT and NTFS. eMMC system/settings storage
remains exFAT. NTFS support is also available for the RG DS Plus second data
card. It does not make an NTFS-only card into a BananaOS boot/system card.

The removable card is mounted read/write with the matching Linux NTFS3 module,
UTF-8 filenames, root ownership and permission masks for game data. BananaOS uses lowercase standard folder names, such as roms/psx and saves.
Existing files and differently named folders are not renamed or deleted.
The nocase mount option makes ROMS/PSX and roms/psx address the same paths,
including the first file access after a remount or reboot. Optional sparse
allocation remains disabled. The NTFS3 inode cold-name validation fix is in
9999-ntfs3-respect-nocase-for-cold-inode-name-validation.patch; the directory
index and inode name validation now both use the NTFS upcase table when nocase
is enabled. Without nocase, the original exact-case behavior is retained.
Missing ROM, BIOS, save, state and other standard folders are created through
the same media-layout helper. Existing files are retained. eMMC game/save bind
mounts use the SD; system and emulator settings stay internal. User themes and
settings can be backed up to and restored from SD; see USERDATA-BACKUP.md.

No force mount, hibernation-file removal or automatic ntfsfix is used. A volume
that the driver cannot mount writable stays unavailable; check/repair it on
Windows and shut Windows down cleanly before inserting it again. Never remove
the SD while a game or file transfer is writing to it.

System > Format SD card offers FAT32, exFAT (default) and NTFS. All choices
erase the whole card's previous partition layout and create one full-size data
partition and the standard folders. Both separate warnings default to Cancel.
The formatter still requires actual eMMC boot, exactly one removable SD,
matching card identity, valid confirmation and strict unmount. NTFS driver
and formatter availability are checked before erasure. Completion follows
write/sync/unmount/remount/read verification for NTFS. This is quick formatting, not secure overwriting of every sector.

The incremental firmware retains the original compressed kernel and DTBs.
ntfs3.ko is built for 7.2.7-banana from the exact version and corresponding
configuration/patches; module vermagic alone is insufficient to validate ABI.
Validation includes loading into the decompressed original release kernel in
QEMU, formatting and mounting with the target ARM64 tools, Unicode/case lookup,
files beyond 4 GiB, save binds and remounts. Disposable loop tests independently
validate NTFS output using NTFS-3G, full repartitioning and folder preservation.
Physical device testing is separate from these tests.

Rebuild mkntfs and the incremental module with tools/build-ntfs-support.sh.
Full Buildroot builds select banana-ntfs-tools and NTFS3 from the defconfigs.
The NTFS source asset contains original NTFS-3G 2026.9.28 and Linux 7.2.7
archives, hashes, kernel inputs and the reproduction script.

Upstream references:
- https://github.com/tuxera/ntfs-3g/releases/tag/2026.9.28
- https://www.kernel.org/doc/html/latest/filesystems/ntfs3.html
