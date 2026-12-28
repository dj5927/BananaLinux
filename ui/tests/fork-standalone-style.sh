#!/bin/sh
set -eu
UI=${1:?Usage: fork-standalone-style.sh banana-ui [runner ...]}; shift
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/banana-sa-style.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
cat > "$tmp/options.py" <<'PY'
import argparse
import json
p=argparse.ArgumentParser()
p.add_argument("command", choices=("view","batch"))
p.add_argument("--system", required=True)
p.add_argument("--data", required=True)
p.add_argument("--game", default="")
p.add_argument("--core", default="")
p.add_argument("--language", default="")
p.add_argument("--systems", default="")
p.add_argument("--psp-engine", default="")
p.add_argument("--profile-key", default="")
p.add_argument("--edits", default="")
args=p.parse_args()
def opts(cat,n):
    return [dict(key=f'{cat}.{i}',label=f'{cat} {i}',help='Fixture option',category=cat,
        base='a',current='a',values=[['a','A'],['b','B']]) for i in range(n)]
options=opts('screen',10)+opts('input',2)+opts('audio',1)
if args.system=='n3ds':
    options+=opts('core/patches',2)
if args.system=='pcenginecd':
    options.append(dict(key='pcecd.system_card',label='System Card',help='Fixture only',
        category='run',base='auto',current='auto',values=[['auto','Auto'],['syscard3.pce','Fixture']]))
if args.command=='batch':
    change=json.loads(args.edits)
    assert args.game and args.system=='pcenginecd'
    assert change=={'reset':False,'values':{'pcecd.system_card':'syscard3.pce'}}
print(json.dumps(dict(ok=True,core=args.core,name='Fixture',options=options)))
PY
for helper in RA SA_DSCORE SA_NANODS SA_BANANADS SA_DUCK SA_PSP SA_DREAMCAST SA_SCUMMVM SA_SATURN SA_YABADABADOO SA_PEEL SA_3DS; do
 export "BANANA_${helper}_SETTINGS_HELPER=$tmp/options.py"
done
export BANANA_RA_SETTINGS_SYNC=1
export BANANA_TEST_DUCKSTATION=1
# Files are installation-presence fixtures only. The helper above supplies metadata,
# and no emulator/core executable is loaded by this headless test.
mkdir -p "$tmp/cores"
for core in swanstation mupen64plus_next parallel_n64 np2kai kairo98 mgba fceumm snes9x fbneo;do
 touch "$tmp/cores/${core}_libretro.so"
done
export BANANA_RA_CORE_DIRS="$tmp/cores${BANANA_RA_CORE_DIRS:+:$BANANA_RA_CORE_DIRS}"

export BANANA_YABADABADOO_ROOT="$tmp/yabadabadoo"
mkdir -p "$BANANA_YABADABADOO_ROOT/lib"
touch "$BANANA_YABADABADOO_ROOT/bananafront" "$BANANA_YABADABADOO_ROOT/lib/ld-linux-armhf.so.3" "$BANANA_YABADABADOO_ROOT/yabadabadoo_libretro.so"
chmod u+x "$BANANA_YABADABADOO_ROOT/bananafront" "$BANANA_YABADABADOO_ROOT/lib/ld-linux-armhf.so.3"

for language in en ko; do
for size in 640x480 1024x768; do
 d="$tmp/$language-$size"; mkdir -p "$d/data" "$d/roms"
 printf "language = %s\n" "$language" > "$d/data/settings.conf"
 "$@" "$UI" --assets "$root/ui/assets/rnds" --systems "$root/system/rootfs/etc/banana/systems.conf" \
  --roms "$d/roms" --data "$d/data" --headless "$d/" --size "$size" --script fork-standalone-style-check > "$d/log" 2>&1 || { cat "$d/log" >&2; exit 1; }
 grep -E '^.*PASS (standalone style|library X and running F\+X)' "$d/log"
 [ "$language" != ko ] || grep -F "language: 한국어 (ko)" "$d/log"
done
done
