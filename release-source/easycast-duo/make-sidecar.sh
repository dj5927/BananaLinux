#!/bin/sh
# Args: official ARM64 archive, built ARM64 ELF, output archive
set -eu
umask 022
[ "$#" = 3 ] || exit 2
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
out=$(realpath -m -- "$3")
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
r=$(python3 "$here/prepare-runtime.py" "$1" "$2" "$temp")
cp "$here/Noto-CJK-license.txt" "$r/licenses/"
cd "$r"
export LC_ALL=C
find . -type f ! -name .ready ! -name SHA256SUMS -printf '%P\0' | sort -z | xargs -0 sha256sum > SHA256SUMS
# Normalized timestamps, ownership and modes; avoid archiving the install marker.
find . -type f ! -name .ready -printf '%P\0' | sort -z |
 tar --null --verbatim-files-from --no-recursion --owner=0 --group=0 --numeric-owner --mtime=@0 --format=gnu -T - -cf "$temp/payload.tar"
gzip -n -9 -c "$temp/payload.tar" > "$temp/payload.tar.gz"
mv -- "$temp/payload.tar.gz" "$out"
