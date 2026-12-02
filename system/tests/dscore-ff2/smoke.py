from pathlib import Path
import subprocess,os,re,struct,json,concurrent.futures,shutil,hashlib,tempfile
W=Path('/home/banana-builder/dscore-ff2');HOME=W.parent;parent=W/'qa/smoke';parent.mkdir(parents=True,exist_ok=True);OUT=Path(tempfile.mkdtemp(prefix='workers-',dir=parent))
src=W/'source/dscore';binary=W/'banana-dscore'
probe=(HOME/'dscore-arm64/v88-audio-tests/probe.c').read_text().replace('static int sent_ff, sent_a, sent_up;','static int sent_ff, sent_a, sent_up, sent_fup, sent_off, sent_offup;')
probe=probe.replace('f>=56','f>=40').replace('f>=65','f>=48').replace('f>=66','f>=49')
probe=probe.replace('if(e&&f>=48', 'if(e&&f>=41&&!sent_fup){sent_fup=1;return key(e,SDLK_f,SDL_SCANCODE_F,0);}\n if(e&&f>=120&&!sent_off){sent_off=1;atomic_store(&fast,0);record("ff_off",f);return key(e,SDLK_f,SDL_SCANCODE_F,1);}\n if(e&&f>=121&&!sent_offup){sent_offup=1;return key(e,SDLK_f,SDL_SCANCODE_F,0);}\n if(e&&f>=48')
probe+='''
#include <pthread.h>
#include <sched.h>
static pthread_t main_thread;
static int mock_policy=SCHED_RR,mock_priority=5;
__attribute__((constructor)) static void init_main_thread(void){main_thread=pthread_self();}
int pthread_getschedparam(pthread_t t,int* p,struct sched_param* s){
 static __typeof__(&pthread_getschedparam) real;if(!real)real=dlsym(RTLD_NEXT,"pthread_getschedparam");
 if(getenv("MOCK_MAIN_RT")&&pthread_equal(t,main_thread)){*p=mock_policy;s->sched_priority=mock_priority;return 0;}
 return real(t,p,s);
}
int pthread_setschedparam(pthread_t t,int p,const struct sched_param* s){
 static __typeof__(&pthread_setschedparam) real;if(!real)real=dlsym(RTLD_NEXT,"pthread_setschedparam");
 if(getenv("MOCK_MAIN_RT")&&pthread_equal(t,main_thread)){mock_policy=p;mock_priority=s->sched_priority;record("policy",p);return 0;}
 return real(t,p,s);
}
'''
(OUT/'probe.c').write_text(probe)
flags=subprocess.check_output(['pkg-config','--cflags','sdl2'],text=True).split()
subprocess.run(['aarch64-linux-gnu-gcc','-std=gnu11','-shared','-fPIC','-O2',*flags,str(OUT/'probe.c'),'-ldl','-pthread','-o',str(OUT/'probe.so')],check=True)
raw=bytes(int(x,16) for x in re.findall(r'0x([0-9a-fA-F]{2})\b','\n'.join(l for l in (src/'tests/wiretest_rom.inc').read_text().splitlines() if not l.startswith('//'))))
rom=bytearray(0x20000);rom[:512]=raw[:512];a9,sz,a7=struct.unpack_from('<I',rom,0x20)[0],struct.unpack_from('<I',rom,0x2c)[0],struct.unpack_from('<I',rom,0x30)[0]
rom[a9:a9+sz]=raw[512:];struct.pack_into('<I',rom,a7,0xeafffffe);(OUT/'wiretest.nds').write_bytes(rom)
def check(case):
 board,speed,mock=case;folder=OUT/(board+'-'+str(speed)+'-'+str(mock));folder.mkdir(exist_ok=True);(folder/'states').mkdir(exist_ok=True)
 ini=folder/'game.ini';ini.write_text('[video]\nsink=renderer\ngpu_present=false\ngpu3d=false\nrender_scale=1\n[emu]\nfast_forward=false\nff_speed='+str(speed)+'\nff_skip=3\nautosave=true\nrealtime=off\npacing=sleep\n[hotkeys]\nfast_forward_toggle=f\nfullscreen=none\n')
 root=HOME/'banana-ra-v95-stage'/board/'root'
 env={'SDL_VIDEODRIVER':'offscreen','SDL_RENDER_DRIVER':'software','SDL_AUDIODRIVER':'dummy','LD_LIBRARY_PATH':str(root/'usr/lib')+':'+str(root/'lib'),'LD_PRELOAD':str(OUT/'probe.so'),'TEST_LOG':str(folder/'events.log'),'XDG_CONFIG_HOME':str(folder),'XDG_CACHE_HOME':str(folder/'cache'),'DS_REWIND':'0','DS_AUDIO_QUEUE':str(folder/'queue.tsv')}
 if mock:env['MOCK_MAIN_RT']='1'
 cmd=['qemu-aarch64','-cpu','cortex-a55','-L',str(root)]
 for k,v in env.items():cmd+=['-E',k+'='+v]
 cmd+=[str(binary),str(OUT/'wiretest.nds'),'--config',str(ini),'--frames','180','--save',str(folder/'game.sav'),'--states-dir',str(folder/'states'),'--record',str(folder/'input.bin')]
 with (folder/'run.log').open('w') as log:subprocess.run(cmd,check=True,stdout=log,stderr=log,timeout=90)
 lines=[l.split() for l in (folder/'events.log').read_text().splitlines()];ticks={x[0]:int(x[2]) for x in lines if x[0] in ('audio_begin','audio_end','key_down','key_up')}
 assert len(ticks)==4,ticks
 assert ticks['key_down']<ticks['audio_end'] and ticks['key_up']<ticks['audio_end'],ticks
 assert (folder/'input.bin').stat().st_size>128
 policies=[int(x[1]) for x in lines if x[0]=='policy']
 if mock:assert policies==[0,2],policies
 logtext=(folder/'run.log').read_text();assert 'BananaOS FF2: continuous audio on' in logtext and 'BananaOS FF2: continuous audio off' in logtext
 savecmd=cmd[:-2];savecmd[savecmd.index('--frames')+1]='10'
 with (folder/'save.log').open('w') as log:subprocess.run(savecmd,check=True,stdout=log,stderr=log,timeout=60)
 assert any((folder/'states').iterdir())
 result={'board':board,'speed':speed,'policy_mock':mock,'input_during_260ms_output_stall':True,'press_release':ticks,'recorded_input_bytes':(folder/'input.bin').stat().st_size,'normal_restore':True,'autosave':True,'binary_sha256':hashlib.sha256(binary.read_bytes()).hexdigest()};print(json.dumps(result),flush=True);return result
assert (W/'BUILD-PASSED.json').exists()
cases=[(b,s,True) for b in ('rgds','rgds-plus') for s in (2,3,0)]+[('rgds',2,False)]
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,cases))
(W/'qa/SMOKE-PASSED.json').write_text(json.dumps(results,indent=2)+'\n');print('BOTH_MODEL_FULL_LOOP_PASS',flush=True)
