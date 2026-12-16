#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
run_case() (
 s=$1; typ=$2; a=$3; b=$4; expected=$5; mode=${6:-uuid}; duplicate=${7:-no}
 t=$(mktemp -d); trap 'rm -rf -- "$t"' EXIT
 mkdir -p "$t"/{bin,dev,run,data/banana,boot/a,boot/b,boot/extlinux,pkg,sys/class/block/mmcblk0/device}
 printf '%s\n' "$typ" > "$t/sys/class/block/mmcblk0/device/type"
 printf '%s\n' "$t/dev/mmcblk0" > "$t/run/disk"
 printf '%s\n' "$s" > "$t/run/slot"
 is=a; [ "$s" = a ] || is=b
 next=b; [ "$s" = a ] || next=a
 dt=rk3568-anbernic-rg-ds.dtb
 for q in a b; do
   if [ "$q" = a ]; then idx=2; pn=$a; else idx=3; pn=$b; fi
   np=mmcblk0p$idx; k="$t/sys/class/block/$np"
   mkdir -p "$k"; printf '1048576\n' > "$k/size"; printf 'PARTNAME=%s\n' "$pn" > "$k/uevent"
   printf '%s\n' "$q-old-slot" > "$t/dev/$np"
   printf '%s kernel\n' "$q" > "$t/boot/$q/Image"; printf '%s dtb\n' "$q" > "$t/boot/$q/$dt"
 done
 {
   printf 'DEFAULT %s\n' "$s"
   for q in a b; do
     cause=fixture-$q
     if [ "$mode" = swapped ]; then [ "$q" = a ] && cause=fixture-b || cause=fixture-a; fi
     tok=PARTUUID=$cause; [ "$mode" != label ] || tok=PARTLABEL=banana-root-$q
     printf 'LABEL %s\n  LINUX /%s/Image\n  FDT /%s/%s\n  APPEND root=%s rootwait\n' "$q" "$q" "$q" "$dt" "$tok"
   done
 } > "$t/boot/extlinux/extlinux.conf"
 if [ "$duplicate" = yes ]; then mkdir -p "$t/sys/class/block/mmcblk1p2"; touch "$t/sys/class/block/mmcblk1p2/uevent"; fi
 printf '#!/bin/sh\nexit 0\n' > "$t/bin/mount"
 printf '#!/bin/sh\nexit 0\n' > "$t/bin/sync"
 cat > "$t/bin/blkid" <<'B'
#!/bin/sh
for last do :; done
case "$last" in *mmcblk0p2|*mmcblk1p2) echo fixture-a;; *mmcblk0p3) echo fixture-b;; *) exit 2;; esac
B
 chmod +x "$t/bin/"*
 printf 'new kernel' > "$t/pkg/Image"; printf 'new DTB' > "$t/pkg/$dt"; printf 'new squashfs payload' > "$t/pkg/rootfs.squashfs"
 printf 'rgds\n' > "$t/pkg/board"; printf '0.8.0.4\n' > "$t/pkg/VERSION"
 (cd "$t/pkg"; sha256sum * > ../sum; mv ../sum sha256sums)
 sed -e "s|/sys/class/block/|$t/sys/class/block/|g" -e "s|/boot/|$t/boot/|g" -e 's/\[ -b "\$PART" \]/[ -f "$PART" ]/' -e 's|/proc/sys/vm/drop_caches|/dev/null|' "$repo/system/rootfs/usr/libexec/banana/update" > "$t/update"
 export PATH="$t/bin:$PATH" BANANA_RUN="$t/run" BANANA_DATA="$t/data/banana" BANANA_BOARD=rgds BANANA_VERSION=0.8.0.3
 (cd "$t"; sha256sum boot/{extlinux/extlinux.conf,a/Image,b/Image} dev/mmcblk0p[23] > before)
 rc=0; sh "$t/update" apply "$t/pkg" > "$t/out" 2>&1 || rc=$?
 if [ "$expected" = yes ]; then
  if [ "$rc" -ne 0 ]; then cat "$t/out"; return 1; fi
  grep -Fxq "DEFAULT $next" "$t/boot/extlinux/extlinux.conf"
  if [ "$next" = b ]; then target=p3; cur=p2; else target=p2; cur=p3; fi
  cmp "$t/dev/mmcblk0$target" "$t/pkg/rootfs.squashfs"
  grep -Fxq "$s-old-slot" "$t/dev/mmcblk0$cur"
 else
  if [ "$rc" -eq 0 ]; then cat "$t/out"; return 1; fi
  grep -Fq 'nothing was written' "$t/out"
  (cd "$t"; sha256sum -c before >/dev/null)
 fi
 printf 'PASS %s %s %s/%s %s %s expected=%s\n' "$typ" "$s" "$a" "$b" "$mode" "$duplicate" "$expected"
)
run_case a MMC banana-emmc-a banana-emmc-b yes
run_case b MMC banana-emmc-a banana-emmc-b yes
run_case a SD banana-root-a banana-root-b yes
run_case b SD banana-root-a banana-root-b yes label
run_case a SD banana-emmc-a banana-emmc-b no
run_case a MMC banana-emmc-a banana-emmc-a no
run_case b MMC banana-unknown banana-emmc-b no
run_case a MMC banana-root-a banana-emmc-b no
run_case a MMC banana-emmc-a banana-emmc-b no swapped
run_case b MMC banana-emmc-a banana-emmc-b no uuid yes
run_case b SD banana-unknown banana-root-b no label
