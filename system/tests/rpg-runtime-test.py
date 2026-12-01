"""Integration test for the same provisioner used on fresh cards and after OTA."""
from pathlib import Path
import importlib.machinery
import importlib.util
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile

loader=importlib.machinery.SourceFileLoader('rpg', str(Path(__file__).resolve().parents[1] /
    'rootfs/usr/libexec/banana/rpg-runtime'))
spec=importlib.util.spec_from_loader(loader.name,loader)
rpg=importlib.util.module_from_spec(spec)
loader.exec_module(rpg)

build=Path(sys.argv[1]).resolve()
board=sys.argv[2]
m=rpg.manifest(build/'root/usr/share/banana/rpg/runtime.json')
stem=f"banana-{board}-{m['version']}.update"
payload=build/stem/rpg.NAME
image=build/'full.img'
archive=(Path(sys.argv[3]) if len(sys.argv) > 3 else build.parent/'assets')/(stem+'.tar')
assert rpg.same(payload,m)
with tempfile.TemporaryDirectory(dir=build) as work:
    root=Path(work)
    sys_data=root/'banana'
    out=rpg.destination(sys_data,m)
    sentinel=sys_data/'settings.conf'
    sentinel.parent.mkdir()
    sentinel.write_text('shelf_order = n3ds\n')
    saves=root/'saves'
    saves.mkdir()
    (saves/'keep.sav').write_bytes(b'unchanged')
    t=json.loads(subprocess.check_output(['sfdisk','--json',str(image)]))['partitiontable']
    assert [p['name'] for p in t['partitions']]==['boot','banana-root-a','banana-root-b']
    sizes=[n['size']*t['sectorsize'] for n in t['partitions'][1:]]
    assert sizes==[256*1024**2]*2
    part=root/'empty-b'
    with image.open('rb') as f, part.open('wb') as p:
        f.seek(t['partitions'][2]['start']*t['sectorsize'])
        remaining=rpg.OFFSET+len(rpg.MAGIC)+m['size']
        while remaining:
            chunk=f.read(min(1024**2,remaining))
            assert chunk
            p.write(chunk)
            remaining-=len(chunk)
    rpg.provision(sys_data,out,m,part,board)
    assert rpg.same(out,m)
    rpg.provision(sys_data,out,m,None,board)
    assert rpg.same(out,m)
    old_runtime=out.with_name('a'*64+'.squashfs')
    old_runtime.write_bytes(b'keep this for rollback')
    out.unlink()
    (sys_data/'updates').mkdir()
    (sys_data/'updates'/archive.name).symlink_to(archive)
    rpg.provision(sys_data,out,m,None,board)
    assert rpg.same(out,m)
    assert old_runtime.read_bytes()==b'keep this for rollback'
    assert (saves/'keep.sav').read_bytes()==b'unchanged'
    assert sentinel.read_text()=='shelf_order = n3ds\n'
    with part.open('r+b') as f:
        f.write(b'hsqs')
    assert not rpg.seed(part,out,m)
    out.write_bytes(b'broken')
    try:
        rpg.write_payload(io.BytesIO(b'corrupt input'), out,m)
    except ValueError:
        pass
    else:
        raise AssertionError('truncated runtime installed')
    assert out.read_bytes()==b'broken'
    assert not list(out.parent.glob('.incoming-*'))
    rpg.provision(sys_data,out,m,None,board)
    assert rpg.same(out,m)
    print('FRESH_IMAGE_AND_OTA_RECOVERY_CHECKSUM_USERDATA_ROLLBACK_PASS',board)

# v66 already booted this runtime. Verify the new image preserved all versioned
# executables, library symlinks and mode bits by inspecting the packaged image.
old={'rgds':'rgds.package.1kbrW8','rgds-plus':'rgds-plus.package.LsqyBk'}[board]
original=(build.parent.parent/'banana-v66-stable'/old/'root/usr/lib/banana/rpg')
if original.is_dir():
    with tempfile.TemporaryDirectory(dir=build) as work:
        dest=Path(work)/'unpacked'
        subprocess.run(['unsquashfs','-no-progress','-d',str(dest),str(payload)],check=True,
                       stdout=subprocess.DEVNULL)
        for f in original.rglob('*'):
            g=dest/f.relative_to(original)
            a,b=f.lstat(),g.lstat()
            assert a.st_mode==b.st_mode,(f,g)
            if f.is_symlink():
                assert os.readlink(f)==os.readlink(g),(f,g)
            elif f.is_file():
                with f.open('rb') as af,g.open('rb') as bf:
                    assert hashlib.file_digest(af,'sha256').digest()==hashlib.file_digest(bf,'sha256').digest(),f
        print('RUNTIME_BYTES_MODES_LINKS_IDENTICAL',board)
        syspath=build/'root'
        ld=syspath/'lib/ld-linux-aarch64.so.1'
        for sysname, folder, exe in [('easyrpg','easyrpg','easyrpg-player'),('mkxp','mkxp','mkxp-z'),
                *[('mkxp', 'mkxp/runtimes/'+v,'mkxp-z') for v in ['ruby18','ruby19','ruby31']]]:
            libs=':'.join(map(str,[dest/folder/'lib',dest/sysname/'lib',dest/'common/lib',syspath/'usr/lib',syspath/'lib']))
            p=subprocess.run(['qemu-aarch64','-L',str(syspath),str(ld),'--library-path',libs,'--list',str(dest/folder/exe)],
                             check=True,capture_output=True,text=True)
            assert 'not found' not in p.stdout,p.stdout
        print('EMULATOR_ARM64_DYNAMIC_DEPENDENCIES_PASS',board)
