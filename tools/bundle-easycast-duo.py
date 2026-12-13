#!/usr/bin/env python3
"""Stage the pinned runtime beside rootfs, or embed it in a blank root B on a fresh image."""
import hashlib
from importlib.machinery import SourceFileLoader
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

KIN = Path(__file__).resolve().parents[1] / 'system/rootfs/usr/libexec/banana'
sys.path.insert(0, str(KIN))
loader = SourceFileLoader('banana_easycast_stage', str(KIN / 'stage-easycast-duo'))
spec = importlib.util.spec_from_loader(loader.name, loader)
stage = importlib.util.module_from_spec(spec)
loader.exec_module(stage)

# Generated from the exact ARM64 build + original driver files; see release-source/easycast-duo.
SIDE_BYTES = 34066763
SIDE_SHA = 'b0e6ecea4bba583a0e2400ce89060aa76c7dc0d7f9aef6bce4631482521ff498'


def check(path, size, hash):
    with path.open('rb') as f:
        if os.fstat(f.fileno()).st_size != size or hashlib.file_digest(f, 'sha256').hexdigest() != hash:
            raise ValueError('EasyCast Duo build input checksum mismatch: ' + str(path))


def bundle(target, images, version, inputs):
    manifest = target / 'usr/share/banana/easycast-duo/runtime.json'
    dest = images / stage.NAME
    if not inputs:
        manifest.unlink(missing_ok=True)
        dest.unlink(missing_ok=True)
        return
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,4}', version):
        raise ValueError('invalid BananaOS version')
    src = Path(inputs) / stage.NAME
    check(src, SIDE_BYTES, SIDE_SHA)
    temp = dest.with_suffix('.incoming')
    if src.resolve() != dest.resolve():
        shutil.copyfile(src, temp)
        temp.replace(dest)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(dict(release=stage.RELEASE, version=version,
                                        size=SIDE_BYTES, sha256=SIDE_SHA)) + '\n')


def seed(image, payload, manifest):
    meta = stage.manifest(manifest)
    check(payload, meta['size'], meta['sha256'])
    table = json.loads(subprocess.check_output(['sfdisk', '--json', str(image)]))['partitiontable']
    parts = table['partitions']
    if (table['label'] != 'gpt' or [p['name'] for p in parts] != ['boot', 'banana-root-a', 'banana-root-b']
            or parts[1]['size'] != parts[2]['size']):
        raise ValueError('expected a fresh SD image with empty root B')
    origin = parts[2]['start'] * table['sectorsize']
    span = parts[2]['size'] * table['sectorsize']
    copied = len(stage.SEED_MAGIC) + meta['size']
    if stage.SEED_OFFSET + copied > span:
        raise ValueError('EasyCast Duo seed does not fit empty root B')
    with image.open('r+b') as f, payload.open('rb') as src:
        f.seek(origin)
        if f.read(4096) != b'\0' * 4096:
            raise ValueError('refusing to write to a populated root B')
        f.seek(origin + stage.SEED_OFFSET)
        zeros = b'\0' * (1024 * 1024)
        left = copied
        while left:
            n = min(left, len(zeros))
            if f.read(n) != zeros[:n]:
                raise ValueError('EasyCast Duo seed area not empty')
            left -= n
        f.seek(origin + stage.SEED_OFFSET)
        f.write(stage.SEED_MAGIC)
        shutil.copyfileobj(src, f)
        f.flush()
        os.fsync(f.fileno())
        f.seek(origin + stage.SEED_OFFSET)
        if f.read(len(stage.SEED_MAGIC)) != stage.SEED_MAGIC:
            raise ValueError('EasyCast Duo seed marker readback mismatch')
        h = hashlib.sha256()
        left = meta['size']
        while left:
            n = min(left, len(zeros))
            block = f.read(n)
            if len(block) != n:
                raise ValueError('EasyCast Duo seed short readback')
            h.update(block)
            left -= n
        if h.hexdigest() != meta['sha256']:
            raise ValueError('EasyCast Duo seed hash readback mismatch')


if __name__ == '__main__':
    if sys.argv[1] == 'bundle':
        _, _, target, images, version, inputs = sys.argv
        bundle(Path(target), Path(images), version, inputs)
    elif sys.argv[1] == 'seed':
        seed(*map(Path, sys.argv[2:]))
    else:
        raise SystemExit('expected bundle or seed')
