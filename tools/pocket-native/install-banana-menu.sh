#!/bin/sh
# Install into a rootfs staging tree only, not active user data.
set -eu
root=$1; exe=$2
[ -d "$root/usr/share/pocket-native/titles" ] && [ -x "$root/usr/share/pocket-native/power.sh" ]
dir="$root/usr/share/pocket-native-banana-menu"
install -d "$dir"
install -m 0755 "$exe" "$dir/pocket-native"
if [ ! -e "$dir/titles" ]; then ln -s ../pocket-native/titles "$dir/titles"; fi
if [ ! -e "$dir/power.sh" ]; then ln -s ../pocket-native/power.sh "$dir/power.sh"; fi
printf '%s\n' '0.6.1' > "$dir/VERSION"
printf '%s\n' 'Pocket Native a130b2acdf47665026d5f7c5ac2aa31100ce47fc with BananaOS menu-only patch.' > "$dir/SOURCE.txt"
