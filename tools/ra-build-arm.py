from pathlib import Path
import subprocess,os,shutil
r=Path('/home/banana-builder/banana-ra-settings-work');out=r/'build/ra-settings'
host=Path('/home/banana-builder/banana/output/rgds/host')
sysroot=host/'aarch64-buildroot-linux-gnu/sysroot'
env=dict(os.environ,PKG_CONFIG_SYSROOT_DIR=str(sysroot),PKG_CONFIG_LIBDIR=str(sysroot/'usr/lib/pkgconfig')+':'+str(sysroot/'usr/share/pkgconfig'))
inc=Path('/home/banana-builder/banana-rom-folders-v57/cross-include')
target=Path('/home/banana-builder/banana-3ds-v94-stage/rgds/root')
assert (inc/'zlib.h').exists()
flags='-Isrc -DBANANA_ALSA -I'+str(inc)+' -I'+str(inc/'freetype2')+' -I'+str(inc/'libdrm')+' -Ithird_party/rcheevos/include'
libs='-L'+str(target/'usr/lib')+' -Wl,-rpath-link,'+str(target/'usr/lib')+' -Wl,-rpath-link,'+str(target/'lib')+' -l:libfreetype.so.6 -l:libdrm.so.2 -l:libasound.so.2 -l:libz.so.1'
cmd=['make','-C',str(r/'ui'),'-B','-j4','banana-ui','CXX='+str(host/'bin/aarch64-linux-g++'),'CC='+str(host/'bin/aarch64-linux-gcc'),'PKG_CONFIG=true','UI_FLAGS='+flags,'UI_LIBS='+libs,'CXXFLAGS=-O2 -g0 -mcpu=cortex-a55']
with (out/'arm-build.log').open('w') as f:p=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT)
print('arm build:',p.returncode,flush=True)
print((out/'arm-build.log').read_text()[-5000:],flush=True)
if not p.returncode:shutil.copy2(r/'ui/banana-ui',out/'banana-ui-arm64')
raise SystemExit(p.returncode)
