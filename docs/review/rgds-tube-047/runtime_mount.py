#!/usr/bin/env python3
"""Optional RG DS trial runtime mounting. Not called by stable firmware.

Requires an immutable, explicitly trial-enabled pin and RG DS device model.
Only fixed SD regular files are opened, loop devices are read-only, and the
squashfs parser sees only the authenticated dm-verity mapping. No raw SD
partition operations, writes to the SD/runtime image, or unverified fallback.
Device execution is not qualified yet; fixtures test the pure table contract.
"""
import os
import fcntl
import time
import re
import stat
import subprocess
from pathlib import Path
from runtime_preflight import POINT, parse_mountinfo
from runtime_owner_check import MAP_NAME, immutable_pin, inspect, decode_verity_table, dmsetup_path

DATA = Path("/data/banana/tube-runtime-0.8.0.47")
IMAGE = DATA / "tube-rgds-runtime-candidate.squashfs"
TREE = DATA / "tube-rgds-runtime-candidate.verity"
RECEIPT = Path("/run/banana/tube-runtime-qualified")
POWERING_OFF = Path("/run/banana/powering-off")


def build_table(pin, data_dev, tree_dev):
    for key in ("root_hash", "salt"):
        if not isinstance(pin.get(key), str) or not re.fullmatch(r"[a-f0-9]{64}", pin[key]):
            raise ValueError("invalid firmware digest")
    blocks = pin.get("data_blocks")
    if type(blocks) is not int or not 0 < blocks <= 262144:
        raise ValueError("invalid trial image block count")
    if (pin.get("format"),pin.get("algorithm"),pin.get("data_block_size"),
            pin.get("hash_block_size"),pin.get("superblock")) != (1,"sha256",4096,4096,False):
        raise ValueError("unsupported trial format")
    if pin.get("image",{}).get("bytes") != blocks * 4096:
        raise ValueError("wrong image size")
    size=pin.get("tree",{}).get("bytes")
    if type(size) is not int or not 0 < size <= 64*1024*1024 or size % 4096:
        raise ValueError("wrong tree size")
    table=f"0 {blocks*8} verity 1 {data_dev} {tree_dev} 4096 4096 {blocks} 0 sha256 {pin['root_hash']} {pin['salt']}"
    decode_verity_table(table,blocks)
    return table


def command(argv, *, fds=(), capture=False):
    result=subprocess.run(argv, check=True, text=True, pass_fds=fds, timeout=10,
                          stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          env={"PATH":"/usr/sbin:/sbin:/usr/bin:/bin","LC_ALL":"C"})
    return result.stdout.strip() if capture else None


def trusted_helper(name, directories):
    for directory in directories:
        path=Path(directory)/name
        try:
            st=path.stat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022 and st.st_mode&0o111:
            return str(path)
    raise ValueError("required trial utility absent: "+name)


def open_regular(path, expected):
    for parent in (path.parent, path.parent.parent, path.parent.parent.parent):
        if not stat.S_ISDIR(parent.lstat().st_mode):
            raise ValueError("runtime SD directory is not a real directory")
    fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK)
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_size!=expected:
        os.close(fd);raise ValueError("wrong SD candidate file/size")
    return fd


def dev_number(path):
    st=Path(path).stat()
    if not stat.S_ISBLK(st.st_mode):
        raise ValueError("loop device missing")
    name=f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    if (Path("/sys/dev/block")/name/"ro").read_text().strip()!="1":
        raise ValueError("loop device not read-only")
    return name


def prepare():
    if POWERING_OFF.exists():raise ValueError("device shutting down")
    if os.geteuid()!=0:
        raise ValueError("native firmware owner required")
    model=Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[0]
    if model not in (b"anbernic,rg-ds",b"anbernic,rg-ds-plus"):
        raise ValueError("unsupported device")
    pin=immutable_pin(Path("/proc/self/mountinfo").read_text())
    if pin.get("trial_enabled") is not True:
        raise ValueError("optional runtime not enabled in immutable firmware")
    build_table(pin,"7:0","7:1") # validate before any device action
    from runtime_seed import provision
    if not os.path.ismount('/data'): raise ValueError('data not mounted')
    provision(DATA.parent,Path('/etc/banana/board').read_text().strip(),Path('/etc/banana/version').read_text().strip(),pin)
    loop=trusted_helper("losetup",("/usr/sbin","/sbin"))
    if "util-linux" not in command([loop,"--version"],capture=True):
        raise ValueError("full util-linux losetup required")
    dm=dmsetup_path()
    mount=trusted_helper("mount",("/bin","/usr/bin"))
    umount=trusted_helper("umount",("/bin","/usr/bin"))
    st=Path(POINT).parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
        raise ValueError("untrusted runtime parent")
    # Do not touch existing mounts, mapping names or directories.
    point=Path(POINT)
    if point.exists() or point.is_symlink() or Path("/dev/mapper",MAP_NAME).exists() or RECEIPT.exists() or RECEIPT.is_symlink():
        raise ValueError("runtime already provisioned or obstructed")
    point.mkdir(mode=0o755)
    loops=[];fds=[];mapped=False;mounted=False
    try:
        for path,size in ((IMAGE,pin["image"]["bytes"]),(TREE,pin["tree"]["bytes"])):
            fd=open_regular(path,size);fds.append(fd)
            device=command([loop,"--find","--show","--read-only",f"/proc/self/fd/{fd}"],fds=(fd,),capture=True)
            if not re.fullmatch(r"/dev/loop[0-9]+",device) or device in loops:
                raise ValueError("unexpected loop device response")
            loops.append(device);dev_number(device)
        if POWERING_OFF.exists():raise ValueError("device shutting down")
        table=build_table(pin,dev_number(loops[0]),dev_number(loops[1]))
        command([dm,"create",MAP_NAME,"--readonly","--table",table])
        mapped=True
        command([mount,"-t","squashfs","-o","ro,nosuid,nodev",f"/dev/mapper/{MAP_NAME}",POINT])
        mounted=True
        observed=inspect()
        major,minor=observed["device"].split(":")
        receipt=f"TUBE1 {observed['mount_id']} {major} {minor}\n".encode("ascii")
        fd=os.open(RECEIPT,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_CLOEXEC|os.O_NOFOLLOW,0o600)
        try:
            if os.write(fd,receipt)!=len(receipt):raise OSError("incomplete runtime receipt")
        except BaseException:
            RECEIPT.unlink(missing_ok=True)
            raise
        finally:os.close(fd)
        return observed
    except BaseException:
        # Never detach backing devices while any dependent mapping remains.
        if mounted or any(r[3]==POINT for r in parse_mountinfo(Path("/proc/self/mountinfo").read_text())):
            command([umount,POINT])
        if mapped:
            command([dm,"remove",MAP_NAME])
        for device in reversed(loops):
            command([loop,"--detach",device])
        point.rmdir()
        raise
    finally:
        for fd in fds:os.close(fd)


def release():
    """Shutdown: only release the exact verified runtime owned this boot."""
    if os.geteuid()!=0:
        raise ValueError("native firmware owner required")
    if not RECEIPT.exists():return
    fd=os.open(RECEIPT,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077 or not 0<st.st_size<128:
            raise ValueError("untrusted runtime receipt")
        receipt=os.read(fd,128)
    finally:os.close(fd)
    observed=inspect()
    major,minor=observed["device"].split(":")
    if receipt!=f"TUBE1 {observed['mount_id']} {major} {minor}\n".encode("ascii"):
        raise ValueError("runtime receipt mismatch")
    devices=[]
    for dev in (observed["data_device"],observed["hash_device"]):
        name=(Path("/sys/dev/block")/dev).resolve(strict=True).name
        if not re.fullmatch(r"loop[0-9]+",name):
            raise ValueError("not an owned loop device")
        path="/dev/"+name
        if dev_number(path)!=dev:raise ValueError("loop identity changed")
        devices.append(path)
    from runtime_seed import provision
    if not os.path.ismount('/data'): raise ValueError('data not mounted')
    provision(DATA.parent,Path('/etc/banana/board').read_text().strip(),Path('/etc/banana/version').read_text().strip(),pin)
    loop=trusted_helper("losetup",("/usr/sbin","/sbin"))
    if "util-linux" not in command([loop,"--version"],capture=True):
        raise ValueError("full util-linux losetup required")
    # No lazy unmount or forced removal: a live user prevents detaching.
    command([trusted_helper("umount",("/bin","/usr/bin")),POINT])
    command([dmsetup_path(),"remove",MAP_NAME])
    for device in reversed(devices):command([loop,"--detach",device])
    RECEIPT.unlink()
    Path(POINT).rmdir()


def run_locked(releasing):
    if os.geteuid()!=0:raise ValueError("native firmware owner required")
    st=Path("/run/banana").lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
        raise ValueError("untrusted runtime parent")
    fd=os.open("/run/banana/tube-runtime.lock",os.O_CREAT|os.O_RDWR|os.O_CLOEXEC|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o077:
            raise ValueError("untrusted runtime lock")
        deadline=time.monotonic()+5
        while True:
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);break
            except BlockingIOError:
                if not releasing or time.monotonic()>=deadline:raise ValueError("runtime transition busy")
                time.sleep(.05)
        return release() if releasing else prepare()
    finally:os.close(fd)


if __name__=="__main__":
    import argparse, json
    p=argparse.ArgumentParser();p.add_argument("--release",action="store_true");args=p.parse_args()
    try:
        result=run_locked(args.release)
        if not args.release:print(json.dumps(result,sort_keys=True))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        raise SystemExit("Tube trial runtime unavailable: "+str(exc))
