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
        --script 'computerpanel dos; computerassert controls; gtouch 585 345; computerassert combined-controls; gshot dos; gtouch 605 195 none; computerassert combined-symbols; gshot symbols; gtouch 605 195 none; computerassert combined-controls; gtouch 215 25 save; gtouch 372 25 load; gtouch 530 25 fast; gtouch 85 25 none; computerassert controls; computerpanel scummvm combined; computerassert combined-controls; gshot scummvm; gtouch 315 25 save; gtouch 516 25 load; classicpanel scummvm keyboard; computerassert combined-controls; gtouch 83 25 none; computerassert banana-menu; computerpanel dos mouse; computerassert combined-controls; computerpanel pc98 pc98; computerassert pc98-controls; gshot pc98; computerpanel pce; gtouch 570 345; gquitassert 1' \
        >"$out/$size/log" 2>&1 || { cat "$out/$size/log" >&2; exit 1; }
    for name in dos symbols scummvm pc98; do test -s "$out/$size/$name-bot.png"; done
    printf '%s: DOS, ScummVM and standard game panels OK\n' "$size"
done
