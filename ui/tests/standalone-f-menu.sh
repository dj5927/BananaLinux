#!/bin/sh
# Headless production Settings path, at both device resolutions.
set -eu
[ "$#" -ge 1 ] || { echo "Usage: $0 banana-ui [runner ...]" >&2; exit 2; }
UI=$1; shift
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/banana-f-menu.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
for size in 640x480 1024x768; do
 d="$tmp/$size"; mkdir -p "$d/data" "$d/roms"
 base=''
 for s in psp dreamcast duckstation saturn mkxp easyrpg; do
  base="$base rpgpanel $s fixture; rpgkey up f none; rpgmenuassert 0 0; rpgkey down f none; rpgkey down f none; rpgkey up f none; rpgmenuassert 1 1; rpgkey up f none; rpgmenuassert 1 1; rpgkey down f none; rpgkey up f none; rpgmenuassert 0 0; rpgkey down f none; rpgkey down x none; rpgkey up x none; rpgkey up f none; rpgmenuassert 1 1; rpgkey down b none; rpgkey up b none; rpgmenuassert 0 0; rpgkey down f none; rpgkey down start quit; rpgkey up start none; rpgkey up f none; rpgmenuassert 0 0;"
 done
 for s in psp dreamcast duckstation saturn; do
  base="$base rpgpanel $s fixture; portblind 1; rpgkey down f none; rpgkey up f menu; rpgmenuassert 0 0; rpgkey down f none; rpgkey down x menu; rpgkey up x none; rpgkey up f none; rpgmenuassert 0 0; rpgkey down f none; rpgkey down select reset; rpgkey up select none; rpgkey up f none; rpgmenuassert 0 0;"
 done
 base="$base rpgpanel saturn fixture; rpgkey down f none; rpgkey down l1 fps; rpgkey up l1 none; rpgkey up f none; rpgkey down f none; rpgkey down l2 load; rpgkey up l2 none; rpgkey up f none; rpgkey down f none; rpgkey down r2 save; rpgkey up r2 none; rpgkey up f none; rpgmenuassert 0 0;"
 base="$base rpgpanel psp fixture; rpgkey down f none; rpgkey down l load; rpgkey up l none; rpgkey up f none; rpgkey down f none; rpgkey down r save; rpgkey up r none; rpgkey up f none; rpgkey down f none; rpgkey down r2 fast; rpgkey up r2 none; rpgkey up f none; rpgmenuassert 0 0;"
 base="$base classicpanel scummvm combined; swanassert 0; swankey down f none; swankey up f none; swanassert 1; swankey down f none; swankey down x none; swankey up x none; swankey up f none; swanassert 0; swanpanel; swankey down f none; swankey up f none; swanassert 0; rpgpanel ports fixture; rpgkey down f none; rpgkey up f none; rpgmenuassert 0 0;"
 "$@" "$UI" --assets "$root/ui/assets/rnds" --systems "$root/system/rootfs/etc/banana/systems.conf" \
  --roms "$d/roms" --data "$d/data" --headless "$d/" --size "$size" --script "$base" > "$d/log" 2>&1 || { cat "$d/log" >&2; exit 1; }
 printf '%s: F quick/native menus and existing chords OK\n' "$size"
done
