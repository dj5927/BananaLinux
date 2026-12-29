"""Offline runtime, launcher and manager regression; no game/console data."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

here=Path(__file__).resolve().parent
base=here.parent/'rootfs/usr/libexec/banana'
sys.path.insert(0,str(base))
from pocket_native075_runtime import provision, NAME
spec=importlib.util.spec_from_file_location('fixture',here/'pocket-native-settings-test.py')
fixture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
launcher=base/'native3ds_launcher.py'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def build_fixture(root):
    source=root/'src'; source.mkdir()
    for n in ('pocket-native','tools/3dsrecomp','tools/llvm','VERSION'):
        p=source/n;p.parent.mkdir(exist_ok=True,parents=True);p.write_text('0.7.5' if n=='VERSION' else n)
    bundle=root/NAME
    files={}
    with tarfile.open(bundle,'w:gz') as t:
        for p in source.rglob('*'):
            if p.is_file():
                name=p.relative_to(source).as_posix()
                files[name]={'size':p.stat().st_size,'sha256':digest(p),'executable':name!='VERSION'}
                t.add(p,arcname=name)
    meta={'version':'0.7.5','name':NAME,'size':bundle.stat().st_size,'sha256':digest(bundle),'files':files}
    return bundle,meta

with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    bundle,meta=build_fixture(root)
    data=root/'data'; cache=data/'banana'/'updates';cache.mkdir(parents=True)
    run=root/'run'
    # normal OTA provisioning from extra, then reuse, tamper detected, old data never touched.
    stem='banana-rgds-0.8.0.51.update'
    with tarfile.open(cache/(stem+'.tar'),'w:') as ota:ota.add(bundle,arcname=stem+'/'+NAME)
    runtime=provision(data,run,meta,'rgds','0.8.0.51')
    assert provision(data,run,meta,'rgds','0.8.0.51')==runtime
    assert (runtime/'VERSION').read_text()=='0.7.5'
    old=data/'banana'/'runtimes'/'previous';old.mkdir();(old/'save').write_bytes(b'keep')
    (runtime/'tools/llvm').write_bytes(b'wrong')
    try:provision(data,run,meta,'rgds','0.8.0.51')
    except ValueError:pass
    else:raise AssertionError('modified runtime accepted')
    assert (old/'save').read_bytes()==b'keep'
    # Plus path and missing/corrupted archive checks.
    plus=root/'plus'; upd=plus/'banana'/'updates';upd.mkdir(parents=True)
    (upd/NAME).write_bytes(b'bad')
    try:provision(plus,root/'runplus',meta,'rgds-plus','0.8.0.51')
    except ValueError:pass
    else:raise AssertionError('bad archive accepted')
    shutil.copyfile(bundle,upd/NAME)
    assert provision(plus,root/'runplus',meta,'rgds-plus','0.8.0.51').is_dir()
    print('PASS runtime OTA extra, cache, reuse, tamper refusal, Plus')
    # Both launcher syntaxes; never run user card script; preserve saves and config.
    kit,entry=fixture.fixture(root)
    save=kit/'saves'/fixture.ID/'save.bin';save.parent.mkdir(parents=True)
    save.write_bytes(b'IN-GAME SAVE')
    runtime=root/'engine';runtime.mkdir()
    engine=runtime/'pocket-native'
    engine.write_text('#!/bin/sh\nif [ "$1" = --manage ]; then\n if [ ! -f "$BANANA_POCKET_ENGINE_DIR/played" ]; then touch "$BANANA_POCKET_ENGINE_DIR/played"; printf "%s" "'+fixture.ID+'" > "$BANANA_POCKET_ENGINE_DIR/next"; exit 4; fi\n exit 0\nfi\nprintf "ENGINE075=%s ARG=%s\n" "$BANANA_POCKET_ENGINE_DIR" "$1"\n')
    engine.chmod(0o755)
    env={**os.environ,'BANANA_NATIVE_RUNTIME_075':str(runtime),'BANANA_NATIVE_RUN':str(run),'BANANA_NATIVE_MANAGER_SHELF':str(kit)}
    def launch(x):return subprocess.run([sys.executable,str(launcher),str(x)],env=env,capture_output=True,timeout=10)
    assert launch(entry).returncode==0
    entry.write_text('#!/bin/bash\ntouch SHOULD_NOT_RUN\nexec bash "$d/engine/run" '+fixture.ID+'\n')
    r=launch(entry); assert r.returncode==0,r.stderr
    log=(save.parent/'log.txt').read_text()
    assert 'Pocket Native 0.7.5' in log and 'ENGINE075='+str(runtime) in log
    assert save.read_bytes()==b'IN-GAME SAVE'
    r=launch('--manage');assert r.returncode==0,(r.stderr,r.stdout)
    assert not (runtime/'next').exists()
    assert save.read_bytes()==b'IN-GAME SAVE'
    assert not list(root.rglob('SHOULD_NOT_RUN'))
    print('PASS old/new launcher, manager play/return, direct save preservation and no card script execution')
