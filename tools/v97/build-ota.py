from pathlib import Path
import os,subprocess,json,hashlib,tarfile,shutil,time,concurrent.futures,stat
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-v97-OTA')
PREV=OUT.parent/'BananaOS-3DS-v94-OTA';REPO=HOME/'banana-v97-work'
STAGE=HOME/'banana-v97-stage';ASSETS=OUT/'release-assets';VER='0.5.3.6.97'
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(args,**kw):return subprocess.run([str(x) for x in args],check=True,**kw)
def tree(root):
 result={}
 for p in root.rglob('*'):
  s=p.lstat();n=p.relative_to(root).as_posix()
  value=os.readlink(p) if p.is_symlink() else sha(p) if p.is_file() else None
  result[n]=(stat.S_IFMT(s.st_mode),stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid,value)
 return result
def build(board):
 folder=STAGE/board;folder.mkdir(exist_ok=False);pkg=folder/f'banana-{board}-{VER}.update';pkg.mkdir()
 before_info=json.loads((HOME/'dscore-ff2/stage96'/board/'VERIFIED.json').read_text())
 original=Path(before_info['tar']);assert sha(original)==before_info['sha256']
 before_outer={}
 with tarfile.open(original) as tf:
  for m in tf:
   if m.isdir():continue
   assert m.isfile(),m.name
   n=Path(m.name).name
   assert n in ('VERSION','board','Image','rootfs.squashfs','sha256sums','banana-rpg-runtime.squashfs') or n.endswith('.dtb'),n
   p=pkg/(n+'.base96' if n in ('VERSION','rootfs.squashfs','sha256sums') else n)
   with tf.extractfile(m) as a,p.open('wb') as b:shutil.copyfileobj(a,b,1024*1024)
   p.chmod(m.mode);before_outer[n]=sha(p)
 root=folder/'root'
 with (folder/'unsquash.log').open('w') as f:run(['unsquashfs','-processors','2','-no-progress','-d',root,pkg/'rootfs.squashfs.base96'],stdout=f,stderr=f)
 before=tree(root)
 (root/'etc/banana/version').write_text(VER+'\n')
 rel=root/'usr/lib/os-release';rel.write_text(rel.read_text().replace('0.5.3.6.96',VER))
 existing={'usr/bin/banana-dscore':STAGE/'banana-dscore-v91',
           'usr/bin/banana-ui':REPO/'build/ra-settings/banana-ui-arm64',
           'usr/share/banana/lang/ko.tsv':REPO/'ui/assets/lang/ko.tsv',
           'usr/libexec/banana/ra-settings.py':REPO/'system/rootfs/usr/libexec/banana/ra-settings.py',
           'usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz':ASSETS/'banana-nintendo-3ds-r19.tar.gz'}
 for rel in ('usr/share/banana/nintendo-3ds/runtime.json','usr/lib/banana/nintendo-3ds/BUILD-INFO.txt'):
  existing[rel]=REPO/'system/rootfs'/rel
 for n,src in existing.items():shutil.copyfile(src,root/n)
 name='usr/libexec/banana/game-settings-reset.py';dest=root/name
 assert not dest.exists()
 shutil.copyfile(REPO/'system/rootfs'/name,dest);dest.chmod(0o755)
 new={name:dest}
 after=tree(root)
 assert set(after)-set(before)==set(new),(board,set(after)-set(before))
 assert not set(before)-set(after)
 changed={n for n in before if before[n]!=after[n]}
 allowed={'etc/banana/version','usr/lib/os-release',*existing}
 assert changed <= allowed and {'etc/banana/version','usr/lib/os-release',*list(existing)[:5]} <= changed,(board,changed,allowed)
 for n in before:assert before[n][:4]==after[n][:4],('metadata changed',board,n)
 manifest=json.loads((root/'usr/share/banana/nintendo-3ds/runtime.json').read_text())
 assert sha(root/'usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz') in str(manifest)
 print('ROOT_SCOPE_VERIFIED',board,sorted(changed|set(new)),flush=True)
 with (folder/'squash.log').open('w') as f:run(['mksquashfs',root,pkg/'rootfs.squashfs','-noappend','-comp','lz4','-Xhc','-processors','3','-no-progress'],stdout=f,stderr=f)
 assert (pkg/'rootfs.squashfs').stat().st_size<512*1024*1024
 (pkg/'VERSION').write_text(VER+'\n')
 listed=sorted([p for p in pkg.iterdir() if p.name in ('Image','rootfs.squashfs','banana-rpg-runtime.squashfs') or p.suffix=='.dtb'])
 for p in listed:
  if p.name!='rootfs.squashfs':assert sha(p)==before_outer[p.name],p.name
 (pkg/'sha256sums').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in listed))
 output=ASSETS/(pkg.name+'.tar')
 with tarfile.open(output,'w') as tf:
  for n in ['VERSION','board','sha256sums']+[p.name for p in listed]:tf.add(pkg/n,arcname=pkg.name+'/'+n,recursive=False)
 result={'board':board,'tar':str(output),'size':output.stat().st_size,'sha256':sha(output),'rootfs_size':(pkg/'rootfs.squashfs').stat().st_size,'changed_root_files':sorted(changed),'new_root_files':sorted(new),'uid':os.getuid(),'baseline_sha256':before_info['sha256']}
 (ASSETS/f'SHA256SUMS-512-{board}.txt').write_text(result['sha256']+'  '+output.name+'\n')
 (folder/'VERIFIED.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
 return result
STAGE.mkdir(exist_ok=True);ASSETS.mkdir(parents=True,exist_ok=True)
state={'phase':'building','started':time.time()};(OUT/'BUILD-OTA-STATUS.json').write_text(json.dumps(state))
try:
 assert (STAGE/'SOURCE-COMMIT').exists()
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(build,('rgds','rgds-plus')))
 (STAGE/'READY.json').write_text(json.dumps(results,indent=2));state.update(phase='completed',results=results,finished=time.time())
except Exception as e:state.update(phase='failed',error=str(e));raise
finally:(OUT/'BUILD-OTA-STATUS.json').write_text(json.dumps(state,indent=2))
