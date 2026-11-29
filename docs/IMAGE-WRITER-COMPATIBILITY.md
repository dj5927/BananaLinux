# Image writer compatibility investigation

User report: Rufus-written cards fail to start while Raspberry Pi Imager 1.9.6
works. On 2026-11-29 the user confirmed v48 still fails when written with Rufus.
No failed physical-card dump or Rufus log has yet been supplied.

## v49: Windows GPT relocation reproduced and corrected

Both published v48 raw images have primary entries at LBA 2 but FirstUsableLBA
18765. Windows can place the primary 32-sector entry array immediately before
FirstUsableLBA, at LBA 18733. That position overlaps the final 16 KiB of the
unlisted Rockchip loader (the loader starts at sector 64). This behavior is
also described in the upstream report:
https://github.com/pbatard/rufus/issues/2573

We reproduced this on Windows using new, disposable fixed VHD files containing
the exact v48 image, extended to 1 GiB to represent a larger SD. After attach,
Get-Partition, Update-Disk and Update-HostStorageCache, the old image's primary
array moved from LBA 2 to 18733 and the loader's SHA-256 changed. In an otherwise
identical candidate with canonical FirstUsableLBA 34, the array remained at LBA
2 and the loader SHA-256 was unchanged. Both virtual disks were detached after
the test; no existing physical disk was written.

v49 normalizes FirstUsableLBA to the end of the actual primary GPT array (34 for
128 entries) in BOTH GPT headers and recalculates their CRCs. The entry array,
partition offsets/IDs, loader, boot filesystem and root slots are not moved.
The incremental image builder and the full Buildroot post-image recipe both
run tools/image-protect-boot.py before compression. The full-image regression
checks prove only the two header bounds/CRCs change from a protected v48 image,
all loader/payload bytes stay equal, and repeated normalization is idempotent.

This is a reproduced Windows loader-corruption fix. It is not yet a physical
Rufus-written SD boot result. Testing the user's failure still requires writing
a NEW v49 full image; OTA does not repair a previously overwritten SD loader or
change that card's GPT. writer-card-check.ps1 now reports the actual card's
FirstUsableLBA, primary array LBA and overlap with the loader.

## Earlier ESP/no-automount hardening

Inspected primary sources: pbatard/rufus src/format.c (WriteDrive and
FormatThread cleanup) and raspberrypi/rpi-imager v1.9.6 src/downloadthread.cpp.
Rufus writes a DD image sequentially then refreshes layout and explicitly
remounts the first supported non-ESP filesystem. Imager saves the first 4 KiB
until the end of writing/verification and ejects when enabled. Thus their
interaction with Windows automount differs even when the image payload agrees.

Previous Banana images marked the firmware FAT partition Microsoft Basic Data,
which makes it a candidate for Rufus's final remount. The v41 full-image
candidate instead marks it EFI System Partition and sets GPT no-automount (bit
63), retaining the legacy bootable attribute, all partition offsets, partition
UUIDs, Rockchip loader bytes and firmware contents. Genimage's source recipe and
the incremental image builder both produce this metadata. U-Boot loads extlinux
from the same FAT partition; this does not introduce a PC EFI boot requirement.

This is an image compatibility hardening, not proof that Windows automount was
the reported cause. Both new GPT copies and their CRCs are checked, and the
loader and filesystem payload are compared independently. Existing OTA cards
keep their original disk metadata; this change applies to newly written full
images. Physical Rufus and Imager A/B boot tests are still needed.

For diagnosis, keep the Rufus log and run tools/writer-card-check.ps1 immediately
after writing, before the card's first handheld boot. It reads only the selected
non-system removable disk and compares its MBR/GPT/loader and boot filesystem
against the chosen raw image. A result from a working Imager-written card with
the same image/card/reader is useful to distinguish actual changed bytes from
partition-table repairs or device/flush issues.
