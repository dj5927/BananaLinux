#!/bin/sh
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")/../rootfs/usr/libexec/banana" && pwd)
pkg=$(CDPATH= cd -- "$(dirname -- "$0")/../../buildroot/package/banana-dscore/rootfs/usr" && pwd)
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bins" "$t/settings" "$t/_one" "$t/_two"
export BANANA_NDS_CONFIG_DIR="$t/settings" BANANA_NDS_LAUNCHERS="$t/bins"
export BANANA_DSCORE_BIN="$t/bins/engine" BANANA_DSCORE_SHARE="$pkg/share/banana/dscore"
export BANANA_DSCORE_DATA="$t/data" BANANA_DSCORE_LOGS="$t/logs"
export BANANA_DSCORE_RUN="$t/run"
# Preserve the launch contract without loading GPU modules on the test host.
cat >"$t/bins/supervisor.py" <<'GPU'
#!/usr/bin/env python3
import os
import sys
os.execv(sys.argv[1], sys.argv[1:])
GPU
export BANANA_DSCORE_GPU_SUPERVISOR="$t/bins/supervisor.py"
export BANANA_DSCORE_SAVES="$t/saves" BANANA_DSCORE_STATES="$t/states"
for name in dscore drastic bananads; do
    printf '#!/bin/sh\nprintf "%%s\\n" "%s"\n' "$name" >"$t/bins/run-$name"
done
cat >"$t/bins/engine" <<'BIN'
#!/bin/sh
printf 'arg: %s\n' "$@"
printf 'screen: %s SDL: %s\n' "$DS_DUAL_SCREENS" "$SDL_KMSDRM_FIRST"
BIN
chmod +x "$t/bins/"*
a="$t/_one/Game #1.nds"; b="$t/_two/Game #1.nds"; asi="$t/test.dsi"
touch "$a" "$b" "$asi"
test "$("$src/run-nds" "$a")" = bananads
printf 'nds_emulator = superdrastic\n' >"$t/settings/settings.conf"
test "$("$src/run-nds" "$a")" = drastic
printf 'Game #1.nds = bananads\nGame #1.nds = superdrastic\n' >"$t/settings/nds-per-game.conf"
test "$("$src/run-nds" "$a")" = drastic
test "$("$src/run-nds" "$asi")" = bananads
printf 'Game #1.nds = dscore\n' >>"$t/settings/nds-per-game.conf"
test "$("$src/run-nds" "$a")" = bananads
cp "$pkg/libexec/banana/run-dscore" "$t/bins/run-dscore"
BANANA_TOP=DSI-1 "$t/bins/run-dscore" "$a"
grep -Fqx "arg: $a" "$t/logs/dscore.log"
grep -Fqx 'arg: --dual-window' "$t/logs/dscore.log"
grep -Fqx 'screen: upper=0,lower=1 SDL: DSI-1' "$t/logs/dscore.log"
for line in 'gpu3d = true' 'render_scale = 2' 'rga_scaling = true' 'screen_shader = sharp_bilinear' 'integer_scale = off'; do
    grep -Fxq "$line" "$t/data/config/dsperate/dsperate.ini"
done
A=$(printf %s "$a" | sha256sum); A=${A%% *}
B=$(printf %s "$b" | sha256sum); B=${B%% *}
test "$A" != "$B"
test -d "$t/states/$A"
test -d "$t/saves/$A"
grep -Fqx "arg: $t/saves/$A/game.sav" "$t/logs/dscore.log"
grep -Fqx "arg: $t/states/$A" "$t/logs/dscore.log"
printf '\n# user setting survives a launch\n' >>"$t/data/config/dsperate/dsperate.ini"
"$t/bins/run-dscore" "$b"
test -f "$t/logs/dscore.previous.log"
test -d "$t/states/$B"
grep -Fqx '# user setting survives a launch' "$t/data/config/dsperate/dsperate.ini"
echo DSCORE_LAUNCHER_TEST_PASS
