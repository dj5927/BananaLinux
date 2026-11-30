import importlib.util
import json
from pathlib import Path
import tempfile
import tarfile
import sys
assets=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix='n3ds-qa-') as tmp:
 for board in ('rgds','rgds-plus'):
    stem=f'banana-{board}-0.5.3.6.60.update'
    outer=assets/f'{stem}.tar'
    base=Path(tmp)/board
    root=base/'root'
    root.mkdir(parents=True)
    with tarfile.open(outer,'r:') as ota:
        squash=base/'sys.squashfs'
        with squash.open('wb') as f:
            import shutil
            shutil.copyfileobj(ota.extractfile(stem+'/rootfs.squashfs'), f)
    selected=['usr/libexec/banana/nintendo-3ds-runtime.py','usr/share/banana/nintendo-3ds/runtime.json']
    import subprocess
    subprocess.run(['unsquashfs','-no-progress','-d',str(root),str(squash),*selected],check=True,stdout=subprocess.DEVNULL)
    spec=importlib.util.spec_from_file_location('nintendo_runtime',root/selected[0])
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    data=base/'data'; updates=data/'banana/updates'; updates.mkdir(parents=True)
    (updates/outer.name).symlink_to(outer)
    conf=json.loads((root/selected[1]).read_text())
    result=mod.install(data,conf,curl='/nonexistent')
    assert result.resolve().is_relative_to(data/'banana/emulators/nintendo-3ds') and (result/'azahar').is_file()
    (updates/outer.name).unlink()
    assert mod.install(data,conf,curl='/nonexistent')==result
    for p in result.rglob('*'):
        assert not p.name.lower().endswith(('.rom','.3ds','.cia','.bin','.key'))
    squash.unlink()
    print('NINTENDO_3DS_OFFLINE_OTA_AND_REUSE_PASS',board,conf['sha256'])