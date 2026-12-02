from pathlib import Path
import os,subprocess,json,hashlib,tarfile,shutil,time,concurrent.futures,stat
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-3DS-v94-OTA');PREV=OUT.parent/'BananaOS-3DS-v93-opt1'
REPO=HOME/'banana-3ds-v94-release';STAGE=HOME/'banana-3ds-v94-stage';ASSETS=OUT/'release-assets'
BASE=json.loads((PREV/'baseline-v93/BASELINE.json').read_text());VER='0.5.3.6.94'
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
 original=PREV/'baseline-v93'/f'banana-{board}-0.5.3.6.93.update.tar'
 assert sha(original)==BASE['ota'][original.name]['sha256']
 before_outer={}
 with tarfile.open(original) as tf:
  for m in tf:
   if m.isdir():continue
   assert m.isfile(),m.name
   n=Path(m.name).name;assert n in ('VERSION','board','Image','rootfs.squashfs','sha256sums','banana-rpg-runtime.squashfs') or n.endswith('.dtb'),n
   p=pkg/(n+'.base93' if n in ('VERSION','rootfs.squashfs','sha256sums') else n)
   with tf.extractfile(m) as a,p.open('wb') as b:shutil.copyfileobj(a,b,1024*1024)
   p.chmod(m.mode);before_outer[n]=sha(p)
 root=folder/'root'
 with (folder/'unsquash.log').open('w') as f:run(['unsquashfs','-processors','2','-no-progress','-d',root,pkg/'rootfs.squashfs.base93'],stdout=f,stderr=f)
 before=tree(root)
 (root/'etc/banana/version').write_text(VER+'\n')
 release=root/'usr/lib/os-release';release.write_text(release.read_text().replace('0.5.3.6.93',VER))
 for n in ('usr/share/banana/nintendo-3ds/runtime.json','usr/lib/banana/nintendo-3ds/BUILD-INFO.txt'):shutil.copyfile(REPO/'system/rootfs'/n,root/n)
 runtime='usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz';shutil.copyfile(ASSETS/'banana-nintendo-3ds-r19.tar.gz',root/runtime)
 after=tree(root);assert before.keys()==after.keys()
 changed={n for n in before if before[n]!=after[n]}
 allowed={'etc/banana/version','usr/lib/os-release','usr/share/banana/nintendo-3ds/runtime.json','usr/lib/banana/nintendo-3ds/BUILD-INFO.txt',runtime}
 assert changed==allowed,(board,changed)
 for n in before:assert before[n][:4]==after[n][:4],('metadata changed',board,n)
 print('ROOT_SCOPE_VERIFIED',board,sorted(changed),flush=True)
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
 result={'board':board,'tar':str(output),'size':output.stat().st_size,'sha256':sha(output),'rootfs_size':(pkg/'rootfs.squashfs').stat().st_size,'changed_root_files':sorted(changed),'uid':os.getuid()}
 (ASSETS/f'SHA256SUMS-512-{board}.txt').write_text(result['sha256']+'  '+output.name+'\n')
 (folder/'VERIFIED.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
 return result
state={'phase':'building','started':time.time()};(OUT/'BUILD-OTA-STATUS.json').write_text(json.dumps(state))
try:
 assert json.loads((OUT/'PREPARE-STATUS.json').read_text())['phase']=='completed'
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(build,('rgds','rgds-plus')))
 (STAGE/'READY.json').write_text(json.dumps(results,indent=2));state.update(phase='completed',results=results,finished=time.time())
except Exception as e:state.update(phase='failed',error=str(e));raise
finally:(OUT/'BUILD-OTA-STATUS.json').write_text(json.dumps(state,indent=2))
