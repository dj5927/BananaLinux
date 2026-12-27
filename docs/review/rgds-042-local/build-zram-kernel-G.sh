#!/bin/bash
set -euo pipefail
p=/mnt/g/RGDS-042-20261227
r=/root/rgds042
B="$r/source/buildroot/board/rgds"
k="$r/kernel-v7.2.7"
t="$r/bootlin"
test -f "$r/zram-only.fragment"
test "$(sha256sum "$p/inputs/aarch64--glibc--stable-2025.08-1.tar.xz" | cut -d' ' -f1)" = dfb47eee874eef9e8a7fc042eee4e0a183f444b6bcde6a82fef8f009918389c9
test ! -e "$t"
mkdir "$t"
tar -xJf "$p/inputs/aarch64--glibc--stable-2025.08-1.tar.xz" --strip-components=1 -C "$t"
test -x "$t/bin/aarch64-linux-gcc"
export PATH="$t/bin:$PATH"
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-
export TMPDIR="$r/tmp"
for i in $(seq 1 120); do
 if command -v make >/dev/null && command -v bison >/dev/null && command -v flex >/dev/null && test -f /usr/include/libelf.h && test -f /usr/include/openssl/ssl.h; then break; fi
 sleep 5
done
command -v make; command -v flex; test -f /usr/include/libelf.h
aarch64-linux-gcc --version | head -1
cd "$k"
scripts/kconfig/merge_config.sh -m "$B/linux-rocknix.config" "$B/linux-banana.fragment"
make olddefconfig
cp .config "$r/kernel-base.config"
scripts/kconfig/merge_config.sh -m .config "$r/zram-only.fragment"
make olddefconfig
scripts/diffconfig "$r/kernel-base.config" .config | tee "$p/kernel-zram-config.diff"
grep -q '^CONFIG_SWAP=y$' .config
grep -q '^CONFIG_ZRAM=m$' .config
grep -q '^CONFIG_ZSMALLOC=m$' .config
grep -q '^# CONFIG_ZRAM_WRITEBACK is not set$' .config
test "$(make -s kernelrelease)" = 7.2.7-banana
make -j4 Image modules rockchip/rk3568-anbernic-rg-ds.dtb rockchip/rk3568-anbernic-rg-ds-plus.dtb
mkdir -p "$r/kernel-modules"
make INSTALL_MOD_PATH="$r/kernel-modules" INSTALL_MOD_STRIP=1 modules_install
cp .config "$p/kernel-zram.config"
echo 'Kernel and modules built'
