import importlib.util,os,subprocess,sys,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
runtime=Path('/home/banana-builder/banana-v97-stage')
stage=Path('/home/banana-builder/banana-v98-stage')
launcher=repo/'system/rootfs/usr/lib/banana/nintendo-3ds/run-panvk.py'
spec=importlib.util.spec_from_file_location('run_panvk',launcher)
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
for board,size in [('rgds','640x480'),('rgds-plus','1024x768')]:
 clean=Path(tempfile.mkdtemp(prefix=board+'-ui-',dir=stage))
 data=clean/'data/banana';roms=clean/'data/roms';rom=roms/'3ds/Test.3ds'
 data.mkdir(parents=True);rom.parent.mkdir(parents=True);rom.write_bytes(b'\0'*1024)
 (data/'settings.conf').write_text('language = ko\n')
 profile=clean/'data/saves/3ds/SkullAzaharSA-b2'
 sentinel=profile/'Azahar/nand/keep.sav';sentinel.parent.mkdir(parents=True);sentinel.write_bytes(b'keep')
 system=clean/'systems.conf'
 system.write_text('[n3ds]\nname = Nintendo 3DS\nfolder = 3ds\next = 3ds\nalways = yes\nrun = /usr/libexec/banana/run-nintendo-3ds %ROM%\n')
 binary=repo/'build/ra-settings/banana-ui-arm64'
 env=dict(os.environ,BANANA_BOARD=board)
 args=['qemu-aarch64','-L',str(runtime/board/'root'),str(binary),'--assets',str(repo/'ui/assets/rnds'),'--data',str(data),'--roms',str(roms),'--systems',str(system),'--size',size,'--headless',str(clean/'menu-')]
 toggle=profile/'profiles'/(mod.rom_profile(str(rom))+'.list-reuse.conf')
 for key,expected in [('a','0'),('right','1')]:
  p=subprocess.run(args+['--script','lib 0 0; press x; press down; press '+key+'; shot reuse-'+expected],env=env,check=True,text=True,capture_output=True,timeout=60)
  print(p.stdout,p.stderr,flush=True)
  assert toggle.read_text().strip()=='list_reuse = '+expected
  effective={};mod.apply_stability(effective,str(rom),profile)
  assert effective['BANANA_3DS_LIST_REUSE']==expected
  assert sentinel.read_bytes()==b'keep'
 print('PASS X menu -> saved profile -> Azahar launcher',board,flush=True)
