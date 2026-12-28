#!/usr/bin/env python3
"""Private trial: authorize the isolated Tube account on the RG DS GPU render node only."""
import grp
import os
import pwd
import stat
import time
from pathlib import Path

NODE = Path('/dev/dri/renderD128')
SYS = Path('/sys/class/drm/renderD128')
GPU = Path('/sys/devices/platform/fde60000.gpu/drm/renderD128')


def check(st, gid):
    if not stat.S_ISCHR(st.st_mode) or (os.major(st.st_rdev), os.minor(st.st_rdev)) != (226, 128):
        raise ValueError('not the expected DRM render character device')
    state = (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode))
    if state not in ((0, 0, 0o600), (0, gid, 0o660)):
        raise ValueError('unexpected existing render ownership; left unchanged')
    return state


def grant():
    if os.geteuid() != 0:
        raise ValueError('firmware owner required')
    model = Path('/proc/device-tree/compatible').read_bytes().split(b'\0')[0]
    if model not in (b'anbernic,rg-ds', b'anbernic,rg-ds-plus'):
        raise ValueError('unsupported board')
    user = pwd.getpwnam('banana-tube')
    group = grp.getgrnam('banana-tube')
    gid = group.gr_gid
    if not user.pw_uid or not gid or user.pw_gid != gid or group.gr_mem or any(
            p.pw_gid == gid and p.pw_name != user.pw_name for p in pwd.getpwall()):
        raise ValueError('dedicated render group required')
    for parent in (NODE.parent.parent, NODE.parent):
        s = parent.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid != 0 or s.st_mode & 0o022:
            raise ValueError('untrusted device directory')
    if SYS.resolve(strict=True) != GPU or (SYS / 'device/driver').resolve(strict=True).name != 'panfrost' or (SYS / 'dev').read_text().strip() != '226:128':
        raise ValueError('unexpected GPU device identity')
    fd = os.open(NODE, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if check(os.fstat(fd), gid) == (0, gid, 0o660):
            return
        # A pinned O_PATH handle avoids following a substituted device name.
        ref = f'/proc/self/fd/{fd}'
        os.chown(ref, 0, gid)
        try:
            os.chmod(ref, 0o660)
        except BaseException:
            os.chown(ref, 0, 0)
            raise
        if check(os.fstat(fd), gid) != (0, gid, 0o660):
            raise ValueError('render permission verification failed')
    finally:
        os.close(fd)


if __name__ == '__main__':
    try:
        for attempt in range(20):
            try:
                grant()
                break
            except FileNotFoundError:
                if attempt == 19:
                    raise
                time.sleep(0.1)
        print('Tube GPU: dedicated render access ready; primary DRM nodes unchanged')
    except (OSError, KeyError, ValueError) as exc:
        raise SystemExit('Tube GPU: ' + str(exc))
