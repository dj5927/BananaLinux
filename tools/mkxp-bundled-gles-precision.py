#!/usr/bin/env python3
"""Apply the GLES atlas-coordinate fix to an isolated copy of the RG DS bundle.

The four bundled ARM64 engine variants have the stock, embedded common.h.
Use an exact-byte, same-length replacement on RG DS / RG DS Plus builds;
both use the Mali-G52, which supports highp in the fragment shader. Desktop
GLSL is unchanged. For new engine builds use patch 0008 instead.
"""
import argparse
import hashlib
import os
import stat
import tempfile
from pathlib import Path

CONTEXT = (
    b'#ifdef GLSLES\n\n#ifdef FRAGMENT_SHADER\n'
    b'/* Only the fragment shader has no default float precision */\n'
    b'precision mediump float;\n#endif\n\n#else\n'
)
HIGH = CONTEXT.replace(b'precision mediump float;', b'precision highp   float;')
assert len(CONTEXT) == len(HIGH)

def patch(data):
    if data[:6] != b'\x7fELF\x02\x01' or int.from_bytes(data[18:20], 'little') != 183:
        raise ValueError('Not the expected AArch64 ELF')
    if data.count(CONTEXT) != 1 or HIGH in data:
        raise ValueError('Unexpected shader layout or already patched engine')
    return data.replace(CONTEXT, HIGH, 1)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('isolated_mkxp_root', type=Path)
    root=parser.parse_args().isolated_mkxp_root.resolve(strict=True)
    targets=[root/'mkxp-z']+[root/'runtimes'/vm/'mkxp-z' for vm in ('ruby18','ruby19','ruby31')]
    patched=[]
    for p in targets:
        if p.resolve(strict=True)!=p or not p.is_file():
            raise ValueError(f'Unexpected target {p}')
        raw=p.read_bytes()
        patched.append((p,raw,patch(raw)))
    for p,raw,new in patched:
        with tempfile.NamedTemporaryFile(dir=p.parent,prefix='mkxp-precision-',delete=False) as f:
            f.write(new)
            os.fchmod(f.fileno(),stat.S_IMODE(p.stat().st_mode))
        os.replace(f.name,p)  # never modify an aliased/hard-linked stock executable
        print(p.relative_to(root),hashlib.sha256(raw).hexdigest(),hashlib.sha256(new).hexdigest())

if __name__ == '__main__':
    main()
