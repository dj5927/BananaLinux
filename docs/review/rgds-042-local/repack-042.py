#!/usr/bin/env python3
"""Repack the two exact .41 update layouts with tested UI, kernel and staged apps."""
from pathlib import Path
import hashlib, json, os, shutil, stat, subprocess, sys, tarfile
R=Path('/root/rgds042');P=Path('/mnt/g/RGDS-042-20261227'); B=R/'base'; D=P/'ota-042'; S=R/'source-zram'
OLD='0.8.0.41';NEW='0.8.0.42'; MOD='lib/modules/7.2.7-banana'
PIN={'rgds':'acdb4f1f56cd1d73018ec80d871c59ef1618b4f7672ab64409964a16fe5c8a11','rgds-plus':'fb2e4df747bc3940922b849f2c56a5c93986328290c3fa997d13fb15bc3b7a91'}
def h(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*x,**kw):return subprocess.run([str(a) for a in x],check=True,**kw)
def inv(root):
 result={}
 for p in [root,*root.rglob('*')]:
  rel=p.relative_to(root).as_posix();st=p.lstat();mode=stat.S_IMODE(st.st_mode)
  if stat.S_ISLNK(st.st_mode):result[rel]=('link',mode,st.st_uid,st.st_gid,os.readlink(p))
  elif stat.S_ISREG(st.st_mode):result[rel]=('file',mode,st.st_uid,st.st_gid,st.st_size,h(p))
  elif stat.S_ISDIR(st.st_mode):result[rel]=('dir',mode,st.st_uid,st.st_gid)
  else:raise ValueError(f'Unexpected type {rel}')
 return result
def regular(root,rel):
 p=root/rel;assert p.is_file() and not p.is_symlink() and p.resolve()==p,(rel,'not regular');return p
def write(root,rel,src,mode=None):
 p=root/rel;assert p.parent.exists() and p.parent.resolve()==p.parent
 if p.exists():
  regular(root,rel);assert p.stat().st_nlink==1
  mode=stat.S_IMODE(p.stat().st_mode) if mode is None else mode
 else:
  assert not p.is_symlink();mode=0o644 if mode is None else mode
 shutil.copyfile(src,p);p.chmod(mode)
def allowed_delta(old,new,receipt):
 approved=set(receipt['changed']+receipt['added']+receipt['removed']+['usr/bin/banana-ui'])
 for n in receipt['added']:
  approved.update(str(p) for p in Path(n).parents if str(p) not in old)
 changed={n for n in old.keys()|new.keys() if old.get(n)!=new.get(n)}
 extra={n for n in changed if n not in approved and not (n==MOD or n.startswith(MOD+'/'))}
 assert not extra,extra
 assert all(n in old and n not in new for n in receipt['removed'])
 assert all(n not in old and n in new for n in receipt['added'])
 assert all(n in old and n in new for n in receipt['changed'])
 for n in changed & old.keys() & new.keys():
  assert old[n][:4]==new[n][:4],(n,old[n][:4],new[n][:4])
 print('allowed root delta',len(changed),'paths, unchanged',len(old.keys()&new.keys()-changed),flush=True)
 return changed
def main(board):
 assert board in PIN
 old=B/board;root=R/f'candidate-{board}'
 assert root.is_dir() and not root.is_symlink()
 receipt=json.loads((R/f'stage-{board}.json').read_text())
 arc=P/'inputs/local-041'/f'banana-{board}-{OLD}.update.tar'
 assert h(arc)==PIN[board]
 baseline_pkg=B/f'banana-{board}-{OLD}.update'
 orig_sums={n:sha for sha,n in [line.split() for line in (baseline_pkg/'sha256sums').read_text().splitlines()]}
 assert all(h(baseline_pkg/n)==sha for n,sha in orig_sums.items())
 ui=P/'built/banana-ui-655-656-639'
 assert h(ui)=='bd30f79ac548edcd494a2a2a8b5fd4dd7c674cd20aa34c0a25e9a0b6c2711650'
 write(root,'usr/bin/banana-ui',ui,0o755)
 kr=json.loads((P/'kernel-receipt.json').read_text());kimage=R/'kernel-zram.Image'
 assert h(kimage)==kr['image_sha256']
 newmod=R/'kernel-modules'/MOD; oldmod=old/MOD
 oldfiles={x.relative_to(oldmod).as_posix() for x in oldmod.rglob('*') if x.is_file() and not x.is_symlink()}
 newfiles={x.relative_to(newmod).as_posix() for x in newmod.rglob('*') if x.is_file() and not x.is_symlink()}
 assert oldfiles<=newfiles,oldfiles-newfiles
 for name in sorted(newfiles):
  rel=f'{MOD}/{name}'; dest=root/rel
  assert not dest.is_symlink()
  dest.parent.mkdir(parents=True,exist_ok=True)
  write(root,rel,regular(newmod,name))
 assert not (root/MOD/'build').exists()
 before=inv(old);expected=inv(root)
 changed=allowed_delta(before,expected,receipt)
 with (R/f'root-delta-{board}.json').open('w') as f:json.dump({'paths':sorted(changed),'before':{n:before.get(n) for n in sorted(changed)},'after':{n:expected.get(n) for n in sorted(changed)}},f,indent=2)
 comp=R/f'final-{board}.squashfs';assert not comp.exists()
 run('mksquashfs',root,comp,'-noappend','-comp','zstd','-Xcompression-level','15','-b','262144','-all-root','-no-progress','-processors','3')
 assert comp.stat().st_size<=512*1024*1024,comp.stat().st_size
 read=R/f'final-readback-{board}';assert not read.exists()
 run('unsquashfs','-d',read,'-no-progress','-processors','2',comp,umask=0)
 actual=inv(read)
 if actual!=expected:
  bad=[n for n in sorted(actual.keys()|expected.keys()) if actual.get(n)!=expected.get(n)]
  raise ValueError(('final extraction metadata/bytes mismatch',len(bad),bad[:15]))
 print('independent full-root read-back identical',len(actual),'entries',flush=True)
 run('qemu-aarch64','-L',read,read/'lib/ld-linux-aarch64.so.1','--library-path',str(read/'lib')+':'+str(read/'usr/lib'),'--list',read/'usr/bin/banana-ui')
 tmp=R/f'assemble-{board}';assert not tmp.exists();tmp.mkdir();name=f'banana-{board}-{NEW}.update';pkg=tmp/name;pkg.mkdir()
 for n in orig_sums:
  if n=='Image':src=kimage
  elif n=='rootfs.squashfs':src=comp
  else:src=baseline_pkg/n
  shutil.copyfile(src,pkg/n);(pkg/n).chmod(0o644)
 shutil.copyfile(baseline_pkg/'board',pkg/'board')
 (pkg/'VERSION').write_text(NEW+'\n')
 sums={n:h(pkg/n) for n in orig_sums}
 for n in orig_sums:
  if n not in ('Image','rootfs.squashfs'):assert sums[n]==orig_sums[n],n
 (pkg/'sha256sums').write_text(''.join(f'{sha}  {n}\n' for n,sha in sums.items()))
 assert set(x.name for x in pkg.iterdir())==set(orig_sums)|{'VERSION','board','sha256sums'}
 tar=tmp/(name+'.tar')
 with tarfile.open(tar,'w') as t:t.add(pkg,arcname=name)
 D.mkdir(exist_ok=True);dest=D/tar.name;assert not dest.exists()
 with dest.open('xb') as d,tar.open('rb') as a:shutil.copyfileobj(a,d,1024*1024)
 sha=h(tar);assert h(dest)==sha
 (D/f'SHA256SUMS-512-{board}.txt').write_text(f'{sha}  {dest.name}\n')
 q={'board':board,'version':NEW,'candidate_sha256':sha,'rootfs_sha256':sums['rootfs.squashfs'],'rootfs_size':comp.stat().st_size,'kernel_sha256':sums['Image'],'ui_sha256':h(ui),'original_sha256':PIN[board],'unchanged_paths':len(before)-len(set(before)&changed),'changed_paths':sorted(changed),'readback_entries':len(actual)}
 (D/f'{board}-receipt.json').write_text(json.dumps(q,indent=2)+'\n')
 print(json.dumps(q,indent=2),flush=True)
if __name__=='__main__':main(sys.argv[1])
