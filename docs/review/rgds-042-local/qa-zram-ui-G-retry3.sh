#!/bin/bash
set -euo pipefail
s=/root/rgds042/source-zram
p=/mnt/g/RGDS-042-20261227
r=/root/rgds042/zram-ui-tests-3
mkdir "$r"
cd "$s/ui"
for size in 640x480 1024x768; do
 F="$r/$size";mkdir "$F"
 ./tests/fixture.sh "$F/fx"
 Z="$F/z";mkdir -p "$Z/run" "$Z/proc" "$Z/sys/block/zram0"
 printf '#!/bin/sh\necho "$1 $(sed -n "s/^zram = //p" "%s")" >> "%s"\n' "$F/fx/data/settings.conf" "$Z/log" > "$Z/tool"
 chmod +x "$Z/tool"
 echo "384000 215040" > "$Z/run/menu-memory"
 printf 'Filename\n/dev/zram0 partition 502000 0 -2\n' > "$Z/proc/swaps"
 echo "346030080 130023424 136314880 0 136314880 0 0 0 0" > "$Z/sys/block/zram0/mm_stat"
 printf 'language = ko\nzram = off\n' >> "$F/fx/data/settings.conf"
 BANANA_ZRAM="$Z/tool" BANANA_RUN="$Z/run" BANANA_PROC="$Z/proc" BANANA_SYS="$Z/sys" ./banana-ui --headless "$F/" --size "$size" --assets assets/rnds --splash assets/splash --banana assets/banana --systems "$s/system/rootfs/etc/banana/systems.conf" --roms "$F/fx/roms" --data "$F/fx/data" --script "home nds; press start; settingssection System; settingskey zram; shot zram-off; press right; sleep 400; shot zram-on; press left; sleep 400" 2> "$Z/ui.log"
 test "$(tr '\n' '|' < "$Z/log")" = "apply on|apply off|"
 for a in off on; do test -s "$F/zram-$a-top.png"; test -s "$F/zram-$a-bot.png"; done
 mkdir -p "$p/qa-zram/$size"
 cp "$F"/zram-*.png "$p/qa-zram/$size/"
 cp "$Z/ui.log" "$p/qa-zram/$size/"
 echo "$size Korean UI switch and rendered screens: PASS"
done
make -j2 tests/sound-reload-test
./tests/sound-reload-test
OUT="$r/memory" ./tests/menu-memory.sh
