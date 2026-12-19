"""No game data is needed: the launcher validates a synthetic ELF and stub path."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import tomllib
HERE=Path(__file__).resolve().parent.parent
HELPER=HERE/'rootfs/usr/libexec/banana/sa-settings-pocket-native.py'
ID='0004000000123400'
def fixture(root):
    kit=root/'roms/3ds/Pocket Native'
    game=kit/'games'/ID
    roms=kit/'roms'
    game.mkdir(parents=True)
    roms.mkdir()
    (roms/(ID+'.3ds')).write_bytes(bytes(512))
    h=bytearray(0x200); h[:7]=b'\x7fELF\x02\x01\x01'
    struct.pack_into('<HHIQQQIHHHHHH',h,16,3,183,1,0,64,0,0,64,56,2,0,0,0)
    struct.pack_into('<IIQQQQQQ',h,64,1,5,0,0x10000,0,len(h),len(h),0x1000)
    struct.pack_into('<IIQQQQQQ',h,120,2,4,0x180,0x10180,0,16,16,8)
    (game/'title.so').write_bytes(h)
    entry=kit/'Fixture $.sh'
    entry.write_text('#!/bin/sh\ntouch SHOULD_NOT_RUN\nexec "$d/engine/run" '+ID+'\n')
    return kit,entry
def checks(tmp):
    kit,entry=fixture(tmp)
    gamepath=kit/'saves'/ID/'settings.toml'
    globalpath=kit/'config/settings.toml'
    prof=tmp/'profiles'/ID;prof.mkdir(parents=True)
    (prof/'profile.toml').write_text('name="Fixture"\n[advanced]\nprewarm=false\nstand_ins=true\n[[option]]\nname="Lighting mode"\ndefault=true\n')
    other=kit/'saves/another-title'
    other.mkdir(parents=True)
    save=other/'save.bin';save.write_bytes(b'KEEP')
    def run(action='view',delta=None,common=False,ok=True,reset=False,standalone=False,language='ko',raw=False):
        args=[sys.executable,str(HELPER),action,'--system','3ds_native','--data',str(tmp/'data'),'--language',language]
        if not standalone: args+=['--game',str(entry)]
        if common: args+=['--pocket-global']
        if delta is not None: args+=['--edits',json.dumps({'reset':reset,'values':delta})]
        r=subprocess.run(args,capture_output=True,text=True,env={**os.environ,'BANANA_POCKET_PROFILES':str(prof.parent),'BANANA_ROMS':str(tmp/'roms')},timeout=5)
        d=json.loads(r.stdout)
        assert d['ok']==ok,(r.stdout,r.stderr)
        return {item['key']:item if raw else item['current'] for item in d.get('options',[])}
    for scope, field, value in ((True, 'left_stick', 'CirclePad'),
                                (True, 'screens.filter', 'Scanlines'),
                                (False, 'region', '5')):
        ko=run(common=scope,language='ko',raw=True)[field]
        en=run(common=scope,language='en',raw=True)[field]
        assert ko['label']!=en['label'] and dict(ko['values'])[value]!=dict(en['values'])[value]
        assert dict(ko['values']).keys()==dict(en['values']).keys()
    g=run(common=True)
    assert g['screens.layout']=='BigTop' and g['resolution']=='1.0'
    assert run(standalone=True)['screens.layout']=='BigTop'
    p=run()
    assert p['advanced.prewarm']=='off' and p['options.Lighting mode']=='on'
    assert not globalpath.exists() and not gamepath.exists()
    run('batch',{'screens.layout':'TopOnly','mapping.A':'Y','frame_cap':'60'},common=True)
    run('batch',{'shortcuts.Fps':'FN+X'},common=True)
    before_shortcut=globalpath.read_bytes()
    run('batch',{'shortcuts.FastForward':'FN+X'},common=True,ok=False)
    assert globalpath.read_bytes()==before_shortcut
    assert run(common=True)['shortcuts.Fps']=='FN+X'
    p=run()
    assert p['screens.layout']=='TopOnly' and p['buttons.A']=='Y' and p['frame_cap']=='60'
    run('batch',{'advanced.prewarm':'on','buttons.A':'B','screens.layout':'Hybrid','language':'7','options.Lighting mode':'off'})
    d=tomllib.loads(gamepath.read_text())
    assert d['advanced']['stand_ins'] and d['advanced']['prewarm'] and d['buttons']['A']=='B'
    assert d['screens']['layout']=='Hybrid' and d['language']==7 and not d['options']['Lighting mode']
    assert run(common=True)['screens.layout']=='TopOnly'
    with gamepath.open('a') as f:f.write('unknown_value={preserve=[1,2,3]}\n')
    before=gamepath.read_bytes()
    run('batch',{'advanced.prewarm':'poison','language':'0'},ok=False)
    assert gamepath.read_bytes()==before
    run('batch',{},reset=True)
    d=tomllib.loads(gamepath.read_text())
    assert d=={'unknown_value':{'preserve':[1,2,3]}},d
    assert run()['advanced.prewarm']=='off' and run()['screens.layout']=='TopOnly'
    assert save.read_bytes()==b'KEEP' and not list(kit.rglob('SHOULD_NOT_RUN'))
    gamepath.write_text('invalid [\n')
    run('batch',{'frame_cap':'30'},ok=False)
    assert gamepath.read_text()=='invalid [\n'
    print('PASS helper: scope inheritance, config round-trip, profile options, mappings, batch reject, selective reset, save unaffected')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--fixture',type=Path)
    a=p.parse_args()
    if a.fixture: print(fixture(a.fixture)[1])
    else:
        with tempfile.TemporaryDirectory(prefix='pocket-settings-') as work: checks(Path(work))
