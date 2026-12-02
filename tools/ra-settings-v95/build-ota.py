from pathlib import Path
import os,subprocess,json,hashlib,tarfile,shutil,time,concurrent.futures,stat
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-RA-v95-OTA')
PREV=OUT.parent/'BananaOS-3DS-v94-OTA';REPO=HOME/'banana-ra-settings-work'
STAGE=HOME/'banana-ra-v95-stage';ASSETS=OUT/'release-assets';VER='0.5.3.6.95'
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
 before_info=json.loads((HOME/'banana-3ds-v94-stage'/board/'VERIFIED.json').read_text())
 original=Path(before_info['tar']);assert sha(original)==before_info['sha256']
 before_outer={}
 with tarfile.open(original) as tf:
  for m in tf:
   if m.isdir():continue
   assert m.isfile(),m.name
   n=Path(m.name).name
   assert n in ('VERSION','board','Image','rootfs.squashfs','sha256sums','banana-rpg-runtime.squashfs') or n.endswith('.dtb'),n
   p=pkg/(n+'.base94' if n in ('VERSION','rootfs.squashfs','sha256sums') else n)
   with tf.extractfile(m) as a,p.open('wb') as b:shutil.copyfileobj(a,b,1024*1024)
   p.chmod(m.mode);before_outer[n]=sha(p)
 root=folder/'root'
 with (folder/'unsquash.log').open('w') as f:run(['unsquashfs','-processors','2','-no-progress','-d',root,pkg/'rootfs.squashfs.base94'],stdout=f,stderr=f)
 before=tree(root)
 (root/'etc/banana/version').write_text(VER+'\n')
 rel=root/'usr/lib/os-release';rel.write_text(rel.read_text().replace('0.5.3.6.94',VER))
 existing={'usr/bin/banana-ui':ASSETS/'banana-ui-ra-v95-aarch64','usr/share/banana/lang/ko.tsv':REPO/'ui/assets/lang/ko.tsv'}
 for n in ('run-retroarch','run-bananafront'):existing['usr/libexec/banana/'+n]=REPO/'system/rootfs/usr/libexec/banana'/n
 for n,src in existing.items():shutil.copyfile(src,root/n)
 new={}
 for n in ('ra-settings.py','ra-settings-launch'):
  name='usr/libexec/banana/'+n;dst=root/name;assert not dst.exists()
  shutil.copyfile(REPO/'system/rootfs'/name,dst);dst.chmod(0o755);new[name]=dst
 info={'version':VER,'source_commit':(STAGE/'SOURCE-COMMIT').read_text().strip(),'baseline':'0.5.3.6.94','ui_sha256':sha(root/'usr/bin/banana-ui'),'helper_sha256':sha(root/'usr/libexec/banana/ra-settings.py')}
 name='usr/share/banana/ra-settings-build.json';dst=root/name;dst.write_text(json.dumps(info,indent=2)+'\n');dst.chmod(0o644);new[name]=dst
 after=tree(root)
 assert set(after)-set(before)==set(new),(board,set(after)-set(before))
 assert not set(before)-set(after)
 changed={n for n in before if before[n]!=after[n]}
 allowed={'etc/banana/version','usr/lib/os-release',*existing}
 assert changed==allowed,(board,changed,allowed)
 for n in before:assert before[n][:4]==after[n][:4],('metadata changed',board,n)
 assert sha(root/'usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz')=='5fb795af444f083438c54354e80b5de5b3de7c91c468073beb3001a656013ddd'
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
