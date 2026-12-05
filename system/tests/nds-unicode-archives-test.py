"""Regression: do not use archived filenames as on-card paths."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / 'system/rootfs/usr/libexec/banana'
CONFIG = ROOT / 'system/rootfs/etc/banana/systems.conf'


def write_zip(path, member, data, legacy=False):
    with ZipFile(path, 'w', ZIP_DEFLATED) as z:
        z.writestr(member, data)
    if legacy:
        raw = path.read_bytes()
        # Match a legacy ZIP from Windows: CP949 member name, no UTF-8 flag.
        part = b'ABCD EFGH'
        assert raw.count(part) == 2
        path.write_bytes(raw.replace(part, '한글 이름'.encode('cp949')))
    os.utime(path, (1700000000, 1700000000))


def output(*command, env=None):
    return subprocess.check_output(command, env=env, text=True).strip()


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    conf, internal, sd, cache, launch = (d / n for n in ('config', '내장', '외장 SD', 'cache', 'launch'))
    for subdir in (conf, internal, sd, launch):
        subdir.mkdir()
    a = internal / '한글 게임.ZiP'
    b = sd / a.name
    raw = bytes(19) + b'normal cartridge'
    dsi = bytes(18) + b'\x03' + b'DSi cartridge'
    write_zip(a, '하위 폴더/한글 이름.nds', raw)
    write_zip(b, 'ABCD EFGH.NdS', dsi, legacy=True)
    env = dict(os.environ, BANANA_UNPACK_DIR=str(cache), BANANA_NDS_ZIP_HELPER=str(LIB / 'nds-zip.py'),
               BANANA_NDS_CONFIG_DIR=str(conf), BANANA_NDS_LAUNCHERS=str(launch), BANANA_NANODS_BIN=str(launch/'run-nanods'))
    for name in ('run-bananads', 'run-nanods'):
        f = launch/name
        f.write_text('#!/bin/sh\nprintf "%s\\n" "${0##*/}:$1"\n')
        f.chmod(0o755)
    (launch/'nds-zip.py').symlink_to(LIB/'nds-zip.py')
    (conf/'settings.conf').write_text('nds_emulator = nanods\n')
    for path, expected, runner in ((a, raw, 'run-nanods'), (b, dsi, 'run-bananads'), (a, raw, 'run-nanods')):
        assert output('sh', str(LIB/'run-nds'), str(path), env=env) == runner + ':' + str(path)
        unzipped = Path(output('sh', '-c', '. "$1"; unpacked "$2" test', '_', str(LIB/'nds-unpack'), str(path), env=env))
        assert unzipped.name == '한글 게임.nds' and unzipped.read_bytes() == expected

    english = sd / 'plain-ascii.zip'
    english.write_bytes(b.read_bytes())
    extracted = d / 'english-outer.nds'
    subprocess.run([sys.executable, str(LIB/'nds-zip.py'), 'extract', str(english), str(extracted)], check=True)
    assert extracted.read_bytes() == dsi

    broken = sd / '손상.zip'
    broken.write_bytes(b'not a zip')
    empty = sd / '설명서만.zip'
    write_zip(empty, '읽어주세요.txt', b'document')
    for path, status in ((broken, 2), (empty, 1)):
        res = subprocess.run([sys.executable, str(LIB/'nds-zip.py'), 'extract', str(path), str(d/'bad.nds')],
                             capture_output=True)
        assert res.returncode == status and not (d/'bad.nds').exists()

    (conf/'systems.conf').write_text('[nds]\next = nds zip dsi\n[gba]\next = gba zip custom\n', encoding='utf-8')
    out = conf/'merged'
    subprocess.run(['sh', str(LIB/'systems-merge'), str(CONFIG), str(conf/'systems.conf'), str(out)], check=True)
    assert '[nds]\n' in out.read_text() and 'ext = nds zip dsi 7z\n' in out.read_text()
    assert 'ext = gba zip custom\n' in out.read_text()
    (conf/'systems.conf').write_text('[nds]\next = nds\n', encoding='utf-8')
    subprocess.run(['sh', str(LIB/'systems-merge'), str(CONFIG), str(conf/'systems.conf'), str(out)], check=True)
    assert 'ext = nds\n' in out.read_text()

print('NDS Unicode ZIP, cache isolation, emulator routing, and 7z listing config: PASS')
