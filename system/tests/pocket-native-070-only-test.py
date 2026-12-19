"""The normal launcher executes the bundled engine path, not either SD launcher."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('fixture',here/'pocket-native-settings-test.py')
fixture=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
launcher=here.parent/'rootfs/usr/libexec/banana/native3ds_launcher.py'
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    kit,entry=fixture.fixture(root)
    runtime=root/'runtime'
    runtime.mkdir()
    engine=runtime/'pocket-native'
    engine.write_text('#!/bin/sh\nprintf "engine=%s\\n" "$BANANA_POCKET_PAUSE"\nprintf "arg=%s\\n" "$1"\n')
    engine.chmod(0o755)
    env=os.environ|{'BANANA_NATIVE_RUNTIME_070':str(runtime),'BANANA_NATIVE_RUN':str(root/'run')}
    def go(target):return subprocess.run([sys.executable,str(launcher),str(target)],env=env,capture_output=True,timeout=8)
    old=root/'roms/3DS_NATIVE/Legacy'
    old.mkdir(parents=True)
    (old/'data').mkdir()
    save=old/'data/save.bin';save.write_bytes(b'never modify')
    (old/'game.3ds').write_bytes((kit/'roms'/f'{fixture.ID}.3ds').read_bytes())
    (old/'title.so').write_bytes((kit/'games'/fixture.ID/'title.so').read_bytes())
    assert go(old).returncode!=0
    old_shell=kit/'Old.sh'
    old_shell.write_text('touch SHOULD_NOT_RUN\nexec "$(dirname "$0")/pocket-native/run.sh" "0004000000123400"\n')
    assert go(old_shell).returncode!=0
    assert save.read_bytes()==b'never modify'
    result=go(entry)
    assert result.returncode==0,result.stderr
    log=(kit/'saves'/fixture.ID/'log.txt').read_text()
    assert 'Pocket Native 0.7.0' in log and 'engine=' in log and 'arg='+str(kit/'roms'/f'{fixture.ID}.3ds') in log
    assert not list(root.rglob('SHOULD_NOT_RUN'))
    print('PASS legacy folder and script refused; 0.7.0 ARM64 route, actual loader entry, preserves all old saves')
