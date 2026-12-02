#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a new offline runtime from a verified prior archive and a newly built Azahar SA."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import tarfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('base', type=Path)
p.add_argument('binary', type=Path)
p.add_argument('output_dir', type=Path)
p.add_argument('version')
args=p.parse_args()
if not re.fullmatch(r'\d+(?:\.\d+){4}',args.version):
    p.error('Expected a firmware version like 0.5.3.6.94')
base_sha='763a32e49f32b034be7dd10d94ef2ef35d4b2149c3633a16453cbd8bfaa44ff7'
with args.base.open('rb') as stream:
    if hashlib.file_digest(stream,'sha256').hexdigest()!=base_sha:
        p.error('Base runtime checksum does not match the v93 r21 payload')
with args.binary.open('rb') as stream:
    h=stream.read(20)
    if not h.startswith(b'\x7fELF\x02\x01') or h[18:20]!=b'\xb7\x00':
        p.error('Expected an AArch64 Linux binary')
name='banana-nintendo-3ds-r19.tar.gz'  # firmware-compatible asset name
args.output_dir.mkdir(parents=True,exist_ok=True)
dst=args.output_dir/name
with tarfile.open(args.base,'r:gz') as original, dst.open('xb') as raw:
    with gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz:
        with tarfile.open(fileobj=gz,mode='w|') as output:
            for member in original:
                if not member.isfile():
                    raise RuntimeError('Unexpected non-file in runtime archive')
                if member.name=='azahar':
                    member.size=args.binary.stat().st_size
                    with args.binary.open('rb') as new:
                        output.addfile(member,new)
                else:
                    with original.extractfile(member) as item:
                        output.addfile(member,item)
with dst.open('rb') as stream:
    digest=hashlib.file_digest(stream,'sha256').hexdigest()
manifest={'size': dst.stat().st_size, 'sha256': digest, 'ota_version': args.version,
          'url': 'https://github.com/dj5927/BananaLinux/releases/download/v'+args.version+'/'+name,
          'asset_version': args.version}
(args.output_dir/'runtime.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(digest, dst)
