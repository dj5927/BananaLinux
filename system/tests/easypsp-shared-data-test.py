#!/usr/bin/env python3
"""PSP media sharing, migration conflicts and BIOS shortcut boundaries."""
import errno
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

b = Path(__file__).resolve().parent.parent / 'rootfs/usr/libexec/banana'
sys.path.insert(0, str(b))
from psp_shared_data import OLD, TRIAL, bios_link, share
from sa_controller_profiles import stage_easy_pad
ini_set = runpy.run_path(str(b/'easyemu-supervisor.py'))['ini_set']

def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)

with tempfile.TemporaryDirectory() as td:
    data = Path(td)
    old = data/OLD
    v20 = data/TRIAL
    put(data/'bios/psp/EBOOT.PBP', 'keep firmware input')
    put(old/'SAVEDATA/A/old.dat', 'A')
    put(old/'SAVEDATA/B/config.dat', 'old conflict')
    put(old/'SAVEDATA/B/extra.dat', 'must not mix')
    put(v20/'SAVEDATA/b/config.dat', '2.0 keeps priority')
    put(old/'SYSTEM/ppsspp.ini', 'old config only')
    put(v20/'SYSTEM/ppsspp.ini', 'new config only')
    put(old/'SYSTEM/controls.ini', '[ControlMapping]\nCross=10-189\n')
    put(v20/'SYSTEM/controls.ini', '[ControlMapping]\nCircle=10-189\n')
    put(old/'Cheats/A.ini', 'old cheat')
    put(v20/'Cheats/B.ini', 'new cheat')
    put(old/'PPSSPP_STATE/A.ppst', 'old state')
    put(old/'NAND/flash0/example.prx', 'old NAND')
    (v20/'NAND').mkdir()
    put(old/'custom/file', 'custom')
    (old/'external').symlink_to(data/'bios/psp/EBOOT.PBP')
    logs = []
    assert bios_link(data) and bios_link(data)
    assert (data/'bios/psp/PSP').is_symlink() and (data/'bios/psp/PSP').resolve() == v20
    assert share(data, logs.append) == v20 and share(data) == v20
    assert (v20/'SAVEDATA/A/old.dat').read_text() == 'A'
    assert not (v20/'SAVEDATA/b/extra.dat').exists()
    assert (old/'SAVEDATA/B/config.dat').read_text() == 'old conflict'
    assert (v20/'SAVEDATA/b/config.dat').read_text() == '2.0 keeps priority'
    assert (v20/'NAND/flash0/example.prx').read_text() == 'old NAND'
    assert (v20/'PPSSPP_STATE/A.ppst').read_text() == 'old state'
    assert not (v20/'external').exists() and 'SAVEDATA/B' in logs[-1]
    for i, (p, mapping) in enumerate(((old,{}),(v20,{'a':'Circle'}))):
        user = p.parents[2]
        effective = stage_easy_pad(user,'psp',mapping,data/f'session-{i}',ini_set,shared_psp=v20)
        mem = effective/'ppsspp/PSP'
        assert (mem/'SYSTEM/ppsspp.ini').read_text() == ('old config only' if i==0 else 'new config only')
        assert (mem/'Cheats/A.ini').read_text() == 'old cheat'
        assert (mem/'Cheats/B.ini').read_text() == 'new cheat'
        assert (mem/'custom/file').read_text() == 'custom'
        assert (mem/'NAND/flash0/example.prx').read_text() == 'old NAND'
        if i==0:
            put(mem/'SAVEDATA/C/game.dat','new Old emulator write')
        else:
            assert (mem/'SAVEDATA/C/game.dat').read_text() == 'new Old emulator write'
    assert (data/'bios/psp/PSP/SAVEDATA/C/game.dat').read_text() == 'new Old emulator write'
    assert (data/'bios/psp/EBOOT.PBP').read_text() == 'keep firmware input'
print('PASS shared saves, cheat/state/NAND, conflict preservation, separate SYSTEM and relative BIOS link')

with tempfile.TemporaryDirectory() as td:
    data = Path(td)
    alias = data/'bios/psp/PSP'
    marker = data/'marker'
    seen = []
    def fake_mount(args, check):
        seen.append(args)
        return SimpleNamespace(returncode=0)
    with patch.object(Path, 'symlink_to', side_effect=OSError(errno.EOPNOTSUPP, 'exFAT')):
        assert bios_link(data, mount=fake_mount, bind_marker=marker)
    assert alias.is_dir() and marker.is_file()
    assert seen == [['mount','--bind',str(data/TRIAL),str(alias)]]
    put(alias/'user-file','preserve')
    assert not bios_link(data,mount=fake_mount)
    assert len(seen) == 1
print('PASS exFAT binding fallback and non-empty user directory protection')
