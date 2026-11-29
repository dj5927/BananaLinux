#!/bin/bash
# Incremental v48 NTFS tools/module for the unchanged 7.2.7-banana kernel.
# A module build is not a runtime ABI test: run the release-kernel VM test too.
set -euo pipefail
repo=$(cd "$(dirname "$0")/..";pwd)
mkdir -p "${1:?output directory required}"
out=$(realpath "$1");mkdir -p "$out/sources"
t=$(mktemp -d);trap 'rm -rf "$t"' EXIT
fetch() {
 local name=$1 hash=$2 url=$3
 [ -f "$out/sources/$name" ] || curl -fL --retry 2 "$url" -o "$out/sources/$name"
 echo "$hash  $out/sources/$name" | sha256sum -c -
 tar -xf "$out/sources/$name" -C "$t"
}
fetch ntfs-3g_ntfsprogs-2026.9.28.tgz 350d9415c59f7c3fa74e23985ad2d56423c6a168337368f672e2e362d8f295c8 https://tuxera.com/opensource/ntfs-3g_ntfsprogs-2026.9.28.tgz
fetch linux-7.2.7.tar.xz 4ac34c47db2540ffb2713943f8d891ff1702e0ba6934525a493b7d1cad43145a https://cdn.kernel.org/pub/linux/kernel/v7.x/linux-7.2.7.tar.xz
cd "$t/ntfs-3g-2026.9.28"
./configure --host=aarch64-linux-gnu --disable-ntfs-3g --disable-crypto --disable-extras --disable-shared --enable-static --disable-ldconfig CFLAGS='-O2 -static' LDFLAGS=-static
make -j5 -C libntfs-3g
# Libtool -static only links its own archives statically. -all-static also
# prevents shared libuuid/libc dependencies in the incremental formatter.
make -j5 -C ntfsprogs LDFLAGS=-all-static mkntfs
if aarch64-linux-gnu-readelf -lW ntfsprogs/mkntfs | grep -q INTERP ||
   aarch64-linux-gnu-readelf -dW ntfsprogs/mkntfs | grep -q NEEDED; then
  echo 'mkntfs must not require a shared loader or library' >&2
  exit 1
fi
aarch64-linux-gnu-strip ntfsprogs/mkntfs
install -m755 ntfsprogs/mkntfs "$out/mkntfs"
cd "$t/linux-7.2.7"
for p in "$repo/buildroot/board/rgds/linux-patches/"*.patch; do patch -p1 -N --no-backup-if-mismatch < "$p"; done
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
scripts/kconfig/merge_config.sh -m "$repo/buildroot/board/rgds/linux-rocknix.config" "$repo/buildroot/board/rgds/linux-banana.fragment"
scripts/config --set-str LOCALVERSION '-banana' --set-str INITRAMFS_SOURCE '' --module NTFS3_FS --enable NTFS3_LZX_XPRESS
make -j5 olddefconfig modules_prepare
grep -qx '# CONFIG_MODVERSIONS is not set' .config
# The original kernel has no CRC symbol versions. Runtime loading and filesystem
# tests on the exact release Image are mandatory before shipping the module.
make -j5 M=fs/ntfs3 KBUILD_MODPOST_WARN=1
test "$(strings fs/ntfs3/ntfs3.ko | sed -n 's/^vermagic=//p')" = '7.2.7-banana SMP preempt mod_unload aarch64'
install -m644 fs/ntfs3/ntfs3.ko "$out/ntfs3.ko"
cp .config "$out/ntfs-kernel.config"
sha256sum "$out/mkntfs" "$out/ntfs3.ko"
