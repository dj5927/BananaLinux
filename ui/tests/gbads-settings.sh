#!/bin/sh
set -eu
ui=${1:?provide banana-ui}; shift
here=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/gbads-settings.XXXXXXXX")
trap 'rm -r -- "$out"' EXIT
for size in 640x480 1024x768; do
 d="$out/$size"
 app="$d/store/apps/gbads"
 mkdir -p "$d/banana" "$d/roms/gba" "$d/cores" "$app/states"
 touch "$d/roms/gba/Dual.gba" "$d/roms/gba/Plain.gba" "$d/roms/gba/OtherDual.gba"
 touch "$d/cores/gpsp_libretro.so" "$d/cores/mgba_libretro.so" "$d/cores/bananagba_libretro.so"     "$d/cores/snes9x_libretro.so" "$d/cores/bananasnes_libretro.so"
 printf 'language = ko\n' > "$d/banana/settings.conf"
 printf 'language = ko\nuser_canary = retained\n' > "$app/states/prefs.cfg"
 printf 'scale = integer\n' > "$app/gba-ds.cfg"
 printf '#!/bin/sh\n' > "$app/launch.sh"
 cat > "$app/gba-ds" <<'EOF'
#!/bin/sh
[ "$1" = --supported ] || exit 3
case "$2" in */Dual.gba|*/OtherDual.gba) exit 0;; *) exit 1;; esac
EOF
 chmod +x "$app/gba-ds"
 BANANA_SA_3DS_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/sa-settings-lizahar.py" BANANA_SA_PEEL_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/sa-settings-peel.py" BANANA_RA_SETTINGS_SYNC=1 BANANA_RA_CORE_DIRS="$d/cores" "$@" "$ui" --assets "$here/ui/assets/rnds" \
   --systems "$here/system/rootfs/etc/banana/systems.conf" --roms "$d/roms" --data "$d/banana" \
   --headless "$d/" --size "$size" --script gba-options-check > "$d/log" 2>&1 || { cat "$d/log"; exit 1; }
 grep -F 'PASS GBA DS native global prefs' "$d/log"
 printf '[gba]\nname = GBA\next = gba\nrun = mock %%ROM%%\n' > "$d/custom.conf"
 "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$d/custom.conf" --roms "$d/roms" --data "$d/banana"    --headless "$d/" --size "$size" --script "games storeapps" > "$d/app.log" 2>&1
 grep -F 'games storeapps: [Peel 3DS (BananaOS).sh]' "$d/app.log"
 grep -Fx 'user_canary = retained' "$app/states/prefs.cfg"
 grep -Fx 'scale = zoom' "$app/states/prefs.cfg"
 grep -Fx 'scale = integer' "$app/gba-ds.cfg"
done
