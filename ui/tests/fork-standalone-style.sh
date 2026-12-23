#!/bin/sh
set -eu
UI=${1:?Usage: fork-standalone-style.sh banana-ui}
root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/banana-sa-style.XXXXXXXX")
trap 'rm -r -- "$tmp"' EXIT
cat > "$tmp/options.py" <<'PY'
import argparse
import json
p=argparse.ArgumentParser()
p.add_argument("command", choices=("view",))
p.add_argument("--system", required=True)
p.add_argument("--data", required=True)
p.add_argument("--game", required=True)
p.add_argument("--core", default="")
p.add_argument("--language", default="")
p.add_argument("--systems", default="")
p.add_argument("--psp-engine", default="")
p.add_argument("--profile-key", default="")
args=p.parse_args()
def opts(cat,n):
    return [dict(key=f'{cat}.{i}',label=f'{cat} {i}',help='Fixture option',category=cat,
        base='a',current='a',values=[['a','A'],['b','B']]) for i in range(n)]
print(json.dumps(dict(ok=True,core=args.core,name='Fixture',
    options=opts('screen',10)+opts('input',2)+opts('audio',1))))
PY
for helper in RA SA_DSCORE SA_NANODS SA_BANANADS SA_DUCK SA_PSP SA_DREAMCAST SA_SCUMMVM SA_SATURN SA_YABADABADOO SA_PEEL; do
 export "BANANA_${helper}_SETTINGS_HELPER=$tmp/options.py"
done
export BANANA_RA_SETTINGS_SYNC=1
for language in en ko; do
for size in 640x480 1024x768; do
 d="$tmp/$language-$size"; mkdir -p "$d/data" "$d/roms"
 printf "language = %s\n" "$language" > "$d/data/settings.conf"
 "$UI" --assets "$root/ui/assets/rnds" --systems "$root/system/rootfs/etc/banana/systems.conf" \
  --roms "$d/roms" --data "$d/data" --headless "$d/" --size "$size" --script fork-standalone-style-check > "$d/log" 2>&1 || { cat "$d/log" >&2; exit 1; }
 grep -E '^.*PASS (standalone style|library X and running F\+X)' "$d/log"
 [ "$language" != ko ] || grep -F "language: 한국어 (ko)" "$d/log"
done
done
