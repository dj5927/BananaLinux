"""Stage the matching verified pair from the retained OTA without touching old trials."""
import hashlib, os, stat, tarfile, tempfile
from pathlib import Path

def provision(base, board, version, pin):
    if board not in ('rgds','rgds-plus') or version not in ('0.8.0.49','0.8.0.50','0.8.0.51','0.8.0.52','0.8.0.53'):
        raise ValueError('unexpected Tube OTA target')
    directory=base/'tube-runtime-0.8.0.49'
    directory.mkdir(exist_ok=True)
    if not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError('invalid Tube data directory')
    stem=f'banana-{board}-{version}.update'
    archive=base/'updates'/(stem+'.tar')
    for kind,ext in [('image','squashfs'),('tree','verity')]:
        name='tube-rgds-runtime-candidate.'+ext
        dest=directory/name
        size=pin[kind]['bytes']
        if dest.is_symlink(): raise ValueError('unexpected link')
        if dest.is_file() and dest.stat().st_size==size:
            # Existing files are authenticated on demand by dm-verity.
            continue
        from contextlib import ExitStack
        with ExitStack() as stack:
            if archive.is_file():
                ota=stack.enter_context(tarfile.open(archive,'r:'))
                member=ota.getmember(stem+'/'+name)
                if not member.isfile() or member.size!=size: raise ValueError('invalid runtime member')
                inp=stack.enter_context(ota.extractfile(member))
            else:
                src=base/'updates'/stem/name
                if not src.is_file() or src.stat().st_size!=size: raise ValueError('missing runtime payload')
                inp=stack.enter_context(src.open('rb'))
            tmp=tempfile.NamedTemporaryFile(dir=directory,delete=False)
            try:
                digest=hashlib.sha256()
                with tmp:
                    remaining=size
                    while remaining:
                        buf=inp.read(min(524288,remaining))
                        if not buf: raise ValueError('truncated runtime')
                        tmp.write(buf)
                        digest.update(buf)
                        remaining-=len(buf)
                    if digest.hexdigest()!=pin[kind]['sha256']: raise ValueError('runtime hash mismatch')
                    tmp.flush()
                    os.fsync(tmp.fileno())
                os.replace(tmp.name,dest)
            finally:
                if os.path.exists(tmp.name): os.unlink(tmp.name)

