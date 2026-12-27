#!/bin/bash
set -euo pipefail
p=/mnt/g/RGDS-042-20261227
r=/root/rgds042
B="$r/source/buildroot/board/rgds"
k="$r/kernel-v7.2.7"
test ! -e "$k"
test "$(sha256sum "$p/inputs/linux-v7.2.7.tar.gz" | cut -d' ' -f1)" = a6d4ef7b799bab6c2bb202fe2da089392a0635ae55f3789df8809e71fa9c6bbd
mkdir "$k"
tar -xzf "$p/inputs/linux-v7.2.7.tar.gz" --strip-components=1 -C "$k"
for f in "$B"/linux-patches/*.patch; do
 echo "Applying $(basename "$f")"
 patch -p1 -N --no-backup-if-mismatch -d "$k" < "$f"
done
cp "$B/kernel/panel-generic-dsi.c" "$k/drivers/gpu/drm/panel/"
grep -q panel-generic-dsi.o "$k/drivers/gpu/drm/panel/Makefile" || printf '%s\n' 'obj-$(CONFIG_DRM_MIPI_DSI) += panel-generic-dsi.o' >> "$k/drivers/gpu/drm/panel/Makefile"
cp "$B/kernel/rocknix-singleadc-joypad.c" "$B/kernel/rocknix-joypad.h" "$B/kernel/banana-joystick-calibration.h" "$k/drivers/input/joystick/"
grep -q rocknix-singleadc-joypad.o "$k/drivers/input/joystick/Makefile" || printf '%s\n' 'obj-$(CONFIG_INPUT_JOYSTICK) += rocknix-singleadc-joypad.o' >> "$k/drivers/input/joystick/Makefile"
cp -r "$B/imu/inv_icm42607" "$k/drivers/iio/imu/"
grep -q 'drivers/iio/imu/inv_icm42607/Kconfig' "$k/drivers/iio/imu/Kconfig" || echo 'source "drivers/iio/imu/inv_icm42607/Kconfig"' >> "$k/drivers/iio/imu/Kconfig"
grep -q 'obj-y += inv_icm42607/' "$k/drivers/iio/imu/Makefile" || echo 'obj-y += inv_icm42607/' >> "$k/drivers/iio/imu/Makefile"
cp "$B"/dts/*.dts "$k/arch/arm64/boot/dts/rockchip/"
for f in "$B"/dts-patches/*.patch; do patch -p1 -N -d "$k/arch/arm64/boot/dts/rockchip" < "$f"; done
for f in "$B"/dts/*.dts; do
 d=$(basename "$f" .dts)
 grep -q "$d.dtb" "$k/arch/arm64/boot/dts/rockchip/Makefile" || printf 'dtb-$(CONFIG_ARCH_ROCKCHIP) += %s.dtb\n' "$d" >> "$k/arch/arm64/boot/dts/rockchip/Makefile"
done
# Separate the zram trial from source used by in-progress userspace #655 build.
cat > "$r/zram-only.fragment" <<'EOF'
CONFIG_SWAP=y
CONFIG_ZSMALLOC=m
CONFIG_ZRAM=m
CONFIG_ZRAM_BACKEND_LZ4=y
# CONFIG_ZRAM_BACKEND_LZ4HC is not set
# CONFIG_ZRAM_BACKEND_ZSTD is not set
# CONFIG_ZRAM_BACKEND_LZO is not set
CONFIG_ZRAM_DEF_COMP_LZ4=y
# CONFIG_ZRAM_WRITEBACK is not set
# CONFIG_ZRAM_MULTI_COMP is not set
EOF
echo 'Kernel source applied exact RGDS .41 board hooks, zram fragment prepared.'
