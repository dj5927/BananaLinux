#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
root=$(mktemp -d)
trap 'find "$root" -type f -delete; find "$root" -depth -type d -empty -delete' EXIT
mkdir -p "$root/roms/3ds/updata_dlc/_Nested" "$root/roms/3ds/_Games" "$root/data"
printf 'language=ko\n' > "$root/data/settings.conf"
touch "$root/roms/3ds/updata_dlc/addon.cia" "$root/roms/3ds/updata_dlc/Not a game.3ds" \
 "$root/roms/3ds/updata_dlc/_Nested/Do not scan.3ds" "$root/roms/3ds/_Games/Other.3ds" "$root/roms/3ds/Standalone.3ds"
./banana-ui --assets assets/rnds --banana assets/banana --systems ../system/rootfs/etc/banana/systems.conf \
 --roms "$root/roms" --data "$root/data" --headless "$root/output" \
 --script 'homeid n3ds; press a; wait 500; romlist; press down; press x; sleep 180; shot cia' > "$root/test.log" 2>&1
grep -F 'rel=Standalone.3ds' "$root/test.log"
grep -F 'rel=_Games' "$root/test.log"
grep -F 'game page for ' "$root/test.log"
! grep -E 'romrow.*(updata_dlc|Not a game|Do not scan|addon.cia)' "$root/test.log"
echo PASS_NINTENDO_3DS_INBOX_EXCLUDED_X_MENU_OPENS
