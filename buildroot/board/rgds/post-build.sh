#!/bin/sh
# Buildroot post-build: what the root filesystem doesn't need on a handheld that boots to one program.
#   post-build.sh <target dir> <board: rgds | rgds-plus>
set -e
T=$1
# Release builders can include the exact offline Peel package without
# downloading during a normal source build.
if [ -n "${BANANA_PEEL_OFFLINE_ZIP:-}" ]; then
    python3 "$(dirname "$0")/../../../tools/stage-peel-offline.py" "$T" "$BANANA_PEEL_OFFLINE_ZIP"
fi
# init's own scripts replace Buildroot's (rcS here starts everything)
rm -f "$T"/etc/init.d/S[0-9]*
# the data partition's mount point, and the boot partition's
mkdir -p "$T/data" "$T/run" "$T/boot"
# the version the settings screen's About shows, and the board (an update package must be for the same one)
cp "$(dirname "$0")/../../../VERSION" "$T/etc/banana/version"
echo "${2:-rgds}" > "$T/etc/banana/board"
if [ "${2:-rgds}" = rgds-plus ]; then
    # The Plus boots from SD and has no internal eMMC installation target.
    for tool in emmc-install emmc-install.py emmc-reinstall emmc-reinstall.py; do
        rm -f -- "$T/usr/libexec/banana/$tool"
    done
fi
# Optional build provenance; do not change the fork's OTA version or channel.
if [ -n "${BANANA_BUILD_ID:-}" ]; then
    printf '%s\n' "$BANANA_BUILD_ID" > "$T/etc/banana/build"
else
    rm -f "$T/etc/banana/build"
fi
# who we are, for programs that ask (PortMaster names the firmware from it)
V=$(cat "$(dirname "$0")/../../../VERSION")
printf 'NAME=BananaOS\nID=bananaos\nID_LIKE=buildroot\nVERSION="%s"\nVERSION_ID=%s\nPRETTY_NAME="BananaOS %s"\nHOME_URL="https://github.com/dj5927/BananaLinux"\n' \
    "$V" "$V" "$V" > "$T/usr/lib/os-release"
ln -sf ../usr/lib/os-release "$T/etc/os-release"
# /roms: the card's games where ports and PortMaster look for them (/roms/ports/PortMaster), as on other firmware
ln -sfn data/roms "$T/roms"
# The incremental RPG bundle supplies a lease-aware SDL2. Reuse only
# that library for compatible PortMaster games, when it is installed.
if [ -f "$T/usr/lib/banana/rpg/common/lib/libSDL2-2.0.so.0" ]; then
    mkdir -p "$T/usr/lib/banana/ports/lib"
    ln -sfn ../../rpg/common/lib/libSDL2-2.0.so.0 "$T/usr/lib/banana/ports/lib/libSDL2-2.0.so.0"
    ln -sfn libSDL2-2.0.so.0 "$T/usr/lib/banana/ports/lib/libSDL2.so"
fi
rm -rf "$T/usr/share/man" "$T/usr/share/doc" "$T/usr/share/info"
# BlueZ keeps its pairings in /var/lib/bluetooth, on the read-only root: in /run instead, where the bluetooth script
# unpacks them from the card (banana/bluetooth.tar) when Bluetooth comes on
if [ -x "$T/usr/libexec/bluetooth/bluetoothd" ]; then
    rm -rf "$T/var/lib/bluetooth" "$T/var/lib/bluealsa"
    ln -sfn /run/banana/bluetooth "$T/var/lib/bluetooth"
    # (and bluez-alsa's volume per device, kept with them)
    ln -sfn /run/banana/bluealsa "$T/var/lib/bluealsa"
fi
# The immutable archives are hash-pinned and used before the network on first launch.
if [ -n "${BANANA_OFFLINE_RUNTIME_DIR:-}" ]; then
    python3 "$(dirname "$0")/../../../tools/bundle-offline-runtimes.py" "$T" "$BANANA_OFFLINE_RUNTIME_DIR"
else
    python3 "$(dirname "$0")/../../../tools/bundle-offline-runtimes.py" "$T"
fi

# The PS1 menu advertises the standalone engine only when the real payload is present.
# Use the local prior OTA for offline builds; otherwise cache the hash-pinned OTA.
sh "$(dirname "$0")/../../../tools/bundle-duckstation-runtime.sh" "$T" "${2:-rgds}" "$BINARIES_DIR/duckstation-base"

# Ship the Ruby compatibility files with the supervisor, independently of the engine archive.
for f in banana-win32.rb banana-script-compat.rb banana-gif.rb banana-filenames.rb banana-filenames-legacy.rb; do
    install -D -m 644 "$(dirname "$0")/../../../system/rpg/mkxp/$f" "$T/usr/share/banana/mkxp-compat/$f"
done

mkxp_host=${HOST_DIR:-$(dirname "$BINARIES_DIR")/host}
if [ -x "$mkxp_host/bin/aarch64-linux-gcc" ]; then
    "$mkxp_host/bin/aarch64-linux-gcc" -std=c99 -Os -Wall -Wextra -Werror -Wl,--as-needed \
        -o "$T/usr/libexec/banana/banana-mkxp-gif" "$(dirname "$0")/../../../system/rpg/mkxp/banana-mkxp-gif.c" \
        -lSDL2_image -lSDL2
else
    echo "Missing Buildroot ARM64 compiler for banana-mkxp-gif" >&2
    exit 1
fi

# Pin the previously published RPG runtime without moving any user files.
rpg_input=${BANANA_RPG_RUNTIME_DIR:-"$BINARIES_DIR/banana-rpg-input"}
if [ -d "$rpg_input" ]; then
    python3 "$(dirname "$0")/../../../tools/bundle-rpg-runtime.py" "$T" "$BINARIES_DIR" "${2:-rgds}" "$rpg_input" "$V"
fi

# EasyCast Duo stays out of the 512 MiB A/B root filesystems. Set the
# versioned, verified build input directory for release builds.
python3 "$(dirname "$0")/../../../tools/bundle-easycast-duo.py" bundle \
    "$T" "$BINARIES_DIR" "$V" "${BANANA_EASYCAST_RUNTIME_DIR:-}"

# Yabadabadoo uses a private ARM32 loader and libs, not the ARM64 system ABI.
if [ "${BANANA_SKIP_YABADABADOO:-0}" != 1 ]; then
    python3 "$(dirname "$0")/../../../tools/bundle-yabadabadoo.py" \
        "$T" "${BANANA_YABADABADOO_CACHE:-$BINARIES_DIR/yabadabadoo}"
fi

# Move the five pinned offline installers outside rootfs; preserve the exact
# upstream 2wist payload for the standard board. Fresh images seed slot B.
if [ "$V" = 0.8.0.55 ] || [ "$V" = 0.8.0.56 ] || [ "$V" = 0.8.3.6 ] || [ "$V" = 0.8.3.7 ]; then
    python3 "$(dirname "$0")/../../../tools/rgds055-package.py" relocate \
        "$T" "$BINARIES_DIR/rgds-offline-bundles" "$BINARIES_DIR/rgds055-retired" "${2:-rgds}" \
        "${BANANA_RGDS_OFFLINE_DIR:-$BINARIES_DIR/rgds-offline-input}"
fi
