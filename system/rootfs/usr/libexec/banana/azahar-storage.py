#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""One Azahar layout for boot, the launcher, settings and the CIA installer."""
from contextlib import contextmanager, nullcontext
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import select
import shutil
import stat
import subprocess
import sys
import tempfile

LEGACY = Path('saves/3ds/SkullAzaharSA-b2')
SAVE = Path('saves/3ds/azahar')
APP = Path('banana/emulators/azahar')
SAVE_DIRS = ('sdmc', 'nand', 'states')
APP_DIRS = ('profiles', 'fonts', 'cache', 'logs', 'lizahar-games', 'slot-previews')
ENGINE_DIRS = ('config', 'cache', 'sysdata', 'log', 'cheats', 'external_dlls',
               'shaders', 'dump', 'load', 'icons')
MARK = '.banana-azahar-layout-1'
RUN = Path('/run/banana')


def exists(path):
    return os.path.lexists(path)


def checked(path):
    for ancestor in (*reversed(path.parents), path):
        if ancestor.is_symlink():
            raise OSError(errno.ELOOP, 'Symbolic link in Azahar storage', str(ancestor))
    return path


def roots(data):
    """Return (settings root, physical Azahar data root, legacy flag)."""
    old = checked(data / LEGACY)
    if old.is_dir():
        return old, checked(old / 'Azahar'), True
    return checked(data / APP), checked(data / SAVE), False


def settings_root(data):
    return roots(data)[0]


@contextmanager
def session(run=RUN, *, nonblocking=True):
    run.mkdir(parents=True, exist_ok=True)
    with checked(run / 'nintendo-3ds-session.lock').open('ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
        os.set_inheritable(lock.fileno(), True)
        yield lock.fileno()


def signature(path):
    mode = path.lstat().st_mode
    if stat.S_ISREG(mode):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    if stat.S_ISDIR(mode):
        return {p.name: signature(p) for p in path.iterdir()}
    raise OSError(errno.EINVAL, 'Unsupported entry in Azahar storage', str(path))


def sync_all():
    # It also works on exFAT/FAT32, where directory fsync may not be available.
    os.sync()


def copy_verified(src, dst, expected):
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copyfile(src, dst)
    if signature(dst) != expected:
        raise OSError(errno.EIO, 'Azahar copy verification failed', str(dst))


def backup_root(data, old, external=Path('/run/sd2')):
    # /data/saves is sometimes a bind of the removable card. Avoid copying the
    # backup to internal memory or moving anything across filesystems.
    st = old.stat()
    for base, source in ((data, old), (external, external/LEGACY)):
        # Linux rename across a bind mount can return EXDEV even if st_dev
        # matches. Use paths on the same physical mount and verify the alias.
        if (not base.is_dir() or base.stat().st_dev != st.st_dev
                or not checked(source).is_dir() or not os.path.samestat(source.stat(), st)):
            continue
        p = checked(base/'banana/backups/azahar')
        p.mkdir(parents=True, exist_ok=True)
        if p.stat().st_dev == st.st_dev:
            return p, source
    raise OSError(errno.EXDEV, 'No same-media Azahar backup directory available')


def migrate(data, *, external=Path('/run/sd2')):
    """Called with the session lock, after the firmware mounts/binds saves."""
    old = checked(data / LEGACY)
    if not old.is_dir():
        return False
    app, saves = checked(data / APP), checked(data / SAVE)
    if exists(saves) and (not saves.is_dir() or not (saves/MARK).is_file()):
        raise FileExistsError(errno.EEXIST, 'Both old and new Azahar saves exist; not merging', str(saves))
    backup, source = backup_root(data, old, external)
    src_engine = checked(old/'Azahar')
    entries = [(p, app/p.name) for p in old.iterdir() if p.name != 'Azahar']
    sd_entries = []
    if src_engine.is_dir():
        for p in src_engine.iterdir():
            if p.name in SAVE_DIRS:
                sd_entries.append((p, saves/p.name))
            else:
                entries.append((p, app/'engine'/p.name))
    expected = {src: signature(src) for src, _ in (*entries, *sd_entries)}
    for src, dst in entries:
        if exists(checked(dst)) and signature(dst) != expected[src]:
            raise FileExistsError(errno.EEXIST, 'Conflicting Azahar setting; not overwriting', str(dst))
    app.mkdir(parents=True, exist_ok=True)
    if not exists(saves):
        with tempfile.TemporaryDirectory(prefix='.azahar-stage-', dir=saves.parent) as stage:
            stage = Path(stage)/'verified'
            stage.mkdir()
            for src, dst in sd_entries:
                copy_verified(src, stage/dst.name, expected[src])
            (stage/MARK).write_text('verified\n')
            sync_all()
            if exists(saves):
                raise FileExistsError(errno.EEXIST, 'Azahar destination appeared', str(saves))
            stage.rename(saves)
    for src, dst in sd_entries:
        if not exists(checked(dst)) or signature(dst) != expected[src]:
            raise OSError(errno.EIO, 'Existing migration differs; retaining the original', str(dst))
    for src, dst in entries:
        if exists(dst):
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.azahar-stage-', dir=dst.parent) as stage:
            copied = Path(stage)/'verified'
            copy_verified(src, copied, expected[src])
            sync_all()
            if exists(dst):
                raise FileExistsError(errno.EEXIST, 'Azahar setting appeared', str(dst))
            copied.rename(dst)
    if any(signature(p) != checksum for p, checksum in expected.items()):
        raise OSError(errno.EBUSY, 'Legacy Azahar data changed during migration')
    sync_all()
    # A fresh unique directory allows an earlier manual backup to coexist.
    with_name = Path(tempfile.mkdtemp(prefix='before-layout-', dir=backup))
    source.rename(with_name / old.name)
    sync_all()
    return True


def prepare(data):
    app, saves, legacy = roots(data)
    saves.mkdir(parents=True, exist_ok=True)
    for name in APP_DIRS:
        checked(app/name).mkdir(parents=True, exist_ok=True)
    old_fonts = checked(data/'store/skull-azahar-sa-b3/fonts')
    for name in ('shared_font.bin', 'bx.bin'):
        src, dst = old_fonts/name, app/'fonts'/name
        if src.is_file() and not src.is_symlink() and not exists(dst):
            try:
                with tempfile.TemporaryDirectory(prefix='.import-', dir=dst.parent) as tmp:
                    staged = Path(tmp)/name
                    shutil.copyfile(src, staged)
                    if not exists(dst):
                        staged.rename(dst)
            except OSError:
                pass  # An optional old font must never prevent launching.
    return app, saves, legacy


@contextmanager
def engine_view(data, run=RUN):
    """The existing binary expects PROFILE/Azahar. Keep that view on tmpfs,
    not as symlinks on the user's exFAT/NTFS card."""
    app, saves, legacy = prepare(data)
    if legacy:
        yield app, saves, app
        return
    engine = checked(app/'engine')
    engine.mkdir(exist_ok=True)
    for parent, dirs in ((saves, SAVE_DIRS), (engine, ENGINE_DIRS)):
        for name in dirs:
            checked(parent/name).mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='azahar-session-', dir=run) as tmp:
        view = Path(tmp)
        for name in APP_DIRS:
            (view/name).symlink_to(app/name, target_is_directory=True)
        native = view/'Azahar'
        native.mkdir()
        for name in SAVE_DIRS:
            (native/name).symlink_to(saves/name, target_is_directory=True)
        for p in engine.iterdir():
            if p.name not in SAVE_DIRS and not p.is_symlink():
                (native/p.name).symlink_to(p, target_is_directory=p.is_dir())
        yield app, saves, view


@contextmanager
def boot_notice(program='/usr/bin/banana-ui'):
    """Show before any scanning/copying. Display errors must not block boot."""
    proc = None
    try:
        try:
            proc = subprocess.Popen([program, '--azahar-migration-notice'],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            ready, _, _ = select.select([proc.stdout], [], [], 7)
            if not ready or os.read(proc.stdout.fileno(), 64).strip() != b'ready':
                print('Azahar migration boot notice was not displayed', file=sys.stderr, flush=True)
        except OSError as exc:
            print(f'Azahar migration boot notice unavailable: {exc}', file=sys.stderr, flush=True)
        yield
    finally:
        if proc is not None:
            proc.stdin.close()
            proc.stdout.close()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def attempt(data, run=RUN, *, notice=nullcontext):
    if (run/'data-failed').exists():
        return
    try:
        with session(run):
            # An eMMC setup might not yet have mounted the card holding saves.
            if (data/'banana/emmc-install.conf').is_file() and not (run/'sd2/emmc-media').exists():
                return
            old = checked(data / LEGACY)
            if not old.is_dir():
                return
            saves = checked(data / SAVE)
            if exists(saves) and (not saves.is_dir() or not (saves/MARK).is_file()):
                raise FileExistsError(errno.EEXIST, 'Both old and new Azahar saves exist; not merging', str(saves))
            with notice():
                migrate(data)
    except OSError as exc:
        print(f'Azahar storage migration deferred: {exc}', file=sys.stderr, flush=True)


if __name__ == '__main__':
    attempt(Path(sys.argv[1]), notice=boot_notice if "--boot-notice" in sys.argv[2:] else nullcontext)
