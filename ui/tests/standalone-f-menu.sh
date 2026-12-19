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
 # Arm both Saturn engine paths in exactly the way the real launcher does.
 yab="$d/yabadabadoo"
 mkdir -p "$yab/lib"
 touch "$yab/bananafront" "$yab/lib/ld-linux-armhf.so.3" "$yab/yabadabadoo_libretro.so"
 chmod u+x "$yab/bananafront" "$yab/lib/ld-linux-armhf.so.3"
 unset BANANA_YABADABADOO_ROOT
 export BANANA_YABADABADOO_ROOT="$yab"
 for s in psp dreamcast duckstation saturn; do
  fps=none; ff=fast
  if [ "$s" = saturn ]; then fps=fps; ff=none; fi
  base="$base rpgpanel $s fixture; rpgkey down l2 none; rpgkey up l2 none;"
  base="$base rpgkey down f none; rpgkey down l1 load; rpgkey down l1 none; rpgkey up l1 none; rpgkey down l2 $fps; rpgkey down l2 none; rpgkey up l2 none; rpgkey down r1 save; rpgkey down r1 none; rpgkey up r1 none; rpgkey down r2 $ff; rpgkey down r2 none; rpgkey up r2 none; rpgkey up f none; rpgmenuassert 0 0;"
  base="$base rpgkey down f none; rpgkey up f none; rpgmenuassert 1 1; rpgkey down f none; rpgkey down l1 none; rpgkey up l1 none; rpgkey down r1 none; rpgkey up r1 none; rpgkey up f none; rpgmenuassert 1 1;"
 done
 base="$base classicpanel scummvm combined; swanassert 0; swankey down f none; swankey up f none; swanassert 1; swankey down f none; swankey down x none; swankey up x none; swankey up f none; swanassert 0; swanpanel; swankey down f none; swankey up f none; swanassert 0; rpgpanel ports fixture; rpgkey down f none; rpgkey up f none; rpgmenuassert 0 0;"
 "$@" "$UI" --assets "$root/ui/assets/rnds" --systems "$root/system/rootfs/etc/banana/systems.conf" \
  --roms "$d/roms" --data "$d/data" --headless "$d/" --size "$size" --script "$base" > "$d/log" 2>&1 || { cat "$d/log" >&2; exit 1; }
 printf 'saturn_engine = yabadabadoo\n' > "$d/data/settings.conf"
 "$@" "$UI" --assets "$root/ui/assets/rnds" --systems "$root/system/rootfs/etc/banana/systems.conf" \
  --roms "$d/roms" --data "$d/data" --headless "$d/" --size "$size" \
  --script 'rpgpanel saturn fixture; rpgkey down f none; rpgkey down l1 load; rpgkey up l1 none; rpgkey down l2 fps; rpgkey up l2 none; rpgkey down r1 save; rpgkey up r1 none; rpgkey down r2 fast; rpgkey up r2 none; rpgkey up f none; rpgmenuassert 0 0;' > "$d/yabadabadoo.log" 2>&1 || { cat "$d/yabadabadoo.log" >&2; exit 1; }
 printf '%s: native hotkey actions, presses/releases, repeat suppression, pause gating and menu routing OK\n' "$size"
done
