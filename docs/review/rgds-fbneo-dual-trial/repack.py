#!/usr/bin/env python3
import hashlib,json,os,shutil,stat,subprocess,tarfile
from pathlib import Path
import argparse
args=argparse.ArgumentParser(description='Reproduce the local FBNeo trial from verified .42 packages.')
args.add_argument('--base',type=Path,required=True,help='baseline directory holding assemble-{board}/banana-{board}-0.8.0.42.update and matching tar')
args.add_argument('--work',type=Path,required=True,help='fresh work directory with engine/build/rgds-dual/bananafront and firmware checkout')
args.add_argument('--output',type=Path,required=True)
opt=args.parse_args()
B=opt.base.resolve(); P=opt.work.resolve(); OUT=opt.output.resolve()
OLD='0.8.0.42'; NEW='0.8.0.42.1'
PIN={'rgds':'b81259f510c8aaa863b78cb3172956de256c8c81453942ca2d042481ea1efa70','rgds-plus':'20f0516d8b07fa4ea0a417c0cbbab4965675ccb2c72ed3e31319d023c3049bbf'}
ROOTPIN={'rgds':'3af0f712ac1dae8747fb62c76bb3b8087c5098565a47345ceda8575ac141c871','rgds-plus':'9dd256bb7ab1c7a8dae9a79ac7e69ab219e343bc7137b73445d7453f54c8492b'}
DELTA={'usr/bin/bananafront','usr/libexec/banana/run-bananafront','etc/banana/version'}
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*cmd,**kw):subprocess.run(list(map(str,cmd)),check=True,**kw)
def inv(root):
    d={}
    for p in root.rglob('*'):
        st=p.lstat();tag=(stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)
        if p.is_symlink():v=('link',*tag,os.readlink(p))
        elif p.is_dir():v=('dir',*tag)
        elif p.is_file():v=('file',*tag,st.st_size,h(p))
        else:raise RuntimeError(('unexpected root entry',p))
        d[p.relative_to(root).as_posix()]=v
    return d
def safe(p):
    assert p.is_file() and not p.is_symlink() and p.stat().st_nlink==1 and p.resolve()==p,p
def main(board):
    print('START',board,flush=True)
    parent=B/f'assemble-{board}'/f'banana-{board}-{OLD}.update'
    tar=parent.with_suffix('.update.tar'); assert h(tar)==PIN[board],board
    orig={n:sha for sha,n in [line.split() for line in (parent/'sha256sums').read_text().splitlines()]}
    assert all(h(parent/n)==sha for n,sha in orig.items())
    assert orig['rootfs.squashfs']==ROOTPIN[board]
    root=P/f'stage-{board}'; read=P/f'readback-{board}'; comp=P/f'trial-{board}.squashfs'
    assert not any(x.exists() for x in (root,read,comp))
    run('unsquashfs','-d',root,'-no-progress','-processors','3',parent/'rootfs.squashfs',umask=0)
    before=inv(root)
    for rel in ('usr/bin/bananafront','usr/libexec/banana/run-bananafront'):
        dst=root/rel;safe(dst)
        src=P/'engine/build/rgds-dual/bananafront' if rel.startswith('usr/bin') else P/'firmware/system/rootfs'/rel
        shutil.copyfile(src,dst);assert h(dst)==h(src)
    v=root/'etc/banana/version';safe(v);assert v.read_text().strip()==OLD;v.write_text(NEW+'\n')
    expected=inv(root);changed={k for k in before.keys()|expected.keys() if before.get(k)!=expected.get(k)}
    assert changed==DELTA,changed
    assert all(before[k][:4]==expected[k][:4] for k in DELTA)
    print('COMPRESS',board,flush=True)
    run('nice','-n','10','mksquashfs',root,comp,'-noappend','-comp','zstd','-Xcompression-level','15','-b','262144','-all-root','-no-progress','-processors','3')
    assert comp.stat().st_size<=512*1024*1024
    run('unsquashfs','-d',read,'-no-progress','-processors','2',comp,umask=0)
    assert inv(read)==expected
    run('qemu-aarch64','-L',read,read/'lib/ld-linux-aarch64.so.1','--library-path',str(read/'lib')+':'+str(read/'usr/lib'),'--list',read/'usr/bin/bananafront')
    name=f'banana-{board}-{NEW}.update';pkg=P/name;pkg.mkdir()
    for n in orig:
        shutil.copyfile(comp if n=='rootfs.squashfs' else parent/n,pkg/n)
    shutil.copyfile(parent/'board',pkg/'board')
    (pkg/'VERSION').write_text(NEW+'\n')
    sums={n:h(pkg/n) for n in orig}
    assert all(sums[n]==orig[n] for n in orig if n!='rootfs.squashfs')
    (pkg/'sha256sums').write_text(''.join(f'{sha}  {n}\n' for n,sha in sums.items()))
    assert set(x.name for x in pkg.iterdir())==set(orig)|{'board','VERSION','sha256sums'}
    archive=P/(name+'.tar')
    with tarfile.open(archive,'x:') as t:t.add(pkg,arcname=name)
    with tarfile.open(archive) as t:
        assert set(m.name for m in t.getmembers())=={name}|{f'{name}/{x.name}' for x in pkg.iterdir()}
        for n in orig:
            with t.extractfile(f'{name}/{n}') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==sums[n]
    OUT.mkdir(exist_ok=True)
    dest=OUT/archive.name
    with dest.open('xb') as d,archive.open('rb') as s:shutil.copyfileobj(s,d,1024*1024)
    sha=h(archive);assert h(dest)==sha
    (OUT/f'SHA256SUMS-{board}.txt').write_text(f'{sha}  {dest.name}\n')
    receipt={'board':board,'version':NEW,'archive':dest.name,'sha256':sha,'size':archive.stat().st_size,'rootfs_size':comp.stat().st_size,'rootfs_sha256':sums['rootfs.squashfs'],'modified_root_paths':sorted(changed),'untouched_paths':len(expected)-len(changed),'binary_sha256':h(read/'usr/bin/bananafront'),'original_sha256':PIN[board]}
    (OUT/f'{board}-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('PACK_VERIFIED',json.dumps(receipt),flush=True)
if __name__=='__main__':
    for board in PIN:main(board)
