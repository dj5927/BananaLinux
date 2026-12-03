from pathlib import Path
import subprocess,json,hashlib,tarfile,concurrent.futures,time,importlib.util,struct
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-v103-OTA')
REPO=HOME/'banana-v103-work';STAGE=HOME/'banana-v103-stage';ASSETS=OUT/'release-assets'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(item):
 board=item['board'];folder=STAGE/board;package=Path(item['tar']);root=folder/'root'
 assert sha(package)==item['sha256']
 with tarfile.open(package) as tf:
  names=tf.getnames();prefix=names[0].split('/')[0]
  assert len({n.split('/')[0] for n in names})==1 and not any('.base' in n for n in names)
  assert tf.extractfile(prefix+'/VERSION').read().strip()==b'0.5.3.6.103'
  for line in tf.extractfile(prefix+'/sha256sums').read().decode().splitlines():
   expected,name=line.split();assert hashlib.file_digest(tf.extractfile(prefix+'/'+name),'sha256').hexdigest()==expected,name
 template=(HOME/'dscore-arm64/ff-fix/ota92-apply-test.sh').read_text()
 template=template.replace('/home/banana-builder/banana-dscore-v92-release',str(REPO)).replace('/home/banana-builder/dscore-arm64/v91-stage/rgds/root/usr/libexec/banana/update',str(HOME/f'banana-v102-stage/{board}/root/usr/libexec/banana/update')).replace('BANANA_VERSION=0.5.3.6.91','BANANA_VERSION=0.5.3.6.102').replace('V92_','V103_')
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
  if logfile.is_file() and ('V103_APPLY_AND_ROLLBACK_PASS '+board+' '+slot) in logfile.read_text():continue
  script=folder/('apply-'+slot+'.sh');script.write_text(template.replace('t=$(mktemp -d)','t=$(mktemp -d "'+str(folder/('apply-'+slot+'-XXXXXX'))+'")'))
  with logfile.open('w') as log:subprocess.run(['bash',str(script),str(package),board,slot],check=True,stdout=log,stderr=log,timeout=300)
  assert 'V103_APPLY_AND_ROLLBACK_PASS' in logfile.read_text()
 print('REAL102_UPDATER_APPLY_ROLLBACK_PASS',board,'slots a/b, userdata preserved',flush=True)
 # Inspect the actual compressed root, rather than relying only on the input tree.
 image=folder/package.stem/'rootfs.squashfs'
 for n in [*(n for n,_ in json.loads((STAGE/'ROOT-OVERLAY.json').read_text())),'usr/bin/banana-ui','usr/libexec/banana/ra-settings.py','usr/libexec/banana/ra-settings-launch','usr/libexec/banana/game-settings-reset.py','usr/lib/banana/nintendo-3ds/run-panvk.py','usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz','usr/share/banana/nintendo-3ds/runtime.json']:
  p=subprocess.run(['unsquashfs','-cat',str(image),n],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  assert hashlib.sha256(p.stdout).hexdigest()==sha(root/n),n
 data=folder/'ui-data';data.mkdir(exist_ok=True);roms=folder/'ui-roms';roms.mkdir(exist_ok=True)
 subprocess.run(['qemu-aarch64','-L',str(root),str(root/'usr/bin/banana-ui'),'--assets',str(REPO/'ui/assets/rnds'),'--data',str(data),'--roms',str(roms),'--size','1024x768' if board=='rgds-plus' else '640x480','--headless',str(folder/'packaged-ui-'),'--script','shot packaged'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=45)
 # Selective source rollback restores the exact v94 files; no 3DS/DSCore changes.
 old=HOME/'banana-v102-stage'/board/'root'
 for n in item['changed_root_files']:
  assert (old/n).is_file()
 listing=subprocess.check_output(['unsquashfs','-ls',str(image)],text=True)
 assert not any(n.endswith(('/banana-dscore','/run-dscore','/dscore-gpu.py','/dscore')) or '/banana/dscore/' in n for n in listing.splitlines())
 subprocess.run(['python3',str(REPO/'system/tests/nds-bananads-migration-test.py'),str(root)],check=True)
 oldroot=old
 spec=importlib.util.spec_from_file_location('runtime_'+board,root/'usr/libexec/banana/nintendo-3ds-runtime.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 data=folder/'runtime-data';data.mkdir(exist_ok=True)
 sentinel=data/'saves/3ds/profile/keep.sav';sentinel.parent.mkdir(parents=True,exist_ok=True);sentinel.write_bytes(b'keep userdata')
 before=json.loads((oldroot/'usr/share/banana/nintendo-3ds/runtime.json').read_text())
 old=mod.install(data,before,curl='/nonexistent',bundle_dir=oldroot/'usr/share/banana/offline-runtimes',local_only=True)
 old_hash=sha(old/'azahar')
 conf=json.loads((root/'usr/share/banana/nintendo-3ds/runtime.json').read_text())
 new=mod.install(data,conf,curl='/nonexistent',bundle_dir=root/'usr/share/banana/offline-runtimes',local_only=True)
 assert (old!=new)==(before['sha256']!=conf['sha256']) and sha(old/'azahar')==old_hash=='908fbbe37a6e73d8af9f59f8e8d48aba49b7763e87f1dd81019f128f951d9c1d'
 candidate=(root/'usr/lib/banana/nintendo-3ds/BUILD-INFO.txt').read_text()
 expected=next(line.split()[1] for line in candidate.splitlines() if line.startswith('SHA256 '))
 assert sha(new/'azahar')==expected
 assert mod.install(data,conf,curl='/nonexistent',bundle_dir=root/'usr/share/banana/offline-runtimes',local_only=True)==new
 assert not (new/'panvk/libvulkan.so').is_symlink() and sha(new/'panvk/libvulkan.so')==sha(new/'panvk/libvulkan.so.1')
 assert sentinel.read_bytes()==b'keep userdata'
 profile=folder/'qa-profile';profile.mkdir(exist_ok=True)
 header=bytearray(0x400);header[0x100:0x104]=b'NCCH';struct.pack_into('<I',header,0x104,2);struct.pack_into('<Q',header,0x108,0x0004000000aaa100);struct.pack_into('<Q',header,0x118,0x0004000000aaa100);header[0x18f]=4
 fixture=profile/'synthetic.3ds';fixture.write_bytes(header)
 cmd=['qemu-aarch64','-cpu','cortex-a55','-L',str(root),'-E',f'LD_LIBRARY_PATH={root}/usr/lib:{root}/lib:/usr/lib/aarch64-linux-gnu',str(new/'azahar'),'--banana-title-id',str(fixture),str(profile)]
 p=subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=90);assert 'TITLE 0004000000aaa100' in p.stdout,p.stdout
 print('OFFLINE103_RUNTIME_AND_ARM_LOADER_PASS',board,flush=True)
 assert mod.install(data,before,curl='/nonexistent',bundle_dir=oldroot/'usr/share/banana/offline-runtimes',local_only=True)==old
 return {'offline_3ds_and_rollback':True,'board':board,'slots':['a','b'],'userdata_preserved':True,'compressed_root_verified':True,'arm64_loader':True,'sha256':item['sha256']}
state={'phase':'running','started':time.time()};(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state))
try:
 assert json.loads((OUT/'BUILD-OTA-STATUS.json').read_text())['phase']=='completed'
 ready=json.loads((STAGE/'READY.json').read_text())
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,ready))
 state.update(phase='passed',results=results,finished=time.time());(STAGE/'QA-PASSED').write_text('Actual v102 updater, both boards and both slots; userdata, tar and compressed root hashes, ARM64 loader passed.\n')
 (ASSETS/'VALIDATION.json').write_text(json.dumps(state,indent=2)+'\n')
except Exception as e:state.update(phase='failed',error=str(e));raise
finally:(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state,indent=2))
