#!/usr/bin/env python3
"""Put an offline runtime behind an invalid/empty root B header in a new image."""
import hashlib
import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

def module():
    loader = importlib.machinery.SourceFileLoader('rpg', str(Path(__file__).resolve().parent.parent /
        'system/rootfs/usr/libexec/banana/rpg-runtime'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod

def pack(image, payload):
    if not image.is_file() or not payload.is_file():
        raise ValueError('regular image and payload files are required')
    rpg = module()
    table = json.loads(subprocess.check_output(['sfdisk','--json',str(image)]))['partitiontable']
    a = table['partitions']
    if (table['label'] != 'gpt' or [p['name'] for p in a] != ['boot','banana-root-a','banana-root-b']
            or a[1]['size'] != a[2]['size']):
        raise ValueError('expected a fresh A/B image with no data partition')
    offset = a[2]['start']*table['sectorsize']
    span = a[2]['size']*table['sectorsize']
    n = payload.stat().st_size
    if not 4096 <= n <= rpg.MAX or rpg.OFFSET + len(rpg.MAGIC) + n > span:
        raise ValueError('invalid payload size')
    with image.open('r+b') as f, payload.open('rb') as src:
        if src.read(4) != b'hsqs':
            raise ValueError('expected a SquashFS payload')
        src.seek(0)
        zeros = bytes(1024*1024)
        f.seek(offset)
        for i in range(0, span, len(zeros)):
            k = min(len(zeros), span-i)
            if f.read(k) != zeros[:k]:
                raise ValueError('refusing to write to a populated slot B')
        f.seek(offset+rpg.OFFSET)
        f.write(rpg.MAGIC)
        shutil.copyfileobj(src, f)
        f.flush()
        f.seek(offset+rpg.OFFSET+len(rpg.MAGIC))
        h = hashlib.sha256()
        for i in range(0, n, len(zeros)):
            h.update(f.read(min(len(zeros), n-i)))
        src.seek(0)
        if h.digest() != hashlib.file_digest(src,'sha256').digest():
            raise ValueError('seed readback mismatch')

if __name__ == '__main__':
    pack(*map(Path,sys.argv[1:]))
