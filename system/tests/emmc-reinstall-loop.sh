#!/bin/bash
# Real target updater writes on a fresh disposable loop disk, in a private mount
# namespace. The preflight callback is a strict fixture; production preflight is
# separately exercised by emmc-reinstall-test.py against sysfs/mount fixtures.
set -euo pipefail
if [ "${1:-}" != --inside ]; then
 interp=$(sed -n 's/^interpreter //p' /proc/sys/fs/binfmt_misc/qemu-aarch64)
 exec unshare --mount --pid --fork --mount-proc bash "$0" --inside "$(realpath "$1")" "$(realpath "$2")" "$(realpath "$3")" "$interp"
fi
base=$2;repo=$3;pkg=$4;interp=$5
mount --make-rprivate /
t=$(mktemp -d /var/tmp/banana-reinstall-loop.XXXXXX);r="$t/root";loop=
cleanup() { umount -R "$r" 2>/dev/null || :; [ -z "$loop" ] || losetup -d "$loop"; rm -rf "$t"; }
trap cleanup EXIT
mkdir -p "$r" "$t/upper" "$t/work" "$t/data"
mount -t overlay overlay -o "lowerdir=$base,upperdir=$t/upper,workdir=$t/work" "$r"
mkdir -p "$r$(dirname "$interp")"
cp -L "$interp" "$r$interp"
while read -r lib; do mkdir -p "$r$(dirname "$lib")";cp -L "$lib" "$r$lib";done < <(ldd "$interp" | awk '/=> \//{print $3} /^[[:space:]]*\/.*ld-linux/{print $1}')
mkdir -p "$r/lib/x86_64-linux-gnu";cp -L /lib/x86_64-linux-gnu/libgcc_s.so.1 "$r/lib/x86_64-linux-gnu/"
mount --bind "$t/data" "$r/data"
mount -t tmpfs tmpfs "$r/run"
mount -t proc proc "$r/proc"
mount --rbind /dev "$r/dev";mount --make-rslave "$r/dev"
mount --rbind /sys "$r/sys";mount --make-rslave "$r/sys"
# Never write the host's global drop_caches control while testing.
touch "$t/drop-caches";mount --bind "$t/drop-caches" "$r/proc/sys/vm/drop_caches"
truncate -s 1G "$t/disk.img"
printf 'label: gpt\nunit: sectors\n\nstart=32768, size=131072, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7\nstart=163840, size=557056, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4\nstart=720896, size=557056, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4\nstart=1277952, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7\n' | sfdisk "$t/disk.img" >/dev/null
loop=$(losetup --find --show --partscan "$t/disk.img")
case "$loop" in /dev/loop[0-9]*) ;; *) exit 1;; esac
test "$(losetup -j "$t/disk.img" | cut -d: -f1)" = "$loop"
for n in $(seq 1 30);do [ -b "${loop}p4" ] && break;sleep .1;done
qemu-aarch64 -L "$base" "$base/usr/bin/mkfs.fat" -F 32 "${loop}p1" >/dev/null
mount -t vfat "${loop}p1" "$r/boot"
mkdir -p "$r/boot/extlinux" "$r/boot/a" "$r/run/banana" "$r/data/banana/updates"
ua=$(blkid -c /dev/null -s PARTUUID -o value "${loop}p2")
ub=$(blkid -c /dev/null -s PARTUUID -o value "${loop}p3")
printf 'DEFAULT a\nLABEL a\n LINUX /a/Image\n FDTDIR /a/\n APPEND root=PARTUUID=%s\nLABEL b\n LINUX /b/Image\n FDTDIR /b/\n APPEND root=PARTUUID=%s\n' "$ua" "$ub" > "$r/boot/extlinux/extlinux.conf"
echo old-kernel > "$r/boot/a/Image"
echo "$loop" > "$r/run/banana/disk";echo a > "$r/run/banana/slot"
echo keep-user-settings > "$r/data/banana/settings.conf"
printf 'ACTIVE-SLOT-RETAINED' | dd of="${loop}p2" conv=notrunc status=none
active=$(sha256sum "${loop}p2" | cut -d' ' -f1)
inactive=$(sha256sum "${loop}p3" | cut -d' ' -f1)
layout=$(head -c 16777216 "$loop" | sha256sum | cut -d' ' -f1)
datahash=$(sha256sum "${loop}p4" | cut -d' ' -f1)
cp "$repo/system/rootfs/usr/libexec/banana/update" "$r/usr/libexec/banana/update"
cat > "$r/usr/libexec/banana/emmc-reinstall" <<'EOF'
#!/bin/sh
[ "$1" = verify ] && [ "$2" = fixture-token ] && [ -f "$3" ] || exit 3
[ ! -e /run/banana/reject-reinstall ] || exit 4
# The updater must already hold the common storage lock before validation.
flock -n /run/banana/update-apply.lock true && exit 5
echo VERIFY_UNDER_STORAGE_LOCK >> /run/banana/reinstall-callback
EOF
chmod +x "$r/usr/libexec/banana/"{update,emmc-reinstall}
name=$(basename "$pkg");cp "$pkg" "$r/data/banana/updates/$name"
stem=${name%.tar};version=$(tar -xOf "$pkg" "$stem/VERSION");board=$(tar -xOf "$pkg" "$stem/board")
do_apply() { chroot "$r" /usr/bin/env BANANA_BOARD="$board" BANANA_VERSION="$version" /usr/libexec/banana/update reinstall "/data/banana/updates/$name" fixture-token; }
touch "$r/run/banana/reject-reinstall"
if do_apply > "$t/rejected-preflight.log" 2>&1;then echo REJECTED_PREFLIGHT_WROTE_SYSTEM;exit 1;fi
test "$(sha256sum "${loop}p3" | cut -d' ' -f1)" = "$inactive"
grep -Fx 'DEFAULT a' "$r/boot/extlinux/extlinux.conf"
rm "$r/run/banana/reject-reinstall"
# Substituting the active partition UUID for slot B must not write anything.
cp "$r/boot/extlinux/extlinux.conf" "$t/extlinux.good"
sed "s/$ub/$ua/" "$t/extlinux.good" > "$r/boot/extlinux/extlinux.conf"
if do_apply > "$t/rejected-root.log" 2>&1; then echo WRONG_ROOT_WROTE_SYSTEM; exit 1; fi
grep -F 'nothing was written' "$t/rejected-root.log"
test "$(sha256sum "${loop}p3" | cut -d' ' -f1)" = "$inactive"
cp "$t/extlinux.good" "$r/boot/extlinux/extlinux.conf"
do_apply
grep -Fx "done $version" "$r/run/banana/emmc-reinstall-status"
grep -Fx VERIFY_UNDER_STORAGE_LOCK "$r/run/banana/reinstall-callback"
grep -Fx 'DEFAULT b' "$r/boot/extlinux/extlinux.conf"
size=$(tar -xOf "$pkg" "$stem/rootfs.squashfs" | wc -c)
expected=$(tar -xOf "$pkg" "$stem/rootfs.squashfs" | sha256sum | cut -d' ' -f1)
test "$(head -c "$size" "${loop}p3" | sha256sum | cut -d' ' -f1)" = "$expected"
tar -xOf "$pkg" "$stem/Image" | cmp - "$r/boot/b/Image"
test "$(sha256sum "${loop}p2" | cut -d' ' -f1)" = "$active"
test "$(head -c 16777216 "$loop" | sha256sum | cut -d' ' -f1)" = "$layout"
test "$(sha256sum "${loop}p4" | cut -d' ' -f1)" = "$datahash"
test "$(cat "$r/data/banana/settings.conf")" = keep-user-settings
echo "TARGET_UPDATER_SAME_VERSION_REINSTALL_INACTIVE_SLOT_READBACK_ACTIVE_DATA_GPT_LOADER_PRESERVE_AND_REJECT_BEFORE_WRITE_PASS $board"
