#!/usr/bin/env python3
"""Populate .incbin inputs from validated SPIR-V pinned to the source files."""
import base64,json,hashlib,sys,zlib
from pathlib import Path
src,bundle=map(Path,sys.argv[1:])
manifest=json.loads(bundle.read_text(encoding='ascii'))
def digest(data):return hashlib.sha256(data).hexdigest()
for name,sha in manifest['inputs'].items():
    if digest((src/name).read_bytes()) != sha:
        raise SystemExit('DSCore shader source changed: '+name)
for name,record in manifest['files'].items():
    data=zlib.decompress(base64.b64decode(record['zlib']))
    if digest(data)!=record['sha256'] or data[:4]!=b'\x03\x02\x23\x07':
        raise SystemExit('Invalid DSCore SPIR-V: '+name)
    (src/name).write_bytes(data)
