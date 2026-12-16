#!/usr/bin/env python3
"""Turn the reviewed 0.8.0.4 updater into a version-pinned RG DS eMMC recovery artifact."""
import re, sys
from pathlib import Path
d=Path(sys.argv[1])
name='banana-rgds-0.8.0.4.update.tar'
digest, filename=(d/'SHA256SUMS-512-rgds.txt').read_text().strip().split()
assert re.fullmatch(r'[a-f0-9]{64}',digest) and filename==name
script=Path('system/rootfs/usr/libexec/banana/update').read_text()
assert 'banana-emmc-"$TO"' in script
header=r"""#!/bin/sh
# RG DS internal eMMC 0.8.0.1–0.8.0.3, one-time upgrade to 0.8.0.4.
# This does not alter the GPT or format anything. The checked updater writes only the inactive slot.
set -eu
die() { printf '%s\n' "$*" >&2; exit 1; }
case "${1:---check}" in --check|--install) ;; *) die "Usage: sh $0 [--check|--install]";; esac
[ "$(id -u)" = 0 ] || die 'Run as root.'
[ "$(cat /etc/banana/board 2>/dev/null)" = rgds ] || die 'Only the RG DS with internal eMMC is supported by this helper.'
version=$(cat /etc/banana/version 2>/dev/null)
case "$version" in 0.8.0.1|0.8.0.2|0.8.0.3) ;; *) die "No recovery needed for version $version.";; esac
disk=$(cat /run/banana/disk 2>/dev/null)
case "$disk" in /dev/mmcblk[0-9]|/dev/mmcblk[0-9][0-9]) ;; *) die 'Boot device is not a recognized MMC disk.';; esac
slot=$(cat /run/banana/slot 2>/dev/null)
case "$slot" in a) active=p2;; b) active=p3;; *) die 'Cannot establish the active system slot.';; esac
[ "$(cat "/sys/class/block/${disk##*/}/device/type" 2>/dev/null)" = MMC ] || die 'Not booted from internal eMMC.'
rootdev=$(awk '$5=="/"{v=$3}END{print v}' /proc/self/mountinfo)
r=$(readlink "/sys/dev/block/$rootdev" 2>/dev/null) || die 'Cannot verify the active partition.'
[ "${r##*/}" = "${disk##*/}$active" ] || die 'The booted partition does not match the updater slot.'
for n in 2:a 3:b; do
  i=${n%:*}; s=${n#*:}
  grep -Fqx "PARTNAME=banana-emmc-$s" "/sys/class/block/${disk##*/}p$i/uevent" || die 'Unexpected internal eMMC layout.'
done
printf 'RG DS eMMC %s, active slot %s, matching layout.\n' "$version" "$slot"
[ "${1:---check}" = --install ] || exit 0
dest=/data/banana/updates
[ -d /data/banana ] || die 'The data partition is not mounted.'
mkdir -p "$dest"
pkg="$dest/@NAME@"
hash='@HASH@'
sum() { sha256sum "$1" | cut -d ' ' -f 1; }
if [ ! -f "$pkg" ] || [ "$(sum "$pkg")" != "$hash" ]; then
  tmp="$dest/.0.8.0.4-recovery-$$.tar"
  trap 'rm -f -- "$tmp"' EXIT HUP INT TERM
  curl -fL --retry 2 --connect-timeout 15 -o "$tmp" 'https://github.com/dj5927/BananaLinux/releases/download/v0.8.0.4/@NAME@' || die 'Download failed.'
  [ "$(sum "$tmp")" = "$hash" ] || die 'The download checksum did not match.'
  mv -f "$tmp" "$pkg"
  trap - EXIT HUP INT TERM
fi
[ "$(sum "$pkg")" = "$hash" ] || die 'Package checksum did not match.'
unset BANANA_RUN BANANA_DATA BANANA_BOARD BANANA_VERSION BANANA_UPDATE_FEED BANANA_UPDATE_BETA_FEED BANANA_UPDATE_CURL
helper=$(mktemp /run/banana/emmc-recovery-update.XXXXXX)
trap 'rm -f -- "$helper"' EXIT HUP INT TERM
cat > "$helper" <<'__BANANA_0804_UPDATE__'
"""
footer="""__BANANA_0804_UPDATE__
sh "$helper" apply "$pkg"
printf '%s\n' 'Update written and verified. Reboot manually when ready.'
"""
out=d/'banana-rgds-emmc-recovery-0.8.0.4.sh'
out.write_text(header.replace('@NAME@',name).replace('@HASH@',digest)+script.rstrip()+'\n'+footer)
