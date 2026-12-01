#!/usr/bin/env python3
"""Fill a firmware root with the pinned emulator archives; abort on any mismatch."""
from hashlib import file_digest
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
source = Path(sys.argv[2]) if len(sys.argv) > 2 else None
share = root / 'usr/share/banana'
target = share / 'offline-runtimes'
target.mkdir(parents=True, exist_ok=True)
for meta_path, name in (('nintendo-3ds/runtime.json', 'banana-nintendo-3ds-r19.tar.gz'), ('easyemu/bundle.json', None)):
    meta = json.loads((share / meta_path).read_text())
    ver = meta.get('asset_version', meta.get('ota_version'))
    if name is None:
        name = 'banana-easyemu-' + meta['version'] + '.tar.gz'
    if not re.fullmatch(r'banana-[a-z0-9.-]+\.tar\.gz', name) or not re.fullmatch(r'\d+(\.\d+){4}', ver):
        raise ValueError('invalid runtime name/version')
    if meta['url'] != f'https://github.com/dj5927/BananaLinux/releases/download/v{ver}/{name}':
        raise ValueError('invalid runtime URL')

    def verified(p):
        if not p.is_file() or p.stat().st_size != meta['size']:
            return False
        with p.open('rb') as f:
            return file_digest(f, 'sha256').hexdigest() == meta['sha256']

    final = target / name
    if verified(final):
        continue
    with tempfile.TemporaryDirectory(dir=target) as tmp:
        p = Path(tmp) / name
        if source is not None:
            shutil.copyfile(source / name, p)
        else:
            subprocess.run(['curl','-fLsS','--proto','=https','--proto-redir','=https',
                            '--connect-timeout','20','--max-time','180','--retry','2',
                            '--max-filesize',str(meta['size']),'-o',str(p),meta['url']],check=True)
        if not verified(p):
            raise ValueError('runtime checksum mismatch: '+name)
        p.chmod(0o644)
        p.replace(final)
    print('Bundled', name, flush=True)
