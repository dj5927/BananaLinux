#!/bin/sh
set -eu
[ "$#" -ge 1 ] || { echo "Usage: $0 banana-ui [runner flags]" >&2; exit 2; }
ui=$1; shift
here=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/banana-classic-game-menu.XXXXXX")
trap 'rm -r -- "$out"' EXIT
for size in 640x480 1024x768; do
    dest=$out/$size
    mkdir -p "$dest/roms" "$dest/data"
    script='classicpanel dos; gshot dos-tiles; gtouch 225 350 none; computerassert banana-menu; gtouch 90 145 none; computerassert quick:display; gtouch 550 140 none; gtouch 470 85 none; computerassert quick:audio; gshot dos-options'
    for sys in pcengine pcenginecd wonderswan wonderswancolor msx ngp ngpc; do
        script="$script; classicpanel $sys; gtouch 310 345 none; computerassert banana-menu; gtouch 90 145 none; computerassert quick:display"
    done
    script="$script; classicpanel scummvm; gtouch 270 345 none; computerassert banana-menu; gshot scumm-grid; gtouch 100 270 none; computerassert quick; gtouch 555 89 none; gshot scumm-options"
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
        --roms "$dest/roms" --data "$dest/data" --headless "$dest/" --size "$size" --script "$script" >"$dest/log" 2>&1 ||
      { cat "$dest/log" >&2; exit 1; }
    grep -qxF 'dos.ra_shader = off' "$dest/data/emulator-defaults.conf"
    grep -qxF 'scummvm.aspect = on' "$dest/data/emulator-defaults.conf"
    for shot in dos-tiles dos-options scumm-grid scumm-options; do test -s "$dest/$shot-bot.png"; done
    echo "$size: all nine new systems enter Banana pause/quick settings; launcher defaults saved"
done
