from pathlib import Path
import os,subprocess,importlib.util,json,shutil,sys
r=Path('/home/banana-builder/banana-v99-work')
out=r/'build/ra-settings'; root=out/('ui-fixture-'+('-'.join(sys.argv[1:]) or 'default'))
helper=r/'system/rootfs/usr/libexec/banana/ra-settings.py'
os.environ['RA_SETTINGS_HELPER']=str(helper)
spec=importlib.util.spec_from_file_location('fixture',r/'system/tests/ra-settings-test.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
cores=root/'usr/lib/libretro';cores.mkdir(parents=True,exist_ok=True)
(root/'fixture-core.c').write_text(m.CORE)
subprocess.run(['cc','-shared','-fPIC',str(root/'fixture-core.c'),'-o',str(cores/'snes9x_libretro.so')],check=True)
data=root/'data/banana';data.mkdir(parents=True,exist_ok=True)
(data/'settings.conf').write_text('ra_frontend = retroarch\nlanguage = ko\ncore.snes = snes9x\n')
(data/'emulator-defaults.conf').write_text('')
etc=root/'etc/banana';etc.mkdir(parents=True,exist_ok=True)
(etc/'settings.conf').write_text('ra_frontend = retroarch\nra_audio_latency = 64\n')
game=root/'data/roms/snes/same.sfc';game.parent.mkdir(parents=True,exist_ok=True);game.touch()
systems=root/'ui-systems.conf'
systems.write_text('[snes]\nname = Super Nintendo\next = sfc\nrun = /usr/libexec/banana/run-retroarch snes9x %ROM%\n')
env=dict(os.environ,BANANA_RA_ROOT=str(root),BANANA_RA_CORE_DIRS=str(cores),BANANA_RA_SETTINGS_HELPER=str(helper),BANANA_RA_SETTINGS_SYNC='1',BANANA_RA_UI_GAME=str(game),BANANA_DS_ROOT=str(root/'data'))
mode=sys.argv[1] if len(sys.argv)>1 else 'host'
size=sys.argv[2] if len(sys.argv)>2 else '640x480'
binary=[str(out/'banana-ui-host')] if mode=='host' else ['qemu-aarch64','-L','/home/banana-builder/banana-3ds-v94-stage/'+('rgds-plus' if size=='1024x768' else 'rgds')+'/root',str(out/'banana-ui-arm64')]
cmd=binary+['--assets',str(r/'ui/assets/rnds'),'--data',str(data),'--roms',str(game.parent.parent),'--systems',str(systems),'--size',size,'--headless',str(out/('native-'+mode+'-'+size+'-')),'--script','rasettingscheck; shot core; press b; press b; shot x-menu; settingssection Super Nintendo defaults; shot defaults']
print('headless native settings check',flush=True)
p=subprocess.run(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=90)
(out/('native-ui-check-'+mode+'-'+size+'.log')).write_text(p.stdout)
print(p.stdout[-10000:],flush=True)
print('exit',p.returncode,flush=True)
raise SystemExit(p.returncode)
