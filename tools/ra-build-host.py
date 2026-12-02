from pathlib import Path
import subprocess,shutil
r=Path('/home/banana-builder/banana-ra-settings-work')
out=r/'build/ra-settings'
out.mkdir(parents=True,exist_ok=True)
with (out/'host-build.log').open('w') as log:
 p=subprocess.run(['make','-C',str(r/'ui'),'-j4','host'],stdout=log,stderr=subprocess.STDOUT)
print('host build:',p.returncode,flush=True)
if not p.returncode:shutil.copy2(r/'ui/banana-ui',out/'banana-ui-host')
print((out/'host-build.log').read_text()[-6000:],flush=True)
raise SystemExit(p.returncode)
