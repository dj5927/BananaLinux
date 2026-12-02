from pathlib import Path
import subprocess,json,hashlib,tarfile,os,concurrent.futures,importlib.util,time,struct
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-3DS-v94-OTA');PREV=OUT.parent/'BananaOS-3DS-v93-opt1'
REPO=HOME/'banana-3ds-v94-release';STAGE=HOME/'banana-3ds-v94-stage';ASSETS=OUT/'release-assets'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def check(item):
 board=item['board'];folder=STAGE/board;package=Path(item['tar']);pkg=folder/package.stem;root=folder/'root'
 assert sha(package)==item['sha256']
 with tarfile.open(package) as tf:
  names=tf.getnames();prefix=names[0].split('/')[0]
  assert len({n.split('/')[0] for n in names})==1 and not any('.base93' in n for n in names)
  assert tf.extractfile(prefix+'/VERSION').read().strip()==b'0.5.3.6.94'
  for line in tf.extractfile(prefix+'/sha256sums').read().decode().splitlines():
   expected,name=line.split();assert hashlib.file_digest(tf.extractfile(prefix+'/'+name),'sha256').hexdigest()==expected,name
 template=(HOME/'dscore-arm64/ff-fix/ota92-apply-test.sh').read_text()
 template=template.replace('/home/banana-builder/banana-dscore-v92-release',str(REPO)).replace('/home/banana-builder/dscore-arm64/v91-stage/rgds/root/usr/libexec/banana/update',str(HOME/f'banana-3ds-cia-build/local-v93-checked/{board}/root/usr/libexec/banana/update')).replace('BANANA_VERSION=0.5.3.6.91','BANANA_VERSION=0.5.3.6.93').replace('V92_','V94_')
 template=template.replace('cleanup() { case "$t" in /tmp/tmp.*) rm -r -- "$t";; esac; }','cleanup() { :; }')
 template=template.replace('mkdir -p "$t"/{boot/', 'mkdir -p "$t"/{boot/')
 template=template.replace("echo 'keep user setting' >",'mkdir -p "$t/data/saves/3ds/profile/Azahar/states" "$t/data/saves/3ds/profile/profiles"\nprintf keep-state > "$t/data/saves/3ds/profile/Azahar/states/keep.cst"\nprintf keep-profile > "$t/data/saves/3ds/profile/profiles/keep.conf"\necho \'keep user setting\' >')
 template=template.replace("grep -Fxq 'keep user setting'",'test "$(cat "$t/data/saves/3ds/profile/Azahar/states/keep.cst")" = keep-state\ntest "$(cat "$t/data/saves/3ds/profile/profiles/keep.conf")" = keep-profile\ngrep -Fxq \'keep user setting\'')
 for slot in ('a','b'):
  previous=folder/('apply-'+slot+'.log')
  if previous.is_file() and ('V94_APPLY_AND_ROLLBACK_PASS '+board+' '+slot) in previous.read_text():continue
  text=template.replace('t=$(mktemp -d)', 't=$(mktemp -d "'+str(folder/('apply-'+slot+'-XXXXXX'))+'")')
  script=folder/('apply-'+slot+'.sh');script.write_text(text)
  with (folder/('apply-'+slot+'.log')).open('w') as log:run(['bash',script,package,board,slot],stdout=log,stderr=log,timeout=300)
  assert 'V94_APPLY_AND_ROLLBACK_PASS' in (folder/('apply-'+slot+'.log')).read_text()
 print('REAL93_UPDATER_APPLY_ROLLBACK_PASS',board,'slots a/b userdata preserved',flush=True)
 spec=importlib.util.spec_from_file_location('runtime_'+board,root/'usr/libexec/banana/nintendo-3ds-runtime.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 data=folder/'runtime-data';data.mkdir(exist_ok=True)
 sentinel=data/'saves/3ds/profile/keep.sav';sentinel.parent.mkdir(parents=True,exist_ok=True);sentinel.write_bytes(b'keep userdata')
 before=json.loads((HOME/'banana-3ds-cia/system/rootfs/usr/share/banana/nintendo-3ds/runtime.json').read_text())
 old=mod.install(data,before,curl='/nonexistent',bundle_dir=PREV/'baseline-v93',local_only=True)
 old_hash=sha(old/'azahar')
 conf=json.loads((root/'usr/share/banana/nintendo-3ds/runtime.json').read_text())
 new=mod.install(data,conf,curl='/nonexistent',bundle_dir=root/'usr/share/banana/offline-runtimes',local_only=True)
 assert old!=new and sha(old/'azahar')==old_hash=='f5921fec13c9388bffc4aeee3b229e40cb4a1cac9f879466f274fb8aca8c30f5'
 assert sha(new/'azahar')=='2dbf862d88a2b741cb56837692edd5bdde68dfafa6089412c4ecf435c304144d'
 assert mod.install(data,conf,curl='/nonexistent',bundle_dir=root/'usr/share/banana/offline-runtimes',local_only=True)==new
 assert not (new/'panvk/libvulkan.so').is_symlink() and sha(new/'panvk/libvulkan.so')==sha(new/'panvk/libvulkan.so.1')
 assert sentinel.read_bytes()==b'keep userdata'
 profile=folder/'qa-profile';profile.mkdir(exist_ok=True)
 header=bytearray(0x400);header[0x100:0x104]=b'NCCH';struct.pack_into('<I',header,0x104,2);struct.pack_into('<Q',header,0x108,0x0004000000aaa100);struct.pack_into('<Q',header,0x118,0x0004000000aaa100);header[0x18f]=4
 fixture=profile/'synthetic.3ds';fixture.write_bytes(header)
 cmd=['qemu-aarch64','-cpu','cortex-a55','-L',str(root),'-E',f'LD_LIBRARY_PATH={root}/usr/lib:{root}/lib:/usr/lib/aarch64-linux-gnu',str(new/'azahar'),'--banana-title-id',str(fixture),str(profile)]
 p=run(cmd,capture_output=True,text=True,timeout=90);assert 'TITLE 0004000000aaa100' in p.stdout,p.stdout
 print('OFFLINE94_RUNTIME_CACHED93_AND_ARM_LOADER_PASS',board,flush=True)
 return {'board':board,'slots':['a','b'],'offline_runtime':conf['sha256'],'old_runtime_preserved':True,'userdata_preserved':True,'sha256':item['sha256']}
state={'phase':'running','started':time.time()};(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state))
try:
 assert json.loads((OUT/'BUILD-OTA-STATUS.json').read_text())['phase']=='completed'
 ready=json.loads((STAGE/'READY.json').read_text())
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(check,ready))
 state.update(phase='passed',results=results,finished=time.time());(STAGE/'QA-PASSED').write_text('Exact93 updater both slots, userdata, hashes, offline new and retained93 runtime, final ARM64 loader passed\n')
except Exception as e:state.update(phase='failed',error=str(e));raise
finally:(OUT/'QA-OTA-STATUS.json').write_text(json.dumps(state,indent=2))
