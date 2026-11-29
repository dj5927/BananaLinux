#!/usr/bin/env python3
"""SD settings snapshots; validated, staged restores applied before the UI boots.

Only regular, allowlisted settings files are copied. ROM/save/media binds and
device installation metadata are never part of a snapshot or restore.
"""
import fcntl
from functools import lru_cache
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tarfile
import time
import uuid

DATA = Path('/data')
RUN = Path('/run/banana')
MEDIA = Path('/run/sd2')
TOOLS = Path('/usr/libexec/banana')
BOARD = Path('/etc/banana/board')
VERSION = Path('/etc/banana/version')
ROOTS = {'banana', 'retroarch', 'drastic', 'bananads', 'superdrastic',
         'bananafront', 'mame-gnw', 'home'}
LIMIT = 2 * 1024**3
FILE_LIMIT = 512 * 1024**2
COUNT_LIMIT = 30000
EXCLUDE = {'banana/emmc-install.conf', 'banana/machine-id', 'banana/logs',
           'banana/updates', 'banana/downloads', 'banana/backups',
           'banana/settings-restore-result.txt', 'home/.cache'}


@lru_cache(maxsize=1)
def excluded_paths():
    for ln in (TOOLS / 'emmc-media').read_text().splitlines():
        if ln.startswith("MAP='"):
            return EXCLUDE | {x.split(':')[1] for x in ln[5:-1].split()}
    raise RuntimeError('Game media exclusions are unavailable.')


def settings_path(name):
    if not isinstance(name, str) or '\\' in name or len(name) > 1024:
        return False
    p = PurePosixPath(name)
    if p.is_absolute() or str(p) != name or any(x in ('', '.', '..') for x in p.parts):
        return False
    if not p.parts or p.parts[0] not in ROOTS:
        return False
    # /data is normally exFAT. Uppercase aliases must not bypass the media or
    # installation-metadata exclusions on a case-insensitive filesystem.
    folded = name.casefold()
    if any(folded == x.casefold() or folded.startswith(x.casefold() + '/') for x in excluded_paths()):
        return False
    # The installed emulator runtime is replaceable; only its user config belongs here.
    if folded.startswith('banana/easyemu/') and not folded.startswith('banana/easyemu/userdata/'):
        return False
    if any(x.casefold() in ('.cache', '__pycache__') for x in p.parts):
        return False
    return True


def status(value):
    RUN.mkdir(parents=True, exist_ok=True)
    atomic(RUN / 'userdata-status', (value + '\n').encode())


def atomic(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.new-' + uuid.uuid4().hex)
    try:
        with tmp.open('xb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def safe_target(root, name):
    p = root
    if root.is_symlink():
        raise RuntimeError('A settings directory is a symbolic link.')
    for part in PurePosixPath(name).parts:
        p = p / part
        if p.is_symlink():
            raise RuntimeError('Symbolic links cannot be backed up or restored: ' + name)
    return p


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def sd_identity():
    rows = [ln.split() for ln in Path('/proc/self/mountinfo').read_text().splitlines()]
    rows = [r for r in rows if r[4] == str(MEDIA)]
    if len(rows) != 1 or rows[0][rows[0].index('-') + 1] not in ('vfat', 'exfat', 'ntfs3'):
        raise RuntimeError('Insert a writable FAT32, exFAT or NTFS game SD after booting eMMC.')
    part = Path('/sys/dev/block/' + rows[0][2]).resolve()
    disk = part.parent if (part / 'partition').exists() else part
    if (disk / 'device/type').read_text().strip() != 'SD':
        raise RuntimeError('Settings backup requires a removable game SD.')
    return {k: (disk / p).read_text().strip() for k, p in
            (('cid', 'device/cid'), ('seq', 'diskseq'), ('dev', 'dev'))} | {'mount': rows[0][2]}


def same_sd(identity):
    if sd_identity() != identity:
        raise RuntimeError('The SD changed. Check the card and try again.')


def backup_dir():
    return safe_target(MEDIA, 'banana/backups/settings')


def selected_files():
    for root in sorted(ROOTS):
        base = DATA / root
        if not base.is_dir() or base.is_symlink():
            continue
        for directory, dirs, files in os.walk(base, followlinks=False):
            d = Path(directory)
            dirs[:] = sorted(x for x in dirs if not (d/x).is_symlink() and
                             # easyemu's ancestor is allowed to reach userdata.
                             (settings_path(str((d/x).relative_to(DATA))) or
                              str((d/x).relative_to(DATA)) in ('banana/easyemu', 'banana/easyemu/userdata')))
            for name in sorted(files):
                p = d / name
                rel = str(p.relative_to(DATA))
                if settings_path(rel) and not p.is_symlink() and stat.S_ISREG(p.stat().st_mode):
                    yield rel, p


def validate_manifest(m):
    if m.get('schema') != 1 or m.get('board') != BOARD.read_text().strip():
        raise RuntimeError('This backup is not for this handheld model.')
    files = m.get('files')
    if not isinstance(files, dict) or not files or len(files) > COUNT_LIMIT:
        raise RuntimeError('Invalid settings backup file count.')
    total = 0
    folded = set()
    for name, item in files.items():
        if not settings_path(name) or not isinstance(item, dict):
            raise RuntimeError('Backup contains a forbidden settings path.')
        key = name.casefold()
        if key in folded:
            raise RuntimeError('Backup contains conflicting filenames.')
        folded.add(key)
        n = item.get('size')
        h = item.get('sha256', '')
        if type(n) is not int or not 0 <= n <= FILE_LIMIT or len(h) != 64 or any(c not in '0123456789abcdef' for c in h):
            raise RuntimeError('Invalid settings backup file metadata.')
        total += n
    if total > LIMIT:
        raise RuntimeError('Settings backup exceeds 2 GiB.')
    return files


def read_archive(path, destination=None):
    # No extractall: paths, types, sizes, duplicates and content hashes are checked.
    with tarfile.open(path, 'r:gz') as tf:
        members = {}
        total = 0
        for item in tf:
            if not item.isfile() or item.name in members or len(members) > COUNT_LIMIT:
                raise RuntimeError('Invalid or duplicate backup entry.')
            if item.name != 'manifest.json' and (not item.name.startswith('data/') or not settings_path(item.name[5:])):
                raise RuntimeError('Backup contains a forbidden archive path.')
            if item.size > (8 * 1024**2 if item.name == 'manifest.json' else FILE_LIMIT):
                raise RuntimeError('Backup entry is too large.')
            total += item.size
            if total > LIMIT + 8 * 1024**2:
                raise RuntimeError('Backup is too large.')
            members[item.name] = item
        if 'manifest.json' not in members:
            raise RuntimeError('Backup manifest is missing.')
        m = json.load(tf.extractfile(members['manifest.json']))
        files = validate_manifest(m)
        if set(members) != {'manifest.json'} | {'data/' + x for x in files}:
            raise RuntimeError('Backup manifest and contents do not match.')
        for name, expected in files.items():
            item = members['data/' + name]
            if item.size != expected['size']:
                raise RuntimeError('Backup file size mismatch.')
            h = hashlib.sha256()
            out = None
            try:
                if destination:
                    p = safe_target(destination, name)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    out = p.open('xb')
                with tf.extractfile(item) as src:
                    for b in iter(lambda: src.read(1024 * 1024), b''):
                        h.update(b)
                        if out:
                            out.write(b)
                if out:
                    out.flush()
                    os.fsync(out.fileno())
            finally:
                if out:
                    out.close()
            if h.hexdigest() != expected['sha256']:
                raise RuntimeError('Backup checksum verification failed.')
        return m


def make_backup(identity):
    folder = backup_dir()
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / ('snapshot-' + uuid.uuid4().hex + '.tmp')
    files = {}
    total = 0
    try:
        with tarfile.open(tmp, 'w:gz', compresslevel=3) as tf:
            for name, path in selected_files():
                same_sd(identity)
                before = path.stat()
                total += before.st_size
                if before.st_size > FILE_LIMIT or total > LIMIT or len(files) >= COUNT_LIMIT:
                    raise RuntimeError('Settings backup is too large (2 GiB total, 512 MiB per file).')
                h = digest(path)
                tf.add(path, arcname='data/' + name, recursive=False)
                after = path.stat()
                if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                    raise RuntimeError('Settings changed during backup. Close games and try again.')
                files[name] = dict(size=before.st_size, sha256=h)
            m = dict(schema=1, board=BOARD.read_text().strip(),
                     version=VERSION.read_text().strip(), created=time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime()), files=files)
            validate_manifest(m)
            raw = json.dumps(m, ensure_ascii=False).encode()
            info = tarfile.TarInfo('manifest.json'); info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
        status('verifying')
        read_archive(tmp)
        same_sd(identity)
        with tmp.open('rb') as f:
            os.fsync(f.fileno())
        latest = safe_target(folder, 'latest.tar.gz')
        previous = safe_target(folder, 'previous.tar.gz')
        # Copy the old latest first: a failed rotation still leaves it usable.
        if latest.is_file():
            oldtmp = folder / 'previous.tmp'
            safe_target(folder, 'previous.tmp')
            shutil.copyfile(latest, oldtmp)
            with oldtmp.open('rb') as f:
                os.fsync(f.fileno())
            os.replace(oldtmp, previous)
        os.replace(tmp, latest)
        os.sync()
    finally:
        tmp.unlink(missing_ok=True)


def pending_dir():
    return DATA / '.banana-settings-restore'


def stage_restore(identity):
    pending = pending_dir()
    if pending.exists():
        raise RuntimeError('A restore is already waiting. Restart to apply it first.')
    stage = DATA / ('.banana-settings-stage-' + uuid.uuid4().hex)
    try:
        stage.mkdir()
        m = read_archive(safe_target(backup_dir(), 'latest.tar.gz'), stage / 'files')
        for name in m['files']:
            safe_target(DATA, name)
        same_sd(identity)
        atomic(stage / 'manifest.json', json.dumps(m).encode())
        atomic(stage / 'phase', b'prepared')
        os.sync()
        os.replace(stage, pending)
        os.sync()
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def copy_atomic(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + '.restore-new')
    if tmp.is_symlink():
        raise RuntimeError('Unsafe restore temporary path.')
    try:
        with source.open('rb') as src, tmp.open('wb') as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush(); os.fsync(dst.fileno())
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def apply_pending():
    # A completed transaction is renamed before cleanup. A power cut during
    # deletion cannot turn a successfully applied restore into a broken journal.
    for old in DATA.glob('.banana-settings-finished-*'):
        if old.is_dir() and not old.is_symlink():
            shutil.rmtree(old)
    p = pending_dir()
    if not p.exists():
        return
    safe_target(DATA, p.name)
    m = json.loads((p / 'manifest.json').read_text())
    files = validate_manifest(m)
    for name, item in files.items():
        source = safe_target(p / 'files', name)
        safe_target(DATA, name)
        if source.stat().st_size != item['size'] or digest(source) != item['sha256']:
            raise RuntimeError('Staged restore verification failed. Restore was stopped.')
    phase = (p / 'phase').read_text()
    if phase == 'prepared':
        undo = {}
        for name in files:
            dst = safe_target(DATA, name)
            if dst.exists() and not dst.is_file():
                raise RuntimeError('A restore destination is not a file.')
            undo[name] = dst.exists()
            if undo[name]:
                copy_atomic(dst, safe_target(p / 'undo', name))
        atomic(p / 'undo.json', json.dumps(undo).encode())
        os.sync()
        atomic(p / 'phase', b'applying')
        os.sync()
    elif phase not in ('applying', 'rolling-back'):
        raise RuntimeError('Unknown restore journal state.')
    undo = json.loads((p / 'undo.json').read_text())
    if set(undo) != set(files) or any(type(v) is not bool for v in undo.values()):
        raise RuntimeError('Invalid restore rollback journal.')
    try:
        if phase == 'rolling-back':
            raise RuntimeError('Resuming interrupted restore rollback.')
        for name in files:
            copy_atomic(safe_target(p / 'files', name), safe_target(DATA, name))
        os.sync()
    except Exception:
        atomic(p / 'phase', b'rolling-back'); os.sync()
        for name, existed in undo.items():
            dst = safe_target(DATA, name)
            if existed:
                copy_atomic(safe_target(p / 'undo', name), dst)
            else:
                dst.unlink(missing_ok=True)
        os.sync()
        finished = DATA / ('.banana-settings-finished-' + uuid.uuid4().hex)
        os.replace(p, finished); os.sync(); shutil.rmtree(finished)
        raise RuntimeError('Restore failed. Previous settings were restored.')
    finished = DATA / ('.banana-settings-finished-' + uuid.uuid4().hex)
    os.replace(p, finished); os.sync(); shutil.rmtree(finished)
    atomic(DATA / 'banana/settings-restore-result.txt', b'Settings and user themes restored successfully.\n')
    os.sync()


def main(args):
    RUN.mkdir(parents=True, exist_ok=True)
    with (RUN / 'update-apply.lock').open('a') as update, (RUN / 'sd-media.lock').open('a') as media:
        fcntl.flock(update, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(media, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args == ['apply-pending']:
            apply_pending(); return
        if len(args) not in (2, 3) or args[1] not in ('backup', 'restore'):
            raise RuntimeError('Invalid settings backup request.')
        action = args[1]
        identity = sd_identity()
        if args[0] == 'probe' and len(args) == 2:
            info = 'Settings and user themes'
            if action == 'restore':
                m = read_archive(safe_target(backup_dir(), 'latest.tar.gz'))
                info = m['created'] + ' / ' + m['version']
            token = uuid.uuid4().hex
            atomic(RUN / 'userdata-plan.json', json.dumps(dict(action=action, identity=identity, token=token)).encode())
            atomic(RUN / 'userdata-token', (token + '\n').encode())
            status('ready ' + info)
            return
        if args[0] != 'run' or len(args) != 3:
            raise RuntimeError('Explicit confirmation is required.')
        plan = json.loads((RUN / 'userdata-plan.json').read_text())
        if plan != dict(action=action, identity=identity, token=args[2]):
            raise RuntimeError('Backup confirmation expired. Check the SD again.')
        (RUN / 'userdata-plan.json').unlink()
        (RUN / 'userdata-token').unlink(missing_ok=True)
        status('checking')
        atomic(RUN / 'awake.pid', str(os.getpid()).encode())
        try:
            if action == 'backup':
                make_backup(identity)
            else:
                stage_restore(identity)
            status('done ' + action)
        finally:
            (RUN / 'awake.pid').unlink(missing_ok=True)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except BlockingIOError:
        # Do not replace another active operation's status.
        print('Another storage operation is busy.', file=sys.stderr)
        if not (RUN / 'userdata-status').exists():
            status('failed: Another storage operation is busy. Try again shortly.')
        sys.exit(1)
    except Exception as e:
        if sys.argv[1:] == ['apply-pending']:
            atomic(DATA / 'banana/settings-restore-result.txt', ('Restore failed: ' + str(e) + '\n').encode())
        else:
            status('failed: ' + str(e))
        print(str(e), file=sys.stderr)
        sys.exit(1)
