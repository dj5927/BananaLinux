from pathlib import Path
import subprocess
W=Path('/home/banana-builder/dscore-ff2');S=W/'source/dscore/src/frontend/sdl';Q=W/'qa';Q.mkdir(exist_ok=True)
flags=subprocess.check_output(['pkg-config','--cflags','sdl2'],text=True).split()
for compiler,tag in [('g++','host'),('aarch64-linux-gnu-g++','arm64')]:
 subprocess.run([compiler,'-O2','-std=c++17',*flags,'-I'+str(S),'-I'+str(W/'source/dscore/src'),str(W/'qa-scheduling.cpp'),'-pthread','-o',str(Q/('scheduling-'+tag))],check=True)
 cmd=[str(Q/('scheduling-'+tag))]
 if tag=='arm64':cmd=['qemu-aarch64','-L','/home/banana-builder/banana-ra-v95-stage/rgds/root',*cmd]
 p=subprocess.run(cmd,check=True,capture_output=True,text=True);(Q/('scheduling-'+tag+'.log')).write_text(p.stdout+p.stderr);print(tag,p.stdout,flush=True)
(Q/'SCHEDULING-PASSED').write_text('actual FF scheduling helper, host and ARM64 policy/error behavior\n')
