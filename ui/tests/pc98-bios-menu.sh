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
mkdir "$out/cores-neko"
cp "$out/cores/np2kai_libretro.so" "$out/cores-neko/"
cc -fPIC -shared "$out/core.c" -o "$out/cores/kairo98_libretro.so"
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
    printf 'language = ko\ncore.pc98 = np2kai\n' > "$dest/storage/banana/settings.conf"
    run() {
        script=$1; shift
        "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
            --roms "$dest/storage/roms" --data "$dest/storage/banana" --headless "$dest/" --size "$size" \
            --script "$script" >>"$dest/log" 2>&1 ||
            { cat "$dest/log" >&2; exit 1; }
    }
    run 'homeid pc98; press a; wait 500; press x; shot x-menu; press right; press right; shot kairo; press down; press a; sleep 25; shot picker; press down; press down; press down; press a; sleep 25; shot after-save' "$@"
    grep -F "press x: game page for $rom" "$dest/log" >/dev/null
    for name in x-menu kairo picker after-save; do test -s "$dest/$name-bot.png"; done
    python3 -B - "$dest" "$rom" <<'PYTEST'
from pathlib import Path
import hashlib,json,sys
dest=Path(sys.argv[1]); rom=sys.argv[2]; data=dest/'storage/banana'
key='pc98:'+rom.encode().hex()
assert (data/'ra-game-cores.conf').read_text().splitlines()==[key+' = kairo98']
assert 'core.pc98 = np2kai' in (data/'settings.conf').read_text()
profiles=list((data/'ra-settings/games/pc98').glob('*/*.json'))
assert len(profiles)==1 and profiles[0].parent.name=='kairo98', profiles
p=json.loads(profiles[0].read_text())
expect='folder:'+hashlib.sha256('0/Z 한글'.encode()).hexdigest()
assert p['game']==rom and p['values']=={'pc98.bios_folder':expect}, p
assert (dest/'storage/bios/np2kai/font.bmp').read_bytes()==b'unchanged stock'
PYTEST
    # The override is restored when reopening the page, so one RIGHT wraps back to inherited.
    run 'homeid pc98; press a; wait 500; press x; press right; shot inherited' "$@"
    test ! -e "$dest/storage/banana/ra-game-cores.conf"
    # Systems with just Neko installed retain BIOS at row 1, not an unusable selector.
    BANANA_RA_CORE_DIRS="$out/cores-neko" run 'homeid pc98; press a; wait 500; press x; press a; sleep 25; press down; press down; press a; sleep 25; shot neko-only' "$@"
    test -s "$dest/neko-only-bot.png"
    test "$(find "$dest/storage/banana/ra-settings/games/pc98/np2kai" -name '*.json' | wc -l)" -eq 1
    # An exact-path reset clears this override and both per-game core profiles.
    run 'homeid pc98; press a; wait 500; press x; press right' "$@"
    grep -q ' = np2kai$' "$dest/storage/banana/ra-game-cores.conf"
    printf "pc98:other-rom = kairo98\n" >> "$dest/storage/banana/ra-game-cores.conf"
    python3 -B "$here/system/rootfs/usr/libexec/banana/game-settings-reset.py" \
        --data "$dest/storage/banana" --system pc98 --game "$rom" >/dev/null
    test "$(cat "$dest/storage/banana/ra-game-cores.conf")" = 'pc98:other-rom = kairo98'
    grep -qxF 'core.pc98 = np2kai' "$dest/storage/banana/settings.conf"
    test "$(find "$dest/storage/banana/ra-settings/games/pc98" -name '*.json' | wc -l)" -eq 0
    echo "$size: PC-98 X starts on the emulator; selected core scopes BIOS; inherit and reset preserve defaults"
done
