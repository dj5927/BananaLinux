#!/usr/bin/env python3
"""Build RG DS/Plus 0.8.3.7 from the exact verified 0.8.3.6 OTA payloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
BASE, NEW = '0.8.3.6', '0.8.3.7'
BASE_COMMIT = 'ffe8b702decb1cfe2e05723b267f726a6f2753cd'
PIN = {
    'rgds': '1e129540dffd4f0e1847a3bdbaae04bab1b9482ec560d0a181a3bd8917c8c355',
    'rgds-plus': 'fc295bf27a7ce8bdedf8d248b0d428cc91f5c286f4bb9081d3977d400767e713',
}
OVERLAY = (
    'etc/banana/rgds-offline-bundles.json', 'etc/banana/tube-runtime-pin.json',
    'usr/libexec/banana/mdcompanion071_runtime.py',
    'usr/libexec/banana/pocket_native075_runtime.py',
    'usr/libexec/banana/stage-emulator-runtimes',
    'usr/libexec/banana/tube/runtime_seed.py',
    'usr/libexec/banana/2wist-019-upgrade.py',
)
TABLE = 'usr/share/banana/arcade-titles.tsv'
TABLE_HASH = 'b66eb9cbcdf321ebeddc065de2880a071ce7fa3ff669600f2d2ba58cb2aa6ce7'


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(*cmd):
    subprocess.run([str(x) for x in cmd], check=True)


def manifest(root):
    result = {}
    for where, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            p = Path(where) / name
            st = p.lstat()
            mode = stat.S_IFMT(st.st_mode) | stat.S_IMODE(st.st_mode)
            value = os.readlink(p) if stat.S_ISLNK(mode) else sha(p) if stat.S_ISREG(mode) else st.st_rdev if not stat.S_ISDIR(mode) else None
            result[p.relative_to(root).as_posix()] = (mode, st.st_uid, st.st_gid, value)
    return result


def verify_tar(path, stem, sums, digest):
    assert sha(path) == digest, path
    with tarfile.open(path, 'r:') as t:
        names = {x.name for x in t.getmembers() if x.isfile()}
        assert names == {stem+'/'+n for n in set(sums)|{'VERSION','board','sha256sums'}}, names
        for n, h in sums.items():
            with t.extractfile(stem+'/'+n) as f:
                assert hashlib.file_digest(f,'sha256').hexdigest() == h, n


def replace(path, data):
    assert path.is_file() and not path.is_symlink(), path
    st = path.stat()
    tmp = path.with_name(path.name+'.arcade0837-new')
    with tmp.open('xb') as f:
        f.write(data)
    os.chmod(tmp, stat.S_IMODE(st.st_mode))
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, path)


def source(rel):
    return (ROOT/'system/rootfs'/rel).read_bytes().replace(b'\r\n',b'\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('base','payload','audit','scratch','ui','scraper'):
        parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--board',choices=PIN,required=True)
    a=parser.parse_args()
    assert (ROOT/'VERSION').read_text().strip()==NEW
    board=a.board
    stem=f'banana-{board}-{BASE}.update'; newstem=f'banana-{board}-{NEW}.update'
    receipt=json.loads((a.base/f'{board}-receipt.json').read_text())
    assert receipt['version']==BASE and receipt['board']==board and receipt['sha256']==PIN[board]
    verify_tar(a.base/(stem+'.tar'),stem,receipt['sums'],PIN[board])
    old=a.payload/board/stem
    for n,h in receipt['sums'].items():
        assert sha(old/n)==h,(board,n)
    assert (old/'board').read_text().strip()==board and (old/'VERSION').read_text().strip()==BASE
    assert sha(ROOT/'system/rootfs'/TABLE)==TABLE_HASH
    for binary in (a.ui,a.scraper):
        assert b'AArch64' in subprocess.check_output(['readelf','-h',str(binary)])
    out=a.audit/'PRIVATE-TEST-OTA';out.mkdir(parents=True,exist_ok=True)
    payload=a.audit/'payload'/board/newstem;payload.mkdir(parents=True)
    a.scratch.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=board+'-',dir=a.scratch) as tmp:
        root=Path(tmp)/'root'
        run('unsquashfs','-no-progress','-processors','4','-d',root,old/'rootfs.squashfs')
        before=manifest(root)
        assert (root/'etc/banana/version').read_text().strip()==BASE
        changes={}
        for rel in OVERLAY:
            baseline=subprocess.check_output(['git','-C',str(ROOT),'show',BASE_COMMIT+':system/rootfs/'+rel]).replace(b'\r\n',b'\n')
            assert (root/rel).read_bytes()==baseline,(board,rel,'baseline mismatch')
            changes[rel]=source(rel)
        changes['etc/banana/version']=(NEW+'\n').encode()
        rel='usr/lib/os-release'; osrel=(root/rel).read_text()
        assert re.search(r'^ID=bananaos$',osrel,re.M)
        osrel=re.sub(r'^VERSION="[^"]+"$',f'VERSION="{NEW}"',osrel,flags=re.M)
        osrel=re.sub(r'^VERSION_ID=[^\n]+$',f'VERSION_ID={NEW}',osrel,flags=re.M)
        osrel=re.sub(r'^PRETTY_NAME="BananaOS [^"]+"$',f'PRETTY_NAME="BananaOS {NEW}"',osrel,flags=re.M)
        assert f'VERSION_ID={NEW}' in osrel
        changes[rel]=osrel.encode()
        changes['usr/bin/banana-ui']=a.ui.read_bytes()
        changes['usr/bin/banana-scrape']=a.scraper.read_bytes()
        for rel,data in changes.items(): replace(root/rel,data)
        assert not (root/TABLE).exists()
        changes[TABLE]=source(TABLE)
        (root/TABLE).write_bytes(changes[TABLE]);(root/TABLE).chmod(0o644)
        after=manifest(root)
        diff={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
        assert diff==set(changes),(board,diff)
        for rel in changes:
            if rel!=TABLE: assert before[rel][:3]==after[rel][:3],rel
        print(board,'exact root delta',sorted(diff),flush=True)
        for f in old.iterdir():
            if f.name not in ('VERSION','rootfs.squashfs','sha256sums'):
                shutil.copyfile(f,payload/f.name)
        (payload/'VERSION').write_text(NEW+'\n')
        run('mksquashfs',root,payload/'rootfs.squashfs','-comp','zstd','-b','262144','-Xcompression-level','15','-all-root','-noappend','-no-progress','-processors','4')
        size=(payload/'rootfs.squashfs').stat().st_size
        assert 0<size<=512*1024**2
        for rel,data in changes.items():
            assert subprocess.check_output(['unsquashfs','-cat',str(payload/'rootfs.squashfs'),rel])==data,rel
    sums={f.name:sha(f) for f in sorted(payload.iterdir()) if f.name not in ('VERSION','board','sha256sums')}
    assert set(sums)==set(receipt['sums'])
    for n,h in receipt['sums'].items():
        if n!='rootfs.squashfs':assert sums[n]==h,(board,n)
    (payload/'sha256sums').write_text(''.join(f'{h}  {n}\n' for n,h in sums.items()))
    archive=out/(newstem+'.tar')
    with tarfile.open(archive,'x:') as t: t.add(payload,arcname=newstem)
    digest=sha(archive)
    verify_tar(archive,newstem,sums,digest)
    result={'board':board,'version':NEW,'base_sha256':PIN[board],'size':archive.stat().st_size,'sha256':digest,'rootfs_size':size,'free_bytes':512*1024**2-size,'sums':sums,'changed_root_files':{k:hashlib.sha256(v).hexdigest() for k,v in changes.items()}}
    (out/f'{board}-receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    (out/f'SHA256SUMS-512-{board}.txt').write_text(f'{digest}  {archive.name}\n')
    print(board,'PASS',size//1048576,'MiB rootfs',result['free_bytes']//1048576,'MiB free',digest,flush=True)


if __name__=='__main__':main()
