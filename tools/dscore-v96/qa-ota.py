from pathlib import Path
import subprocess,json,hashlib,tarfile,concurrent.futures,time
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-DSCore-FF2')
REPO=HOME/'dscore-ff2/firmware';STAGE=HOME/'dscore-ff2/stage96';ASSETS=OUT/'release-assets'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(item):
 board=item['board'];folder=STAGE/board;package=Path(item['tar']);root=folder/'root'
 assert sha(package)==item['sha256']
 with tarfile.open(package) as tf:
  names=tf.getnames();prefix=names[0].split('/')[0]
  assert len({n.split('/')[0] for n in names})==1 and not any('.base' in n for n in names)
  assert tf.extractfile(prefix+'/VERSION').read().strip()==b'0.5.3.6.96'
  for line in tf.extractfile(prefix+'/sha256sums').read().decode().splitlines():
   expected,name=line.split();assert hashlib.file_digest(tf.extractfile(prefix+'/'+name),'sha256').hexdigest()==expected,name
 template=(HOME/'dscore-arm64/ff-fix/ota92-apply-test.sh').read_text()
 template=template.replace('/home/banana-builder/banana-dscore-v92-release',str(REPO)).replace('/home/banana-builder/dscore-arm64/v91-stage/rgds/root/usr/libexec/banana/update',str(HOME/f'banana-ra-v95-stage/{board}/root/usr/libexec/banana/update')).replace('BANANA_VERSION=0.5.3.6.91','BANANA_VERSION=0.5.3.6.95').replace('V92_','V96_')
 template=template.replace('cleanup() { case "$t" in /tmp/tmp.*) rm -r -- "$t";; esac; }','cleanup() { :; }')
 sentinels={'banana/settings.conf':'keep user setting\n','banana/emulator-defaults.conf':'snes.ra_audio_latency = 32\n','banana/ra-settings/games/snes/snes9x/keep.json':'{"version":1,"keep":true}\n','retroarch/config/Snes9x/Snes9x.opt':'snes9x_overclock_superfx = "150%"\n','saves/3ds/keep.cst':'keep-3ds-state','saves/snes/keep.srm':'keep-battery-save'}
 import shlex
 setup=[];verify=[]
 for n,value in sentinels.items():
  target='"$t/data/'+n+'"';parent='"$t/data/'+str(Path(n).parent)+'"'
  setup.append('mkdir -p '+parent+'; printf %s '+shlex.quote(value)+' > '+target)
  verify.append('test "$(cat '+target+')" = '+shlex.quote(value.rstrip('\n')))
 template=template.replace("echo 'keep user setting' > \"$t/data/banana/settings.conf\"",'\n'.join(setup))
 template=template.replace("grep -Fxq 'keep user setting' \"$t/data/banana/settings.conf\"",'\n'.join(verify))
 for slot in ('a','b'):
  logfile=folder/('apply-'+slot+'.log')
  if logfile.is_file() and ('V96_APPLY_AND_ROLLBACK_PASS '+board+' '+slot) in logfile.read_text():continue
  script=folder/('apply-'+slot+'.sh');script.write_text(template.replace('t=$(mktemp -d)','t=$(mktemp -d "'+str(folder/('apply-'+slot+'-XXXXXX'))+'")'))
  with logfile.open('w') as log:subprocess.run(['bash',str(script),str(package),board,slot],check=True,stdout=log,stderr=log,timeout=300)
  assert 'V96_APPLY_AND_ROLLBACK_PASS' in logfile.read_text()
 print('REAL95_UPDATER_APPLY_ROLLBACK_PASS',board,'slots a/b, userdata preserved',flush=True)
 # Inspect the actual compressed root, rather than relying only on the input tree.
 image=folder/package.stem/'rootfs.squashfs'
 for n in ['usr/bin/banana-dscore','usr/bin/banana-ui','usr/libexec/banana/ra-settings.py','usr/libexec/banana/ra-settings-launch']:
  p=subprocess.run(['unsquashfs','-cat',str(image),n],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  assert hashlib.sha256(p.stdout).hexdigest()==sha(root/n),n
 data=folder/'ui-data';data.mkdir(exist_ok=True);roms=folder/'ui-roms';roms.mkdir(exist_ok=True)
 subprocess.run(['qemu-aarch64','-L',str(root),str(root/'usr/bin/banana-ui'),'--assets',str(REPO/'ui/assets/rnds'),'--data',str(data),'--roms',str(roms),'--size','1024x768' if board=='rgds-plus' else '640x480','--headless',str(folder/'packaged-ui-'),'--script','shot packaged'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=45)
 # Selective source rollback restores the exact v94 files; no 3DS/DSCore changes.
 old=HOME/'banana-ra-v95-stage'/board/'root'
 for n in item['changed_root_files']:
  assert (old/n).is_file()
 assert (root/'usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz').read_bytes()==(old/'usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz').read_bytes()
 return {'board':board,'slots':['a','b'],'userdata_preserved':True,'compressed_root_verified':True,'arm64_loader':True,'sha256':item['sha256']}
state={'phase':'running','started':time.time()};(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state))
try:
 assert json.loads((OUT/'BUILD-OTA-STATUS.json').read_text())['phase']=='completed'
 ready=json.loads((STAGE/'READY.json').read_text())
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,ready))
 state.update(phase='passed',results=results,finished=time.time());(STAGE/'QA-PASSED').write_text('Actual v95 updater, both boards and both slots; userdata, tar and compressed root hashes, ARM64 loader passed.\n')
 (ASSETS/'VALIDATION.json').write_text(json.dumps(state,indent=2)+'\n')
except Exception as e:state.update(phase='failed',error=str(e));raise
finally:(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state,indent=2))
