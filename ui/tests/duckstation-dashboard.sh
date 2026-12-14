#!/bin/sh
set -eu
ui=${1:?provide banana-ui}
shift
here=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/duckstation-dashboard.XXXXXXXX")
trap 'rm -r -- "$out"' EXIT
# Reproduce the three performance rows captured on the device.
grep -E '^Display.AspectRatio[[:space:]]|^Audio.OutputMuted[[:space:]]|^Audio.OutputVolume[[:space:]]'   "$here/system/rootfs/usr/share/banana/duckstation-options.tsv" > "$out/options.tsv"
test "$(wc -l < "$out/options.tsv")" -eq 3
for size in 640x480 1024x768; do
  dest="$out/$size"
  mkdir -p "$dest/roms" "$dest/data"
  printf 'language = ko\n' > "$dest/data/settings.conf"
  BANANA_DUCK_OPTIONS="$out/options.tsv" BANANA_RA_SETTINGS_SYNC=1 \
  BANANA_SA_DUCK_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/sa-settings-duck.py" \
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
    --roms "$dest/roms" --data "$dest/data" --headless "$dest/" --size "$size" \
    --script duckstation-dashboard-check > "$dest/log" 2>&1 || { cat "$dest/log"; exit 1; }
  grep -F 'PASS DuckStation top-only menu, performance, restart and quit' "$dest/log"
  for state in menu performance restart quit; do
    cmp "$dest/duck-before.png" "$dest/duck-$state-below.png"
  done
  cmp "$dest/duck-menu.png" "$dest/duck-menu-after-touch.png"
  ! cmp -s "$dest/duck-menu.png" "$dest/duck-performance.png"
done
