from pathlib import Path
import os
import subprocess
import sys
import tempfile
root = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'rootfs'
scripts = root/'usr/libexec/banana'
assert 'nds_emulator = bananads' in (root/'etc/banana/settings.conf').read_text()
with tempfile.TemporaryDirectory() as work:
    work = Path(work)
    data = work/'data'
    data.mkdir()
    settings = data/'settings.conf'
    games = data/'nds-per-game.conf'
    runner = work/'launchers'
    runner.mkdir()
    for engine in ('bananads','drastic','nanods'):
        path = runner/('run-'+engine)
        path.write_text('#!/bin/sh\nprintf "%s" '+engine+'\n')
        path.chmod(0o755)
    for name in ('나노.nds','드퀘4.nds','other.nds','explicit.nds','another.nds','dsi.nds'):
        rom=bytearray(30)
        if name=='dsi.nds':rom[18]=3
        (work/name).write_bytes(rom)
    env = dict(os.environ, BANANA_NDS_CONFIG_DIR=str(data),BANANA_NDS_LAUNCHERS=str(runner),BANANA_NANODS_BIN=str(runner/'run-nanods'))
    def check(name, engine):
        got=subprocess.check_output(['sh',str(scripts/'run-nds'),str(work/name)], env=env, stderr=subprocess.PIPE, text=True)
        assert got==engine,(name,got,engine)
    check('other.nds','bananads')
    settings.write_bytes(b'nds_emulator = dscore\r\nlanguage = ko\r\n# nds_emulator = dscore\n')
    games.write_bytes('나노.nds = nanods\r\n드퀘4.nds = dscore\r\nexplicit.nds = superdrastic\n# example.nds = dscore\ndsi.nds = superdrastic\nanother.nds = bananads'.encode())
    save=work/'saves/nds/dscore/hash/game.sav'
    save.parent.mkdir(parents=True)
    save.write_bytes(b'KEEP-SAVE')
    nano=work/'saves/nds/nanods/hash/game.sav'
    nano.parent.mkdir(parents=True)
    nano.write_bytes(b'KEEP-NANO-SAVE')
    check('드퀘4.nds','bananads')
    check('나노.nds','bananads')
    check('explicit.nds','drastic')
    check('dsi.nds','bananads')
    for _ in range(2):subprocess.run([sys.executable,str(scripts/'migrate-nds-bananads.py'),str(data)],check=True)
    assert settings.read_bytes()==b'nds_emulator = bananads\r\nlanguage = ko\r\n# nds_emulator = dscore\n'
    assert games.read_bytes()=='나노.nds = bananads\r\n드퀘4.nds = bananads\r\nexplicit.nds = superdrastic\n# example.nds = dscore\ndsi.nds = superdrastic\nanother.nds = bananads'.encode()
    assert save.read_bytes()==b'KEEP-SAVE'
    assert nano.read_bytes()==b'KEEP-NANO-SAVE'
    settings.write_text('nds_emulator = nanods\n')
    check('other.nds','bananads')
    subprocess.run([sys.executable,str(scripts/'migrate-nds-bananads.py'),str(data)],check=True)
    assert settings.read_text()=='nds_emulator = bananads\n'
    settings.write_text('nds_emulator = superdrastic\n')
    subprocess.run([sys.executable,str(scripts/'migrate-nds-bananads.py'),str(data)],check=True)
    assert settings.read_text()=='nds_emulator = superdrastic\n'
    check('other.nds','drastic')
    check('드퀘4.nds','bananads')
print('NDS_MIGRATION_AND_MAIN_LAUNCH_PASS')
