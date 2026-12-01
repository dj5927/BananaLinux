#!/usr/bin/env python3
"""Same-version eMMC OS repair through the inactive A/B slot, never a disk wipe."""
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import time
import uuid

RUN=Path('/run/banana')
DATA=Path('/data/banana')
ETC=Path('/etc/banana')
SYS=Path('/sys')
MOUNTS=Path('/proc/self/mountinfo')
BOOT=Path('/boot')
UPDATE='/usr/libexec/banana/update'
MAX_PACKAGE=1024**3


def atomic(p,text):
    p.parent.mkdir(parents=True,exist_ok=True)
    q=p.with_name(p.name+'.new')
    with q.open('w') as f:
        f.write(text);f.flush();os.fsync(f.fileno())
    q.replace(p)


def status(text):
    atomic(RUN/'emmc-reinstall-status',text+'\n')


def preflight():
    board=(ETC/'board').read_text().strip();version=(ETC/'version').read_text().strip()
    if board not in ('rgds','rgds-plus') or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,5}(?:-[A-Za-z0-9.-]+)?',version):
        raise RuntimeError('지원하지 않는 기기 또는 버전입니다.')
    disk=(RUN/'disk').read_text().strip();slot=(RUN/'slot').read_text().strip()
    if not re.fullmatch(r'/dev/mmcblk[0-9]+',disk) or slot not in ('a','b'):
        raise RuntimeError('현재 시스템 저장소를 확인할 수 없습니다.')
    name=disk[5:];block=SYS/'class/block'/name
    if (block/'device/type').read_text().strip()!='MMC':
        raise RuntimeError('내장 eMMC로 부팅한 상태에서만 강제 재설치할 수 있습니다.')
    rows=[ln.split() for ln in MOUNTS.read_text().splitlines()]
    for mount,part in (('/',name+('p2' if slot=='a' else 'p3')),('/data',name+'p4'),('/boot',name+'p1')):
        found=[r for r in rows if r[4]==mount]
        if len(found)!=1 or (SYS/'dev/block'/found[0][2]).resolve().name!=part:
            raise RuntimeError('eMMC의 실행 슬롯·설정·부팅 파티션이 일치하지 않습니다.')
    if not (DATA/'emmc-install.conf').is_file():
        raise RuntimeError('eMMC 설치 정보를 찾을 수 없습니다. SD 부팅 설치가 필요합니다.')
    conf=(BOOT/'extlinux/extlinux.conf').read_text()
    default=re.findall(r'^DEFAULT\s+(\S+)\s*$',conf,re.M)
    if default!=[slot]:
        raise RuntimeError('적용 대기 중인 부팅 변경이 있습니다. 먼저 재부팅하세요.')
    if not all(re.search(r'^LABEL '+s+r'\s*$',conf,re.M) for s in ('a','b')):
        raise RuntimeError('부팅 설정이 손상됐습니다. SD로 부팅해 eMMC를 다시 설치하세요.')
    other=name+('p3' if slot=='a' else 'p2')
    if any((SYS/'dev/block'/r[2]).resolve().name==other for r in rows):
        raise RuntimeError('재설치할 반대쪽 시스템 슬롯이 사용 중입니다.')
    if (block/'ro').read_text().strip()!='0' or not (SYS/'class/block'/other/'size').is_file():
        raise RuntimeError('eMMC에 기록할 수 없거나 시스템 슬롯이 없습니다.')
    for p in (DATA,DATA/'updates'):
        if p.is_symlink():raise RuntimeError('설치 파일 경로가 올바르지 않습니다.')
    ident={p:(block/p).read_text().strip() for p in ('device/cid','dev','diskseq','size')}
    return dict(disk=disk,slot=slot,board=board,version=version,identity=ident)


def package_path(plan):
    return DATA/'updates'/('banana-'+plan['board']+'-'+plan['version']+'.update.tar')


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024**2),b''):h.update(b)
    return h.hexdigest()


def validate_package(path,plan):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>MAX_PACKAGE:
        raise RuntimeError('재설치 패키지 파일이 올바르지 않습니다.')
    prefix=path.name[:-4]+'/'
    with tarfile.open(path,'r:') as tf:
        entries={}
        total=0
        for entry in tf:
            n=entry.name
            if entry.isdir() and n.rstrip('/')==prefix.rstrip('/'):continue
            if not entry.isfile() or not n.startswith(prefix):raise RuntimeError('패키지 경로 또는 파일 형식이 잘못됐습니다.')
            rel=n[len(prefix):]
            if not rel or '/' in rel or '\\' in rel or str(PurePosixPath(rel))!=rel or rel in ('.','..') or rel in entries:
                raise RuntimeError('패키지에 잘못된 경로나 중복 파일이 있습니다.')
            total+=entry.size
            if entry.size>MAX_PACKAGE or total>MAX_PACKAGE or len(entries)>32:
                raise RuntimeError('패키지 크기 또는 파일 수가 잘못됐습니다.')
            entries[rel]=entry
        def small(name):
            if name not in entries or entries[name].size>65536:raise RuntimeError('패키지 정보가 없거나 너무 큽니다.')
            return tf.extractfile(entries[name]).read().decode().strip()
        if small('board')!=plan['board'] or small('VERSION')!=plan['version']:
            raise RuntimeError('현재 기기·버전과 다른 패키지입니다.')
        sums={}
        for line in small('sha256sums').splitlines():
            match=re.fullmatch(r'([0-9a-f]{64}) [ *]([^/\\]+)',line)
            if not match or match[2] in sums:raise RuntimeError('패키지 체크섬 목록이 잘못됐습니다.')
            sums[match[2]]=match[1]
        dtbs={x for x in entries if x.endswith('.dtb')}
        required={'Image','rootfs.squashfs'}|dtbs
        if not dtbs or not required<=sums.keys() or not sums.keys()<=entries.keys():
            raise RuntimeError('커널·시스템·기기 트리의 체크섬이 빠졌습니다.')
        if set(entries)!={'board','VERSION','sha256sums'}|sums.keys():
            raise RuntimeError('검증되지 않은 파일이 패키지에 들어 있습니다.')
        capacity=int((SYS/'class/block'/(plan['disk'][5:]+('p3' if plan['slot']=='a' else 'p2'))/'size').read_text())*512
        if entries['rootfs.squashfs'].size>capacity or not entries['rootfs.squashfs'].size:
            raise RuntimeError('시스템 이미지가 eMMC 슬롯에 맞지 않습니다.')
        for name,expected in sums.items():
            h=hashlib.sha256()
            with tf.extractfile(entries[name]) as f:
                for b in iter(lambda:f.read(1024**2),b''):h.update(b)
            if h.hexdigest()!=expected:raise RuntimeError('패키지 검증 실패: '+name)
    return sha(path)


def start(args,**kwargs):
    for attempt in range(4):
        try:return subprocess.Popen(args,**kwargs)
        except BlockingIOError:
            if attempt==3:raise
            time.sleep(.1*(attempt+1))


def fetch_package(plan,path):
    path.parent.mkdir(parents=True,exist_ok=True)
    base='https://github.com/dj5927/BananaLinux/releases/download/v'+plan['version']+'/'
    curl=['curl','-fLsS','--proto','=https','--proto-redir','=https','--connect-timeout','20','--speed-limit','1024','--speed-time','60','--retry','2']
    status('downloading checksum')
    with start(curl+['--max-filesize','4096',base+'SHA256SUMS-512-'+plan['board']+'.txt'],stdout=subprocess.PIPE) as p:
        raw,_=p.communicate()
        if p.returncode:raise RuntimeError('현재 버전의 체크섬을 받을 수 없습니다. Wi-Fi와 배포 상태를 확인하세요.')
    expected=[ln.split()[0] for ln in raw.decode().splitlines() if len(ln.split())==2 and ln.split()[1].lstrip('*')==path.name]
    if len(expected)!=1 or not re.fullmatch('[0-9a-f]{64}',expected[0]):raise RuntimeError('공식 체크섬 목록에 재설치 파일이 없습니다.')
    tmp=path.with_suffix(path.suffix+'.reinstall-part')
    if tmp.is_symlink():raise RuntimeError('다운로드 경로가 올바르지 않습니다.')
    try:
        with start(curl+['--max-filesize',str(MAX_PACKAGE),'-o',str(tmp),base+path.name]) as p:
            while p.poll() is None:
                status('downloading '+str(tmp.stat().st_size//1024**2 if tmp.exists() else 0)+' MiB')
                time.sleep(.5)
            if p.returncode:raise RuntimeError('재설치 파일 다운로드 실패. Wi-Fi와 저장 공간을 확인하세요.')
        if sha(tmp)!=expected[0]:raise RuntimeError('공식 체크섬과 다운로드 파일이 다릅니다.')
        tmp.replace(path)
        os.sync()
    finally:tmp.unlink(missing_ok=True)


def verify_prepared(token,path):
    receipt=json.loads((RUN/'emmc-reinstall-prepared.json').read_text())
    if token!=receipt['token'] or preflight()!=receipt['plan'] or str(package_path(receipt['plan']))!=path:
        raise RuntimeError('재설치 확인 정보가 변경됐습니다. 다시 확인하세요.')
    if validate_package(Path(path),receipt['plan'])!=receipt['sha256']:
        raise RuntimeError('재설치 파일이 준비 후 변경됐습니다.')
    (RUN/'emmc-reinstall-prepared.json').unlink()


def main(args):
    RUN.mkdir(parents=True,exist_ok=True)
    if len(args)==3 and args[0]=='verify':
        # Called by update reinstall after it has taken update-apply.lock.
        verify_prepared(args[1],args[2]);return
    if args!=['probe'] and not (len(args)==3 and args[:2]==['run','REINSTALL-EMMC-OS']):
        raise RuntimeError('명시적인 eMMC OS 재설치 동의가 필요합니다.')
    with (RUN/'emmc-reinstall.lock').open('a') as own:
        fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with (RUN/'update-apply.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            plan=preflight()
            if args==['probe']:
                token=uuid.uuid4().hex
                atomic(RUN/'emmc-reinstall-plan.json',json.dumps(dict(token=token,plan=plan)))
                atomic(RUN/'emmc-reinstall-token',token+'\n')
                status('ready '+plan['version']);return
            saved=json.loads((RUN/'emmc-reinstall-plan.json').read_text())
            if saved!=dict(token=args[2],plan=plan):raise RuntimeError('동의 후 시스템 상태가 바뀌었습니다. 다시 확인하세요.')
            (RUN/'emmc-reinstall-plan.json').unlink()
            (RUN/'emmc-reinstall-token').unlink(missing_ok=True)
            (RUN/'emmc-reinstall-result').unlink(missing_ok=True)
            atomic(RUN/'awake.pid',str(os.getpid()))
            try:
                path=package_path(plan)
                if not path.exists():fetch_package(plan,path)
                status('verifying')
                digest=validate_package(path,plan)
                if preflight()!=plan:raise RuntimeError('설치 준비 중 eMMC 상태가 변경됐습니다.')
                if shutil.disk_usage(DATA).free<path.stat().st_size+32*1024**2:
                    raise RuntimeError('재설치 파일을 풀 저장 공간이 부족합니다.')
                atomic(RUN/'emmc-reinstall-prepared.json',json.dumps(dict(token=args[2],plan=plan,sha256=digest)))
            except BaseException:
                (RUN/'awake.pid').unlink(missing_ok=True)
                raise
        # Delegate lock acquisition and all writes to the existing updater.
        # It rechecks the receipt/identity/package while holding its own lock.
        try:
            status('checking')
            env={k:v for k,v in os.environ.items() if not k.startswith('BANANA_')}
            log=DATA/'logs/emmc-reinstall.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as f,start([UPDATE,'reinstall',str(path),args[2]],env=env,stdout=f,stderr=f) as child:
                rc=child.wait()
            line=(RUN/'emmc-reinstall-status').read_text().strip()
            if rc or line!='done '+plan['version']:
                raise RuntimeError('재설치에 실패했습니다. 현재 실행 슬롯은 유지됩니다. 로그: /data/banana/logs/emmc-reinstall.log')
            atomic(RUN/'emmc-reinstall-result',line+'\n')
        finally:
            (RUN/'emmc-reinstall-prepared.json').unlink(missing_ok=True)
            (RUN/'awake.pid').unlink(missing_ok=True)


if __name__=='__main__':
    try:main(sys.argv[1:])
    except BlockingIOError:
        if not (RUN/'emmc-reinstall-status').exists():status('failed: 다른 저장소 작업이 진행 중입니다. 완료 후 다시 시도하세요.')
        sys.exit(1)
    except Exception as e:
        if sys.argv[1:2]!=['verify']:status('failed: '+str(e))
        print(str(e),file=sys.stderr);sys.exit(1)
