#!/usr/bin/env python3
"""Run production RG DS updater logic on regular files only. Never run as root."""
import argparse
import hashlib
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import tarfile

def expect(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def digest(p, size=None):
    h = hashlib.sha256()
    with p.open('rb') as f:
        while size is None or size:
            buf = f.read(1048576 if size is None else min(size, 1048576))
            if not buf:
                break
            h.update(buf)
            if size is not None:
                size -= len(buf)
    expect(size in (None, 0), 'hash input shorter than expected')
    return h.hexdigest()

def replace_once(s, a, b):
    expect(s.count(a) == 1, f'unsupported updater fixture seam: {a}')
    return s.replace(a, b)

def main():
    a = argparse.ArgumentParser()
    for name in ('updater', 'extlinux', 'package'):
        a.add_argument(name, type=Path)
    a.add_argument('board', choices=('rgds', 'rgds-plus'))
    a.add_argument('sha256')
    a.add_argument('--tmpdir', type=Path, default=Path(__file__).resolve().parent)
    a.add_argument('--slots', choices=('a','b','both'), default='both')
    o = a.parse_args()
    expect(os.getuid() != 0, 'do not run this test as root')
    for p in (o.updater, o.extlinux, o.package):
        expect(p.is_file(), f'not a regular input: {p}')
    expect(digest(o.package) == o.sha256, 'outer package SHA mismatch')
    dt = 'rk3568-anbernic-rg-ds' + ('-plus' if o.board == 'rgds-plus' else '')
    source = o.updater.read_text()
    print('updater_sha256', digest(o.updater), 'extlinux_sha256', digest(o.extlinux),
          'package_sha256', o.sha256, flush=True)
    # The production updater unpacks the tar itself. Check safe filenames/type first.
    with tarfile.open(o.package, 'r:') as tar:
        members = tar.getmembers()
        roots = {Path(m.name).parts[0] for m in members}
        expect(len(roots) == 1, 'expected one package directory')
        root, = roots
        expect(re.fullmatch(r'banana-[a-z0-9.-]+\.update', root), 'odd package name')
        expect(all(re.fullmatch(r'[a-zA-Z0-9_.-]+', p) and p not in ('.','..')
                   for m in members for p in Path(m.name).parts), 'unsafe member names')
        expect(len({m.name for m in members}) == len(members), 'duplicate members')
        expect(all((m.isdir() and m.name == root) or
                   (m.isfile() and len(Path(m.name).parts)==2) for m in members),
               'unexpected archive hierarchy/types')
        def asset(name):
            return tar.extractfile(f'{root}/{name}').read()
        version = asset('VERSION').decode().strip()
        expect(asset('board').decode().strip() == o.board, 'board mismatch')
        sums = {name: sha for sha,name in
                (line.split() for line in asset('sha256sums').decode().splitlines())}
        expect(all(re.fullmatch(r'[0-9a-f]{64}', s) and
                   re.fullmatch(r'[A-Za-z0-9_.-]+', n) and n not in ('.','..')
                   for n,s in sums.items()), 'unsafe manifest')
        expect(asset('boot-confirm').strip() == b'banana-boot-trial-v1', 'requires trial marker')
        size = tar.getmember(f'{root}/rootfs.squashfs').size
        expect(0 < size <= 536870912, 'root exceeds 512 MiB')
    for active in ('ab' if o.slots=='both' else o.slots):
        target = 'b' if active == 'a' else 'a'
        with tempfile.TemporaryDirectory(prefix='ota-ab-files-', dir=o.tmpdir) as tmp:
            t = Path(tmp)
            for d in ('boot/a','boot/b','boot/extlinux','bin','dev','run','data/banana/updates',
                      'data/saves/nds','sys/class/block/mmcblk0p2','sys/class/block/mmcblk0p3'):
                (t/d).mkdir(parents=True,exist_ok=True)
            disks = {s:t/f'dev/mmcblk0p{i}' for s,i in (('a',2),('b',3))}
            for s,i in (('a',2),('b',3)):
                p=disks[s]
                with p.open('xb') as f:
                    f.write(f'original root {s}'.encode())
                    f.seek(536870911)
                    f.write(s.encode())
                (t/f'sys/class/block/mmcblk0p{i}/size').write_text('1048576\n')
                (t/f'sys/class/block/mmcblk0p{i}/uevent').write_text(f'PARTNAME=banana-root-{s}\n')
                (t/f'boot/{s}/Image').write_text(f'original kernel {s}')
                (t/f'boot/{s}/{dt}.dtb').write_text(f'original DTB {s}')
            ext=t/'boot/extlinux/extlinux.conf'
            original=re.sub(r'^DEFAULT .*$',f'DEFAULT {active}',
                            o.extlinux.read_text().replace('@DTB@',dt),flags=re.M)
            ext.write_text(original)
            run=t/'run'
            (run/'disk').write_text(str(t/'dev/mmcblk0')+'\n')
            (run/'slot').write_text(active+'\n')
            (t/'data/banana/settings.conf').write_bytes(b'language = ko\r\n')
            (t/'data/saves/nds/progress.sav').write_bytes(bytes(range(256))*32)
            (t/'dev/mmcblk0p4').write_bytes(b'untouched data device fixture')
            protected = [disks[active],t/f'boot/{active}/Image',t/f'boot/{active}/{dt}.dtb',
                         t/'data/banana/settings.conf',t/'data/saves/nds/progress.sav',t/'dev/mmcblk0p4']
            before = {str(p):digest(p) for p in protected}
            rewritten = source
            # Fail closed on missing seams; no mount, real /dev, global caches or root.
            for x,y in (
                ('[ -b "$PART" ]','[ -f "$PART" ] && [ ! -L "$PART" ]'),
                ('d=${DISK#/dev/mmcblk}',f'd=${{DISK#{t}/dev/mmcblk}}'),
                ('echo 3 > /proc/sys/vm/drop_caches','echo 3 > /dev/null'),
                ('/usr/libexec/banana/boot-syncfs',str(t/'bin/boot-syncfs')),
                ('[ "$(id -u)" -eq 0 ]','[ "$BANANA_RUN" = "'+str(run)+'" ]')):
                rewritten=replace_once(rewritten,x,y)
            rewritten=(rewritten.replace('/boot/',f'{t}/boot/').replace(' /boot ',f' {t}/boot ')
                       .replace('/sys/class/block/',f'{t}/sys/class/block/'))
            script=t/'update'
            script.write_text(rewritten)
            for name, body in {
                'mount': '#!/bin/sh\n[ "$1" = -o ] && [ "$3" = "'+str(t/'boot')+'" ]\n',
                'boot-syncfs': '#!/bin/sh\nsync -f "$1"\n',
            }.items():
                shim=t/'bin'/name
                shim.write_text(body)
                shim.chmod(0o755)
            env=dict(PATH=f'{t}/bin:/usr/bin:/bin',LANG='C',BANANA_RUN=str(run),
                     BANANA_DATA=str(t/'data/banana'),BANANA_BOARD=o.board,BANANA_VERSION='0.8.0.41')
            def update(*args, expected=0):
                res=subprocess.run(['/bin/sh',str(script),*map(str,args)],env=env,text=True,
                                   stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
                print(' '.join(map(str,args[:2])),res.returncode,res.stdout.strip(),flush=True)
                expect(res.returncode == expected, 'unexpected updater return')
                return res.stdout.strip()
            bad=t/'bad'
            bad.mkdir()
            for f in ('Image','rootfs.squashfs','boot-confirm',f'{dt}.dtb'):
                (bad/f).write_bytes(b'bad '+f.encode())
            (bad/'VERSION').write_text(version)
            (bad/'board').write_text(o.board)
            (bad/'sha256sums').write_text('0'*64+'  Image\n')
            other_before=digest(disks[target])
            expect('hash is wrong' in update('apply',bad,expected=1), 'missing corruption rejection')
            expect(ext.read_text()==original and digest(disks[target])==other_before
                   and (t/f'boot/{target}/Image').read_text()==f'original kernel {target}',
                   'preflight damaged either slot')
            update('apply',o.package.resolve())
            expect((run/'update-status').read_text().strip()==f'done {version}', 'missing completion')
            expect(ext.read_text()==original.replace(f'DEFAULT {active}',f'DEFAULT {target}'),
                   'extlinux changed beyond default or did not switch')
            expect(digest(disks[target],size)==sums['rootfs.squashfs'], 'wrong written root checksum')
            expect(disks[target].stat().st_size==536870912, 'slot resized')
            with disks[target].open('rb') as f:
                f.seek(-1,2)
                expect(f.read()==target.encode(), 'untouched tail clobbered')
            for name in ['Image',*(n for n in sums if n.endswith('.dtb'))]:
                expect(digest(t/'boot'/target/name)==sums[name], 'wrong boot file '+name)
            expect(not (t/'data/banana/updates/.unpack').exists(), 'staging not cleaned')
            record=t/'boot/banana-boot-trial'
            wanted=f'{target} {active} {version} {sums["rootfs.squashfs"]}'
            expect(record.read_text().strip()==wanted+' 0', 'wrong boot trial record')
            (run/'slot').write_text(target+'\n')
            (run/'boot-volume-verified').touch()
            env['BANANA_VERSION']=version
            expect(update('boot-trial','start')==sums['rootfs.squashfs']+' 0','unexpected trial start')
            expect(record.read_text().strip()==wanted+' 1','trial start not durable in fixture')
            update('boot-trial','rollback',sums['rootfs.squashfs'],'timeout')
            expect(ext.read_text()==original and not record.exists(), 'rollback not complete')
            expect(f'slot {target} to {active} (timeout)' in (t/'boot/banana-rolled-back').read_text(),
                   'rollback status not persisted')
            expect(before == {str(p):digest(p) for p in protected}, 'active slot or live data changed')
            expect(digest(disks[target],size)==sums['rootfs.squashfs'],'new root changed during rollback')
            print('PASS',o.board,version,active+'->'+target+'->'+active, size,
                  'root_sha256',sums['rootfs.squashfs'],flush=True)

if __name__=='__main__':
    main()
