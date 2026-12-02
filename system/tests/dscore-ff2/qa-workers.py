from pathlib import Path
import subprocess,os
W=Path('/home/banana-builder/dscore-ff2');S=W/'source/dscore/src';Q=W/'qa'
for compiler,tag,extra in [('g++','host',[]),('aarch64-linux-gnu-g++','arm64',[]),('g++','sanitized',['-g','-fsanitize=address,undefined','-fno-omit-frame-pointer'])]:
 exe=Q/('workers-'+tag)
 subprocess.run([compiler,'-std=c++17','-O1','-pthread',*extra,'-I'+str(S),str(W/'qa-workers.cpp'),str(S/'core/host_cores.cpp'),'-o',str(exe)],check=True)
 cmd=[str(exe)] if tag!='arm64' else ['qemu-aarch64','-L','/home/banana-builder/banana-ra-v95-stage/rgds/root',str(exe)]
 p=subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=45,env={**os.environ,'ASAN_OPTIONS':'detect_leaks=1:halt_on_error=1','UBSAN_OPTIONS':'halt_on_error=1'})
 (Q/('workers-'+tag+'.log')).write_text(p.stdout+p.stderr);print(tag,p.stdout.strip(),flush=True)
(Q/'WORKERS-PASSED').write_text('host/ARM64/ASan+UBSan worker priority, lifetime and isolation passed\n')
