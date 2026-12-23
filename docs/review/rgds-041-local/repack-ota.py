#!/usr/bin/env python3
import hashlib, importlib.util, json, os, re, shutil, stat, subprocess, sys, tarfile, tempfile
from pathlib import Path
P=Path(os.environ['BANANA_OTA_WORK_ROOT']).resolve(strict=True)
W=P/'linux/work'
S=W/'source'; B=W/'base-source'
DEST=P/'local-041'
OLD='0.8.0.40'; NEW='0.8.0.41'
PIN={'rgds':'f478eceb8d21190282ea91cc09c9a35031a97579c5ed05bc679adc1050ea9ef1','rgds-plus':'1691027a644ef8b3926e4ae16c196a67b0f5f00a27fbdc3f39ece72737c9f551'}
CHANGED={
'etc/banana/systems.history':False,'etc/init.d/rcS':False,
'usr/libexec/banana/duckstation-supervisor.py':False,'usr/libexec/banana/nanods-runtime':False,
'usr/libexec/banana/nds-save-share.py':True,'usr/libexec/banana/raw-console-saves.py':True,
'usr/libexec/banana/run-bananafront':False,'usr/libexec/banana/run-kyuhachi':False,
'usr/libexec/banana/run-nanods':False,'usr/libexec/banana/run-nds':False,
'usr/libexec/banana/run-retroarch':False,'usr/libexec/banana/run-rpg':False,
'usr/libexec/banana/standalone_storage.py':True,'usr/share/banana/nds-save-compat-v1.tsv':True}
BUILTS={'banana-ui':'2b1c83a76f3585e32a2d5a602f94aa4f365aa6d353f28cbe95c2b95d993db2cf',
'bananafront':'77f44191a5df2629d24b17237cf6d986600baff69dbb794d5894adc6bc6b59f9','banana-nanods':'449b185adcf0ead73d964676d2aed81411b7190bc7ec2ceb9235e92efbce8fce'}
FBPATHS={'usr/lib/libretro/fbneo_libretro.so','usr/share/banana/fbneo/hiscore.dat','usr/share/licenses/fbneo/LICENSE.md','usr/share/licenses/fbneo/license.txt','usr/share/licenses/fbneo/ymfm_LICENSE.txt'}
PEEL='usr/share/banana/peel3ds/Peel-3DS-v0.3.0-rgds-opengl-offline-only.zip'
LEGACY='usr/lib/banana/3ds-native/pocket-native'
VERS='etc/banana/version'
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def cmd(*a,**kw): return subprocess.run(list(map(str,a)),check=True,**kw)
def out(*a): return subprocess.check_output(list(map(str,a)),text=True)
def regular(root,p):
    q=root/p
    assert q.is_file() and not q.is_symlink() and q.resolve()==q,(p,'not regular')
    return q
def mode(p):return stat.S_IMODE(p.lstat().st_mode)
def contents(tree):
    res={}; links={}
    for p in sorted(tree.rglob('*')):
        q=p.relative_to(tree).as_posix()
        if p.is_symlink() or not p.is_file():continue
        s=p.stat();res[q]=h(p)
        if s.st_nlink>1:links.setdefault((s.st_dev,s.st_ino),[]).append(q)
    return res,sorted(tuple(sorted(v)) for v in links.values() if len(v)>1)
def unpack_fb():
    arc=W/'RGDS-FBNeo-20261220-A55-overlay.tar.gz'
    assert h(arc)=='84f3b01ac833257cb94d166ecab3536f48ffc3fb45e5d3ea182422cdec510857'
    overlay=W/'fbneo-overlay'
    if not overlay.exists():
        overlay.mkdir()
        with tarfile.open(arc,'r:gz') as t:
            assert {m.name for m in t}==FBPATHS|{'MANIFEST.sha256'}
            t.extractall(overlay,filter='data')
    # Manifest may contain comments; validate only exact five allowed paths, no arbitrary read.
    hashes={}
    for line in (overlay/'MANIFEST.sha256').read_text().splitlines():
        if not line or line.startswith('#'):continue
        m=re.match(r'^([0-9a-f]{64})\s+\*?(.*)$',line)
        if m and m.group(2) in FBPATHS:hashes[m.group(2)]=m.group(1)
    assert set(hashes)==FBPATHS,hashes
    for p,d in hashes.items():assert h(regular(overlay,p))==d,p
    return overlay
def main(board):
    assert board in PIN
    sp=S/'docs/review/rgds-peel-v030-offline/repack-offline-ota.py'
    spec=importlib.util.spec_from_file_location('stock_qa',sp); qa=importlib.util.module_from_spec(spec);spec.loader.exec_module(qa)
    assert (S/'VERSION').read_text().strip()==OLD and (B/'VERSION').read_text().strip()==OLD
    assert shutil.disk_usage(W).free>=8*1024**3
    DEST.mkdir(exist_ok=True)
    arc=P/'official-040'/f'banana-{board}-{OLD}.update.tar'
    assert h(arc)==PIN[board]
    old=f'banana-{board}-{OLD}.update';new=f'banana-{board}-{NEW}.update'
    assert not (DEST/(new+'.tar')).exists()
    overlay=unpack_fb()
    for n,d in BUILTS.items(): assert h(W/'built'/n)==d
    stage=W/f'pack-{board}'
    assert not stage.exists();stage.mkdir()
    img=stage/old
    with tarfile.open(arc,'r:') as tf:
        seen=set()
        for m in tf:
            if m.name.rstrip('/')==old:
                assert m.isdir();continue
            n=Path(m.name)
            assert m.isfile() and len(n.parts)==2 and n.parts[0]==old and n.name not in seen
            seen.add(n.name);tf.extract(m,stage,filter='data')
    assert (img/'VERSION').read_text().strip()==OLD and (img/'board').read_text().strip()==board
    assert (img/'boot-confirm').read_text().strip()=='banana-boot-trial-v1'
    recorded=qa.checks((img/'sha256sums').read_text())
    assert set(recorded)|{'VERSION','board','sha256sums'}==seen
    assert all(h(img/n)==d for n,d in recorded.items())
    orig=img/'rootfs.squashfs';tree=stage/'tree'
    info=out('unsquashfs','-s',orig);assert 'Compression zstd' in info and 'Block size 262144' in info
    oldmeta=qa.squash_metadata(orig)
    cmd('unsquashfs','-d',tree,'-no-progress','-processors','2',orig,umask=0)
    before,links=contents(tree)
    assert (tree/'etc/banana/board').read_text().strip()==board
    assert h(tree/PEEL)=='e939d57d941f164796292bbd3a03dfeb4d5c4167787f70469127b34d49fcae52'
    assert h(tree/LEGACY)=='e62f3259ff356d31b3d0978ae085818ee837b03d4bda88042e57526d89665e38'
    expected=dict(before); replaced=set(); newpaths=set()
    def write(name,src,perms=None,added=False):
        tr=tree/name
        assert tr.parent.is_dir() and tr.parent.resolve()==tr.parent,name
        if added:
            assert not tr.exists() and not tr.is_symlink(),name
            newpaths.add(name)
        else:
            regular(tree,name); assert tr.stat().st_nlink==1,name
            if perms is None:perms=mode(tr)
        assert perms is not None
        tr.write_bytes(src.read_bytes());tr.chmod(perms);expected[name]=h(src);replaced.add(name)
    for n,added in CHANGED.items():
        src=regular(S/'system/rootfs',n)
        if not added:
            base=regular(B/'system/rootfs',n)
            assert h(tree/n)==h(base),(n,'published differs from source',h(tree/n),h(base))
        mode_new=0o755 if mode(src)&0o111 else 0o644
        write(n,src,mode_new if added else None,added)
    for n in BUILTS:write('usr/bin/'+n,W/'built'/n,0o755)
    for n in sorted(FBPATHS):write(n,regular(overlay,n),0o644,not (tree/n).exists())
    v=regular(tree,VERS);assert v.read_text().strip()==OLD
    assert v.stat().st_nlink==1
    v.write_text(NEW+'\n');expected[VERS]=h(v);replaced.add(VERS)
    assert contents(tree)==(expected,links), 'unanticipated changes before packing'
    qa.restore_exact_stock_suid(tree,oldmeta,orig)
    candidate=stage/'new.squashfs'
    cmd('mksquashfs',tree,candidate,'-noappend','-comp','zstd','-Xcompression-level','8','-b','262144','-all-root','-no-progress','-processors','2')
    assert 0<candidate.stat().st_size<=512*1024**2,candidate.stat().st_size
    newmeta=qa.squash_metadata(candidate)
    for rel in replaced:
        key='squashfs-root/'+rel
        actual=newmeta.pop(key)
        if rel in newpaths:assert key not in oldmeta
        else:
            original=oldmeta.pop(key)
            assert actual[:2]==original[:2],(rel,actual,original)
        assert actual[1]=='0/0',rel
    qa.require_metadata_equal(newmeta,oldmeta)
    readback=stage/'readback'
    cmd('unsquashfs','-d',readback,'-no-progress','-processors','2',candidate,umask=0)
    assert contents(readback)==(expected,links)
    assert h(readback/PEEL)=='e939d57d941f164796292bbd3a03dfeb4d5c4167787f70469127b34d49fcae52'
    assert h(readback/LEGACY)=='e62f3259ff356d31b3d0978ae085818ee837b03d4bda88042e57526d89665e38'
    for n in ['usr/bin/'+k for k in BUILTS]+['usr/lib/libretro/fbneo_libretro.so']:
        print(out('readelf','-h',readback/n))
        dep=out('readelf','-d',readback/n)
        assert 'libvulkan.so.1' not in dep or n!='usr/bin/banana-nanods'
        cmd('qemu-aarch64','-L',readback,readback/'lib/ld-linux-aarch64.so.1','--library-path',str(readback/'lib')+':'+str(readback/'usr/lib'),'--list',readback/n)
    # Replicate the original package format; preserve all other files and bytes.
    recorded['rootfs.squashfs']=h(candidate)
    os.replace(candidate,orig)
    (img/'VERSION').write_text(NEW+'\n')
    (img/'sha256sums').write_text(''.join(f'{d}  {n}\n' for n,d in recorded.items()))
    assert all(h(img/n)==d for n,d in recorded.items())
    assert h(arc)==PIN[board]
    image=stage/new;img.rename(image)
    draft=stage/(new+'.tar')
    with tarfile.open(draft,'w') as tf:tf.add(image,arcname=new)
    d=h(draft); dst=DEST/draft.name
    with dst.open('xb') as f:
        with draft.open('rb') as src:shutil.copyfileobj(src,f,1024*1024)
    assert h(dst)==d
    (DEST/f'SHA256SUMS-512-{board}.txt').write_text(f'{d}  {dst.name}\n')
    receipt={'board':board,'candidate_sha256':d,'rootfs_sha256':recorded['rootfs.squashfs'],'rootfs_size':(image/'rootfs.squashfs').stat().st_size,
             'base_sha256':PIN[board],'source':'e1e85518d6567ebda8ccc46ddc4154284bf6a6ce','changed':sorted(replaced),'added':sorted(newpaths),'unchanged_file_count':len(expected)-len(replaced)}
    (DEST/f'{board}-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt),flush=True)
if __name__=='__main__':main(sys.argv[1])
