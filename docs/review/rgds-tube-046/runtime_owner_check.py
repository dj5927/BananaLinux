#!/usr/bin/env python3
"""Firmware-side read-only authenticated-runtime preflight.

Install only in the immutable firmware, not in the writable SD data folder.
The current trial does not invoke this automatically, attach loops, mount
filesystems, change permissions, or run any app. No device state is changed.
"""
import json
import os
import stat
import subprocess
from pathlib import Path
from runtime_preflight import POINT, DEVICE, verify, parse_mountinfo

PIN = Path("/etc/banana/tube-runtime-pin.json")
MAP_NAME = "banana-tube-runtime"
DMSETUP = (Path("/sbin/dmsetup"), Path("/usr/sbin/dmsetup"))

def dmsetup_path():
    for path in DMSETUP:
        try: st=path.stat()
        except FileNotFoundError: continue
        if stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022 and st.st_mode&0o111:
            return str(path)
    raise ValueError("firmware dmsetup unavailable")


def decode_verity_table(text, blocks):
    """Accept a single read-only verity target with no weakening options.

    Kernel v7.2.7 Documentation/admin-guide/device-mapper/verity.rst:
    version, data/hash devices, block sizes, count, hash start, digest/salt.
    The regular-file qualification has no superblock and hash offset zero.
    """
    lines = text.strip().splitlines()
    if len(lines) != 1:
        raise ValueError("not one verity target")
    row = lines[0].split()
    if len(row) not in (13, 14) or row[0] != "0" or row[2] != "verity":
        raise ValueError("unsupported mapping table")
    if len(row) == 14 and row[13] != "0":
        raise ValueError("unexpected verity options")
    if type(blocks) is not int or blocks <= 0 or row[1] != str(blocks * 8):
        raise ValueError("unexpected mapping size")
    if not DEVICE.fullmatch(row[4]) or not DEVICE.fullmatch(row[5]) or row[4] == row[5]:
        raise ValueError("expected independent data/hash devices")
    if row[3] != "1" or row[6:8] != ["4096", "4096"] or row[8] != str(blocks) or row[9] != "0":
        raise ValueError("unsupported mapping geometry")
    return dict(verity_target=True, format=1, data_block_size=4096,
                hash_block_size=4096, data_blocks=blocks, superblock=False,
                algorithm=row[10], root_hash=row[11], salt=row[12],
                data_device=row[4], hash_device=row[5])


def immutable_pin(mountinfo):
    roots = [r for r in parse_mountinfo(mountinfo) if r[3] == "/"]
    if len(roots) != 1 or roots[0][5] != "squashfs" or "ro" not in roots[0][4] or "ro" not in roots[0][6]:
        raise ValueError("immutable firmware root required")
    # A separate mount over the intended pin could bypass immutable rootfs.
    if any(r[3] != "/" and (str(PIN) == r[3] or str(PIN).startswith(r[3] + "/"))
           for r in parse_mountinfo(mountinfo)):
        raise ValueError("pin not on immutable root")
    for parent in (PIN.parent, PIN.parent.parent):
        st = parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022:
            raise ValueError("untrusted firmware pin directory")
    fd = os.open(PIN, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != 0 or st.st_mode & 0o022 or not 0 < st.st_size <= 8192:
            raise ValueError("untrusted firmware pin")
        raw = os.read(fd, 8193)
        if len(raw) != st.st_size:
            raise ValueError("incomplete firmware pin")
    finally:
        os.close(fd)
    return json.loads(raw)


def inspect():
    if os.geteuid() != 0:
        raise ValueError("native firmware owner required")
    mountinfo = Path("/proc/self/mountinfo").read_text()
    pin = immutable_pin(mountinfo)
    candidates = [r for r in parse_mountinfo(mountinfo) if r[3] == POINT]
    if len(candidates) != 1:
        raise ValueError("runtime unavailable")
    mid, dev = candidates[0][:2]
    sysdev = Path("/sys/dev/block") / dev
    if (sysdev / "dm/name").read_text().strip() != MAP_NAME or (sysdev / "ro").read_text().strip() != "1":
        raise ValueError("wrong kernel mapping")
    # The registered mapping is independently tied to the mounted dev_t.
    node = Path("/dev/mapper") / MAP_NAME
    st = node.stat()
    if not stat.S_ISBLK(st.st_mode) or f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}" != dev:
        raise ValueError("wrong device-map node")
    # The fixed dmsetup is supplied by firmware. No shell or arbitrary mapping.
    table = subprocess.check_output([dmsetup_path(), "table", MAP_NAME], text=True, timeout=2,
                                    env={"PATH": "/sbin:/usr/sbin:/usr/bin:/bin", "LC_ALL": "C"})
    observed = decode_verity_table(table, pin["data_blocks"])
    observed.update(mapping_readonly=True, device=dev, mount_id=mid)
    # Re-read actual mount identity after kernel table observation.
    verify(Path("/proc/self/mountinfo").read_text(), pin, observed)
    return {"mount_id": mid, "device": dev, "root_hash": pin["root_hash"],
            "data_device": observed["data_device"], "hash_device": observed["hash_device"],
            "scope": "read-only kernel observation; caller must retain verified mount"}


if __name__ == "__main__":
    try:
        print(json.dumps(inspect(), sort_keys=True))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        raise SystemExit("Tube runtime unavailable: " + str(exc))
