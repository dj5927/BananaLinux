#!/bin/sh
# Only synthetic /proc, /sys, /dev and command stand-ins; no host swap actions.
set -eu
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
L=$(cd "$(dirname "$0")/../rootfs/usr/libexec/banana" && pwd)
FAIL=0
check() {
  if [ "$1" = "$2" ]; then printf 'PASS %s\n' "$3"; else printf 'FAIL %s: got <%s> expected <%s>\n' "$3" "$1" "$2"; FAIL=1; fi
}
echo "zram: compressed memory on and off as the setting says (#561)"
# the script on made-up /proc, /sys and /dev, with stand-ins for the programs that would touch the kernel
ZR=$T/zr; mkdir -p "$ZR/bin" "$ZR/proc/sys/vm" "$ZR/sys/block" "$ZR/run"
cat > "$ZR/bin/modprobe" << EOF
#!/bin/sh
echo "modprobe \$*" >> "$ZR/log"
if [ "\$*" = "-r zram" ]; then rm -rf "$ZR/sys/block/zram0" "$ZR/sys/module/zsmalloc"; exit 0; fi
[ -e "$ZR/nozram" ] || mkdir -p "$ZR/sys/block/zram0" "$ZR/sys/module/zsmalloc"
EOF
cat > "$ZR/bin/mkswap" << EOF
#!/bin/sh
echo "mkswap \${1##*/} \$(cat "$ZR/sys/block/zram0/comp_algorithm" "$ZR/sys/block/zram0/disksize" | tr '\n' ' ')" >> "$ZR/log"
EOF
cat > "$ZR/bin/swapon" << EOF
#!/bin/sh
echo "swapon \${1##*/}" >> "$ZR/log"; [ -e "$ZR/noswapon" ] && exit 1; printf '%s partition 500000 0 -2\n' "\$1" >> "$ZR/proc/swaps"
EOF
cat > "$ZR/bin/swapoff" << EOF
#!/bin/sh
echo "swapoff \${1##*/}" >> "$ZR/log"; echo Filename > "$ZR/proc/swaps"
EOF
chmod +x "$ZR"/bin/*
echo Filename > "$ZR/proc/swaps"
zmem() { printf 'MemTotal:        1000000 kB\nMemAvailable:    %s kB\nSwapTotal:       500000 kB\nSwapFree:        %s kB\n' "$1" "$2" > "$ZR/proc/meminfo"; }
# zr <command> [<setting>]: the status and what was run
BOARD=rgds
zr() { : > "$ZR/log"; [ -n "$2" ] && echo "zram = $2" > "$ZR/conf"
    rc=0
    PATH="$ZR/bin:$PATH" BANANA_BOARD="$BOARD" BANANA_PROC="$ZR/proc" BANANA_SYS="$ZR/sys" BANANA_DEV=/made-up BANANA_SETTINGS="$ZR/conf" BANANA_RUN="$ZR/run" \
        sh "$L/zram" $1 2>/dev/null || rc=$?; echo "$rc:$(tr '\n' '|' < "$ZR/log")"; }
zmem 400000 500000
check "$(zr apply off)" "0:" "off, and never on: nothing loaded"
ZUP="0:modprobe zram num_devices=1|mkswap zram0 lz4 500000K |swapon zram0|"
check "$(zr apply on)" "$ZUP" "on: the module, lz4, half the memory, swapon"
check "$(cat "$ZR/proc/sys/vm/page-cluster")" "0" "on: no read-ahead"
check "$(zr apply on)" "0:" "on twice: nothing more"
zmem 150000 400000
check "$(zr apply off)" "2:" "off with more in it than fits back in memory: it stays on"
check "$(grep -c zram0 "$ZR/proc/swaps")" "1" "... and in use"
zmem 400000 400000
check "$(zr apply off)" "0:swapoff zram0|modprobe -r zram|" "off: swapoff, unload with dependencies"
check "$(test ! -d "$ZR/sys/module/zsmalloc" && echo gone)" gone "off: the unused zsmalloc dependency goes too"
check "$(cat "$ZR/proc/sys/vm/page-cluster")" "3" "off: the kernel's own read-ahead again"
touch "$ZR/noswapon"
check "$(zr apply on)" "1:modprobe zram num_devices=1|mkswap zram0 lz4 500000K |swapon zram0|modprobe -r zram|" "swapon refused: the module doesn't stay"
rm -f "$ZR/noswapon"; touch "$ZR/nozram"
check "$(zr apply on)" "1:modprobe zram num_devices=1|" "a kernel without zram: an error, nothing else tried"

# Missing values use the board default. Explicit choices (including an existing .42 off) win.
rm -f "$ZR/nozram" "$ZR/conf"
echo Filename > "$ZR/proc/swaps"
BOARD=rgds
check "$(zr apply '')" "0:" "RG DS, no config: off"
BOARD=rgds-plus
check "$(zr apply '')" "$ZUP" "Plus, no config: on"
check "$(zr apply off)" "0:swapoff zram0|modprobe -r zram|" "Plus explicit off"
printf 'theme = dark\n' > "$ZR/conf"
check "$(zr apply '')" "$ZUP" "Plus existing config without zram: on"
printf 'zram = on\nzram = "off"\r\n' > "$ZR/conf"
check "$(zr apply '')" "0:swapoff zram0|modprobe -r zram|" "Plus last quoted off wins"
check "$(zr apply bogus)" "$ZUP" "Plus invalid setting falls back on"
check "$(zr apply off)" "0:swapoff zram0|modprobe -r zram|" "Plus can switch off"
BOARD=rgds
check "$(zr apply on)" "$ZUP" "RG DS can opt in"
check "$(zr apply off)" "0:swapoff zram0|modprobe -r zram|" "RG DS can switch off"
exit "$FAIL"
