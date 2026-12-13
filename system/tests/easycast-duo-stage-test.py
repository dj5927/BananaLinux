#!/usr/bin/env python3
"""Run against the pinned offline sidecar; hardware is not required."""
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
from unittest.mock import patch

repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / 'tools'))
from importlib.machinery import SourceFileLoader
tools = SourceFileLoader('bundle_easycast', str(repo / 'tools/bundle-easycast-duo.py')).load_module()
stage = tools.stage
import easycast_duo as dc
version = '0.7.15'
payload = Path(sys.argv[1]).resolve()
checks = 0


def check(ok):
    global checks
    assert ok
    checks += 1


def failure(f, msg):
    try:
        f()
    except ValueError as e:
        check(msg in str(e))
    else:
        raise AssertionError(msg)


with tempfile.TemporaryDirectory() as t:
    temp = Path(t)
    target = temp / 'target'
    images = temp / 'images'
    images.mkdir()
    manifest = target / 'usr/share/banana/easycast-duo/runtime.json'
    tools.bundle(target, images, version, payload.parent)
    m = stage.manifest(manifest)
    check(m['size'] == payload.stat().st_size)
    check(m['version'] == version and m['sha256'] == tools.SIDE_SHA)
    check(not list(target.rglob('*.tar.gz')))
    passthru = images / stage.NAME
    check(passthru.read_bytes() == payload.read_bytes())
    (temp / 'bad-input').mkdir()
    (temp / 'bad-input' / stage.NAME).write_bytes(b'invalid archive')
    failure(lambda: tools.bundle(target, images, version, temp/'bad-input'), 'checksum')
    check(stage.manifest(manifest) == m)

    def user_data(location):
        file = location / 'banana/easyemu/userdata/dreamcast/config/flycast/emu.cfg'
        file.parent.mkdir(parents=True)
        file.write_text('[config]\nexisting = untouched\n')
        return file

    def fake_ota(data, board, count=1):
        stem = f'banana-{board}-{version}.update'
        path = data / 'banana/updates' / (stem + '.tar')
        path.parent.mkdir(parents=True)
        with tarfile.open(path, 'w') as out:
            for _ in range(count):
                out.add(payload, arcname=f'{stem}/{stage.NAME}')
        return path

    run = temp / 'run'
    run.mkdir()
    for board, ota_board in [('rgds','rgds'), ('rgds-plus','rgds-plus'), ('rgds','universal')]:
        data = temp / (board + ota_board)
        conf = user_data(data)
        ota = fake_ota(data, ota_board)
        check(stage.provision(data, board, m, run=run))
        runtime = data / stage.SUBDIR
        check(stage.installed(data) == runtime)
        standalone = {"BANANA_EASYCAST_DUO_PANEL": "on", "EASYCAST_SCREEN": "top"}
        lease = dict(standalone, BANANA_DRM_LEASE_FD="7",
                     BANANA_EASYCAST_VMU="/run/banana/easycast-vmu-123")
        check(dc.root(data, standalone) == runtime and dc.root(data, lease) == runtime)
        check(dc.root(data, dict(standalone, BANANA_DRM_LEASE_FD="7")) is None)
        conf.write_text("[config]\neasycast.Screen=1\nexisting = untouched\n")
        user = conf.parents[2]
        out = dc.prepare_env(lease, runtime, user)
        check(out["EASYCAST_SCREEN"] == "top" and out["SDL_KMSDRM_FIRST"] == "DSI-2")
        check(out["LD_PRELOAD"].startswith("/usr/lib/banana/banana-leaseshim.so"))
        standalone_out = dc.prepare_env(standalone, runtime, user)
        check("EASYCAST_SCREEN" not in standalone_out and standalone_out["SDL_KMSDRM_FIRST"] == "DSI-1")

        subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=runtime, check=True)
        check(conf.read_text().endswith('existing = untouched\n'))
        ota.unlink()
        check(stage.provision(data, board, m, run=run))
        shutil.rmtree(data)

    data = temp / 'duplicate'
    ota = fake_ota(data, 'rgds', 2)
    failure(lambda: stage.provision(data,'rgds',m,run=run), 'exact EasyCast Duo')
    check(not (data / stage.SUBDIR).exists())
    ota.unlink()

    with io.BytesIO(b'bad data') as f:
        failure(lambda: stage.install(f, data, m), 'truncated')
    with payload.open('rb') as src:
        failure(lambda: stage.install(src, data, dict(m, sha256='0'*64)), 'checksum')
    check(not list((data/'banana/easycast-duo').iterdir()))
    check(not stage.provision(data, 'rgds', m, run=run))

    # Exact whitelist, no attacker-controlled links/traversal even inside a valid archive.
    malicious = temp / 'malicious.tar.gz'
    with tarfile.open(malicious, 'w:gz') as tf:
        entry = tarfile.TarInfo('licenses/../unexpected')
        entry.size = 1
        tf.addfile(entry, io.BytesIO(b'x'))
    failure(lambda: stage.extract(malicious, temp/'bad-out'), 'unexpected')
    check(not (temp/'bad-out').exists())

    # Sparse test image with existing RPG seed bytes; stub only the host GPT listing.
    disk = temp / 'sd.img'
    sector = 512
    origin = 1024*1024
    slot = 512*1024**2
    with disk.open('wb') as f:
        f.truncate(origin+slot)
    with disk.open('r+b') as f:
        f.seek(origin + 4096)
        f.write(b'BANANA-RPG-SEED-V1\nRPG bytes are preserved')
    table = json.dumps({'partitiontable': {'label':'gpt','sectorsize':sector,
           'partitions':[{'name':'boot'}, {'name':'banana-root-a','size':slot//sector},
                         {'name':'banana-root-b','start':origin//sector,'size':slot//sector}]}})
    with patch.object(tools.subprocess, 'check_output', return_value=table.encode()):
        tools.seed(disk, passthru, manifest)
        failure(lambda: tools.seed(disk,passthru,manifest), 'area not empty')
    with disk.open('rb') as f:
        f.seek(origin)
        check(f.read(4096) == b'\0'*4096)
        check(f.read(42).startswith(b'BANANA-RPG-SEED-V1\nRPG bytes are preserved'))
        f.seek(origin+stage.SEED_OFFSET)
        check(f.read(len(stage.SEED_MAGIC)) == stage.SEED_MAGIC)
    # Stage from a simulated partition device without loading the disk into RAM.
    part = temp / 'slot-b'
    with disk.open('rb') as src, part.open('wb') as dst:
        src.seek(origin+stage.SEED_OFFSET)
        dst.seek(stage.SEED_OFFSET)
        dst.write(src.read(len(stage.SEED_MAGIC)+m['size']))
    check(stage.provision(data, 'rgds-plus', m, part, run))
    check(stage.installed(data) is not None)
    with part.open('rb+') as f:
        f.write(b'hsqs')
    check(not stage.from_image(data,part,m))
    tools.bundle(target, images, version, '')
    check(not passthru.exists() and not manifest.exists())

print(f'PASS: {checks} EasyCast Duo offline sidecar, eMMC/SD registration and integrity checks.')
