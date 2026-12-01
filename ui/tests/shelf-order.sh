#!/bin/sh
# Exercise the real Settings and home screens at both panel resolutions.
set -eu
HERE=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d)
trap 'rm -f "$T"/data/* "$T"/*.*; rmdir "$T/data" "$T/roms" "$T"' EXIT
mkdir "$T/data" "$T/roms"
for def in nds:Nintendo_DS gba:Game_Boy_Advance gbc:Game_Boy_Color snes:Super_Nintendo psx:PlayStation psp:PlayStation_Portable n3ds:Nintendo_3DS files:Files; do
    printf '[%s]\nname = %s\nalways = yes\n' "${def%%:*}" "${def#*:}" | tr '_' ' ' >> "$T/systems.conf"
done
open='press start; press r; press r; press a; press r; press down; press a; press a'
run() {
    "$HERE/banana-ui" --headless "$T/test-" --size "$size" --assets "$HERE/assets/rnds" \
        --splash "$HERE/assets/splash" --banana "$HERE/assets/banana" --systems "$T/systems.conf" \
        --roms "$T/roms" --data "$T/data" --script "$1" 2>"$T/result.log" || { cat "$T/result.log" >&2; return 1; }
}
has() { grep -Fxq "banana-ui: shelf-order: $1" "$T/result.log" || { cat "$T/result.log" >&2; return 1; }; }
for size in 640x480 1024x768; do
    printf 'language = ko\nshelf.gbc = hide\n' > "$T/data/settings.conf"
    printf 'psx\nnds\n' > "$T/data/favorite-systems.txt"
    run "shelf-order; $open; press down; press a; press up; press b; press b; shelf-order"
    has 'nds psx gba snes psp n3ds files'
    ! grep -q '^shelf_order' "$T/data/settings.conf"
    # Pick DS, move it across a page, and place it. Drag GBA below SNES, then save with the touch chip.
    run "$open; press a; press r; press a; press l; touch 1 300 80 300 190; shot reordered; touch 1 570 440; shelf-order"
    has 'psx nds snes gba psp n3ds files'
    grep -Fxq 'shelf_order = gbc,snes,gba,psx,psp,n3ds,nds,files' "$T/data/settings.conf"
    grep -Fxq 'shelf.gbc = hide' "$T/data/settings.conf"
    run 'shelf-order'
    has 'psx nds snes gba psp n3ds files'
    run "$open; press x; press b; shelf-order"
    has 'psx nds snes gba psp n3ds files'
    run "$open; press x; press start; shelf-order"
    has 'nds psx gba snes psp n3ds files'
    # A hidden platform keeps its saved rank; unknown and duplicate IDs do not matter, and new ones go last.
    printf 'language = ko\nshelf_order = n3ds,n3ds,retired,gbc\n' > "$T/data/settings.conf"
    run 'shelf-order'
    has 'nds psx n3ds gbc gba snes psp files'
    if [ -n "${SHELF_SHOTS:-}" ]; then
        cp "$T/test-reordered-top.png" "$SHELF_SHOTS/$size-top.png"
        cp "$T/test-reordered-bot.png" "$SHELF_SHOTS/$size-bot.png"
    fi
    printf 'PASS system ordering (%s)\n' "$size"
done
