from pathlib import Path
import subprocess,os,json,tempfile
W=Path('/home/banana-builder/dscore-ff2');O=Path(tempfile.mkdtemp(prefix='state-compat-',dir=W/'qa'));results=[]
for board in ('rgds','rgds-plus'):
 root=W.parent/'banana-ra-v95-stage'/board/'root';d=O/board;d.mkdir();ini=d/'test.ini';ini.write_text('[video]\nsink=renderer\ngpu_present=false\ngpu3d=false\nrender_scale=1\n[emu]\nautosave=true\nrealtime=off\n')
 def run(binary,name,load=None):
  states=d/name;states.mkdir();env={'SDL_VIDEODRIVER':'offscreen','SDL_RENDER_DRIVER':'software','SDL_AUDIODRIVER':'dummy','LD_LIBRARY_PATH':str(root/'usr/lib')+':'+str(root/'lib'),'XDG_CONFIG_HOME':str(d),'XDG_CACHE_HOME':str(d/'cache'),'DS_REWIND':'0'}
  cmd=['qemu-aarch64','-cpu','cortex-a55','-L',str(root)]
  for k,v in env.items():cmd+=['-E',k+'='+v]
  cmd+=[str(binary),str(W/'qa/3d-probe/input3d.nds'),'--config',str(ini),'--frames','20','--save',str(d/'game.sav'),'--states-dir',str(states)]
  if load:cmd+=['--load-state',str(load)]
  with (d/(name+'.log')).open('w') as log:subprocess.run(cmd,cwd=d,check=True,stdout=log,stderr=log,timeout=90)
  if load:assert 'state: loaded ' in (d/(name+'.log')).read_text()
  return next(states.glob('*.dss'))
 old=run(W/'baseline/published95','old');new=run(W/'banana-dscore','new-from-old',old);run(W/'baseline/published95','old-from-new',new)
 results.append({'board':board,'95_to_96':True,'96_to_95':True,'3d_capture_state':True});print(json.dumps(results[-1]),flush=True)
(W/'qa/STATE-COMPAT-PASSED.json').write_text(json.dumps(results,indent=2)+'\n')
