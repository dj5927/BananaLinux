#!/bin/sh
# What the menu does with its memory when a game starts (main.cpp letMemoryGo): after some browsing the memory its
# pictures were in is back with the system, not kept by the C library, and the screens it comes back to are the same.
# Dark and Light's engine, Carts, and the layout themes each have a cache of their own.
#   OUT=<folder> menu-memory.sh
HERE=$(cd "$(dirname "$0")/.." && pwd)
OUT=${OUT:-$HERE/tests/out}
M=$OUT/menu-memory
rm -rf "$M"; mkdir -p "$M"
"$HERE/tests/fixture.sh" "$M/fx" >/dev/null
export BANANA_FAKE_NOW=${BANANA_FAKE_NOW:-1767225600} BANANA_THEMES="$HERE/../system/rootfs/usr/share/banana/themes"
browse=
for i in 1 2 3 4 5 6; do browse="$browse bench 90 15 right; press a; bench 60 15 right; press b; bench 90 15 left;"; done
fail=0
# <theme> <the least it gives back, MB>
# (not Plaza: the ring round its picked tile, kept from the ring's growing, is a pixel off the one drawn afresh)
while read -r theme least; do
    n=$(echo "$theme" | tr : -)
    echo "theme = $theme" > "$M/fx/data/settings.conf"
    "$HERE/banana-ui" --headless "$M/$n-" --size 1024x768 --assets "$HERE/assets/rnds" \
        --systems "$HERE/../system/rootfs/etc/banana/systems.conf" --roms "$M/fx/roms" --data "$M/fx/data" \
        --script "homeid nds; $browse press a; wait 3000; frame; wait 3000; frame; shot before; trim; shot after" 2> "$M/$n.log" ||
        { echo "FAIL menu-memory: $theme: $(tail -1 "$M/$n.log")"; fail=1; continue; }
    awk -v least="$least" '/ trim: / { had = $3; left = $5; seen = 1 } END { exit !(seen && had - left >= least * 1024) }' "$M/$n.log" ||
        { echo "FAIL menu-memory: $theme gives back less than $least MB: $(grep ' trim: ' "$M/$n.log")"; fail=1; }
    for p in top bot; do
        cmp -s "$M/$n-before-$p.png" "$M/$n-after-$p.png" || { echo "FAIL menu-memory: $theme: another picture after ($p)"; fail=1; }
    done
done <<EOF
dark 5
light 5
carts 15
user:glass-light 40
user:canvas 15
EOF
# the theme gallery looked through and closed: its previews, two a theme, go with it. The first run draws them, as the
# first visit does; then the same steps are measured with the gallery opened and not
echo "theme = dark" > "$M/fx/data/settings.conf"
gallery() {   # gallery <name> <script>: what the menu holds once a game starts, in kB
    "$HERE/banana-ui" --headless "$M/$1-" --size 1024x768 --assets "$HERE/assets/rnds" --splash "$HERE/assets/splash" \
        --banana "$HERE/assets/banana" --systems "$HERE/../system/rootfs/etc/banana/systems.conf" --roms "$M/fx/roms" \
        --data "$M/fx/data" --script "$2" 2> "$M/$1.log" || return 1
    awk '/ trim: / { left = $5 } END { print left + 0 }' "$M/$1.log"
}
look=; for i in $(seq 1 25); do look="$look press right; frame;"; done
row="homeid nds; frame; settingssection Display & sound; settingskey theme; frame;"
leave="press start; wait 1000; frame; press a; wait 1000; frame; shot end; trim"
gallery gallery-made "$row press a; frame" >/dev/null || fail=1
made=$(ls "$M/fx/data/themes/.thumbs" 2>/dev/null | wc -l)
[ "$made" -ge 20 ] || { echo "FAIL menu-memory: the gallery made $made previews"; fail=1; }
not=$(gallery gallery-not "$row $leave") && opened=$(gallery gallery-opened "$row press a; frame; $look press b; $leave") || fail=1
[ "${opened:-999999}" -le $((${not:-0} + 40960)) ] ||
    { echo "FAIL menu-memory: the theme gallery's previews stay: ${opened:-?} kB held, ${not:-?} kB without a look at it"; fail=1; }
for p in top bot; do
    cmp -s "$M/gallery-not-end-$p.png" "$M/gallery-opened-end-$p.png" || { echo "FAIL menu-memory: another picture after the gallery ($p)"; fail=1; }
done
[ $fail = 0 ] && echo "menu-memory: all checks passed"
exit $fail
