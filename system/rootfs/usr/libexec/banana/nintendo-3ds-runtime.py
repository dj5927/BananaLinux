#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover/install one firmware-pinned runtime, then exec its standalone launcher."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

REQUIRED = {'azahar', 'title-overrides.ini', 'panvk/libvulkan.so.1', 'panvk/libvulkan_panfrost.so',
            'panvk/panvk_icd.json', 'panvk/libudev.so.1', 'panvk/libcap.so.2',
            'fonts/shared_font.bin', 'fonts/bx.bin'}
OPTIONAL = ['panvk/MESA-LICENSE.txt', 'panvk/MESA-MIT.txt', 'panvk/MESA-SGI-B-2.0.txt', 'panvk/libcap2-COPYRIGHT.txt', 'panvk/libudev1-COPYRIGHT.txt', 'panvk/libvulkan1-COPYRIGHT.txt']
STORAGE = runpy.run_path(str(Path(__file__).with_name('azahar-storage.py')))
NAME = 'banana-nintendo-3ds-r19.tar.gz'
MAX_ARCHIVE = 75 * 1024**2
MAX_RUNTIME = 80 * 1024**2
ORIGIN = 'https://github.com/dj5927/BananaLinux/releases/download/'

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def verified(path, manifest):
    return path.is_file() and path.stat().st_size == manifest['size'] and digest(path) == manifest['sha256']

def recover(data, manifest, out):
    for board in ('universal','rgds','rgds-plus'):
        stem = 'banana-' + board + '-' + manifest['ota_version'] + '.update'
        for folder in (data/'banana/updates', data/'updates'):
            ota = folder/(stem+'.tar')
            if not ota.is_file():
                continue
            try:
                with tarfile.open(ota, 'r:') as tf:
                    member = tf.getmember(stem+'/'+NAME)
                    if not member.isfile() or member.size != manifest['size']:
                        continue
                    with tf.extractfile(member) as src, out.open('wb') as dst:
                        shutil.copyfileobj(src, dst, 1024**2)
                if verified(out,manifest):
                    return True
            except (OSError, KeyError, tarfile.TarError) as exc:
                print('Nintendo 3DS: OTA runtime not usable:', exc, file=sys.stderr)
    return False

def extract(archive, staging):
    with tarfile.open(archive, 'r:gz') as tf:
        names=set()
        total=0
        for entry in tf:
            n=entry.name
            total += entry.size
            if not entry.isfile() or n in names or n not in REQUIRED | set(OPTIONAL) or total > MAX_RUNTIME:
                raise RuntimeError('invalid Nintendo 3DS runtime archive')
            names.add(n)
            path=staging/n
            path.parent.mkdir(parents=True,exist_ok=True)
            with tf.extractfile(entry) as src,path.open('xb') as dst:
                shutil.copyfileobj(src,dst,1024**2)
            path.chmod(0o755 if n=='azahar' else 0o644)
        if not REQUIRED<=names:
            raise RuntimeError('Nintendo 3DS runtime archive is incomplete')
        # /data may be exFAT or another filesystem without symbolic links.
    # Match the packaged loader bytes; this alias is needed by Azahar's dlopen.
    loader = staging / 'panvk/libvulkan.so.1'
    alias = staging / 'panvk/libvulkan.so'
    shutil.copyfile(loader, alias)
    alias.chmod(0o644)

def install(data, manifest, curl='curl', bundle_dir=Path('/usr/share/banana/offline-runtimes'), local_only=False):
    asset_version = manifest.get('asset_version', manifest['ota_version'])
    if (not re.fullmatch('[0-9]+(?:[.][0-9]+){4}',manifest['ota_version']) or
        not re.fullmatch('[0-9]+(?:[.][0-9]+){4}',asset_version) or
        not re.fullmatch('[0-9a-f]{64}',manifest['sha256']) or
        not isinstance(manifest['size'], int) or not 0<manifest['size']<=MAX_ARCHIVE or
        manifest['url'] != ORIGIN+'v'+asset_version+'/'+NAME):
        raise RuntimeError('invalid Nintendo 3DS firmware manifest')
    parent=data/'banana/emulators/azahar/runtime'
    parent.mkdir(parents=True,exist_ok=True)
    dest=parent/('r19-'+manifest['sha256'][:12])
    with (parent/'.install.lock').open('ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker=dest/'.ready'
        if marker.is_file() and marker.read_text().strip()==manifest['sha256'] and all((dest/n).is_file() for n in REQUIRED) and (dest/'panvk/libvulkan.so').is_file() and os.access(dest/'azahar',os.X_OK):
            return dest
        legacy = data/'banana/emulators/nintendo-3ds'/dest.name
        if not dest.exists() and legacy.is_dir() and not legacy.is_symlink():
            if ((legacy/'.ready').is_file() and
                    (legacy/'.ready').read_text().strip() == manifest['sha256'] and
                    all((legacy/n).is_file() for n in REQUIRED) and
                    (legacy/'panvk/libvulkan.so').is_file() and os.access(legacy/'azahar', os.X_OK)):
                os.rename(legacy, dest)
                return dest
        with tempfile.TemporaryDirectory(prefix='.install-',dir=parent) as temp:
            temp=Path(temp)
            archive=temp/NAME
            manual=data/'banana/updates'/NAME
            bundled = bundle_dir / NAME
            if verified(bundled,manifest):
                archive = bundled
                print('Nintendo 3DS: using bundled offline runtime',file=sys.stderr)
            elif verified(manual,manifest):
                shutil.copyfile(manual,archive)
            elif local_only:
                raise RuntimeError('Nintendo 3DS offline runtime is missing')
            elif not recover(data,manifest,archive):
                print('Nintendo 3DS: downloading firmware-pinned runtime',file=sys.stderr)
                subprocess.run([curl, '-fL', '--proto', '=https', '--proto-redir', '=https',
                                '--connect-timeout', '15', '--max-time', '180', '--max-filesize',
                                str(manifest['size']), '--retry', '1', '-o', str(archive),
                                manifest['url']], check=True)
            if not verified(archive,manifest):
                raise RuntimeError('Nintendo 3DS runtime checksum mismatch')
            staging=temp/'payload'
            staging.mkdir()
            extract(archive,staging)
            (staging/'.ready').write_text(manifest['sha256']+'\n')
            old=temp/'invalid'
            if dest.exists():
                os.replace(dest,old)
            try:
                os.replace(staging,dest)
            except BaseException:
                if old.exists():
                    os.replace(old,dest)
                raise
    return dest

def main():
    cia_path = Path(__file__).with_name('nintendo-3ds-cia.py')
    if len(sys.argv) == 4 and sys.argv[1] in ('--cia-scan', '--cia-install'):
        cia = runpy.run_path(str(cia_path))
        return cia['main'](install, Path('/data'), sys.argv[1][6:], *sys.argv[2:])
    if len(sys.argv)!=3:
        return 64
    try:
        lock = os.open('/run/banana/nintendo-3ds-session.lock', os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.set_inheritable(lock, True)
        cia = runpy.run_path(str(cia_path))
        root = Path(sys.argv[2])
        app, savedata, _ = STORAGE['prepare'](root)
        try:
            cia['recover'](app, savedata=savedata)
        except cia['InstallError'] as exc:
            raise RuntimeError('Nintendo 3DS content recovery needs attention') from exc
        manifest=json.loads(Path('/usr/share/banana/nintendo-3ds/runtime.json').read_text())
        runtime=install(root,manifest)
        launcher='/usr/lib/banana/nintendo-3ds/run-panvk.py'
        env=dict(os.environ, SKULL_SA_PANVK_PATH=str(runtime/'panvk'), BANANA_AZAHAR_DATA_ROOT=str(root),
                 SKULL_SA_DIAG_DIR=str(app/'logs'), XDG_CONFIG_HOME=str(app), XDG_CACHE_HOME=str(app/'cache'),
                 SKULL_SA_DEFAULTS=str(root/'banana/emulator-defaults.conf'))
        os.execve('/usr/bin/python3',['/usr/bin/python3',launcher,str(runtime/'azahar'),sys.argv[1],str(app)],env)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print('Nintendo 3DS:',exc,file=sys.stderr,flush=True)
        return 69

if __name__=='__main__':
    raise SystemExit(main())
