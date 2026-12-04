#!/bin/sh
# Drive the actual game-list X menu against synthetic media; no games or firmware required.
set -eu
[ "$#" -ge 1 ] || { echo "Usage: $0 banana-ui [runner flags]" >&2; exit 2; }
ui=$1; shift
here=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/banana-pc98-bios-menu.XXXXXX")
trap 'rm -r -- "$out"' EXIT
mkdir -p "$out/cores" "$out/mock-root"
cat > "$out/core.c" <<'C'
#include <stdbool.h>
typedef bool (*callback)(unsigned,void*);
struct info { const char *name,*version,*extensions; bool path,block_extract; };
void retro_set_environment(callback f) { (void)f; }
void retro_get_system_info(struct info *x) { *x=(struct info){"SyntheticPC98","1","cue",false,false}; }
void retro_init(void) {}
void retro_deinit(void) {}
C
cc -fPIC -shared "$out/core.c" -o "$out/cores/np2kai_libretro.so"
export BANANA_RA_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/ra-settings.py"
export BANANA_RA_SETTINGS_SYNC=1 BANANA_RA_CORE_DIRS="$out/cores" BANANA_RA_ROOT="$out/mock-root"
for size in 640x480 1024x768; do
    dest=$out/$size
    mkdir -p "$dest/storage/roms/pc98" "$dest/storage/banana" "$dest/storage/bios/np2kai/A first" "$dest/storage/bios/np2kai/Z 한글"
    rom="$dest/storage/roms/pc98/boot.hdi"
    printf 'synthetic test disk' > "$rom"
    printf 'unchanged stock' > "$dest/storage/bios/np2kai/font.bmp"
    printf 'first fake font' > "$dest/storage/bios/np2kai/A first/font.bmp"
    printf 'second fake font' > "$dest/storage/bios/np2kai/Z 한글/FONT.ROM"
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
        --roms "$dest/storage/roms" --data "$dest/storage/banana" --headless "$dest/" --size "$size" \
        --script 'homeid pc98; press a; wait 500; press x; shot x-menu; press a; sleep 25; shot picker; press down; press down; press down; press a; sleep 25; shot after-save' >"$dest/log" 2>&1 ||
        { cat "$dest/log" >&2; exit 1; }
    grep -F "press x: game page for $rom" "$dest/log" >/dev/null
    for name in x-menu picker after-save; do test -s "$dest/$name-bot.png"; done
    python3 -B - "$dest" "$rom" <<'PY'
from pathlib import Path
import hashlib,json,sys
dest=Path(sys.argv[1])
rom=sys.argv[2]
profiles=list((dest/'storage/banana/ra-settings/games/pc98/np2kai').glob('*.json'))
assert len(profiles)==1, profiles
p=json.loads(profiles[0].read_text())
expect='folder:'+hashlib.sha256('0/Z 한글'.encode()).hexdigest()
assert p['game']==rom and p['values']=={'pc98.bios_folder':expect}, p
assert (dest/'storage/bios/np2kai/font.bmp').read_bytes()==b'unchanged stock'
PY
    echo "$size: X opens the BIOS folder list; selected second folder persisted to the exact game"
done
