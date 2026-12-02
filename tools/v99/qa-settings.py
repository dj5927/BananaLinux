from pathlib import Path
import os, sys, subprocess, json, tempfile

repo=Path(__file__).resolve().parents[2]
root=Path('/home/banana-builder/banana-v98-stage')
stage=Path('/home/banana-builder/banana-v99-stage')
binary=repo/'build/ra-settings/banana-ui-arm64'
libexec=repo/'system/rootfs/usr/libexec/banana'

for board,size in [('rgds','640x480'),('rgds-plus','1024x768')]:
  for system,engine,folder,ext in [('n3ds','3ds','3ds','3ds'),('psx','duck','psx','cue')]:
    clean=Path(tempfile.mkdtemp(prefix=board+'-'+engine+'-',dir=stage))
    data=clean/'data/banana';roms=clean/'data/roms';rom=roms/folder/('Test.'+ext)
    data.mkdir(parents=True);rom.parent.mkdir(parents=True)
    rom.write_bytes(b'\0'*1024 if engine=='3ds' else b'REM synthetic\n')
    cfg=data/'settings.conf';cfg.write_text('language = ko\ncore.psx = duckstation_sa\n')
    n3ds=clean/'data/saves/3ds/SkullAzaharSA-b2/Azahar/nand/keep.sav'
    n3ds.parent.mkdir(parents=True);n3ds.write_bytes(b'keep')
    table=clean/'systems.conf'
    table.write_text(f'[{system}]\nname = {system}\nfolder = {folder}\next = {ext}\nalways = yes\nrun = /bin/false %ROM%\n')
    helper=libexec/('sa-settings-'+engine+'.py')
    env=dict(os.environ,BANANA_BOARD=board,BANANA_RA_SETTINGS_SYNC='1',BANANA_TEST_DUCKSTATION='1',
             BANANA_SA_3DS_SETTINGS_HELPER=str(libexec/'sa-settings-3ds.py'),BANANA_SA_DUCK_SETTINGS_HELPER=str(libexec/'sa-settings-duck.py'),
             BANANA_DUCK_OPTIONS=str(root/board/'root/usr/share/banana/duckstation-options.tsv'))
    args=['qemu-aarch64','-L',str(root/board/'root'),str(binary),'--assets',str(repo/'ui/assets/rnds'),'--data',str(data),'--roms',str(roms),'--systems',str(table),'--size',size,'--headless',str(clean/'menu-')]
    def backend(scope):
      p=subprocess.run([sys.executable,str(helper),'view','--system',system,'--data',str(data)]+(['--game',str(rom)] if scope else []),env=env,text=True,capture_output=True,check=True,timeout=50)
      state=json.loads(p.stdout)
      assert state['ok'],state
      return state
    def drive(script):
      p=subprocess.run(args+['--script',script],env=env,check=True,text=True,capture_output=True,timeout=80)
      print(p.stdout,p.stderr,flush=True)
    menu='lib 0 0; press x; press up; press up; press a; wait 1500; '
    before=backend(True); defaults_before=backend(False)
    assert before['modified']==0
    assert len(before['options'])>15 and {'screen','audio','system'}.issubset({o['category'] for o in before['options']}),before
    drive(menu+'press right; shot unsaved')
    assert backend(True)['modified']==0,'Eager write: game'
    drive(menu+'press right; press start; wait 1500; shot saved')
    after=backend(True)
    assert after['modified']==1,(system,after)
    assert defaults_before==backend(False),'Game setting leaked into defaults'
    assert n3ds.read_bytes()==b'keep'
    base=('settingssection Emulators; settingskey emu_defaults.n3ds; ' if system=='n3ds' else
          'settingssection PlayStation defaults; settingskey duckstation_settings; ')
    base+='press a; wait 1500; '
    drive(base+'press right; shot defaults-unsaved')
    assert backend(False)==defaults_before,'Eager write: defaults'
    drive(base+'press right; press start; wait 1500; shot defaults-saved')
    assert backend(False)['modified']==1,(system,backend(False))
    assert backend(True)['modified']==1
    assert n3ds.read_bytes()==b'keep'
    print('PASS SA staged settings: X menu and defaults',board,system,flush=True)
