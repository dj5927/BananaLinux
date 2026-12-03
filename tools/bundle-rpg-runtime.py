#!/usr/bin/env python3
"""Install the hash-pinned 512 MiB fork RPG runtime build input."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

PAYLOADS = {
    'rgds': 'ede612f0fb9844123f252faddb3c15c321eea243687494fbd21e30c73c5b35ed',
    'rgds-plus': '2825bf4cc7118a629ab24754df3d253d7558b389d21c7eb3b43e07bc146e5dc5',
}
NAME = 'banana-rpg-runtime.squashfs'


def bundle(target, images, board, inputs, version):
    source = inputs / NAME
    if board not in PAYLOADS or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,4}', version):
        raise ValueError('unsupported RPG board or version')
    with source.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    if digest != PAYLOADS[board] or source.stat().st_size != 70955008:
        raise ValueError('RPG runtime does not match the published board payload')
    src_lib = inputs / 'libSDL2-2.0.so.0'
    # PortMaster's dedicated SDL must remain present independently of the runtime.
    if not src_lib.is_file() or src_lib.read_bytes()[:4] != b'\x7fELF':
        raise ValueError('missing PortMaster SDL')
    lib_dir = target / 'usr/lib/banana/ports/lib'
    lib_dir.mkdir(parents=True, exist_ok=True)
    for name, sourcefile in ((NAME, source), ('libSDL2-2.0.so.0', src_lib)):
        out = (images if name == NAME else lib_dir) / name
        temp = out.with_suffix(out.suffix + '.staged')
        shutil.copyfile(sourcefile, temp)
        temp.replace(out)
    alias = lib_dir / 'libSDL2.so'
    if not alias.exists() and not alias.is_symlink():
        alias.symlink_to('libSDL2-2.0.so.0')
    manifest = target / 'usr/share/banana/rpg/runtime.json'
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(dict(version=version, size=source.stat().st_size, sha256=digest)) + '\n')


if __name__ == '__main__':
    dest, images, board, inputs, version = sys.argv[1:]
    bundle(Path(dest), Path(images), board, Path(inputs), version)
