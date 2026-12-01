#!/usr/bin/env python3
"""Mocks the real module lease; never inserts/removes drivers on the test host."""
from pathlib import Path
import os,runpy,sys,tempfile
lib=Path(__file__).resolve().parent.parent/'rootfs/usr/libexec/banana'
sys.path.insert(0,str(lib))
m=runpy.run_path(str(lib/'dscore-gpu.py'))
with tempfile.TemporaryDirectory() as folder:
 t=Path(folder); rom=t/'Game.nds'; rom.write_bytes(b'0'*12+b'ABCD')
 d=t/'xdg'; conf=d/'dsperate/dsperate.ini'; games=conf.parent/'games'; games.mkdir(parents=True)
 os.environ['XDG_CONFIG_HOME']=str(d)
 assert m['settings'](conf,rom,d)==(True,'2',True)
 def value(v): conf.write_text('[video]\ngpu3d = '+v+'\nrender_scale=2\nrga_scaling=false\n')
 value('true')
 (games/'ABCD.ini').write_text('[video]\ngpu3d=false\n')
 assert m['settings'](conf,rom,d)==(False,'2',False)
 (games/'Game.ini').write_text('[video]\ngpu3d=true # note\nrender_scale=4\n')
 assert m['settings'](conf,rom,d)==(True,'4',False)
 (games/'ABCD.ini').unlink();(games/'Game.ini').unlink()
 events=[]
 class Driver:
  def __init__(self,data,key,note,log,run_dir): self.log=log; events.append('lock')
  def start(self,env,stopped): assert self.driver=='mali'; events.append('mali'); return env
  def close(self): assert not self.log.closed; events.append('restore')
 class Child:
  def __init__(self,rc):self.rc=rc
  def poll(self):return self.rc
 def spawn(cmd,env):
  events.append(env['BANANA_DSCORE_GPU_ACTIVE'])
  if env['DS_GPU3D']=='1': return Child(76)
  return Child(0)
 assert m['session']('/mock/dscore',str(rom),[],conf,run_dir=t,gpu_factory=Driver,spawn=spawn)==0
 assert events==['lock','mali','mali','restore','fallback'],events
 events.clear()
 def switch(cmd,env):
  events.append(env['BANANA_DSCORE_GPU_ACTIVE'])
  if env['DS_GPU3D']=='1':
   Path(env['BANANA_DSCORE_VK_READY']).write_text('ready')
   value('false')
   return Child(75)
  return Child(0)
 value('true')
 assert m['session']('/mock/dscore',str(rom),[],conf,run_dir=t,gpu_factory=Driver,spawn=switch)==0
 assert events==['lock','mali','mali','restore','panfrost'],events
 events.clear()
 def no_relaunch(cmd,env):
  Path(env['BANANA_DSCORE_VK_READY']).write_text('ready')
  return Child(-11)
 value('true')
 assert m['session']('/mock/dscore',str(rom),[],conf,run_dir=t,gpu_factory=Driver,spawn=no_relaunch)==139
 assert events==['lock','mali','restore'],events
 print('DSCORE_RENDERER_LEASE_TEST_PASS')
