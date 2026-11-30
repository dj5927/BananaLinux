import importlib.util
import json
from pathlib import Path
import tempfile
import tarfile
import sys
assets=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix='n3ds-qa-') as tmp:
 for board in ('rgds','rgds-plus'):
    stem=f'banana-{board}-0.5.3.6.63.update'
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
    from unittest.mock import patch
    def links_unsupported(*_args,**_kwargs):
        raise PermissionError(1, 'Operation not permitted')
    with patch('pathlib.Path.symlink_to', links_unsupported):
        result=mod.install(data,conf,curl='/nonexistent')
    from configparser import ConfigParser
    ini=ConfigParser()
    assert ini.read(result/'title-overrides.ini')
    assert len(ini.sections())==8
    assert ini['0004000000188E00']['right_skip']=='0'
    assert ini['0004000000179800']['right_skip']=='0'
    assert all(ini[x]['new_3ds']=='1' for x in ini.sections()
               if x not in ('0004000000188E00','0004000000179800'))
    from configparser import ConfigParser
    ini=ConfigParser()
    assert ini.read(result/'title-overrides.ini')
    assert len(ini.sections())==8
    assert ini['0004000000188E00']['right_skip']=='0'
    assert ini['0004000000179800']['right_skip']=='0'
    assert all(ini[x]['new_3ds']=='1' for x in ini.sections()
               if x not in ('0004000000188E00','0004000000179800'))
    loader_alias=result/'panvk/libvulkan.so'
    assert not loader_alias.is_symlink()
    assert loader_alias.read_bytes()==(result/'panvk/libvulkan.so.1').read_bytes()
    assert result.resolve().is_relative_to(data/'banana/emulators/nintendo-3ds') and (result/'azahar').is_file()
    (updates/outer.name).unlink()
    assert mod.install(data,conf,curl='/nonexistent')==result
    from hashlib import file_digest
    for name, expected in {
        'bx.bin':'e4994bf84a4e073b02531c291afee5c526e2313ef8c044e5dda923b5c3f5a72e',
        'shared_font.bin':'4486aeeeabb9fa68b33635a31defc1505b2a514c0a3f84bd49c543bd099c30a5',
    }.items():
        with (result/'fonts'/name).open('rb') as f:
            assert file_digest(f,'sha256').hexdigest()==expected, name
    for p in result.rglob('*'):
        assert not p.name.lower().endswith(('.rom','.3ds','.cia','.key'))
        if p.suffix.lower()=='.bin':
            assert p.relative_to(result).as_posix() in ('fonts/shared_font.bin','fonts/bx.bin'), p
    squash.unlink()
    print('NINTENDO_3DS_OFFLINE_OTA_AND_REUSE_PASS',board,conf['sha256'])