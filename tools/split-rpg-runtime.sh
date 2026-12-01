#!/bin/sh
# Run once on a disposable, populated image root before sealing rootfs.squashfs.
set -eu
root=$1
out=$2
version=$3
rpg="$root/usr/lib/banana/rpg"
test -x "$rpg/mkxp/mkxp-z"
test -x "$rpg/easyrpg/easyrpg-player"
test ! -e "$out"
test ! -e "$root/usr/share/banana/rpg/runtime.json"
mksquashfs "$rpg" "$out" -noappend -comp lz4 -Xhc -processors 4 -no-progress
ports="$root/usr/lib/banana/ports/lib"
test -f "$ports/libSDL2-2.0.so.0"
# PortMaster's SDL used to be a link into the RPG tree. Keep it in the slot.
cp -L "$ports/libSDL2-2.0.so.0" "$ports/.sdl-retained"
rm -- "$ports/libSDL2-2.0.so.0"
mv "$ports/.sdl-retained" "$ports/libSDL2-2.0.so.0"
mkdir -p "$root/usr/share/banana/rpg"
python3 - "$out" "$version" "$root/usr/share/banana/rpg/runtime.json" <<'PY'
import hashlib,json,pathlib,re,sys
src=pathlib.Path(sys.argv[1])
assert re.fullmatch(r'[0-9]+(?:\.[0-9]+){4}',sys.argv[2])
assert src.stat().st_size <= 128*1024**2
with src.open('rb') as f:
    digest=hashlib.file_digest(f,'sha256').hexdigest()
pathlib.Path(sys.argv[3]).write_text(json.dumps(dict(version=sys.argv[2], size=src.stat().st_size,sha256=digest))+'\n')
PY
rm -r -- "$rpg"
