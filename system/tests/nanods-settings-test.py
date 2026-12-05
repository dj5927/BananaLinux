import json,os,pathlib,subprocess,sys,tempfile,zipfile
fw=pathlib.Path(__file__).resolve().parents[2]
lib=fw/'system/rootfs/usr/libexec/banana'
share=fw/'system/rootfs/usr/share/banana/nanods'
with tempfile.TemporaryDirectory(prefix='nanods-settings-') as name:
    t=pathlib.Path(name); data=t/'banana';data.mkdir()
    game=t/'roms/한글 게임.nds';other=t/'other'/game.name
    for file in (game,other):
        file.parent.mkdir();file.write_bytes(bytes(512))
    args=[sys.executable,str(lib/'sa-settings-nanods.py')]
    env={**os.environ,'BANANA_NANODS_SHARE':str(share)}
    def cmd(action,rom='',edit=None):
        p=[*args,action,'--data',str(data)]
        if rom:p+=['--game',str(rom)]
        if edit is not None:p+=['--edits',json.dumps(edit)]
        return subprocess.check_output(p,env=env,text=True)
    def row(key,rom=''):
        return next(r for r in json.loads(cmd('view',rom))['options'] if r['key']==key)
    assert len(json.loads(cmd('view'))['options'])==30
    assert row('audio.ff_pitch_lock')['current']=='true'
    cmd('batch',edit={'values':{'video.render_scale':'3','pad.a':'x'}})
    assert row('video.render_scale',game)['current']=='3'
    cmd('batch',game,{'values':{'video.render_scale':'4','video.gpu3d':'false','audio.ff_pitch_lock':'false','pad.a':'b'}})
    profile=pathlib.Path(cmd('profile',game).strip())
    assert profile!=pathlib.Path(cmd('profile',other).strip())
    assert row('video.render_scale',game)['current']=='4' and row('video.render_scale',other)['current']=='3'
    assert row('pad.a',game)['current']=='b' and row('pad.a',other)['current']=='x'
    failed=subprocess.run(args+['batch','--data',str(data),'--edits','{"values":{"emu.ff_speed":"99"}}'],env=env,stdout=subprocess.PIPE)
    assert failed.returncode==1
    launch=t/'launch';launch.mkdir()
    for file in ('run-nanods','sa-settings-nanods.py','nds-unpack','nds-zip.py'):
        (launch/file).write_bytes((lib/file).read_bytes());(launch/file).chmod(0o755)
    for app in ('run-bananads','run-drastic','nanods-runtime'):
        file=launch/app
        file.write_text('#!/bin/sh\nprintf "%s|%s\\n" "\u0024{0##*/}" "\u0024{BANANA_NANODS_PROFILE:-}"\n')
        file.chmod(0o755)
    engine=t/'engine';engine.touch();engine.chmod(0o755)
    env.update(BANANA_NDS_ZIP_HELPER=str(launch/'nds-zip.py'),BANANA_NANODS_LAUNCHERS=str(launch),BANANA_NDS_LAUNCHERS=str(launch),BANANA_NANODS_BIN=str(engine),BANANA_NDS_CONFIG_DIR=str(data))
    (data/'settings.conf').write_text('nds_emulator = nanods\n')
    def start(file):return subprocess.check_output(['sh',str(lib/'run-nds'),str(file)],env=env,text=True).strip()
    assert json.loads(cmd('view',str(game)))['name']=='Nano DS'
    assert start(game)=='nanods-runtime|'+str(profile)
    archive=game.with_suffix('.zip')
    with zipfile.ZipFile(archive,'w') as z: z.write(game,'nested/game.nds')
    assert start(archive)=='nanods-runtime|'+cmd('profile',str(archive)).strip()
    assert (data/'emulators/nanods/cache/unpacked'/game.name).read_bytes()==game.read_bytes()
    (data/'settings.conf').write_text('language = ko\n')
    assert start(game)=='run-bananads|'
    (data/'settings.conf').write_text('nds_emulator = nanods\n')
    (data/'nds-per-game.conf').write_text(game.name+' = superdrastic\n',encoding='utf-8')
    assert start(game)=='run-drastic|'
    (data/'nds-per-game.conf').unlink()
    dsi=t/'foo.nds'; b=bytearray(512);b[18]=3;dsi.write_bytes(b)
    assert start(dsi)=='run-bananads|'
    engine.chmod(0o644);assert start(game)=='run-bananads|'
    cmd('batch',game,{'reset':True})
    assert not row('video.render_scale',game)['own'] and row('video.render_scale',game)['current']=='3'
    assert row('video.render_scale')['current']=='3'
print('PASS: 30 options, inherited defaults, per-ROM Unicode paths, button controls, reset and fallback routes')
