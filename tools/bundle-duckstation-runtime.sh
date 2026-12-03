#!/bin/sh
# Recover the exact licensed DuckStation SA payload from the prior tested OTA.
set -eu
root=$1
board=$2
cache=$3
case "$board" in
    rgds) sum=af71e34f107764f58f048385cd8890446929e29fc4dacc2e94d9e57451fccab5 ;;
    rgds-plus) sum=723f04f5fc1564343ac7bf6fd9aa9980f4c0a9600e88671846dab75ac13e273e ;;
    *) echo "Unsupported DuckStation board: $board" >&2; exit 1 ;;
esac
name=banana-$board-0.5.3.6.105.update
check() { printf '%s  %s\n' "$sum" "$1" | sha256sum -c -; }
if [ -n "${BANANA_DUCKSTATION_BASE_OTA:-}" ]; then
    ota=$BANANA_DUCKSTATION_BASE_OTA
    [ ! -d "$ota" ] || ota="$ota/$name.tar"
else
    mkdir -p "$cache"
    ota="$cache/$name.tar"
fi
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
if [ -z "${BANANA_DUCKSTATION_BASE_OTA:-}" ] && [ ! -f "$ota" ]; then
    dl=$(mktemp "$cache/$name.XXXXXX")
    trap 'rm -f -- "$dl"; rm -rf -- "$work"' EXIT
    curl -fLsS --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 20 --max-time 600 \
        --max-filesize 536870912 -o "$dl" "https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.105/$name.tar"
    check "$dl"
    mv -f -- "$dl" "$ota"
fi
check "$ota"
tar -xOf "$ota" "$name/rootfs.squashfs" >"$work/donor.sq"
unsquashfs -no-progress -processors 3 -d "$work/donor" "$work/donor.sq" usr/lib/banana/duckstation
src="$work/donor/usr/lib/banana/duckstation"
test -x "$src/duckstation-nogui"
test -s "$src/LICENSE"
test -s "$src/resources/fonts/Roboto-Regular.ttf"
mkdir -p "$root/usr/lib/banana/duckstation"
cp -a "$src/." "$root/usr/lib/banana/duckstation/"
test -x "$root/usr/lib/banana/duckstation/duckstation-nogui"
