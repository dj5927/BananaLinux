#!/usr/bin/env python3
"""Run with the release's target Python; all storage is a temporary fixture."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile

spec = importlib.util.spec_from_file_location('userdata', sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
with tempfile.TemporaryDirectory(prefix='banana-backup-', dir='/tmp') as tmp:
    t = Path(tmp)
    m.DATA=t/'data';m.RUN=t/'run';m.MEDIA=t/'sd';m.TOOLS=t/'tools'
    m.BOARD=t/'board';m.VERSION=t/'version'
    for p in (m.DATA,m.RUN,m.MEDIA,m.TOOLS):p.mkdir()
    m.BOARD.write_text('rgds\n');m.VERSION.write_text('0.5.3.6.48\n')
    (m.TOOLS/'emmc-media').write_text("MAP='roms:roms bios:bios saves:saves states:states store:store saves/nds:drastic/backup bios/psx:banana/duckstation/bios saves/psx:banana/duckstation/memcards saves/psp:banana/easyemu/userdata/psp/config/ppsspp/PSP/SAVEDATA'\n")
    m.sd_identity=lambda:dict(cid='one',seq='1',dev='179:0',mount='179:1')
    ident=m.sd_identity()
    def put(name,value):
        p=m.DATA/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
    expected={'banana/settings.conf':'language=ko','banana/themes/사용자/theme.json':'{"name":"내 테마"}',
              'retroarch/config/core.cfg':'option=custom','drastic/config.cfg':'buttons=custom',
              'banana/easyemu/userdata/psp/config/ppsspp/PSP/SYSTEM/ppsspp.ini':'UserSetting=1',
              'home/.config/store-app/settings.ini':'custom=1','home/.local/share/store-app/profile.json':'{}'}
    for k,v in expected.items():put(k,v)
    excluded={'banana/emmc-install.conf':'device','banana/machine-id':'id','banana/logs/test.log':'log',
              'banana/updates/firmware.tar':'payload','banana/easyemu/runtime/core':'binary',
              'banana/duckstation/bios/scph.bin':'bios','banana/duckstation/memcards/a.mcd':'save',
              'banana/easyemu/userdata/psp/config/ppsspp/PSP/SAVEDATA/test.sav':'save',
              'drastic/backup/test.sav':'save','home/.cache/cache':'cache','roms/game.bin':'ROM'}
    for k,v in excluded.items():put(k,v)
    for path in ('banana/EMMC-install.conf', 'banana/MACHINE-ID',
                 'banana/DuckStation/BIOS/scph.bin', 'drastic/BACKUP/test.sav',
                 'banana/EasyEmu/userdata/psp/config/ppsspp/PSP/savedata/test.sav'):
        assert not m.settings_path(path), 'case alias bypassed exclusion: '+path
    (m.DATA/'banana/link.conf').symlink_to(m.DATA/'banana/settings.conf')
    m.make_backup(ident)
    archive=m.backup_dir()/'latest.tar.gz'
    manifest=m.read_archive(archive)
    assert set(manifest['files'])==set(expected),(set(manifest['files']),set(expected))
    original=archive.read_bytes()
    put('banana/settings.conf','new setting')
    m.make_backup(ident)
    assert (m.backup_dir()/'previous.tar.gz').read_bytes()==original
    # Restore is staged, never written over the running frontend's settings.
    put('banana/settings.conf','current setting')
    put('banana/keep-current.conf','do not delete')
    m.stage_restore(ident)
    assert (m.DATA/'banana/settings.conf').read_text()=='current setting'
    m.apply_pending()
    assert (m.DATA/'banana/settings.conf').read_text()=='new setting'
    assert (m.DATA/'banana/keep-current.conf').read_text()=='do not delete'
    for k,v in excluded.items():assert (m.DATA/k).read_text()==v
    # Simulated failure after one replacement must roll back all touched files.
    put('banana/settings.conf','rollback original')
    m.stage_restore(ident)
    copy=m.copy_atomic
    count=[0]
    def fail_once(src,dst):
        if '/files/' in str(src):
            count[0]+=1
            if count[0]==2:raise OSError('simulated write failure')
        return copy(src,dst)
    m.copy_atomic=fail_once
    try:m.apply_pending();raise AssertionError('failure ignored')
    except RuntimeError as e:assert 'Previous settings' in str(e)
    finally:m.copy_atomic=copy
    assert (m.DATA/'banana/settings.conf').read_text()=='rollback original'
    # Simulate power loss, which bypasses ordinary exception handling. Boot retries.
    m.stage_restore(ident)
    count[0]=0
    def powercut(src,dst):
        if '/files/' in str(src):
            count[0]+=1
            if count[0]==2:raise KeyboardInterrupt()
        return copy(src,dst)
    m.copy_atomic=powercut
    try:m.apply_pending();raise AssertionError('powercut missing')
    except KeyboardInterrupt:pass
    finally:m.copy_atomic=copy
    assert (m.pending_dir()/'phase').read_text()=='applying'
    m.apply_pending()
    assert (m.DATA/'banana/settings.conf').read_text()=='new setting'
    # Board mismatch, corruption, traversal and links are all rejected pre-apply.
    def reject(path):
        try:m.read_archive(path);raise AssertionError('invalid archive accepted')
        except (RuntimeError,tarfile.TarError,EOFError):pass
    m.BOARD.write_text('rgds-plus');reject(archive);m.BOARD.write_text('rgds')
    for badname,kind in (('../escape','file'),('data/banana/../../escape','file'),('data/banana/link','link'),('data/banana/emmc-install.conf','file')):
        bad=t/'bad.tar.gz'
        with tarfile.open(bad,'w:gz') as tf:
            ti=tarfile.TarInfo(badname)
            if kind=='link':ti.type=tarfile.SYMTYPE;ti.linkname='/etc/passwd';tf.addfile(ti)
            else:ti.size=1;tf.addfile(ti,io.BytesIO(b'x'))
        reject(bad)
    corrupt=t/'corrupt.tar.gz'
    with tarfile.open(archive) as src,tarfile.open(corrupt,'w:gz') as dst:
        for ti in src:
            raw=src.extractfile(ti).read()
            if ti.name=='data/banana/settings.conf':raw=b'x'*len(raw)
            dst.addfile(ti,io.BytesIO(raw))
    reject(corrupt)
    # Destination symlink and changed card cannot stage a restore.
    target=m.DATA/'banana/settings.conf';target.unlink();target.symlink_to(t/'outside')
    try:m.stage_restore(ident);raise AssertionError('symlink accepted')
    except RuntimeError:pass
    assert not m.pending_dir().exists() and not (t/'outside').exists()
    target.unlink();put('banana/settings.conf','new setting')
    m.sd_identity=lambda:dict(cid='different')
    try:m.stage_restore(ident);raise AssertionError('changed card accepted')
    except RuntimeError:pass
    assert not m.pending_dir().exists()
    assert archive.read_bytes()!=b''
    print('USERDATA_BACKUP_SCOPE_ROTATION_STAGE_RESTORE_ROLLBACK_POWERLOSS_CHECKSUM_PATH_BOARD_CARD_GUARDS_PASS')
