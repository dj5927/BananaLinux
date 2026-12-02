from pathlib import Path
import os,subprocess,json
r=Path('/home/banana-builder/banana-3ds-v94-stage/rgds/root')
w=Path('/home/banana-builder/banana-ra-settings-work')
out=w/'build/ra-settings'
out.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,PYTHONHOME=str(r/'usr'))
cmd=['qemu-aarch64','-L',str(r),str(r/'usr/bin/python3')]
print('Python',subprocess.run(cmd+['--version'],env=env,capture_output=True,text=True,timeout=15),flush=True)
failed=[]
for core in sorted(p.name.removesuffix('_libretro.so') for p in (r/'usr/lib/libretro').glob('*_libretro.so')):
 p=out/(core+'.json')
 c=cmd+[str(w/'system/rootfs/usr/libexec/banana/ra-settings.py'),'probe','--core',str(r/'usr/lib/libretro'/(core+'_libretro.so')),'--output',str(p),'--language','ko']
 run=subprocess.run(c,env=env,capture_output=True,text=True,timeout=20)
 print(core,run.returncode,run.stderr[-2000:],flush=True)
 if run.returncode==0:
  d=json.loads(p.read_text()); print(d['name'],len(d['options']),flush=True)
 else: failed.append(core)
print('failed cores:',failed,flush=True)
raise SystemExit(bool(failed))
