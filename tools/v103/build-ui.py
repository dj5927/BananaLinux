from pathlib import Path
import subprocess,os,shutil,shlex,concurrent.futures
r=Path('/home/banana-builder/banana-v103-work');out=r/'build/ra-settings'
host=Path('/home/banana-builder/banana/output/rgds/host')
sysroot=host/'aarch64-buildroot-linux-gnu/sysroot'
env=dict(os.environ,PKG_CONFIG_SYSROOT_DIR=str(sysroot),PKG_CONFIG_LIBDIR=str(sysroot/'usr/lib/pkgconfig')+':'+str(sysroot/'usr/share/pkgconfig'))
inc=Path('/home/banana-builder/banana-rom-folders-v57/cross-include')
target=Path('/home/banana-builder/banana-3ds-v94-stage/rgds/root')
assert (inc/'zlib.h').exists()
flags='-Isrc -DBANANA_ALSA -I'+str(inc)+' -I'+str(inc/'freetype2')+' -I'+str(inc/'libdrm')+' -Ithird_party/rcheevos/include'
libs='-L'+str(target/'usr/lib')+' -Wl,-rpath-link,'+str(target/'usr/lib')+' -Wl,-rpath-link,'+str(target/'lib')+' -l:libfreetype.so.6 -l:libdrm.so.2 -l:libasound.so.2 -l:libz.so.1'
cmd=['make','-C',str(r/'ui'),'-B','-j4','banana-ui','CXX='+str(host/'bin/aarch64-linux-g++'),'CC='+str(host/'bin/aarch64-linux-gcc'),'PKG_CONFIG=true','UI_FLAGS='+flags,'UI_LIBS='+libs,'CXXFLAGS=-O2 -g0 -mcpu=cortex-a55']
# Build the normal Makefile target as individual translation units so a parallel
# cross-build and subsequent one-file fixes reuse the same compiler flags.
u=r/'ui';obj=out/'arm-objects';obj.mkdir(parents=True,exist_ok=True)
dry=subprocess.check_output(cmd[:3]+['-n']+cmd[3:],env=env,text=True)
lines=dry.splitlines()
for line in lines:
 if ' -c -o rc-obj/' in line or line.startswith('mkdir -p rc-obj/'):
  subprocess.run(line,shell=True,cwd=u,env=env,check=True)
line=next(line for line in lines if ' -o banana-ui ' in line)
args=shlex.split(line);stop=args.index('-o')
cc=args[:stop];inputs=args[stop+2:];sources=[x for x in inputs if x.endswith(('.c','.cpp'))]
headers=(list((u/'src').rglob('*.h'))+list((u/'rnds').rglob('*.h'))+
         [u/'Makefile',Path(__file__)])
header_stamp=max(x.stat().st_mtime_ns for x in headers)
def unit(src):
 dst=obj/(src.replace('/','_')+'.o')
 if not dst.is_file() or dst.stat().st_mtime_ns<max((u/src).stat().st_mtime_ns,header_stamp):
  q=subprocess.run(cc+['-c',src,'-o',str(dst)],cwd=u,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
  print(src,q.returncode,q.stdout[-2500:],flush=True)
  q.check_returncode()
 return src,str(dst)
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:objs=dict(pool.map(unit,sources))
result=out/'banana-ui-arm64'
subprocess.run(cc+['-o',str(result)+'.new']+[objs.get(x,x) for x in inputs],env=env,cwd=u,check=True)
Path(str(result)+'.new').replace(result)
print('ARM64 FRONTEND BUILD PASS',flush=True)
