#!/usr/bin/env bash
# Apply real trial packages through the v66 updater using only scratch files.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
pkg=$(realpath "$1"); board=$2; slot=$3
if [ "$slot" = a ]; then other=b; src=2; dst=3; else other=a; src=3; dst=2; fi
t=$(mktemp -d)
cleanup() { case "$t" in /tmp/tmp.*) rm -r -- "$t";; esac; }
trap cleanup EXIT
mkdir -p "$t"/{boot/{a,b,extlinux},bin,dev,run,data/banana/updates,sys/class/block/{mmcblk0p2,mmcblk0p3}}
for i in 2 3; do
    truncate -s 256M "$t/dev/mmcblk0p$i"
    echo 524288 > "$t/sys/class/block/mmcblk0p$i/size"
done
printf 'original slot bytes' | dd of="$t/dev/mmcblk0p$src" conv=notrunc status=none
echo "$t/dev/mmcblk0" > "$t/run/disk"; echo "$slot" > "$t/run/slot"
echo 'keep user setting' > "$t/data/banana/settings.conf"
cp "$pkg" "$t/data/banana/updates/"
dt=rk3568-anbernic-rg-ds
[ "$board" = rgds ] || dt="$dt-plus"
sed -e "s/@DTB@/$dt/g" -e "s/^DEFAULT .*/DEFAULT $slot/" "$repo/buildroot/board/rgds/extlinux.conf.in" > "$t/boot/extlinux/extlinux.conf"
for s in a b; do echo "v66 $s" > "$t/boot/$s/Image"; done
printf '#!/bin/sh\nexit 0\n' > "$t/bin/mount"; chmod +x "$t/bin/mount"
sed -e "s#/boot/#$t/boot/#g; s#/proc/sys/vm/drop_caches#/dev/null#; s#/sys/class/block/#$t/sys/class/block/#; s#\\[ -b \"\\\$PART\" \\]#[ -f \"\\\$PART\" ]#" "$repo/system/rootfs/usr/libexec/banana/update" > "$t/update"
export PATH="$t/bin:$PATH" BANANA_RUN="$t/run" BANANA_DATA="$t/data/banana" BANANA_BOARD="$board" BANANA_VERSION=0.5.3.6.66
sh "$t/update" apply "$t/data/banana/updates/$(basename "$pkg")"
grep -Fxq "DEFAULT $other" "$t/boot/extlinux/extlinux.conf"
grep -Fxq 'keep user setting' "$t/data/banana/settings.conf"
grep -Fxq "v66 $slot" "$t/boot/$slot/Image"
test "$(head -c 19 "$t/dev/mmcblk0p$src")" = 'original slot bytes'
test -f "$t/data/banana/updates/$(basename "$pkg")"
test ! -e "$t/data/banana/updates/.unpack"
sh "$t/update" switch "$slot"
grep -Fxq "DEFAULT $slot" "$t/boot/extlinux/extlinux.conf"
printf 'V66_APPLY_AND_ROLLBACK_PASS %s %s\n' "$board" "$slot"
