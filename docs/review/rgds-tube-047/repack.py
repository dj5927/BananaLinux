#!/usr/bin/env python3
"""Exact released v0.8.0.46 base; .47 modifies Tube UI, verified runtime pair and versioned provisioning only."""
import hashlib,json,os,shutil,stat,subprocess,sys,tarfile
from pathlib import Path
P=Path('/root/tube47-finish-20261229');OLD=Path('/root/tube46');ORIG=Path('/mnt/g/RGDS-Tube-AIO-0.8.0.46');OUT=Path('/mnt/g/RGDS-Tube-AIO-0.8.0.47');NEW='0.8.0.47'
PIN={'rgds':('7f21e4cde3cc3a7f48ff55a570aed944888c9db2399fdd50e1407744daca45ca','b02dd3325dc1f4007604e333301b12739b50973ed76268c37bbdfa838464d420'),'rgds-plus':('84cdaf233df5f735da4ebd72b324556cf03be1fc8568b781dd4147eed486fc0f','478642a9e96d033c5a7924cc7d5ee13fb5c567ea6c33eefd71f093e6854926f1')}
MODS={
'usr/bin/banana-ui':'06c4bb625d5a4cc299d4b3b2f31c63e17a233276b91ab577448e57f092a0e015',
'etc/banana/tube-runtime-pin.json':'9bc748a5e16804c75ca6aa3db3638493e59c36e8c449a8c1d4dd8077b14fa32f',
'usr/libexec/banana/tube/runtime_seed.py':'f2069adaf81aff6c03127356c4c5e4baf3208dfc358b3d607a6a23d3a753a907',
'usr/libexec/banana/tube/runtime_mount.py':'d0d0ae0b5df8eb3284203fb545f64f7444561aa5839bd6ad3fbce20233ea5ee3'}
def h(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*cmd,**kw):return subprocess.run(list(map(str,cmd)),check=True,**kw)
def inv(root):
 out={}
 for p in root.rglob('*'):
  s=p.lstat();v=(stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
  x=tuple((n,os.getxattr(p,n,follow_symlinks=False)) for n in sorted(os.listxattr(p,follow_symlinks=False)))
  if p.is_symlink():v=('link',*v,os.readlink(p),x)
  elif p.is_dir():v=('dir',*v,x)
  elif p.is_file():v=('file',*v,h(p),x)
  else:raise RuntimeError(p)
  out[p.relative_to(root).as_posix()]=v
 return out
def delta(a,b):return {k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)}
assert os.geteuid()==0 and not OUT.exists() and len(sys.argv)==3
ui=Path(sys.argv[1]);assert h(ui)==sys.argv[2] and 'AArch64' in run('readelf','-h',ui,capture_output=True,text=True).stdout
rpin=json.loads((P/'tube-runtime-pin.json').read_text());assert rpin['scope']=='RG DS and Plus 0.8.0.47' and rpin['trial_enabled'] is True
for key,n in [('image','playback.squashfs'),('tree','playback.verity')]:assert (P/n).stat().st_size==rpin[key]['bytes'] and h(P/n)==rpin[key]['sha256']
run('veritysetup','verify','--no-superblock','--format=1','--hash=sha256','--data-block-size=4096','--hash-block-size=4096','--salt='+rpin['salt'],'--data-blocks='+str(rpin['data_blocks']),P/'playback.squashfs',P/'playback.verity',rpin['root_hash'])
OUT.mkdir()
for board,(sha,rootsha) in PIN.items():
 orig=OLD/f'banana-{board}-0.8.0.46.update';assert h(ORIG/(orig.name+'.tar'))==sha and h(orig/'rootfs.squashfs')==rootsha
 sums={n:v for v,n in (l.split() for l in (orig/'sha256sums').read_text().splitlines())};assert all(h(orig/n)==v for n,v in sums.items());assert sums['tube-rgds-runtime-candidate.squashfs']=='c12ddc0d1011d1c2dbb1b4b05b6376b5eec08786dd1c8bc5bae79b9ce56e6d3e'
 stage=P/f'stage-{board}';readback=P/f'readback-{board}';comp=P/f'root-{board}.squashfs'
 run('unsquashfs','-no-progress','-processors','3','-d',stage,orig/'rootfs.squashfs',umask=0)
 before=inv(stage);version=stage/'etc/banana/version';assert version.read_text().strip()=='0.8.0.46';version.write_text(NEW+'\n')
 for name,pin in MODS.items():assert (stage/name).is_file() and not (stage/name).is_symlink() and h(stage/name)==pin,name
 shutil.copyfile(ui,stage/'usr/bin/banana-ui');shutil.copyfile(P/'tube-runtime-pin.json',stage/'etc/banana/tube-runtime-pin.json')
 for name in ('usr/libexec/banana/tube/runtime_seed.py','usr/libexec/banana/tube/runtime_mount.py'):
  f=stage/name;s=f.read_text();assert s.count('0.8.0.46')==1;s=s.replace('0.8.0.46',NEW);compile(s,str(f),'exec');f.write_text(s)
 expected=inv(stage);changes=delta(before,expected);assert changes=={'etc/banana/version'}|set(MODS),changes
 print('COMPRESS',board,flush=True)
 run('nice','-n','10','mksquashfs',stage,comp,'-noappend','-comp','zstd','-Xcompression-level','15','-b','262144','-no-progress','-processors','3')
 assert comp.stat().st_size<=512*1024*1024
 run('unsquashfs','-no-progress','-processors','2','-d',readback,comp,umask=0);assert inv(readback)==expected
 name=f'banana-{board}-{NEW}.update';pkg=P/name;pkg.mkdir()
 replace={'rootfs.squashfs':comp,'tube-rgds-runtime-candidate.squashfs':P/'playback.squashfs','tube-rgds-runtime-candidate.verity':P/'playback.verity'}
 for n in sums:shutil.copyfile(replace.get(n,orig/n),pkg/n)
 shutil.copyfile(orig/'board',pkg/'board');(pkg/'VERSION').write_text(NEW+'\n')
 newsums={n:h(pkg/n) for n in sums};assert all(newsums[n]==sums[n] for n in sums if n not in replace)
 (pkg/'sha256sums').write_text(''.join(f'{v}  {n}\n' for n,v in newsums.items()))
 ar=P/(name+'.tar')
 with tarfile.open(ar,'x:') as t:t.add(pkg,arcname=name)
 with tarfile.open(ar) as t:
  assert set(m.name for m in t.getmembers())=={name}|{f'{name}/{x.name}' for x in pkg.iterdir()}
  for n,v in newsums.items():
   with t.extractfile(f'{name}/{n}') as stream:assert hashlib.file_digest(stream,'sha256').hexdigest()==v
 dest=OUT/ar.name
 with dest.open('xb') as d,ar.open('rb') as s:shutil.copyfileobj(s,d,1024*1024)
 assert h(dest)==h(ar);(OUT/f'SHA256SUMS-512-{board}.txt').write_text(h(dest)+'  '+dest.name+'\n')
 receipt={'board':board,'version':NEW,'sha256':h(dest),'size':dest.stat().st_size,'rootfs_sha256':h(comp),'rootfs_size':comp.stat().st_size,'base_046_sha256':sha,'changed_paths':sorted(changes),'ui_sha256':h(ui),'runtime_pin':rpin,'sums':newsums}
 (OUT/f'{board}-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print('PACK_VERIFIED',board,h(ar),ar.stat().st_size,flush=True)
