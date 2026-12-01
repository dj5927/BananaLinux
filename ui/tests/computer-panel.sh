#!/bin/sh
# Verify the installed UI's bottom touch panels at both RG DS screen sizes.
set -eu
[ "$#" -ge 1 ] || { echo "Usage: $0 banana-ui [runner args before banana-ui]" >&2; exit 2; }
UI=$1; shift
here=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/banana-computer-panel.XXXXXX")
trap 'rm -r -- "$out"' EXIT
for size in 640x480 1024x768; do
    mkdir -p "$out/$size/roms" "$out/$size/data"
    "$@" "$UI" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
        --roms "$out/$size/roms" --data "$out/$size/data" --headless "$out/$size/" --size "$size" \
        --script 'computerpanel dos; computerassert controls; gshot dos; gtouch 581 345; computerassert mouse; gshot mouse; gtouch 390 420; computerassert keyboard; gshot keys; gtouch 590 350; computerassert mouse; gtouch 550 420; computerassert controls; computerpanel scummvm; gtouch 570 345; computerassert mouse; gshot scummvm; computerpanel dos keyboard; computerassert keyboard; computerpanel scummvm mouse; computerassert mouse; computerpanel pce; gtouch 570 345; gquitassert 1' \
        >"$out/$size/log" 2>&1 || { cat "$out/$size/log" >&2; exit 1; }
    for name in dos mouse keys scummvm; do test -s "$out/$size/$name-bot.png"; done
    printf '%s: DOS, ScummVM and standard game panels OK\n' "$size"
done
