#!/bin/sh
set -eu
[ "$#" = 1 ] || exit 2
ui=$1
repo=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
t=$(mktemp -d /tmp/banana-core-menu.XXXXXX)
trap 'rm -r -- "$t"' EXIT
mkdir -p "$t/cores" "$t/mock"
cat > "$t/core.c" <<'C'
#include <stdbool.h>
typedef bool (*callback)(unsigned,void*);
struct info { const char *name,*version,*extensions; bool path,block_extract; };
void retro_set_environment(callback f) { (void)f; }
void retro_get_system_info(struct info *x) { *x=(struct info){CORE_NAME,"test","nes|md|cue",false,false}; }
void retro_init(void) {}
void retro_deinit(void) {}
C
for core in fceumm nestopia mesen picodrive genesis_plus_gx pcsx_rearmed swanstation mednafen_pce_fast; do
    cc -DCORE_NAME="\"$core\"" -fPIC -shared "$t/core.c" -o "$t/cores/${core}_libretro.so"
done
export BANANA_RA_SETTINGS_HELPER="$repo/system/rootfs/usr/libexec/banana/ra-settings.py"
export BANANA_GAME_SETTINGS_HELPER="$repo/system/rootfs/usr/libexec/banana/game-settings-reset.py"
export BANANA_RA_SETTINGS_SYNC=1 BANANA_RA_CORE_DIRS="$t/cores" BANANA_RA_ROOT="$t/mock"
for size in 640x480 1024x768; do
    p=$t/$size
    mkdir -p "$p/banana" "$p/roms/nes" "$p/roms/megadrive" "$p/roms/psx" "$p/roms/pcengine" "$p/roms/pcenginecd"
    touch "$p/roms/nes/Menu Test.nes" "$p/roms/megadrive/Menu Test.md" "$p/roms/pcengine/Menu Test.pce"
    for dir in psx pcenginecd; do
        printf 'FILE "Menu Test.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n' > "$p/roms/$dir/Menu Test.cue"
        dd if=/dev/zero of="$p/roms/$dir/Menu Test.bin" bs=2352 count=1 2>/dev/null
    done
    run() {
        "$ui" --assets "$repo/ui/assets/rnds" --systems "$repo/system/rootfs/etc/banana/systems.conf" \
            --roms "$p/roms" --data "$p/banana" --headless "$p/" --size "$size" --script "$1" >>"$p/log" 2>&1 ||
        { cat "$p/log" >&2; exit 1; }
    }
    run 'settingssection NES defaults; settingskey core.nes; press right; press right; shot nes-global'
    grep -qxF 'core.nes = nestopia' "$p/banana/settings.conf"
    run 'settingssection Mega Drive defaults; settingskey core.megadrive; press right; press right; shot md-global'
    grep -qxF 'core.megadrive = genesis_plus_gx' "$p/banana/settings.conf"
    sed -i '/^core.psx = /d' "$p/banana/settings.conf"
    printf 'core.psx = pcsx_rearmed\n' >> "$p/banana/settings.conf"
    run 'settingssection PlayStation defaults; settingskey core.psx; press right; shot psx-global'
    grep -qxF 'core.psx = swanstation' "$p/banana/settings.conf"
    run 'homeid nes; press a; wait 400; press x; press right; press right; press right; shot nes-game; press up; press up; press a; wait 150; shot mesen-options'
    run 'homeid megadrive; press a; wait 400; press x; press right; shot md-game'
    run 'homeid psx; press a; wait 400; press x; press right; shot psx-game'
    run 'settingssection PC Engine defaults; settingskey core.pcengine; press right; shot pce-global'
    run 'settingssection PC Engine CD defaults; settingskey core.pcenginecd; press right; shot pcecd-global'
    grep -qxF 'core.pcengine = mednafen_pce_fast' "$p/banana/settings.conf"
    grep -qxF 'core.pcenginecd = mednafen_pce_fast' "$p/banana/settings.conf"
    python3 - "$p" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]); scope=p/'banana/ra-game-cores.conf'
def key(s,n):return s+':'+str(p/f'roms/{s}/{n}').encode().hex()
records=dict(s.split(' = ',1) for s in scope.read_text().splitlines())
assert records=={key('nes','Menu Test.nes'):'mesen',key('megadrive','Menu Test.md'):'picodrive',key('psx','Menu Test.cue'):'pcsx_rearmed'},records
PY
    python3 "$BANANA_GAME_SETTINGS_HELPER" --data "$p/banana" --system nes --game "$p/roms/nes/Menu Test.nes"
    test "$(wc -l < "$p/banana/ra-game-cores.conf")" = 2
    grep -qxF 'core.nes = nestopia' "$p/banana/settings.conf"
    if grep -q '^nes:' "$p/banana/ra-game-cores.conf"; then exit 1; fi
    echo "$size: global and per-game independent; both PC Engine shelves selectable; reset isolated"
done
