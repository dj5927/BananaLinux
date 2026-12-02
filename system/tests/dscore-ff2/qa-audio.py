from pathlib import Path
import subprocess,os,json,array,math
W=Path('/home/banana-builder/dscore-ff2');FW=W/'firmware';SRC=W/'source/dscore/src/frontend/sdl';OUT=W/'qa';OUT.mkdir(exist_ok=True)
BASE=W/'baseline/source';BASE.mkdir(exist_ok=True)
for n in ['audio.h','audio.cpp','banana_ff_clock.h','banana_ff_output.h']:
 (BASE/n).write_bytes(subprocess.check_output(['git','-C',str(W/'source'),'show','HEAD:dscore/src/frontend/sdl/'+n]))
driver=(FW/'system/tests/dscore-ff-audio-driver.cpp').read_text()
driver=driver.replace('const double speed=ff?actual:1.0;','const double speed=ff?(mode=="variable" ? (std::fmod(clock_us,600000.0)<300000.0 ? 0.8:1.9):actual):1.0;')
driver=driver.replace('#if defined(BASELINE)\n    audio.push(nds,ff);\n#else\n    audio.push(nds,mode=="uncapped",ff && mode!="uncapped"?2.0:0.0);\n#endif','#if defined(BASELINE)\n    audio.push(nds,mode=="uncapped",ff && mode!="uncapped"?2.0:0.0);\n#else\n    audio.push(nds,false,ff?(mode=="uncapped"?-1.0:2.0):0.0);\n#endif')
(OUT/'driver.cpp').write_text(driver)
flags=subprocess.check_output(['pkg-config','--cflags','sdl2'],text=True).split()
def run(a,**kw):return subprocess.run([str(x) for x in a],check=True,**kw)
modes=[('normal',1),('fast',2),('jitter',2),('slow',1.35),('transition',2),('uncapped',3),('variable',2)]
results={}
for tag,src in [('old95',BASE),('new',SRC)]:
 cmd=['g++','-std=c++17','-O2',*flags,'-I'+str(FW/'system/tests/dscore-audio-stub'),'-I'+str(src)]
 if tag=='old95':cmd+=['-DBASELINE']
 run(cmd+[OUT/'driver.cpp',src/'audio.cpp','-o',OUT/(tag+'-audio')])
 for mode,speed in modes:
  path=OUT/(tag+'-'+mode+'.pcm')
  p=run([OUT/(tag+'-audio'),mode,speed,12,path],capture_output=True,text=True)
  (OUT/(tag+'-'+mode+'.log')).write_text(p.stdout+p.stderr)
  pcm=array.array('h');pcm.frombytes(path.read_bytes());v=pcm[48000*2*3:48000*2*11:2]
  metrics={'zero_fraction':sum(x==0 for x in v)/len(v),'max_step':max(abs(b-a) for a,b in zip(v,v[1:])),'hz':sum(a<=0<b for a,b in zip(v,v[1:]))/(len(v)/48000),'stats':p.stdout.strip()}
  results.setdefault(mode,{})[tag]=metrics
assert (OUT/'old95-normal.pcm').read_bytes()==(OUT/'new-normal.pcm').read_bytes(),'ordinary playback changed'
for mode,speed in [('fast',2),('jitter',2),('slow',1.35),('uncapped',3)]:
 m=results[mode]['new'];assert abs(m['hz']-440*speed)<12,(mode,m)
 assert m['zero_fraction']<0.003,(mode,m);assert m['max_step']<5000,(mode,m)
 assert 'dropped=0 ' in m['stats'],(mode,m)
assert results['uncapped']['new']['max_step']<results['uncapped']['old95']['max_step']/2
assert results['variable']['new']['zero_fraction']<results['variable']['old95']['zero_fraction']/2,results['variable']
(OUT/'AUDIO-RESULTS.json').write_text(json.dumps(results,indent=2)+'\n');(OUT/'AUDIO-PASSED').write_text('normal byte-identical; capped/jitter/under-cap/unlimited continuous PCM; variable-load improvement\n')
print(json.dumps(results,indent=2),flush=True)
