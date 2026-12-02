from pathlib import Path
import subprocess,os
W=Path('/home/banana-builder/dscore-ff2');SRC=W/'source/dscore/src/frontend/sdl';Q=W/'qa';FW=W/'firmware'
flags=subprocess.check_output(['pkg-config','--cflags','sdl2'],text=True).split();env={**os.environ,'ASAN_OPTIONS':'detect_leaks=1:halt_on_error=1','UBSAN_OPTIONS':'halt_on_error=1'}
for name,files,extra in [('audio',[Q/'driver.cpp',SRC/'audio.cpp'],flags+['-I'+str(FW/'system/tests/dscore-audio-stub')]),('queue',[FW/'system/tests/dscore-ff-queue-test.cpp'],[])]:
 exe=Q/('sanitized-'+name)
 subprocess.run(['g++','-std=c++17','-O1','-g','-fno-omit-frame-pointer','-fsanitize=address,undefined','-pthread','-I'+str(SRC),*extra,*map(str,files),'-o',str(exe)],check=True)
 jobs=[[]] if name=='queue' else [[m,'3','3',str(Q/('san-'+m+'.pcm'))] for m in ('uncapped','variable','transition')]
 for args in jobs:
  p=subprocess.run([str(exe),*args],env=env,check=True,capture_output=True,text=True);print(name,args[:1],p.stdout.strip(),flush=True)
(Q/'SANITIZERS-PASSED').write_text('Actual audio path/callback edges and queue/clock under ASan+UBSan passed\n')
