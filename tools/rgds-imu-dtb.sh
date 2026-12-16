#!/bin/sh
# Reuse the published Image unchanged. Add just the ICM-42607-P node to a
# published RG DS / RG DS Plus DTB. Never edit the input or an existing output.
set -eu
[ "$#" = 2 ] || { echo "usage: $0 <published.dtb> <new.dtb>" >&2; exit 2; }
src=$1 out=$2
[ -f "$src" ] && [ ! -e "$out" ] && [ ! -L "$out" ] || exit 2
for p in dtc fdtget fdtput; do command -v "$p" >/dev/null; done
model=$(fdtget -t s "$src" / model)
case "$model" in
    "Anbernic RG DS"|"Anbernic RG DS Plus") ;;
    *) echo "Not an RG DS/Plus DTB: $model" >&2; exit 1 ;;
esac
bus=/i2c@fe5b0000
node=$bus/imu@68
[ "$(fdtget -t s "$src" "$bus" status)" = okay ] || exit 1
[ "$(fdtget -t x "$src" "$bus" '#address-cells')" = 1 ] || exit 1
[ "$(fdtget -t x "$src" "$bus" '#size-cells')" = 0 ] || exit 1
if fdtget -l "$src" "$bus" | grep -q '@68$'; then
    echo 'An I2C device at 0x68 is already present; not rewriting it.' >&2
    exit 1
fi
w=$(mktemp -d "$(dirname "$out")/.imu-dtb.XXXXXX")
trap 'rm -rf -- "$w"' EXIT HUP INT TERM
cp "$src" "$w/new.dtb"
fdtput -c "$w/new.dtb" "$node"
fdtput -t s "$w/new.dtb" "$node" compatible invensense,icm42607p
fdtput -t x "$w/new.dtb" "$node" reg 68
fdtput -t s "$w/new.dtb" "$node" mount-matrix -- -1 0 0 0 1 0 0 0 -1
[ "$(fdtget -t s "$w/new.dtb" "$node" compatible)" = invensense,icm42607p ] || exit 1
[ "$(fdtget -t x "$w/new.dtb" "$node" reg)" = 68 ] || exit 1
[ "$(fdtget -t s "$w/new.dtb" "$node" mount-matrix)" = '-1 0 0 0 1 0 0 0 -1' ] || exit 1
# The resulting tree must be semantically identical to the shipped tree if
# the new node is removed (including reservations, all other devices and properties).
cp "$w/new.dtb" "$w/undo.dtb"
fdtput -r "$w/undo.dtb" "$node"
dtc -q -s -I dtb -O dts -o "$w/before.dts" "$src"
dtc -q -s -I dtb -O dts -o "$w/after.dts" "$w/undo.dtb"
cmp -s "$w/before.dts" "$w/after.dts"
chmod 0644 "$w/new.dtb"
# Atomic no-clobber publication in the staging directory (same filesystem).
ln "$w/new.dtb" "$out"
