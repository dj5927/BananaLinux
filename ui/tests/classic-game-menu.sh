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
    # The eight libretro systems must emit exactly the standard BananaFront/RA command,
    # not enter SwanStation's private menu. Only ScummVM owns an SA menu here.
    script='classicpanel dos; gshot dos-tiles; gtouch 270 350 menu; computerassert controls'
    for sys in pcengine pcenginecd wonderswan wonderswancolor msx ngp ngpc; do
        script="$script; classicpanel $sys; gtouch 310 345 menu"
    done
    script="$script; classicpanel scummvm; gtouch 270 345 none; computerassert banana-menu; gshot scumm-grid; gtouch 100 270 none; computerassert performance; gshot scumm-options; press right; press b; gshot scumm-saved; computerassert banana-menu"
    BANANA_SA_SCUMMVM_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/sa-settings-scummvm.py" BANANA_RA_SETTINGS_SYNC=1 \
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
        --roms "$dest/roms" --data "$dest/data" --headless "$dest/" --size "$size" --script "$script" >"$dest/log" 2>&1 ||
      { cat "$dest/log" >&2; exit 1; }
    ! grep -q '^scummvm\.' "$dest/data/emulator-defaults.conf" 2>/dev/null
    grep -E '^[a-f0-9]+\.[a-z_]+ = (on|off|as_is|combined|menu|mouse|keyboard|nearest|linear|keep|stretch)$' "$dest/data/rpg-per-game.conf"
    for shot in dos-tiles scumm-grid scumm-options; do test -s "$dest/$shot-bot.png"; done
    echo "$size: eight cores use the shared menu command; ScummVM saves performance to this game only"
done
