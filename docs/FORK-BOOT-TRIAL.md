# RG DS and RG DS Plus boot trials

The bundled updater can make a new installation provisional. It first writes
and verifies the inactive root and its boot files. It validates that both
boot entries name the corresponding partitions on the running boot disk and
that the fallback kernel and device tree exist. Only a package with the hashed
`boot-confirm` marker is eligible. Existing SD PARTLABEL/PARTUUID and internal
RG DS eMMC PARTUUID layouts are supported. A duplicate root identifier or
ambiguous layout is never a reason to switch automatically.

After a successful OTA, the next boot can confirm itself when the menu has
actually submitted a frame to DRM and all queued flips for that frame have
completed. A boot with unavailable data cannot confirm. Powering off
before the menu once does not immediately roll back. After two incomplete
boots, the fallback is scheduled on the next start. A current boot also
falls back when data startup stalls for 15 minutes or the menu never
appears during the three minutes after data preparation. The guard does not
force a reboot while startup may still be writing settings or repairing data:
the fallback is selected for the next restart. Once data preparation finishes,
a guard rollback requests a normal reboot. Both slots share the same data
partition; rollback is not a substitute for backing up saves and settings.

The first upgrade from 0.8.0.5 (or older) uses the old updater. It cannot
write a trial record, so that transition uses the existing manual Previous
version option, even though the new system includes the monitor. No automatic
protection covers a startup failure before Linux reaches and mounts the boot
partition, malformed boot firmware, or failure of the boot media itself.

Diagnostics: `banana/logs/boot-progress.txt` on data, with one previous
copy, and `banana-rolled-back` on the boot partition after an actual
automatic fallback. Rejected or ordinary legacy installations do not
arm a trial. No saved game is copied or rewritten by the boot guard.
