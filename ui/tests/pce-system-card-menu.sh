#!/bin/sh
# Drive the actual game-list X menu against synthetic media; no games or firmware required.
set -eu
[ "$#" -ge 1 ] || { echo "Usage: $0 banana-ui [runner flags]" >&2; exit 2; }
ui=$1; shift
here=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/banana-pce-card-menu.XXXXXX")
trap 'rm -r -- "$out"' EXIT
mkdir -p "$out/cores" "$out/mock-root"
cat > "$out/core.c" <<'C'
#include <stdbool.h>
typedef bool (*callback)(unsigned,void*);
struct info { const char *name,*version,*extensions; bool path,block_extract; };
void retro_set_environment(callback f) { (void)f; }
void retro_get_system_info(struct info *x) { *x=(struct info){"SyntheticPCE","1","cue",false,false}; }
void retro_init(void) {}
void retro_deinit(void) {}
C
cc -fPIC -shared "$out/core.c" -o "$out/cores/mednafen_pce_fast_libretro.so"
export BANANA_RA_SETTINGS_HELPER="$here/system/rootfs/usr/libexec/banana/ra-settings.py"
export BANANA_RA_SETTINGS_SYNC=1 BANANA_RA_CORE_DIRS="$out/cores" BANANA_RA_ROOT="$out/mock-root"
for size in 640x480 1024x768; do
    dest=$out/$size
    mkdir -p "$dest/storage/roms/pcenginecd" "$dest/storage/banana" "$dest/storage/bios/pcenginecd"
    rom="$dest/storage/roms/pcenginecd/pce-test.cue"
    printf 'FILE "pce-track.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' > "$rom"
    dd if=/dev/zero of="$dest/storage/roms/pcenginecd/pce-track.bin" bs=2352 count=1 2>/dev/null
    printf 'unchanged stock' > "$dest/storage/bios/syscard3.pce"
    printf 'first fake card' > "$dest/storage/bios/pcenginecd/A card.bin"
    printf 'second fake card' > "$dest/storage/bios/pcenginecd/Z 테스트 카드"
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
        --roms "$dest/storage/roms" --data "$dest/storage/banana" --headless "$dest/" --size "$size" \
        --script 'homeid pcenginecd; press a; wait 500; press x; shot x-menu; press a; sleep 25; shot picker; press down; press down; press down; press a; sleep 25; shot after-save' >"$dest/log" 2>&1 ||
        { cat "$dest/log" >&2; exit 1; }
    grep -F "press x: game page for $rom" "$dest/log" >/dev/null
    for name in x-menu picker after-save; do test -s "$dest/$name-bot.png"; done
    python3 -B - "$dest" "$rom" <<'PY'
from pathlib import Path
import hashlib,json,sys
dest=Path(sys.argv[1])
rom=sys.argv[2]
profiles=list((dest/'storage/banana/ra-settings/games/pcenginecd/mednafen_pce_fast').glob('*.json'))
assert len(profiles)==1, profiles
p=json.loads(profiles[0].read_text())
expect='card:'+hashlib.sha256('0/Z 테스트 카드'.encode()).hexdigest()
assert p['game']==rom and p['values']=={'pcecd.system_card':expect}, p
assert (dest/'storage/bios/syscard3.pce').read_bytes()==b'unchanged stock'
PY
    echo "$size: X opens the card list; selected second card persisted to the exact game"
done
