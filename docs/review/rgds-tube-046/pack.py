from util import *
P=Path('/root/tube46')
O=Path('/root/rgds0445-easyrpg-20261229')
T=Path('/root/rgds0437-tube-combined-20261229')
R=Path('/root/tube-direct-1229-final')
OUT=Path('/mnt/g/RGDS-Tube-AIO-0.8.0.46')
OUT.mkdir(exist_ok=True)
b=sys.argv[1]
old=O/f'banana-{b}-0.8.0.45.update'
basehash={'rgds':'aa324b8f7dd8da972039db2ea771abdeed7c9d56d373a2438a5adeb904c50599','rgds-plus':'182b7432855adeea43810fe6ff1b13ab5013067fc68f61963739b6a57b12aa38'}[b]
assert h(Path(str(old)+'.tar'))==basehash
with tarfile.open(str(old)+'.tar') as t:
 for x in old.iterdir():
    with t.extractfile(old.name+'/'+x.name) as f:assert hashlib.file_digest(f,'sha256').hexdigest()==h(x)
src=T/('readback-'+b)
root=P/('stage-'+b)
if not root.exists():run('unsquashfs','-processors','3','-no-progress','-d',root,old/'rootfs.squashfs',umask=0)
before=inv(O/('readback-'+b))
lines=(P/('diff-'+T.name+'-'+b)).read_text().splitlines()
assert len(lines)==117
paths={l[12:].split(' -> ')[0] for l in lines if l.startswith(('>','*deleting','cL')) and not l.endswith('/')}
assert {'etc/banana/version','usr/bin/banana-ui','sbin/losetup','etc/passwd'}<=paths,paths
for name in sorted(paths):
    dest=root/name
    dest.parent.mkdir(exist_ok=True,parents=True)
    if dest.is_symlink():assert name=='sbin/losetup';dest.unlink()
    assert (src/name).is_file() and not (src/name).is_symlink(),name
    shutil.copy2(src/name,dest)
(root/'etc/banana/version').write_text('0.8.0.46\n')
shutil.copyfile(P/'banana-ui',root/'usr/bin/banana-ui')
seed='usr/libexec/banana/tube/runtime_seed.py'
shutil.copyfile(P/'runtime_seed.py',root/seed)
session=root/'usr/bin/banana-ui-session'
s=session.read_text()
session.write_text(s[:s.index(' ] &&\n   [ -f /data/banana/tube-runtime/')]+ ' ]; then\n'+s[s.index('    (umask 077; set -C;'):])
run('dash','-n',session)
mount=root/'usr/libexec/banana/tube/runtime_mount.py'
s=mount.read_text().replace('"/data/banana/tube-runtime"','"/data/banana/tube-runtime-0.8.0.46"')
s=s.replace('    loop=trusted_helper("losetup"', '''    from runtime_seed import provision
    if not os.path.ismount('/data'): raise ValueError('data not mounted')
    provision(DATA.parent,Path('/etc/banana/board').read_text().strip(),Path('/etc/banana/version').read_text().strip(),pin)
    loop=trusted_helper("losetup"''')
assert 'provision(DATA.parent' in s
compile(s,str(mount),'exec')
mount.write_text(s)
pin=root/'etc/banana/tube-runtime-pin.json'
meta=json.loads(pin.read_text())
extra={}
for kind,ext in [('image','squashfs'),('tree','verity')]:
    f=R/('playback.'+ext)
    meta[kind]=dict(bytes=f.stat().st_size,sha256=h(f))
    extra['tube-rgds-runtime-candidate.'+ext]=f
meta.update(salt=meta['image']['sha256'],data_blocks=meta['image']['bytes']//4096,root_hash='66e1bcb82c9dbd689e824588d41a546fa68b1ee585a35fe68072fa800bd418d8',scope='RG DS and Plus 0.8.0.46')
meta.pop('tampered_rejected',None)
pin.write_text(json.dumps(meta,indent=2)+'\n')
expected=inv(root)
changes=delta(before,expected)
assert changes==paths|{seed,'etc/fonts','usr/libexec/banana/tube'},changes^(paths|{seed,'etc/fonts','usr/libexec/banana/tube'})
assert (root/'etc/banana/board').read_text().strip()==b
print('DELTA OK',b,len(changes),flush=True)
comp=P/('root-'+b+'.squashfs')
if not comp.exists():run('mksquashfs',root,comp,'-noappend','-comp','zstd','-Xcompression-level','15','-b','262144','-no-progress','-processors','3')
assert comp.stat().st_size<=512*1024*1024
check=P/('readback-'+b)
if not check.exists():run('unsquashfs','-no-progress','-processors','3','-d',check,comp,umask=0)
assert inv(check)==expected
print('READBACK OK',b,flush=True)
name='banana-'+b+'-0.8.0.46.update'
pkg=P/name
pkg.mkdir(exist_ok=True)
for x in old.iterdir():
    if x.name not in ('sha256sums','VERSION'):
        source={'Image':T/f'banana-{b}-0.8.0.43.7.update/Image','rootfs.squashfs':comp}.get(x.name,x)
        shutil.copyfile(source,pkg/x.name)
for n,f in extra.items():shutil.copyfile(f,pkg/n)
(pkg/'VERSION').write_text('0.8.0.46\n')
sums={x.name:h(x) for x in sorted(pkg.iterdir()) if x.name not in ('board','VERSION','sha256sums')}
(pkg/'sha256sums').write_text(''.join(f'{v}  {n}\n' for n,v in sums.items()))
ar=P/(name+'.tar')
with tarfile.open(ar,'x:') as t:t.add(pkg,arcname=name)
dest=OUT/ar.name
shutil.copyfile(ar,dest)
digest=h(ar)
assert h(dest)==digest
(OUT/f'SHA256SUMS-512-{b}.txt').write_text(digest+'  '+ar.name+'\n')
(OUT/f'{b}-receipt.json').write_text(json.dumps(dict(board=b,base=basehash,version='0.8.0.46',changed_paths=sorted(changes),sha256=digest,size=ar.stat().st_size,sums=sums),indent=2))
print('PACK OK',digest,flush=True)
