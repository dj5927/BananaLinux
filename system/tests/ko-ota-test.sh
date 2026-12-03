#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT HUP INT TERM
export BANANA_DATA="$tmp/data" BANANA_RUN="$tmp/run" BANANA_BOARD=rgds BANANA_VERSION=0.5.3.6.1 BANANA_UPDATE_FREE_KB=1000000
unset BANANA_UPDATE_FEED BANANA_UPDATE_BETA_FEED
mkdir -p "$BANANA_DATA/updates" "$BANANA_RUN"
update="$tmp/update"
sed "s|/sys/class/block/|$tmp/sys/|g" "$root/system/rootfs/usr/libexec/banana/update" > "$update"
for p in mmcblk0p2 mmcblk0p3; do
    mkdir -p "$tmp/sys/$p"
    echo 524288 > "$tmp/sys/$p/size"
done
sh "$update" check | grep -Fx 'state=none'
for p in mmcblk0p2 mmcblk0p3; do echo 1048576 > "$tmp/sys/$p/size"; done

# Even an old saved beta password cannot reactivate the upstream channel.
echo old > "$BANANA_DATA/updates/.beta"
if sh "$update" beta-on; then exit 1; else test "$?" -eq 4; fi
cat > "$BANANA_DATA/updates/.check-ko512" <<'EOF'
state=newer
board=rgds
channel=github
file=banana-rgds-0.5.3.7.update.tar
url=https://github.com/JorreFog/BananaLinux/releases/download/v0.5.3.7/banana-rgds-0.5.3.7.update.tar
sums=https://github.com/JorreFog/BananaLinux/releases/download/v0.5.3.7/SHA256SUMS-rgds.txt
size=1024
EOF
if sh "$update" download > "$tmp/log" 2>&1; then
    echo "FAIL: accepted upstream OTA"; exit 1
fi
grep -q 'not from the Korean edition' "$tmp/log"
echo "ko-ota-test: upstream assets and beta channel rejected"

# A manual check immediately after another one must request the feed again.
# Daily checks keep their normal throttle and do not fetch a new list now.
export BANANA_UPDATE_FEED="file://$tmp/feed.json"
unset BANANA_UPDATE_REUSE
echo 'update_daily = on' > "$BANANA_DATA/settings.conf"
release() {
    v=$1; f="banana-rgds-$v.update.tar"
    printf '%s\n' "[{\"tag_name\":\"v$v\",\"draft\":false,\"prerelease\":true,\"assets\":[{\"browser_download_url\":\"file://$tmp/$f\",\"size\":12},{\"browser_download_url\":\"file://$tmp/SHA256SUMS-rgds.txt\",\"size\":100}]}]" > "$tmp/feed.json"
}
release 0.5.3.6.69
sh "$update" check | grep -Fx 'latest=0.5.3.6.69'
release 0.5.3.6.70
sh "$update" check --daily
grep -Fx 'latest=0.5.3.6.69' "$BANANA_DATA/updates/.check"
sh "$update" check | grep -Fx 'latest=0.5.3.6.70'

# The production downloader should accept matching checksums from Windows.
f=banana-rgds-0.5.3.6.70.update.tar
printf 'OTA fixture\n' > "$tmp/$f"
hash=$(sha256sum "$tmp/$f"); hash=${hash%% *}
for sep in '  ' ' *'; do
    printf '%s%s%s\r\n' "$hash" "$sep" "$f" > "$tmp/SHA256SUMS-rgds.txt"
    sh "$update" download
    cmp "$tmp/$f" "$BANANA_DATA/updates/$f"
done
printf '%064d  %s\r\n' 0 "$f" > "$tmp/SHA256SUMS-rgds.txt"
if sh "$update" download > "$tmp/bad-hash" 2>&1; then
    echo 'FAIL: accepted a bad checksum'; exit 1
fi
grep -q "SHA-256 doesn't match" "$tmp/bad-hash"
echo 'ko-ota-test: manual fresh check, daily throttle, CRLF and checksum rejection passed'

# New upstream-base numbering must still be newer on the *Korean* 512 MiB feed.
export BANANA_VERSION=0.5.3.6.105
release 0.6.0
sh "$update" check | grep -Fx 'latest=0.6.0'
