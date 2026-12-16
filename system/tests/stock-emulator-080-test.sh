#!/bin/sh
# Stock 0.8.0 runtime regressions on isolated helper/script fixtures.
# Adapted from Bananalinux v0.8.0 system/tests/launchers-test.sh.
cd "$(dirname "$0")/../.." || exit 1
R=$PWD L=$PWD/system/rootfs/usr/libexec/banana
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
passed=0 failed=0
check() { if [ "$1" = "$2" ]; then passed=$((passed + 1)); echo "  ok: $3"; else failed=$((failed + 1)); echo "  FAIL: $3 (got '$1', want '$2')"; fi; }
# a sleep program for the stand-ins: this bash has a sleep builtin, which command -v names instead of a file
sleepbin() { local s; s=$(command -v sleep); case $s in /*) echo "$s";; *) for d in /usr/bin /bin; do [ -x "$d/sleep" ] && { echo "$d/sleep"; return; }; done;; esac; }
# fn <file> <name>...: those shell functions out of a launcher, defined here
fn() { f=$1; shift; for n; do eval "$(sed -n "/^$n() {/,/^}/p" "$f")"; done; }

echo "run-retroarch: what a game cut short after RetroArch saved its settings left in retroarch.cfg is put back"
# run-retroarch whole, its paths on a made-up card, the helpers it runs as stand-ins; retroarch a stand-in that notes
# the save folder and state slot it runs with, saves its settings on exit as config_save_on_exit does (the appended
# lines into retroarch.cfg; RA_SET: a line changed in the game), and with RA_CUT kills the launcher before it can put
# anything back (the shutdown's wait up, the power gone)
RR=$T/rr; mkdir -p "$RR/data/banana" "$RR/data/roms/gba" "$RR/data/roms/snes" "$RR/run/banana" "$RR/lx" "$RR/lr" "$RR/etc" "$RR/bin"
cp "$R/system/rootfs/etc/banana/settings.conf" "$R/system/rootfs/etc/banana/retroarch.cfg" "$RR/etc/"
: > "$RR/lr/gpsp_libretro.so"; : > "$RR/lr/snes9x_libretro.so"; : > "$RR/data/roms/gba/Zelda.gba"; : > "$RR/data/roms/snes/Mario.sfc"
echo 'ra_frontend = retroarch' > "$RR/data/banana/settings.conf"
for s in ra-secrets saves-flat gba-seed ra-coreopts board; do printf '#!/bin/sh\nexit 0\n' > "$RR/lx/$s"; done
printf '#!/bin/sh\necho "${2:-off}"\n' > "$RR/lx/shader-look"
printf 'one_panel_dark() { :; }\none_panel_restore() { :; }\n' > "$RR/lx/one-panel"
cat > "$RR/bin/retroarch" <<'EOF'
#!/bin/sh
while [ $# -gt 0 ]; do case $1 in --config) C=$2; shift ;; --appendconfig) A=$2; shift ;; esac; shift; done
all() { cat "$C"; echo "$A" | tr '|' '\n' | while read -r f; do [ -f "$f" ] && cat "$f"; done; }
v() { all | sed -n "s/^$1 = \"\(.*\)\"/\1/p" | tail -n 1; }
echo "$(v savefile_directory) $(v state_slot)" > "$RA_SEEN"
{ all; printf '%s' "$RA_SET"; } | awk -F' = ' 'NF > 1 { if (!($1 in v)) k[n++] = $1; v[$1] = $0 } END { for (i = 0; i < n; i++) print v[k[i]] }' > "$C.ra" && mv "$C.ra" "$C"
# the cut: rr kills the launcher on this marker, as a shutdown's KILL does, while the sleep keeps this process alive
# (never a pid guessed here: $PPID is the caller's shell when a shell in between execs)
[ -n "$RA_CUT" ] && { : > "$RA_CUT_MARK"; sleep 1; }
exit 0
EOF
# Isolate the menu and emulator choices, including the fork's default resolver.
printf 'emu_override() { :; }\n' > "$RR/emulator-defaults"
# Nothing in this fixture needs a host-wide disk sync; the real install still flushes.
printf '#!/bin/sh\nexit 0\n' > "$RR/bin/sync"
chmod +x "$RR/lx/"* "$RR/bin/retroarch" "$RR/bin/sync"
sed -e "s|/data/|$RR/data/|g" -e "s|/run/banana|$RR/run/banana|g" -e "s|/usr/libexec/banana|$RR/lx|g" \
    -e "s|/usr/lib/libretro|$RR/lr|g" -e "s|/etc/banana|$RR/etc|g" "$L/run-retroarch" > "$RR/run-retroarch"
# rr <system> <core> <rom>: one game as banana-ui starts it (no game panel); prints the save folder and slot it ran with.
# With RA_CUT the stand-in retroarch leaves a marker and the launcher, the pid this shell started, is killed before it
# can put anything back
rr() { rm -f "$RR/seen" "$RR/cut"
    BANANA_SYSTEM=$1 BANANA_ROM=$RR/data/roms/$1/$3 RA_SEEN=$RR/seen RA_CUT_MARK=$RR/cut PATH="$RR/bin:$PATH" \
        sh "$RR/run-retroarch" "$2" "$RR/data/roms/$1/$3" >/dev/null 2>&1 &
    rlp=$!
    if [ -n "$RA_CUT" ]; then
        ( for poll in $(seq 1 200); do [ ! -e "$RR/cut" ] || break; sleep 0.05; done; kill -KILL $rlp 2>/dev/null ) & rkw=$!
    fi
    wait $rlp
    if [ -n "$rkw" ]; then kill $rkw 2>/dev/null; wait $rkw 2>/dev/null; rkw=; fi
    sed "s|$RR||g" "$RR/seen" 2>/dev/null; }
rcfg() { sed -n "s/^$1 = \"\(.*\)\"/\1/p" "$RR/data/retroarch/retroarch.cfg" | tail -n 1 | sed "s|$RR||g"; }
rr snes snes9x Mario.sfc >/dev/null
check "$(rr gba gpsp Zelda.gba | cut -d' ' -f1) $(rcfg savefile_directory)" "/data/saves/gba /data/saves" "a GBA game: saves/gba while it runs, saves/ back after"
RA_CUT=1 rr gba gpsp Zelda.gba >/dev/null
check "$(rcfg savefile_directory)" "/data/saves/gba" "(a GBA game cut short leaves saves/gba in retroarch.cfg)"
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f1) $(rcfg savefile_directory)" "/data/saves /data/saves" "the next game, another system's: its saves in saves/ again"
rr gba gpsp Zelda.gba >/dev/null
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f1)" "/data/saves" "... and after the next GBA game too (it put back saves/, not saves/gba)"
check "$(ls -A "$RR/data/retroarch" | grep -c 'savefile')" "0" "nothing kept after a whole run"
sed -i '/^savefile_directory = /d' "$RR/data/retroarch/retroarch.cfg"; echo "savefile_directory = \"$RR/data/mine\"" >> "$RR/data/retroarch/retroarch.cfg"
RA_CUT=1 rr gba gpsp Zelda.gba >/dev/null
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f1)" "/data/mine" "a save folder of the user's own is the one put back"
sed -i '/^savefile_directory = /d' "$RR/data/retroarch/retroarch.cfg"; echo "savefile_directory = \"$RR/data/saves/gba\"" >> "$RR/data/retroarch/retroarch.cfg"
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f1)" "/data/saves" "a card cut short before this (saves/gba, nothing kept): saves/ back"
# Power off after sleeping: bananad turns RetroArch's slot down to -1 (its automatic one) to save the resume state
sed -i '/^state_slot = /d' "$RR/data/retroarch/retroarch.cfg"; echo 'state_slot = "3"' >> "$RR/data/retroarch/retroarch.cfg"
rr snes snes9x Mario.sfc >/dev/null
RA_SET='state_slot = "-1"' rr snes snes9x Mario.sfc >/dev/null
check "$(rcfg state_slot)" "3" "the automatic slot of bananad's save: the slot 3 from before back after a whole run"
RA_SET='state_slot = "-1"' RA_CUT=1 rr snes snes9x Mario.sfc >/dev/null
check "$(rcfg state_slot)" "-1" "(a run cut short after that save leaves -1 in retroarch.cfg)"
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f2) $(rcfg state_slot)" "3 3" "the next game runs with slot 3 again, and keeps it"
RA_SET='state_slot = "5"' rr snes snes9x Mario.sfc >/dev/null
rr snes snes9x Mario.sfc >/dev/null
RA_SET='state_slot = "-1"' RA_CUT=1 rr snes snes9x Mario.sfc >/dev/null
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f2)" "5" "a slot picked in RetroArch since is the one put back"
rm -f "$RR/data/retroarch/.banana-state-slot"; sed -i 's/^state_slot = .*/state_slot = "-1"/' "$RR/data/retroarch/retroarch.cfg"
check "$(rr snes snes9x Mario.sfc | cut -d' ' -f2)" "0" "a card left at -1 before this (no slot kept): 0, RetroArch's first"
printf 'Anbernic RG DS Plus\0' > "$T/model-plus"; printf 'Anbernic RG DS\0' > "$T/model-rgds"
echo "board: the model this image booted, for a universal card too"
printf 'universal\n' > "$T/board-universal"; printf 'rgds\n' > "$T/board-rgds"
printf 'console=ttyS2 banana.board=rgds-plus root=/dev/mmcblk0p5\n' > "$T/cmdline-plus"
B=$L/board
check "$(BANANA_BOARD=rgds-plus sh "$B" "$T/none" "$T/none" "$T/none")" "rgds-plus" "BANANA_BOARD wins (the tests' override)"
check "$(BANANA_BOARD= sh "$B" "$T/none" "$T/none" "$T/none")" "" "...including an explicit empty one"
check "$(sh "$B" "$T/board-rgds" "$T/model-plus" "$T/none")" "rgds" "a one-board image says rgds, even with another model file"
check "$(sh "$B" "$T/board-universal" "$T/model-plus" "$T/none")" "rgds-plus" "a universal image: the Plus's device-tree model"
check "$(sh "$B" "$T/board-universal" "$T/model-rgds" "$T/none")" "rgds" "...and the original's"
check "$(sh "$B" "$T/board-universal" "$T/none" "$T/cmdline-plus")" "rgds-plus" "no model: banana.board= on the command line"
check "$(sh "$B" "$T/board-universal" "$T/none" "$T/none")" "" "neither: nothing, so callers keep the safe two-stick default"
echo "mod_BananaOS.txt: the RG DS's right stick, not the Plus's phantom one (#337, #344)"
# PortMaster's get_controls as its control.txt has it (2026.10.03): the GUID's lines of the database into the file
# SDL and gptokeyb read (SDL_GAMECONTROLLERCONFIG_FILE), and that file's text in sdl_controllerconfig
PM=$T/pm; mkdir -p "$PM"
PAD='190000004b4800000111000000010000,retrogame_joypad,a:b1,b:b0,back:b8,dpdown:b14,dpleft:b15,dpright:b16,dpup:b13,leftshoulder:b4,leftstick:b11,lefttrigger:b6,leftx:a0,lefty:a1,rightshoulder:b5,rightstick:b12,righttrigger:b7,rightx:a2,righty:a3,start:b9,x:b2,y:b3,platform:Linux,'
ONE='190000004b4800000111000000010000,retrogame_joypad,a:b1,b:b0,back:b8,dpdown:b14,dpleft:b15,dpright:b16,dpup:b13,leftshoulder:b4,leftstick:b11,lefttrigger:b6,leftx:a0,lefty:a1,rightshoulder:b5,rightstick:b12,righttrigger:b7,start:b9,x:b2,y:b3,platform:Linux,'
OTHER='03000000091200000031000011010000,OpenSimHardware OSH PB Controller,a:b0,b:b1,leftx:a0,lefty:a1,rightx:a2,righty:a3,platform:Linux,'
printf '%s\n%s\n' "$OTHER" "$PAD" > "$PM/gamecontrollerdb.txt"
cat > "$PM/control.txt" <<EOF
SDLDBUSERFILE=$PM/gamecontrollerdb.txt
get_controls() {
  DEVICE="\${1}"; param_device="\${2}"
  export SDL_GAMECONTROLLERCONFIG_FILE="$PM/out.txt"
  if [[ ! -z \${DEVICE} ]]; then grep "\${SDLDBUSERFILE}" -e "\${DEVICE}" > $PM/out.txt; else cp "$PM/gamecontrollerdb.txt" $PM/out.txt; fi
  sdl_controllerconfig="\$(< "\${SDL_GAMECONTROLLERCONFIG_FILE}")"
}
EOF
MOD=$R/system/rootfs/usr/share/banana/portmaster/mod_BananaOS.txt
# a port's script: control.txt, the mod, get_controls with this board; prints the name given, the file's lines, sdl_controllerconfig
pm() { BANANA_BOARD=$1 bash -c '. "$1/control.txt"; . "$2"; get_controls; printf "%s|%s|%s" "$param_device" "$(grep -c . "$SDL_GAMECONTROLLERCONFIG_FILE")" "$sdl_controllerconfig"' pm "$PM" "$MOD"; }
check "$(pm rgds)" "rgds|1|$PAD" "the original RG DS keeps rightx/righty (ABS_RX/RY: its real right stick), in the variable ports export"
check "$(cat "$PM/out.txt")" "$PAD" "...and in the file SDL, PortMaster's menu and gptokeyb read"
check "$(pm rgds-plus)" "rgds|1|$ONE" "the RG DS Plus loses rightx/righty (its empty multiplexer inputs)"
check "$(cat "$PM/out.txt")" "$ONE" "...and the file has no right stick either"
pm rgds-plus >/dev/null
check "$(cat "$PM/out.txt")" "$ONE" "a second get_controls on the Plus changes nothing"
check "$(pm unknown)" "rgds|1|$PAD" "an unknown board keeps the right stick: the safe failure for a real one"
check "$(pm '')" "rgds|1|$PAD" "no board file at all also keeps it"
# a database without the pad's line: the board's full line put in, not nothing
printf '%s\n' "$OTHER" > "$PM/gamecontrollerdb.txt"
check "$(pm rgds)" "rgds|1|$PAD" "no line for the pad on the RG DS: its two-stick line put in"
check "$(pm rgds-plus)" "rgds|1|$ONE" "no line for the pad on the Plus: its one-stick line put in"
printf '%s\n' "$OTHER" > "$PM/gamecontrollerdb.txt"
check "$(pm unknown)" "rgds|1|$PAD" "no line for the pad on an unknown board: the two-stick line"
check "$(cat "$PM/gamecontrollerdb.txt")" "$OTHER" "the database itself is left alone"

echo "run-retroarch: the RG DS's right stick, the Plus and N64 without it"
fn "$L/run-retroarch" joypad_dir
check "$(joypad_dir rgds nes)" "/usr/share/libretro/autoconfig" "the RG DS's pad profile has its right stick"
check "$(joypad_dir rgds-plus nes)" "/usr/share/libretro/autoconfig-one-stick" "the Plus's profile leaves the empty axes unbound"
check "$(joypad_dir rgds n64)" "/usr/share/libretro/autoconfig-one-stick" "N64 keeps its C buttons on R2 + A/B/X/Y"
check "$(joypad_dir unknown nes)" "/usr/share/libretro/autoconfig" "an unknown board keeps the right stick"
JP=$R/buildroot/package/retroarch/retrogame_joypad.cfg
check "$(grep '^input_r_[xy]_.*_axis' "$JP" | tr '\n' ' ')" 'input_r_x_minus_axis = "-2" input_r_x_plus_axis = "+2" input_r_y_minus_axis = "-3" input_r_y_plus_axis = "+3" ' "the RG DS's bind has ABS_RX/RY on the right-stick axes"
check "$(sed -e '/^input_r_x_/d' -e '/^input_r_y_/d' "$JP" | grep -c '^input_r_[xy]_.*_axis')" "0" "the generated Plus/N64 profile has no right axes"
check "$(sed -e '/^input_r_x_/d' -e '/^input_r_y_/d' "$JP" | grep -c '^input_l_[xy]_')" "4" "...and keeps the left stick"

echo "run-3ds: a kit's game starts even when BananaOS's program or the launcher's form doesn't fit (0.6.0)"
# run-3ds with its program folders on a made-up card; the programs are stand-ins that say who ran and how it ended
P3=$T/3ds; K3="$P3/roms/Pocket Native"; ID3=0004000000055D00
mkdir -p "$P3/builtin" "$K3/pocket-native/games/$ID3" "$P3/data/cache"
: > "$K3/pocket-native/games/$ID3/title.so"
printf '#!/bin/sh\necho builtin >> "%s/ran"\n[ -n "$BUILTIN_OLD" ] && { echo "could not load title.so, it was built for version 8 of the interface, this is 7, interpreting everything"; exec sleep 30; }\n[ -n "$BUILTIN_PLAY" ] && exec sleep 30\nexit ${BUILTIN_EXIT:-0}\n' "$P3" > "$P3/builtin/pocket-native"
printf '#!/bin/sh\necho kit >> "%s/ran"; exit 0\n' "$P3" > "$K3/pocket-native/pocket-native"
chmod +x "$P3/builtin/pocket-native" "$K3/pocket-native/pocket-native"
sed -e "s|/data/store/apps/pocketnative|$P3/store|g" -e "s|/usr/share/pocket-native|$P3/builtin|g" -e "s|/data/cache/|$P3/data/cache/|g" \
    -e "s|/data/home|$P3|g" "$L/run-3ds" > "$P3/run-3ds"
check "$(grep -c "$P3" "$P3/run-3ds")" "9" "(the test's copy of run-3ds has the made-up card's paths)"
r3() { rm -f "$P3/ran"; sh "$P3/run-3ds" "$1" >/dev/null 2>&1; echo "$?:$(tr '\n' ' ' < "$P3/ran" 2>/dev/null)"; }
printf '#!/bin/sh\nexec "$(dirname "$0")/pocket-native/run.sh" %s\n' "$ID3" > "$K3/Game.sh"
check "$(r3 "$K3/Game.sh")" "0:builtin " "the kit's launcher: BananaOS's program, as before"
# upstream Store binary (no titles/ or power.sh in store dir): falls back to kit's titles/ and built-in power.sh
mkdir -p "$P3/store" "$K3/pocket-native/titles"
printf '#!/bin/sh\necho "store|$POCKET_NATIVE_TITLES|$POCKET_NATIVE_POWER" >> "%s/ran"; exit 0\n' "$P3" > "$P3/store/pocket-native"
printf '#!/bin/sh\necho "power:$1" >> "%s/ran"\n' "$P3" > "$P3/builtin/power.sh"
chmod +x "$P3/store/pocket-native" "$P3/builtin/power.sh"
check "$(r3 "$K3/Game.sh")" "0:store|$K3/pocket-native/titles|$P3/builtin/power.sh power:normal " "upstream Store binary falls back to kit titles/ and built-in power.sh"
rm -rf "$P3/store" "$P3/builtin/power.sh" "$K3/pocket-native/titles"
mv "$P3/builtin" "$P3/builtin.away"
check "$(r3 "$K3/Game.sh")" "0:kit " "no program in BananaOS (the RG DS before 0.6.0): the kit's own, from a folder with a space in its name"
mv "$P3/builtin.away" "$P3/builtin"
check "$(BUILTIN_EXIT=1 r3 "$K3/Game.sh")" "0:builtin kit " "BananaOS's program stops at the start: the kit's own program runs the game"
T3=$(date +%s)
check "$(BUILTIN_OLD=1 r3 "$K3/Game.sh")" "0:builtin kit " "BananaOS's program older than the kit's game goes on interpreting (#386): stopped, the kit's own runs it"
check "$(( $(date +%s) - T3 < 10 ))" "1" "... within the first seconds, not when the game ends"
check "$(grep -c 'of the interface' "$K3/pocket-native/games/$ID3/data/log-builtin.txt")" "1" "... BananaOS's program's log kept (log-builtin.txt)"
# a quit from outside within the first seconds (TERM to the launcher, as a shutdown or bananad sends it)
r3q() { rm -f "$P3/ran"; BUILTIN_PLAY=1 sh "$P3/run-3ds" "$K3/Game.sh" >/dev/null 2>&1 & q=$!; sleep 1; kill -TERM $q; wait $q
    echo "$?:$(tr '\n' ' ' < "$P3/ran" 2>/dev/null)"; }
check "$(r3q)" "143:builtin " "a shutdown's TERM in the first 10 s ends the game: not started again with the kit's program"
printf '#!/bin/sh\necho launcher >> "%s/ran"\n' "$P3" > "$K3/Other.sh"
check "$(r3 "$K3/Other.sh")" "0:launcher " "a launcher run-3ds doesn't read: run as the kit wrote it, as the ports folder does"
printf '#!/bin/sh\necho launcher >> "%s/ran"\nexec "$(dirname "$0")/pocket-native/run.sh" 0004000000099900\n' "$P3" > "$K3/Gone.sh"
check "$(r3 "$K3/Gone.sh" | cut -d: -f2)" "launcher " "a game not in the kit's games folder: its launcher as it is too"



echo "run-pico8: the licensed executable keeps its pad mapping and restarts only on Splore Back"
P8=$T/p8; mkdir -p "$P8/roms" "$P8/run" "$P8/bin"
sed -e "s|/data/roms/pico-8|$P8/roms|g" -e "s|/run/banana|$P8/run|g" \
    -e "s|/usr/libexec/banana|$P8/bin|g" "$L/run-pico8" > "$P8/run-pico8"
cat > "$P8/emulator-defaults" <<'EOF'
emu_override() { printf '%s' "$TEST_PICO_OVERRIDE"; }
face_layout() { printf 'fork-pad'; }
face_sdl_mapping() { export TEST_LAYOUT=$1; }
EOF
cat > "$P8/roms/pico8_64" <<'EOF'
#!/bin/sh
printf 'layout=%s path=%s last=%s\n' "$TEST_LAYOUT" "${PATH%%:*}" "$*" >> "$TEST_P8/log"
if [ "$1" = -home ] && [ "$7" = -splore ] && [ ! -f "$TEST_P8/restarted" ]; then
    : > "$TEST_P8/restarted"; touch "$TEST_P8/run/pico8-back"
fi
exit 0
EOF
cat > "$P8/bin/run-retroarch" <<'EOF'
#!/bin/sh
printf 'fallback %s\n' "$*"
EOF
chmod +x "$P8/bin/run-retroarch"
TEST_P8=$P8 sh "$P8/run-pico8" "Splore.p8"
check "$(grep -c 'layout=fork-pad .* -splore$' "$P8/log")" "2" "Splore restarts once on its Back marker; the fork's pad mapping is retained"
check "$(grep -Fc "path=$P8/bin/pico8-bin" "$P8/log")" "2" "both Splore launches prepend only the local wget shim"
check "$(ls -A "$P8/run")" "" "both Splore markers are removed on exit"
check "$(TEST_P8=$P8 TEST_PICO_OVERRIDE=fake08 sh "$P8/run-pico8" "Plain Cart.p8")" "fallback fake08 Plain Cart.p8" "the fork's Fake-08 game override stays intact"
TEST_P8=$P8 sh "$P8/run-pico8" "Plain Cart.p8"
check "$(grep -c ' -run Plain Cart.p8$' "$P8/log")" "1" "ordinary carts launch only once and don't use Splore markers"

echo "PICO-8's wget shim: HTTPS through curl, no partial downloads"
mkdir -p "$P8/mock"
cat > "$P8/mock/curl" <<'EOF'
#!/bin/sh
out=
while [ $# -gt 0 ]; do case $1 in -o) out=$2; shift ;; esac; shift; done
if [ -n "$out" ]; then printf 'cart' > "$out"; else printf 'cart'; fi
exit "${TEST_CURL_STATUS:-0}"
EOF
chmod +x "$P8/mock/curl"
check "$(PATH="$P8/mock:$PATH" sh "$L/pico8-bin/wget" -q -T 3 -O - https://www.lexaloffle.com/)" "cart" "streamed downloads emit curl's stdout"
PATH="$P8/mock:$PATH" sh "$L/pico8-bin/wget" -O "$P8/cart.p8" https://www.lexaloffle.com/
check "$(cat "$P8/cart.p8")" "cart" "a completed download is renamed to its final path"
TEST_CURL_STATUS=1 PATH="$P8/mock:$PATH" sh "$L/pico8-bin/wget" -O "$P8/cart.p8" https://www.lexaloffle.com/
check "$?" "4" "a failed download reports wget's failure"
check "$(cat "$P8/cart.p8") $(test -e "$P8/cart.p8.part" && echo partial || echo clean)" "cart clean" "a failed download leaves an existing cart intact and removes partial data"

printf '\n%d passed, %d failed\n' "$passed" "$failed"
[ "$failed" -eq 0 ]
