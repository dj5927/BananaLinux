#!/bin/bash
# Exercise retail 3DS artwork with the real shelf ID and card paths.
set -euo pipefail
SCRAPE=$1
CONF=$2
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=$(mktemp -d)
python3 "$HERE/fake-art.py" "$OUT/port" &
srv=$!
trap 'kill "$srv" 2>/dev/null || true; rm -rf "$OUT"' EXIT
for i in $(seq 1 50); do [ -s "$OUT/port" ] && break; sleep .1; done
U=http://127.0.0.1:$(cat "$OUT/port")
export BANANA_SCRAPE_LIBRETRO="$U/libretro" BANANA_SCRAPE_META="$U/meta" BANANA_SCRAPE_LIBRETRO_GH="$U/gh_raw" BANANA_SCRAPE_LIBRETRO_GH_API="$U/gh_api" BANANA_SCRAPE_IGDB="$U/igdb" BANANA_SCRAPE_IGDB_IMG="$U/img" BANANA_SCRAPE_TWITCH="$U/twitch/token"
export BANANA_SYSTEMS="$CONF" BANANA_DATA="$OUT/data" BANANA_RUN="$OUT/run" BANANA_ROMS="$OUT/roms" BANANA_SD2="$OUT/sd2-path" BANANA_ETC_SETTINGS="$OUT/etc-settings.conf"
mkdir -p "$OUT"/{data/cache,data/saves/n3ds,run,roms/3ds,roms/dreamcast,roms/3DS_NATIVE,sd2/3ds/RPG}
printf '%s\n' "$OUT/sd2" > "$BANANA_SD2"
printf 'boxart_source = libretro\n' > "$BANANA_ETC_SETTINGS"
printf 'boxart_top.n3ds = libretro\nboxart_bottom.n3ds = libretro\n' > "$BANANA_DATA/settings.conf"
printf 'synthetic save\n' > "$BANANA_DATA/saves/n3ds/save"
yp='Yellow Planet (USA)'
printf 'synthetic rom\n' > "$BANANA_ROMS/3ds/$yp.3ds"
printf 'synthetic rom 2\n' > "$OUT/sd2/3ds/RPG/$yp.3ds"
printf 'synthetic dc\n' > "$BANANA_ROMS/dreamcast/$yp.chd"
printf 'synthetic native\n' > "$BANANA_ROMS/3DS_NATIVE/$yp.3ds"
sha256sum "$BANANA_DATA/settings.conf" "$BANANA_DATA/saves/n3ds/save" "$BANANA_ROMS/3ds/$yp.3ds" "$OUT/sd2/3ds/RPG/$yp.3ds" > "$OUT/preserved"
"$SCRAPE" --search n3ds Yellow | grep -Fx "$(printf 'NAME\t%s' "$yp")"
"$SCRAPE" --search dreamcast Yellow | grep -Fx "$(printf 'NAME\t%s' "$yp")"
if "$SCRAPE" --search 3ds_native Yellow; then echo 'FAIL Pocket Native acquired retail art'; exit 1; fi
"$SCRAPE"
test -s "$BANANA_ROMS/3ds/media/box/$yp.jpg"
test -s "$OUT/sd2/3ds/media/box/$yp.jpg"
test -s "$BANANA_ROMS/dreamcast/media/box/$yp.jpg"
test ! -e "$BANANA_ROMS/3DS_NATIVE/media"
grep -F 'GET /libretro/Nintendo - Nintendo 3DS/Named_Boxarts/' "$OUT/port.log"
# Ordinary bulk preserves existing cover files. Use valid fake PNG data.
mkdir -p "$OUT/sd2/3ds/media/box"
python3 - "$U" "$OUT/sd2/3ds/media/box/$yp.png" <<'PY'
import sys,urllib.request
from pathlib import Path
Path(sys.argv[2]).write_bytes(urllib.request.urlopen(sys.argv[1]+'/libretro/Nintendo%20-%20Nintendo%203DS/Named_Boxarts/Yellow%20Planet%20%28USA%29.png').read())
PY
rm "$OUT/sd2/3ds/media/box/$yp.jpg"
sha256sum "$OUT/sd2/3ds/media/box/$yp.png" > "$OUT/cover"
"$SCRAPE"
sha256sum -c "$OUT/cover"
test ! -e "$OUT/sd2/3ds/media/box/$yp.jpg"
# A deliberate match in a disposable card replaces its PNG, not the main card.
mkdir -p "$OUT/clone/3ds/RPG" "$OUT/clone/3ds/media/box"
cp "$OUT/sd2/3ds/RPG/$yp.3ds" "$OUT/clone/3ds/RPG/$yp.3ds"
cp "$OUT/sd2/3ds/media/box/$yp.png" "$OUT/clone/3ds/media/box/$yp.png"
printf '%s\n' "$OUT/clone" > "$BANANA_SD2"
"$SCRAPE" --match n3ds "$OUT/clone/3ds/RPG/$yp.3ds" "$yp" | grep '^OK cover'
test -s "$OUT/clone/3ds/media/box/$yp.jpg"
test ! -e "$OUT/clone/3ds/media/box/$yp.png"
test ! -e "$OUT/clone/3ds/RPG/media"
sha256sum -c "$OUT/cover"
sha256sum -c "$OUT/preserved"
# Skip must leave a fresh 3DS folder unmodified.
mkdir -p "$OUT/skip/3ds"
cp "$OUT/clone/3ds/RPG/$yp.3ds" "$OUT/skip/3ds/$yp.3ds"
printf '%s\n' "$OUT/skip" > "$BANANA_SD2"
printf 'art.n3ds = off\n' >> "$BANANA_DATA/settings.conf"
"$SCRAPE"
test ! -e "$OUT/skip/3ds/media"
# Legacy custom shelf IDs still use the same collection.
printf '[3ds]\nname = Nintendo 3DS\nfolder = 3ds\next = 3ds\n' > "$OUT/legacy.conf"
BANANA_SYSTEMS="$OUT/legacy.conf" "$SCRAPE" --search 3ds Yellow | grep -Fx "$(printf 'NAME\t%s' "$yp")"
echo 'retail 3DS artwork: PASS'
