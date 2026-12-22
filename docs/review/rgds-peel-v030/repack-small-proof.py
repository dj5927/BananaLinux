#!/usr/bin/env python3
"""Small real squashfs/archive shape test; no genuine firmware artifact."""
import pathlib,runpy,subprocess,sys,tarfile,tempfile
P=pathlib.Path
w=P(__file__).resolve().parent; original=P(sys.argv[1]).resolve(strict=True)
tree=P(sys.argv[2]).resolve(strict=True) if len(sys.argv)>2 else w/'tree'
script=w/'repack-rgds-peel-v030.py';ns=runpy.run_path(str(script)); serial=ns["fingerprint"]
with tempfile.TemporaryDirectory(dir=w,prefix='mini-repack-') as tmp:
 t=P(tmp); root=t/'mini'; d=t/'banana-rgds-0.8.0.38.update'; dest=t/'dest';d.mkdir();dest.mkdir()
 old='usr/share/banana/peel3ds/Peel-3DS-v0.2.10-BananaOS-aarch64.zip'
 for rel in ('etc/banana/version','etc/banana/board','usr/libexec/banana/peel-3ds',old):
    f=root/rel;f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('wb') as p: subprocess.run(['unsquashfs','-cat',original,rel],stdout=p,check=True)
 d.joinpath('VERSION').write_text('0.8.0.38\n');d.joinpath('board').write_text('rgds\n')
 d.joinpath('Image').write_bytes(b'synthetic; not a kernel');d.joinpath('rk3568-anbernic-rg-ds.dtb').write_bytes(b'synthetic; not a dtb')
 d.joinpath('boot-confirm').write_text('banana-boot-trial-v1\n')
 subprocess.run(['mksquashfs',root,d/'rootfs.squashfs','-noappend','-comp','zstd','-Xcompression-level','8','-b','262144','-all-root','-processors','2'],check=True)
 d.joinpath('sha256sums').write_text(''.join(f'{serial(d/f)}  {f}\n' for f in ('Image','rk3568-anbernic-rg-ds.dtb','rootfs.squashfs','boot-confirm')))
 a=t/(d.name+'.tar')
 with tarfile.open(a,'w') as p: p.add(d,arcname=d.name)
 before=serial(a)
 ns['BASE_SHA']['rgds']=before
 ns['main'].__globals__['NEEDED']=0
 sys.argv=[str(script),'rgds',str(a),str(tree/'system/rootfs/usr/libexec/banana/peel-3ds'),str(dest)]
 try: ns['main']()
 finally: assert before==serial(a)
 out=dest/'banana-rgds-0.8.0.39.update.tar'; assert out.is_file()
 assert (dest/'SHA256SUMS-512-rgds.txt').read_text().split()[0]==serial(out)
 with tarfile.open(out) as p:
    stem='banana-rgds-0.8.0.39.update/'
    assert p.extractfile(stem+'VERSION').read()==b'0.8.0.39\n'
    assert p.extractfile(stem+'Image').read()==b'synthetic; not a kernel'
 if len(sys.argv)>3:
    # Optional in the local synthetic case; the hosted lane calls validator
    # against the real sources directly after output is built.
    pass
 stock=pathlib.Path(__import__('os').environ['PEEL_TEST_STOCK'])
 subprocess.run([sys.executable,w/'candidate-readback.py',stock,a,out,t,'rgds'],check=True)
 print('Miniature artifact verified; full production repack still pending.')
