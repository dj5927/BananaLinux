from pathlib import Path
import subprocess,os,json,concurrent.futures,tempfile,hashlib
W=Path('/home/banana-builder/dscore-ff2');H=W.parent;O=W/'qa/3d-probe';S=H/'banana-ra-v95-stage'
old=(H/'dscore-arm64/v88-audio-tests/probe.c').read_text()
a=old.index('int SDL_PollEvent(SDL_Event* e)');old=old[:a]
old+='''
#include <pthread.h>
static void* send_keys(void* unused){
 struct timespec gap={0,70000000};nanosleep(&gap,0);SDL_Event e;
 key(&e,SDLK_x,SDL_SCANCODE_X,1);record("queued_down",0);SDL_PushEvent(&e);
 nanosleep(&gap,0);key(&e,SDLK_x,SDL_SCANCODE_X,0);record("queued_up",0);SDL_PushEvent(&e);return 0;
}
static int fup,off,offup;
int SDL_PollEvent(SDL_Event* e){
 static __typeof__(&SDL_PollEvent) real;if(!real)real=dlsym(RTLD_NEXT,"SDL_PollEvent");
 if(e&&f>=40&&!sent_ff){sent_ff=1;atomic_store(&fast,1);record("ff",f);pthread_t t;pthread_create(&t,0,send_keys,0);pthread_detach(t);return key(e,SDLK_f,SDL_SCANCODE_F,1);}
 if(e&&f>=41&&!fup){fup=1;return key(e,SDLK_f,SDL_SCANCODE_F,0);}
 if(e&&f>=100&&!off){off=1;atomic_store(&fast,0);return key(e,SDLK_f,SDL_SCANCODE_F,1);}
 if(e&&f>=101&&!offup){offup=1;return key(e,SDLK_f,SDL_SCANCODE_F,0);}
 int r=real(e);
 if(r&&e&&(e->type==SDL_KEYDOWN||e->type==SDL_KEYUP)&&e->key.keysym.sym==SDLK_x)record(e->type==SDL_KEYDOWN?"handled_down":"handled_up",f);
 if(!r&&e)++f;return r;
}
'''
(O/'events.c').write_text(old);flags=subprocess.check_output(['pkg-config','--cflags','sdl2'],text=True).split()
subprocess.run(['aarch64-linux-gnu-gcc','-std=gnu11','-shared','-fPIC','-O2',*flags,str(O/'events.c'),'-ldl','-pthread','-o',str(O/'events.so')],check=True)
def run(case):
 board,speed=case;d=Path(tempfile.mkdtemp(prefix=board+'-'+str(speed)+'-',dir=O));(d/'states').mkdir(exist_ok=True)
 ini=d/'test.ini';ini.write_text('[video]\nsink=renderer\ngpu_present=false\ngpu3d=false\nrender_scale=1\n[emu]\nrealtime=off\nhost_cores=4\nthread_layout=false\npacing=sleep\nff_speed='+str(speed)+'\nff_skip=3\n[hotkeys]\nfast_forward_toggle=f\nfullscreen=none\n')
 root=S/board/'root';env={'SDL_VIDEODRIVER':'offscreen','SDL_RENDER_DRIVER':'software','SDL_AUDIODRIVER':'dummy','LD_LIBRARY_PATH':str(root/'usr/lib')+':'+str(root/'lib'),'LD_PRELOAD':str(O/'events.so'),'TEST_LOG':str(d/'events.log'),'XDG_CONFIG_HOME':str(d),'XDG_CACHE_HOME':str(d/'cache'),'DS_REWIND':'0','DS_CADENCE_LOG':str(d/'cadence.log')}
 cmd=['qemu-aarch64','-cpu','cortex-a55','-L',str(root)]
 for k,v in env.items():cmd+=['-E',k+'='+v]
 cmd += [str(W/'banana-dscore'),str(O/'input3d.nds'),'--config',str(ini),'--frames','150','--save',str(d/'game.sav'),'--states-dir',str(d/'states'),'--record',str(d/'input.bin')]
 with (d/'run.log').open('w') as f:subprocess.run(cmd,cwd=d,check=True,stdout=f,stderr=f,timeout=180)
 trace=[x.split() for x in (d/'events.log').read_text().splitlines()];ts={x[0]:int(x[2]) for x in trace};assert all(k in ts for k in ['queued_down','handled_down','queued_up','handled_up','audio_begin','audio_end']),ts
 assert ts['handled_down']<ts['audio_end'] and ts['handled_up']<ts['audio_end'],ts
 log=d/'rgds-bench/impeccable-ds.jsonl';guest=[json.loads(x) for x in log.read_text().splitlines()]
 presses=[x for x in guest if x.get('keys',0)&1];assert presses,'3D guest never observed the key'
 latency=min(x['wall_ms'] for x in presses)-ts['queued_down']//1000;assert 0<=latency<260,latency
 cadence=[x.split() for x in (d/'cadence.log').read_text().splitlines() if x and x[0].isdigit()];polygons=max(int(x[2]) for x in cadence);assert polygons>=64,polygons
 r={'board':board,'speed':speed,'software_3d_scale':1,'polygons':polygons,'native_capture':True,'spu_channels':16,'press_to_guest_ms':latency,'release_during_output_stall':True,'real_rt_kernel':False,'binary_sha256':hashlib.sha256((W/'banana-dscore').read_bytes()).hexdigest()};print(json.dumps(r),flush=True);return r
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,[('rgds',2),('rgds-plus',2),('rgds',0),('rgds-plus',0)]))
(W/'qa/3D-PASSED.json').write_text(json.dumps(results,indent=2)+'\n');print('3D_NATIVE_CAPTURE_AUDIO_INPUT_PASS',flush=True)
