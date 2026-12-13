#!/bin/sh
# Simulate a populated VMU without a game, then exercise F and the touch menu.
set -eu
ui=${1:?usage: easycast-banana-menu.sh /path/to/banana-ui}
shift
here=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd)
out=$(mktemp -d "${TMPDIR:-/tmp}/easycast-banana-ui.XXXXXXXX")
trap 'rm -r -- "$out"' EXIT
python3 - "$out/frame" <<'PY'
from pathlib import Path
import sys
Path(sys.argv[1]).write_bytes(bytes([1]+[int(x<7 and y<7) for y in range(32) for x in range(48)]))
PY
for size in 640x480 1024x768; do
    dest="$out/$size"
    mkdir -p "$dest/roms" "$dest/data"
    printf 'language = ko\n' > "$dest/data/settings.conf"
    "$@" "$ui" --assets "$here/ui/assets/rnds" --systems "$here/system/rootfs/etc/banana/systems.conf" \
       --roms "$dest/roms" --data "$dest/data" --headless "$dest/" --size "$size" \
       --script "easycast-vmu-check $out/frame" >"$dest/log" 2>&1 || { cat "$dest/log"; exit 1; }
    grep -F 'PASS EasyCast shared Banana menu (F and touch) with VMU' "$dest/log"
    test -s "$dest/bananamenu.png"
    test -s "$dest/vmupanel.png"
    test -s "$dest/vmu-upper-menu.png"
    cmp "$dest/vmu-open-before.png" "$dest/vmu-open-after.png"
    cmp "$dest/vmu-upper-menu.png" "$dest/vmu-upper-after-touch.png"
    if command -v convert >/dev/null; then
        # Sample inside the synthetic first dark block and outside it in the LCD paper.
        for xy in '250 122 263327' '300 122 b6c194'; do
            read -r xp yp rgb <<VALUES
$xy
VALUES
            pixel=$(python3 - "$size" "$xp" "$yp" <<'PY'
import sys
s=int(sys.argv[1].split("x")[1])/480
print(str(round(s*int(sys.argv[2])))+","+str(round(s*int(sys.argv[3]))))
PY
)
            convert "$dest/vmupanel.png" -crop 1x1+"$(echo "$pixel" | tr ',' '+')" +repage txt:- | grep -iq "#$rgb"
        done
    fi
done
