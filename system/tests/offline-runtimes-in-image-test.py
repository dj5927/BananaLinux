"""Run the production installers from a packed root without network or older OTA files."""
from importlib.machinery import SourceFileLoader
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch


def module(name, image, filename):
    loader = SourceFileLoader(name, str(image / 'usr/libexec/banana' / filename))
    spec = importlib.util.spec_from_loader(name, loader)
    obj = importlib.util.module_from_spec(spec)
    loader.exec_module(obj)
    return obj


def no_network(*args, **kwargs):
    raise AssertionError('attempted network or another subprocess')


for image in map(Path, sys.argv[1:]):
    share = image / 'usr/share/banana'
    bundle = share / 'offline-runtimes'
    az = module('az', image, 'nintendo-3ds-runtime.py')
    easy = module('easy', image, 'easyemu-supervisor.py')
    stage = module('stage', image, 'stage-emulator-runtimes')
    board = (image/'etc/banana/board').read_text().strip()
    version = (image/'etc/banana/version').read_text().strip()
    azmeta = json.loads((share/'nintendo-3ds/runtime.json').read_text())
    easymeta = json.loads((share/'easyemu/bundle.json').read_text())
    with tempfile.TemporaryDirectory() as tmp, patch('subprocess.Popen', no_network):
        data = Path(tmp)
        (data/'saves').mkdir()
        old_save = data/'saves/keep.sav'
        old_save.write_bytes(b'preserve me')
        assert stage.stage(data, share, board, version)
        a = az.install(data, azmeta, bundle_dir=bundle)
        e = easy.install_bundle(data, easymeta, print, bundle_dir=bundle)
        for exe in (a/'azahar', e/'psp/PPSSPPSDL', e/'dreamcast/flycast'):
            assert exe.read_bytes()[:4] == b'\x7fELF'
        assert az.install(data, azmeta, bundle_dir=Path('/not-present')) == a
        assert easy.install_bundle(data, easymeta, print, bundle_dir=Path('/not-present')) == e
        assert not list(data.rglob('*.tar.gz'))
        assert old_save.read_bytes() == b'preserve me'
    print(f'OFFLINE_3DS_PSP_FLYCAST_AND_REUSE_PASS {board}', flush=True)
