from pathlib import Path
import subprocess,os,json
r=Path('/home/banana-builder/banana-ra-settings-work');out=r/'build/ra-settings'
env=dict(os.environ,RA_SETTINGS_HELPER=str(r/'system/rootfs/usr/libexec/banana/ra-settings.py'))
jobs=[['python3',str(r/'system/tests/ra-settings-test.py')],['bash',str(r/'system/tests/emulator-defaults-test.sh')],['bash',str(r/'system/tests/face-layout-test.sh')]]
results=[]
for i,cmd in enumerate(jobs):
 print('checking',cmd,flush=True)
 p=subprocess.run(cmd,cwd=r,env=env,capture_output=True,text=True,timeout=60)
 (out/('regression-'+str(i)+'.log')).write_text(p.stdout+p.stderr)
 print(p.returncode,(p.stdout+p.stderr)[-3500:],flush=True)
 results.append({'command':cmd,'returncode':p.returncode})
for name in ['run-retroarch','run-bananafront','ra-settings-launch']:
 subprocess.run(['sh','-n',str(r/'system/rootfs/usr/libexec/banana'/name)],check=True)
entry=Path('/proc/sys/fs/binfmt_misc/qemu-aarch64')
print('binfmt',entry.read_text() if entry.exists() else 'not registered',flush=True)
(out/'regressions.json').write_text(json.dumps(results,indent=2))
raise SystemExit(any(x['returncode'] for x in results))
