#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Boot migration and the split paths used by the native runtime and CIA UI."""
from contextlib import contextmanager
import errno
import runpy
import tempfile
from pathlib import Path
from unittest.mock import patch

lib = Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana'
storage = runpy.run_path(str(lib/'azahar-storage.py'))
cia = runpy.run_path(str(lib/'nintendo-3ds-cia.py'))
migrate, roots, bridge = (storage[k] for k in ('migrate', 'roots', 'engine_view'))
legacy, new, app = (storage[k] for k in ('LEGACY', 'SAVE', 'APP'))


def put(path, data=b'keep'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


title = 0x0004008c00188e00
files = {
    'Azahar/sdmc/Nintendo 3DS/0000/0000/title/00040000/00188e00/data/00000001/main': b'save',
    'Azahar/nand/dbs/ticket.db/example.tik': b'ticket',
    'Azahar/states/old.cst': b'state',
    'Azahar/log/azahar_log.txt': b'log',
    'Azahar/shaders/a.bin': b'shader',
    'Azahar/sysdata/existing.dat': b'system file',
    'profiles/game.conf': b'scale=2\n',
    'fonts/bx.bin': b'font',
    'stability.ini': b'[graphics]\n',
    'slot-previews/preview.bmp': b'preview',
}


def seed(d):
    for name, content in files.items():
        put(d/legacy/name, content)


with tempfile.TemporaryDirectory() as temp, patch.dict(migrate.__globals__, sync_all=lambda: None):
    temp = Path(temp)
    d = temp/'data'
    run = temp/'run'
    run.mkdir()
    seed(d)
    assert roots(d) == (d/legacy, d/legacy/'Azahar', True)
    assert migrate(d)
    assert roots(d) == (d/app, d/new, False)
    assert not (d/legacy).exists()
    backup, = (d/'banana/backups/azahar').glob('*/SkullAzaharSA-b2')
    for name, content in files.items():
        assert (backup/name).read_bytes() == content
        if name.split('/')[:2] in [['Azahar', x] for x in ('sdmc','nand','states')]:
            active = d/new/name.removeprefix('Azahar/')
        elif name.startswith('Azahar/'):
            active = d/app/'engine'/name.removeprefix('Azahar/')
        else:
            active = d/app/name
        assert active.read_bytes() == content, active
    assert not migrate(d)
    with bridge(d, run) as (settings, saves, view):
        assert settings == d/app and saves == d/new
        assert (view/'Azahar/sdmc').resolve() == d/new/'sdmc'
        assert (view/'Azahar/nand').resolve() == d/new/'nand'
        put(view/'Azahar/states/new.cst', b'live')
        assert (d/new/'states/new.cst').read_bytes() == b'live'
        put(view/'profiles/next.conf')
        assert (d/app/'profiles/next.conf').is_file()
        p=cia['title_dir'](view,title,savedata=saves)
        assert p.is_relative_to(d/new) and not p.is_relative_to(view)
    assert not view.exists()
    assert not (d/'bios/azahar').exists()

    # A user-created destination must never be even partially overwritten.
    d = temp/'conflict'
    seed(d)
    put(d/new/'states/old.cst', b'user override')
    try:
        migrate(d)
    except FileExistsError:
        pass
    else:
        raise AssertionError('conflict was accepted')
    assert (d/new/'states/old.cst').read_bytes() == b'user override'
    assert roots(d)[2] and (d/legacy/'Azahar/states/old.cst').read_bytes()==b'state'

    # Interruption after save publication, before transferring an app entry.
    d = temp/'interrupted'
    seed(d)
    real_copy = migrate.__globals__['copy_verified']
    def fail_app(src, dst, expected):
        if src == d/legacy/'profiles':
            raise OSError(errno.ENOSPC, 'fixture')
        return real_copy(src, dst, expected)
    with patch.dict(migrate.__globals__, copy_verified=fail_app):
        try:
            migrate(d)
        except OSError as e:
            assert e.errno == errno.ENOSPC
        else:
            raise AssertionError('simulated interruption ignored')
    assert roots(d)[2] and (d/new/storage['MARK']).is_file()
    assert migrate(d)
    assert not roots(d)[2] and (d/new/'states/old.cst').read_bytes()==b'state'

    # An eMMC system without its game SD does not create a fresh save home.
    d = temp/'offline'
    seed(d)
    put(d/'banana/emmc-install.conf')
    storage['attempt'](d,run)
    assert roots(d)[2] and not (d/new).exists()
    put(run/'sd2/emmc-media')
    storage['attempt'](d,run)
    assert not roots(d)[2]
print('Azahar: real paths, collision, partial recovery, missing SD, and backup passed')

with tempfile.TemporaryDirectory() as temp, patch.dict(migrate.__globals__, sync_all=lambda: None):
    temp = Path(temp)
    d, run = temp/'data', temp/'run'
    events = []

    @contextmanager
    def notice():
        assert (d/legacy).is_dir() and not (d/new).exists()
        events.append('start')
        try:
            yield
        finally:
            events.append(('close', (d/new).exists()))

    attempt = storage['attempt']
    attempt(d, run, notice=notice)  # new install: no delay
    seed(d)
    put(run/'data-failed')
    attempt(d, run, notice=notice)
    (run/'data-failed').unlink()
    assert events == []
    attempt(d, run, notice=notice)
    attempt(d, run, notice=notice)  # completed migration: never display again
    assert events == ['start', ('close', True)]
    d = temp/'blocked'
    seed(d)
    put(d/new/'states/user.cst')
    attempt(d, run, notice=notice)
    assert len(events) == 2 and (d/legacy).exists()

    d = temp/'renderer-missing'
    seed(d)
    attempt(d, run, notice=lambda: storage['boot_notice'](str(temp/'not-installed')))
    assert (d/new/'states/old.cst').read_bytes() == b'state'

    d = temp/'renderer'
    seed(d)
    helper = temp/'notice-fake'
    helper.write_text('#!/bin/sh\n[ "$1" = "--azahar-migration-notice" ] || exit 2\nprintf "ready\\n"\nread discarded || :\nprintf released > "' + str(temp/'released') + '"\n')
    helper.chmod(0o755)
    def fail_copy(*_):
        raise OSError(errno.ENOSPC, 'fixture')
    with patch.dict(migrate.__globals__, copy_verified=fail_copy):
        attempt(d, run, notice=lambda: storage['boot_notice'](str(helper)))
    assert (temp/'released').read_text() == 'released'
    assert (d/legacy).exists() and not (d/new).exists()
print('Azahar boot notice: before copy, no repeat, absent display, and shutdown on failed migration passed')
