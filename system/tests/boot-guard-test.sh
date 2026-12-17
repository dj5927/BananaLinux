#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
run_case() (
 mode=$1; slot=$2; outcome=$3
 next=b; [ "$slot" = a ] || next=a
 t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT
 mkdir -p "$t"/{bin,dev,run,data/banana,boot/a,boot/b,boot/extlinux,pkg,sys/class/block/mmcblk0/device}
 type=SD; tag=root
 if [ "$mode" = emmc ]; then type=MMC; tag=emmc; fi
 echo "$type" > "$t/sys/class/block/mmcblk0/device/type"
 echo "$t/dev/mmcblk0" > "$t/run/disk"
 echo "$slot" > "$t/run/slot"
 touch "$t/run/boot-volume-verified"
 dt=rk3568-anbernic-rg-ds.dtb
 for q in a b; do
   idx=2; [ "$q" = a ] || idx=3
   part=mmcblk0p$idx; k="$t/sys/class/block/$part"
   mkdir -p "$k"; echo 1048576 > "$k/size"; echo "PARTNAME=banana-$tag-$q" > "$k/uevent"
   printf '%s-old-slot\n' "$q" > "$t/dev/$part"
   printf '%s kernel\n' "$q" > "$t/boot/$q/Image"; printf '%s dtb\n' "$q" > "$t/boot/$q/$dt"
 done
 {
   printf 'DEFAULT %s\n' "$slot"
   for q in a b; do
     tok=PARTUUID=fixture-$q; [ "$mode" != sd-label ] || tok=PARTLABEL=banana-root-$q
     printf 'LABEL %s\n  LINUX /%s/Image\n  FDT /%s/%s\n  APPEND root=%s rootwait\n' "$q" "$q" "$q" "$dt" "$tok"
   done
 } > "$t/boot/extlinux/extlinux.conf"
 for x in mount sync; do printf '#!/bin/sh\nexit 0\n' > "$t/bin/$x"; done
 cat > "$t/bin/blkid" <<'B'
#!/bin/sh
for last do :; done
case "$last" in *mmcblk0p2|*mmcblk1p2) echo fixture-a;; *mmcblk0p3) echo fixture-b;; *) exit 2;; esac
B
 printf '#!/bin/sh\necho reboot > "%s/run/reboot-called"\n' "$t" > "$t/bin/reboot"
 # Only the guard's boot waits are shortened. Successful slow startup still takes multiple polling passes.
 cat > "$t/bin/sleep" <<'B'
#!/bin/sh
/bin/sleep 0.10
B
 chmod +x "$t/bin/"*
 printf 'new kernel' > "$t/pkg/Image"; printf 'new DTB' > "$t/pkg/$dt"; printf 'new squashfs payload' > "$t/pkg/rootfs.squashfs"
 printf 'rgds\n' > "$t/pkg/board"; printf '0.8.0.6\n' > "$t/pkg/VERSION"
 [ "$outcome" = legacy ] || printf 'banana-boot-trial-v1\n' > "$t/pkg/boot-confirm"
 (cd "$t/pkg"; sha256sum * > ../sum; mv ../sum sha256sums)
 if [ "$outcome" = unsigned-marker ]; then sed -i '/ boot-confirm$/d' "$t/pkg/sha256sums"; fi
 sed -e "s|/sys/class/block/|$t/sys/class/block/|g" -e "s|/boot/|$t/boot/|g" -e "s| /boot | $t/boot |g" \
     -e "s|/usr/libexec/banana/boot-syncfs|$repo/system/rootfs/usr/libexec/banana/boot-syncfs|g" \
     -e "s|/dev/mmcblk}|$t/dev/mmcblk}|g" -e 's/\[ -b "$PART" \]/[ -f "$PART" ]/' \
     -e 's|/proc/sys/vm/drop_caches|/dev/null|' -e 's~\[ "$(id -u)" -eq 0 \] || exit 1~:~' \
     "$repo/system/rootfs/usr/libexec/banana/update" > "$t/update"
 sed -e "s|/boot/|$t/boot/|g" -e "s|/usr/libexec/banana/update|$t/update|g" \
     -e "s|/usr/libexec/banana/boot-syncfs|$repo/system/rootfs/usr/libexec/banana/boot-syncfs|g" \
     "$repo/system/rootfs/usr/libexec/banana/boot-guard" > "$t/guard"
 chmod +x "$t/update" "$t/guard"
 export PATH="$t/bin:$PATH" BANANA_RUN="$t/run" BANANA_DATA="$t/data/banana" BANANA_BOARD=rgds BANANA_VERSION=0.8.0.5
 export BANANA_BOOT_WAIT_DATA=15 BANANA_BOOT_WAIT_MENU=4
 printf 'saved data\n' > "$t/data/banana/user.sav"
 original=p2; [ "$slot" = a ] || original=p3
 if [ "$outcome" = unsigned-marker ]; then
    if "$t/update" apply "$t/pkg" > "$t/log" 2>&1; then cat "$t/log"; return 1; fi
    grep -q 'marker isn.t verified' "$t/log"
    grep -q "DEFAULT $slot" "$t/boot/extlinux/extlinux.conf"
    [ ! -f "$t/boot/banana-boot-trial" ]
    grep -Fxq "$slot-old-slot" "$t/dev/mmcblk0$original"
    echo "PASS $mode $slot $outcome"
    exit 0
 fi
 "$t/update" apply "$t/pkg"
 grep -Fxq "DEFAULT $next" "$t/boot/extlinux/extlinux.conf"
 echo "$next" > "$t/run/slot"
 export BANANA_VERSION=0.8.0.6
 if [ "$outcome" = legacy ]; then
    [ ! -e "$t/boot/banana-boot-trial" ]
    "$t/guard" watch
    grep -Fxq "DEFAULT $next" "$t/boot/extlinux/extlinux.conf"
    echo "PASS $mode $slot $outcome"
    exit 0
 fi
 [ -f "$t/boot/banana-boot-trial" ]
 case $outcome in
 success)
    (/bin/sleep .65; touch "$t/run/boot-data-ready" "$t/run/boot-ok") &
    ;;
 timeout) touch "$t/run/boot-data-ready" ;;
 interrupted)
    # Simulate two boots losing power before their menu confirmation.
    "$t/update" boot-trial start >/dev/null
    "$t/update" boot-trial start >/dev/null
    ;;
 wrong-uuid)
    sed -i "s/root=PARTUUID=fixture-$slot/root=PARTUUID=wrong/" "$t/boot/extlinux/extlinux.conf"
    ;;
 clone)
    mkdir -p "$t/sys/class/block/mmcblk1p2"; touch "$t/sys/class/block/mmcblk1p2/uevent"
    ;;
 missing-kernel) unlink "$t/boot/$slot/Image" ;;
 changed-trial)
    # A user opts for the other slot while the monitor is live; it must not issue a reboot.
    (
      for i in $(seq 1 200); do
        if grep -q ' 1$' "$t/boot/banana-boot-trial" 2>/dev/null &&
           "$t/update" switch "$slot" >/dev/null 2>&1; then exit 0; fi
        /bin/sleep .02
      done
      exit 1
    ) &
    switch_pid=$!
    ;;
 unverified-disk) unlink "$t/run/boot-volume-verified" ;;
 stall) ;;
 *) exit 2 ;;
 esac
 "$t/guard" watch
 if [ "$outcome" = success ]; then
    "$t/guard" progress
    grep -Fxq 'boot complete: menu displayed' "$t/data/banana/logs/boot-progress.txt"
 fi
 case $outcome in
 timeout|stall|interrupted)
    grep -Fxq "DEFAULT $slot" "$t/boot/extlinux/extlinux.conf"
    grep -q "slot $next to $slot" "$t/boot/banana-rolled-back"
    [ ! -e "$t/boot/banana-boot-trial" ]
    [ "$outcome" != timeout ] || test -f "$t/run/reboot-called"
    [ "$outcome" = timeout ] || test ! -e "$t/run/reboot-called"
    ;;
 success)
    grep -Fxq "DEFAULT $next" "$t/boot/extlinux/extlinux.conf"
    [ ! -e "$t/boot/banana-boot-trial" ]
    [ ! -e "$t/run/reboot-called" ]
    ;;
 changed-trial)
    wait "$switch_pid"
    grep -Fxq "DEFAULT $slot" "$t/boot/extlinux/extlinux.conf"
    [ ! -e "$t/run/reboot-called" ]
    [ ! -e "$t/boot/banana-rolled-back" ]
    ;;
 *)
    grep -Fxq "DEFAULT $next" "$t/boot/extlinux/extlinux.conf"
    [ ! -e "$t/run/reboot-called" ]
    [ ! -e "$t/boot/banana-rolled-back" ]
    ;;
 esac
 grep -Fxq "$slot-old-slot" "$t/dev/mmcblk0$original"
 grep -Fxq 'saved data' "$t/data/banana/user.sav"
 echo "PASS $mode $slot $outcome"
)
run_case emmc a success
run_case emmc b timeout
run_case sd-label a timeout
run_case sd b success
run_case emmc a stall
run_case emmc b interrupted
run_case emmc a wrong-uuid
run_case emmc b clone
run_case sd a missing-kernel
run_case sd a unverified-disk
run_case sd b changed-trial
run_case sd a unsigned-marker
run_case emmc b legacy
echo BOOT_GUARD_FIXTURES_PASS
