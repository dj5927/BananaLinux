from pathlib import Path
import subprocess,os,json,hashlib,shutil,time
W=Path('/home/banana-builder/dscore-ff2');SRC=W/'source/dscore';OUT=W/'build';FW=W/'firmware'
env={**os.environ,'PKG_CONFIG_LIBDIR':'/usr/lib/aarch64-linux-gnu/pkgconfig:/usr/share/pkgconfig'}
subprocess.run(['python3',str(FW/'buildroot/package/banana-dscore/install_spirv.py'),str(SRC),str(FW/'buildroot/package/banana-dscore/vulkan-spirv.json')],check=True)
args=['cmake','-S',str(SRC),'-B',str(OUT),'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_SYSTEM_NAME=Linux','-DCMAKE_SYSTEM_PROCESSOR=aarch64','-DCMAKE_C_COMPILER=aarch64-linux-gnu-gcc','-DCMAKE_CXX_COMPILER=aarch64-linux-gnu-g++','-DDSPERATE_TESTS=OFF','-DDSPERATE_HEADLESS=OFF','-DDSPERATE_WAYLAND=OFF','-DDSPERATE_CHEEVOS=OFF','-DDSPERATE_NET=OFF','-DDSPERATE_HARDEN=ON','-DDSPERATE_TUNE=-mtune=cortex-a55','-DDSPERATE_VERSION=0.9.2-BananaOS','-DDSPERATE_VULKAN=ON','-DDSPERATE_VULKAN_INCLUDE=/usr/include']
with (W/'configure.log').open('w') as f:subprocess.run(args,check=True,env=env,stdout=f,stderr=f)
print('ARM64 build starting',flush=True)
with (W/'build.log').open('w') as f:p=subprocess.run(['cmake','--build',str(OUT),'--target','dsperate','-j4'],check=False,env=env,stdout=f,stderr=f)
print((W/'build.log').read_text()[-6000:],flush=True);p.check_returncode()
candidate=W/'banana-dscore';shutil.copy2(OUT/'src/frontend/sdl/dsperate',candidate)
subprocess.run(['aarch64-linux-gnu-strip','--strip-unneeded',str(candidate)],check=True)
with candidate.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
result={'size':candidate.stat().st_size,'sha256':h,'completed':time.time()};(W/'BUILD-PASSED.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
