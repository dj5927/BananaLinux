#!/usr/bin/env python3
"""Install the running SD system into eMMC. CLI never accepts a target disk."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import errno
import traceback

RUN = Path('/run/banana')
DATA = Path('/data')
WORK = Path('/run/banana/emmc-target')
PHASE = 'starting'
LOCK_WAIT = 3.0
BUSY = '다른 업데이트·설치·포맷 작업이 진행 중입니다. 완료 후 다시 시도하세요.'

class StorageBusy(RuntimeError): pass

def log(text):
    line=time.strftime('%Y-%m-%d %H:%M:%S')+' pid='+str(os.getpid())+' '+PHASE+' '+text+'\n'
    for p in (RUN/'emmc-install.log', DATA/'banana/logs/emmc-install.log'):
        try:
            p.parent.mkdir(parents=True,exist_ok=True)
            if p.exists() and p.stat().st_size>1024**2:p.replace(p.with_suffix('.log.1'))
            with p.open('a',encoding='utf-8') as f:f.write(line)
        except OSError:pass

def phase(name):
    global PHASE
    PHASE=name;log('begin')

def acquire_lock(lock):
    import fcntl
    deadline=time.monotonic()+LOCK_WAIT
    while True:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic()>=deadline:raise StorageBusy(BUSY) from None
            time.sleep(.05)

def run_tool(args, *, input=None, check=False, **kw):
    # Retry only Popen creation: EAGAIN here means no child/tool has started.
    # Never repeat a tool that ran or an operation that may already have written.
    if input is not None:kw['stdin']=subprocess.PIPE
    for attempt in range(4):
        try:
            child=subprocess.Popen(args,**kw)
            break
        except OSError as e:
            if e.errno!=errno.EAGAIN or attempt==3:
                raise RuntimeError('시스템 명령 시작 실패 ('+str(args[0])+'): '+str(e)) from e
            log('tool start EAGAIN; retry '+str(attempt+1)+' '+str(args[0]))
            time.sleep(.1*(attempt+1))
    with child:
        out,err=child.communicate(input)
        result=subprocess.CompletedProcess(args,child.returncode,out,err)
    if check and result.returncode:
        raise subprocess.CalledProcessError(result.returncode,args,output=out,stderr=err)
    return result

def cmd(*args, **kw):
    return run_tool(args, stdout=subprocess.PIPE, text=True, check=True, **kw).stdout.strip()

def status(text):
    RUN.mkdir(parents=True, exist_ok=True)
    temp = RUN / 'emmc-status.new'
    temp.write_text(text + '\n')
    temp.replace(RUN / 'emmc-status')

def installed_info():
    """Read-only preview. Installation itself still requires an SD root."""
    if os.geteuid()!=0:raise RuntimeError('root is required')
    if Path('/etc/banana/board').read_text().strip() not in ('rgds','rgds-plus'):raise RuntimeError('unsupported handheld')
    source=(RUN/'disk').read_text().strip()
    if not source.startswith('/dev/mmcblk') or not source[11:].isdigit():return ''
    if Path('/sys/class/block/'+source[5:]+'/device/type').read_text().strip()!='MMC':return ''
    roots=[ln.split()[2] for ln in Path('/proc/self/mountinfo').read_text().splitlines() if ln.split()[4]=='/']
    if not roots or Path('/sys/dev/block/'+roots[-1]).resolve().name not in (source[5:]+'p2',source[5:]+'p3'):
        raise RuntimeError('running root does not match internal eMMC')
    return 'internal '+Path('/etc/banana/version').read_text().strip()+' '+source

def completed(p, backup):
    """Publish success only after the final readback/flush and unmounts passed."""
    try:version=Path('/etc/banana/version').read_text().strip()
    except OSError:version='unknown'
    line='done eMMC '+version+' '+p['target']+' '+p['slot']
    # Receipt failures must not turn a verified installation into a failure.
    records=((RUN/'emmc-result',line+'\n'),
             (DATA/'banana/logs/emmc-last-install.json',json.dumps(dict(state='complete',version=version,target=p['target'],slot=p['slot'],source=p['source'],time=time.strftime('%Y-%m-%d %H:%M:%S')),ensure_ascii=False)+'\n'),
             (backup/'INSTALL-COMPLETE.txt','Target: '+p['target']+'\nPartition UUIDs: '+','.join(p['guids'])+'\n'))
    for dest,text in records:
        try:
            dest.parent.mkdir(parents=True,exist_ok=True)
            temp=dest.with_name(dest.name+'.new');temp.write_text(text,encoding='utf-8');temp.replace(dest)
        except OSError as e:log('completion receipt warning: '+str(e))
    status(line)

def uuid():
    return Path('/proc/sys/kernel/random/uuid').read_text().strip()

def sha(path, size=None):
    h = hashlib.sha256()
    with open(path, 'rb', buffering=0) as f:
        while size is None or size > 0:
            b = f.read(min(size, 1048576) if size is not None else 1048576)
            if not b:
                if size: raise RuntimeError('short read: ' + str(path))
                break
            h.update(b)
            if size is not None: size -= len(b)
    return h.hexdigest()

def table(disk):
    return json.loads(cmd('sfdisk', '--json', disk))['partitiontable']

# Both supported SD layouts have the same boot area. The eMMC target
# always gets the new layout even while the running SD still has 256 MiB slots.
SECTOR_BYTES = 512
BOOT_START = 32768
BOOT_SECTORS = 131072
ROOT_START = BOOT_START + BOOT_SECTORS
LEGACY_ROOT_SECTORS = 524288
ROOT_SECTORS = 1048576
DATA_START = ROOT_START + 2 * ROOT_SECTORS
MIN_DATA_BYTES = 2 * 1024**3
GPT_TAIL_BYTES = 33 * SECTOR_BYTES


def partition_plan(src, capacity):
    parts = src['partitions']
    if src.get('label') != 'gpt' or src.get('sectorsize', 512) != SECTOR_BYTES or len(parts) != 4:
        raise RuntimeError('unsupported source partition table')
    source_slot = parts[1]['size']
    if source_slot not in (LEGACY_ROOT_SECTORS, ROOT_SECTORS):
        raise RuntimeError('unsupported source partition sizes')
    if [(p['start'],p['size']) for p in parts[:3]] != [
        (BOOT_START,BOOT_SECTORS),(ROOT_START,source_slot),(ROOT_START+source_slot,source_slot)
    ] or parts[3]['start'] != ROOT_START+2*source_slot or parts[3]['size'] <= 0:
        raise RuntimeError('unsupported source partition offsets or sizes')
    if capacity - DATA_START * SECTOR_BYTES - GPT_TAIL_BYTES < MIN_DATA_BYTES:
        raise RuntimeError('eMMC needs at least 2 GiB for settings and runtimes after allocating 512 MiB per system slot')
    guids = [uuid() for _ in range(4)]
    lines = ['label: gpt', 'label-id: ' + uuid(), 'unit: sectors', '']
    # Internal boot uses unique PARTUUIDs and must not shadow a legacy SD label.
    for i, name in enumerate(('boot', 'banana-emmc-a', 'banana-emmc-b')):
        p = parts[i]
        start, size = (BOOT_START, BOOT_SECTORS) if i == 0 else (ROOT_START+(i-1)*ROOT_SECTORS, ROOT_SECTORS)
        lines.append(f'start={start}, size={size}, type={p["type"]}, uuid={guids[i]}, name="{name}"')
    lines.append('start={}, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, uuid={}, name="banana-data"'.format(DATA_START, guids[3]))
    return '\n'.join(lines) + '\n', guids

def probe():
    if os.geteuid() != 0: raise RuntimeError('root is required')
    board = Path('/etc/banana/board').read_text().strip()
    if board not in ('rgds', 'rgds-plus'): raise RuntimeError('unsupported handheld')
    source = (RUN / 'disk').read_text().strip()
    if not source.startswith('/dev/mmcblk') or not source[11:].isdigit():
        raise RuntimeError('boot from a BananaOS SD card first')
    if Path('/sys/class/block/' + source[5:] + '/device/type').read_text().strip() != 'SD':
        raise RuntimeError('installation must run from SD')
    mounts=[ln.split() for ln in Path('/proc/mounts').read_text().splitlines()]
    if not any(row[0]==source+'p4' and row[1]=='/data' and row[2] in ('exfat','vfat') for row in mounts):
        raise RuntimeError('source SD data partition is unavailable')
    if not any(row[0]==source+'p1' and row[1]=='/boot' for row in mounts):
        raise RuntimeError('source SD boot partition is unavailable')
    root=[ln.split()[2] for ln in Path('/proc/self/mountinfo').read_text().splitlines() if ln.split()[4]=='/'][-1]
    if Path('/sys/dev/block/'+root).resolve().name not in (source[5:]+'p2',source[5:]+'p3'):
        raise RuntimeError('running root does not match source SD')
    targets = [p for p in Path('/sys/class/block').glob('mmcblk[0-9]*')
               if p.name[6:].isdigit() and (p/'device/type').is_file()
               and (p/'device/type').read_text().strip() == 'MMC']
    if len(targets) != 1: raise RuntimeError('exactly one internal eMMC is required')
    target = '/dev/' + targets[0].name
    if target == source: raise RuntimeError('source equals target')
    if (targets[0]/'ro').read_text().strip() != '0': raise RuntimeError('eMMC is read-only')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        node=Path('/sys/dev/block/'+line.split()[2]).resolve().name
        if node == targets[0].name or node.startswith(targets[0].name+'p'):
            raise RuntimeError('eMMC is mounted; unmount it first')
    for ln in Path('/proc/mounts').read_text().splitlines():
        if ln.split()[0].startswith(target): raise RuntimeError('eMMC is mounted; unmount it first')
    try:
        swaps = Path('/proc/swaps').read_text().splitlines()[1:]
    except FileNotFoundError:
        # Linux omits /proc/swaps when CONFIG_SWAP=n (our shipped kernel).
        # Other read failures must still abort this preflight.
        swaps = []
    if any(ln.split()[0].startswith(target) for ln in swaps):
        raise RuntimeError('eMMC swap is in use')
    for p in [targets[0], *targets[0].glob(targets[0].name + 'p*')]:
        holders = p/'holders'
        if holders.is_dir() and list(holders.iterdir()): raise RuntimeError('eMMC is in use')
    capacity = int((targets[0]/'size').read_text()) * 512
    layout, guids = partition_plan(table(source), capacity)
    slot = (RUN / 'slot').read_text().strip()
    if slot not in ('a', 'b'): raise RuntimeError('unknown running slot')
    if not Path('/boot/' + slot + '/Image').is_file(): raise RuntimeError('boot files are unavailable')
    for tool in ('dd','sfdisk','partx','mkfs.exfat','mount','umount','blockdev','sync'):
        if shutil.which(tool) is None: raise RuntimeError('missing tool: ' + tool)
    # Backups + copied settings/runtime need space on the source and target.
    settings = [p for p in DATA.iterdir() if p.name not in ('roms','bios','saves','states','screenshots','store','lost+found')]
    needed = sum(p.stat().st_size for d in settings for p in ([d] if d.is_file() else d.rglob('*')) if p.is_file())
    if capacity - DATA_START * SECTOR_BYTES - GPT_TAIL_BYTES < needed + 512*1024**2: raise RuntimeError('settings and runtime do not fit eMMC')
    if shutil.disk_usage(DATA).free < 32*1024**2: raise RuntimeError('SD needs 32 MiB for boot backups')
    return dict(source=source,target=target,capacity=capacity,layout=layout,guids=guids,slot=slot,settings=settings)

def rewrite_extlinux(text, guids, slot):
    lines=[]; label=None
    for line in text.splitlines():
        if line.startswith('DEFAULT '): line='DEFAULT ' + slot
        if line.startswith('LABEL '): label=line.split()[1]
        if line.lstrip().startswith('APPEND '):
            if label not in ('a','b'): raise RuntimeError('unknown extlinux slot')
            tokens=line.split()
            if sum(x.startswith('root=') for x in tokens) != 1: raise RuntimeError('invalid root arguments')
            tokens=[x for x in tokens if not x.startswith('banana.slot=')]
            tokens=[('root=PARTUUID='+guids[1 if label=='a' else 2]) if x.startswith('root=') else x for x in tokens]
            line='  ' + ' '.join(tokens) + ' banana.slot=' + label
        lines.append(line)
    if not all(any(x.startswith('LABEL '+s) for x in lines) for s in ('a','b')):
        raise RuntimeError('missing extlinux slots')
    return '\n'.join(lines)+'\n'

def install(p):
    phase('boot-backup')
    source,target=p['source'],p['target']
    backup=DATA/'banana/backups'/('emmc-'+time.strftime('%Y%m%d-%H%M%S'))
    backup.mkdir(parents=True)
    (backup/'WARNING.txt').write_text('Boot and GPT recovery metadata only. This is NOT a full backup of the erased eMMC.\n')
    cmd('dd','if='+target,'of='+str(backup/'first-16MiB.bin'),'bs=1M','count=16','conv=fsync',stderr=subprocess.DEVNULL)
    with open(target,'rb',buffering=0) as f:
        f.seek(p['capacity']-34*512)
        (backup/'last-34-sectors.bin').write_bytes(f.read(34*512))
    dump=run_tool(['sfdisk','--dump',target],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    (backup/'partition-table.txt').write_text(dump.stdout)
    cmd('sync')
    # This is the first destructive operation. Target was discovered, never supplied by CLI.
    status('writing 2%')
    phase('partition-table')
    run_tool(['sfdisk','--wipe','always','--wipe-partitions','always',target],input=p['layout'],text=True,check=True,stdout=subprocess.DEVNULL)
    # sfdisk normally re-reads the GPT itself. Check the kernel's partition
    # map (not just node existence): the old p3/p4 nodes may still exist after
    # their start sectors moved. Never copy or format using those old offsets.
    def kernel_layout_matches():
        blocks = Path('/sys/class/block')
        name = Path(target).name
        expected = ((BOOT_START,BOOT_SECTORS),(ROOT_START,ROOT_SECTORS),
                    (ROOT_START+ROOT_SECTORS,ROOT_SECTORS),(DATA_START,None))
        try:
            for i, (start, size) in enumerate(expected, 1):
                part = blocks/(name+'p'+str(i))
                if not Path(target+'p'+str(i)).is_block_device():
                    return False
                if int((part/'start').read_text()) != start:
                    return False
                actual = int((part/'size').read_text())
                if (size is None and actual < MIN_DATA_BYTES//SECTOR_BYTES) or (size is not None and actual != size):
                    return False
        except (OSError, ValueError):
            return False
        return True

    for i in range(20):
        if kernel_layout_matches(): break
        if i == 4 and not run_tool(['blockdev','--rereadpt',target], capture_output=True).returncode:
            log('re-read eMMC partition table')
        time.sleep(.2)
    else:
        raise RuntimeError('kernel did not confirm the new eMMC partition layout; install from SD again')
    # Rockchip loader in the user area; hardware boot partitions are never modified.
    phase('bootloader-copy')
    cmd('dd','if='+source,'of='+target,'bs=512','skip=64','seek=64','count=32704','conv=fsync,notrunc',stderr=subprocess.DEVNULL)
    for i in (1,2,3):
        phase('partition-copy-'+str(i))
        status('writing {}%'.format(5+i*20))
        cmd('dd','if='+source+'p'+str(i),'of='+target+'p'+str(i),'bs=4M','conv=fsync,notrunc',stderr=subprocess.DEVNULL)
        cmd('blockdev','--flushbufs',target+'p'+str(i))
        size=int(cmd('blockdev','--getsize64',source+'p'+str(i)))
        if sha(source+'p'+str(i),size)!=sha(target+'p'+str(i),size): raise RuntimeError('eMMC readback mismatch')
    phase('internal-data-format')
    cmd('mkfs.exfat','-L','BANANA-INT',target+'p4')
    WORK.mkdir(parents=True,exist_ok=True)
    try:
        phase('settings-copy')
        cmd('mount','-t','exfat',target+'p4',str(WORK))
        status('writing 80%')
        for item in p['settings']:
            if item.is_dir(): shutil.copytree(item,WORK/item.name,dirs_exist_ok=True)
            elif item.is_file(): shutil.copy2(item,WORK/item.name)
        (WORK/'banana').mkdir(exist_ok=True)
        (WORK/'banana/emmc-install.conf').write_text('version=1\nmedia=sd\n')
        # Runtime settings stay internal. User game folders are read from SD at boot.
        cmd('sync')
    finally:
        cmd('umount',str(WORK),stderr=subprocess.DEVNULL)
    try:
        phase('boot-configuration')
        cmd('mount','-t','vfat',target+'p1',str(WORK))
        conf=WORK/'extlinux/extlinux.conf'
        # The other SD slot may predate PARTUUID-aware slot detection. It must
        # not boot internally until a future OTA installs a compatible system.
        inactive = 'b' if p['slot'] == 'a' else 'a'
        (WORK/inactive/'Image').unlink(missing_ok=True)
        text=rewrite_extlinux(conf.read_text(),p['guids'],p['slot'])
        conf.write_text(text)
        cmd('sync')
        if conf.read_text()!=text: raise RuntimeError('boot configuration readback failed')
    finally:
        cmd('umount',str(WORK),stderr=subprocess.DEVNULL)
    # Loader readback independently from the partition table.
    phase('final-readback')
    cmd('blockdev','--flushbufs',target)
    def boot_hash(disk):
        with open(disk,'rb',buffering=0) as f:
            f.seek(32768); return hashlib.sha256(f.read(16777216-32768)).hexdigest()
    if boot_hash(source)!=boot_hash(target): raise RuntimeError('bootloader readback mismatch')
    cmd('sync')
    completed(p,backup)

def main():
    if sys.argv[1:] not in (['probe'],['install','ERASE-INTERNAL-EMMC']):
        raise RuntimeError('explicit erase confirmation is required')
    RUN.mkdir(parents=True,exist_ok=True)
    phase('storage-lock')
    with open(RUN/'update-apply.lock','a') as lock:
        acquire_lock(lock)
        status('checking')
        phase('preflight')
        if sys.argv[1:] == ['probe']:
            internal=installed_info()
            if internal:
                status(internal)
                return
        p=probe()
        if sys.argv[1:] == ['probe']:
            # Complete diagnostic I/O while locked; publish readiness only
            # after the file descriptor closes below.
            log('probe checked')
        elif sys.argv[1:] == ['install','ERASE-INTERNAL-EMMC']:
            (RUN/'emmc-result').unlink(missing_ok=True)
            (RUN/'awake.pid').write_text(str(os.getpid()))
            try: install(p)
            finally:
                if (RUN/'awake.pid').read_text().strip()==str(os.getpid()): (RUN/'awake.pid').unlink()
        else: raise RuntimeError('explicit erase confirmation is required')
    if sys.argv[1:] == ['probe']:
        status('ready '+p['target']+' '+str(p['capacity']//(1024**3))+' GiB')

def report_failure(e):
    log(traceback.format_exc())
    if isinstance(e,StorageBusy):
        # A duplicate caller must not replace another install's live progress.
        try:
            pid=int((RUN/'awake.pid').read_text())
            args=Path('/proc/'+str(pid)+'/cmdline').read_bytes().split(b'\0')
            if pid!=os.getpid() and any(a.endswith(b'/emmc-install.py') for a in args):
                print(BUSY,file=sys.stderr);return
        except (OSError,ValueError):pass
        message=BUSY
    else:
        message='설치 단계 ['+PHASE+'] 실패: '+str(e)+' / 로그: /data/banana/logs/emmc-install.log'
    status('failed: '+message)
    print(message,file=sys.stderr)

if __name__ == '__main__':
    try: main()
    except Exception as e:
        report_failure(e);sys.exit(1)
