#!/bin/bash
set -euo pipefail
w=$1
t=$(mktemp -d)
mkdir "$t/bin" "$t/data" "$t/saves" "$t/states"
for e in nanods bananads drastic dscore; do printf '#!/bin/sh\nprintf "%s\\n"\n' "$e" > "$t/bin/run-$e"; chmod 755 "$t/bin/run-$e"; done
export BANANA_NDS_CONFIG_DIR="$t/data" BANANA_NDS_LAUNCHERS="$t/bin" BANANA_NANODS_BIN="$t/bin/run-nanods" BANANA_DSCORE_BIN="$t/bin/run-dscore"
dd if=/dev/zero of="$t/Fixture.nds" bs=64 count=1 status=none
cp "$t/Fixture.nds" "$t/Fixture.dsi"
printf keep > "$t/saves/retired.0.sav"
printf keep > "$t/states/retired.0.dss"
run() { sh "$w/system/rootfs/usr/libexec/banana/run-nds" "$t/Fixture.$1"; }
printf 'nds_emulator = dscorelatest\n' >"$t/data/settings.conf"
test "$(run nds)" = bananads
grep -Fx 'nds_emulator = dscorelatest' "$t/data/settings.conf"
printf 'nds_emulator = nanods\n' >"$t/data/settings.conf"
printf 'Fixture.nds = dscorelatest\n' >"$t/data/nds-per-game.conf"
test "$(run nds)" = nanods
grep -Fx 'Fixture.nds = dscorelatest' "$t/data/nds-per-game.conf"
printf 'Fixture.nds = superdrastic\n' >"$t/data/nds-per-game.conf"
test "$(run nds)" = drastic
printf 'Fixture.nds = nanods\n' >"$t/data/nds-per-game.conf"
test "$(run nds)" = nanods
test "$(run dsi)" = bananads
test "$(cat "$t/saves/retired.0.sav")" = keep
test "$(cat "$t/states/retired.0.dss")" = keep
echo RETIRED_DSCORE_ROUTING_OK
