#!/usr/bin/python3
"""Offline application upgrade only; keep original upstream transaction, no Internet."""
from pathlib import Path
import fcntl, hashlib, os, re, shutil, stat, tempfile, types, zipfile
PIN = "3c516681de958235086adf90c7332fe3ebba567a28877aa94fbc2576cccd2140"
SIZE = 24082619
TARGET = (0,1,9)
PARTS = ("app","menu","VERSION","FILES.txt","LICENSE.txt","NOTICES.txt","INSTALL.txt","INSTALL.ko.txt")
def safe(path, kind=None, tree=False):
    # Caller passes absolute paths resolved only at trusted data mount boundary.
    for p in reversed((path,*path.parents)):
        if p.is_symlink(): raise ValueError("unsafe 2wist path: "+str(p))
    if path.exists():
        if kind=="file" and not path.is_file(): raise ValueError("not regular file")
        if kind=="dir" and not path.is_dir(): raise ValueError("not directory")
        if tree:
            for p in path.rglob("*"):
                if p.is_symlink() or not (p.is_dir() or p.is_file()): raise ValueError("unsafe 2wist tree")
    return path
def upgrade(data, archive):
    data=Path(data).absolute()
    archive=Path(archive).absolute()
    home=safe(data/"2wist","dir")
    if not home.is_dir(): return "fresh"
    ver=safe(home/"VERSION","file")
    if not ver.is_file(): return "unknown-preserved"
    m=re.fullmatch(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})",ver.read_text().strip())
    if not m: return "unknown-preserved"
    current=tuple(map(int,m.groups()))
    if current>=TARGET: return "no-downgrade"
    if current < (0,1,1): return "unsupported-preserved"
    for n in ("app/2wist","menu/2wist-menu","menu/2wist-id"):
        if not safe(home/n,"file").is_file(): return "partial-preserved"
    work=safe(home/"updates","dir");work.mkdir(exist_ok=True)
    tile=safe(data/"store/tiles/2wist.sh","file")
    if not tile.is_file() or "2wist-recover 1" not in tile.read_text(): return "unsafe-tile-preserved"
    safe(work/"lock","file")
    fd=os.open(work/"lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"a") as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: return "busy-preserved"
        for n in ("pending","ready","tried","undone"):
            safe(work/n,"file")
        if (work/"pending").exists(): return "pending-preserved"
        if ver.read_text().strip()!=".".join(map(str,current)): return "version-changed"
        target_tag="v"+".".join(map(str,TARGET))
        attempt=safe(work/("banana-offline-attempt-"+target_tag),"file")
        # Only automatic firmware provisioning is one-shot per target. The official
        # app's explicit install/restore path is unchanged and ignores this marker.
        if attempt.exists(): return "offline-attempt-preserved"
        # Migrate deployed 0.8.3.6 rollbacks even if the menu dismissed "undone".
        # The official tile saves the rejected payload in failed/ before restoring.
        failed=safe(work/"failed/VERSION","file")
        if failed.is_file() and failed.read_text().strip()==target_tag[1:]:
            return "rolled-back-target-preserved"
        for n in PARTS: safe(home/n,"dir" if n in ("app","menu") else "file",n in ("app","menu"))
        if not safe(archive,"file").is_file() or archive.stat().st_size!=SIZE: raise ValueError("ZIP size")
        with archive.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=PIN: raise ValueError("ZIP pin")
        with zipfile.ZipFile(archive) as z:
            up=types.ModuleType("verified_upstream_2wist"); exec(compile(z.read("2wist/menu/update.py"),"verified_upstream_2wist.py","exec"),up.__dict__)
        up.HOME,up.WORK=home,work
        assert up.PARTS==PARTS
        previous=safe(work/"previous","dir",True)
        # Original switch removes last previous; save it instead. Do not touch
        # interrupted upstream work/new, work/back or user-created history.
        backup=None
        with tempfile.TemporaryDirectory(prefix=".banana-offline-",dir=work) as d:
            new=Path(d)
            up.unpack(archive,new);up.validate(new,target_tag)
            # Record the attempt only after validation, before any transaction
            # mutation. Sync both the file and directory before switching parts,
            # so even an interrupted rollback cannot trigger a boot-time retry.
            with os.fdopen(os.open(attempt,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as mark:
                mark.write(target_tag+"\n"); mark.flush(); os.fsync(mark.fileno())
            dirfd=os.open(work,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try: os.fsync(dirfd)
            finally: os.close(dirfd)
            if previous.exists():
                backup=Path(tempfile.mkdtemp(prefix="banana-prior-previous-",dir=work))
                previous.rename(backup/"previous")
            try:
                up.switch(new)
            except BaseException:
                # Upstream creates pending before renames, rolls back on OSError;
                # unhandled power loss leaves pending for the original tile.
                if backup and not (work/"pending").exists() and not previous.exists():
                    (backup/"previous").rename(previous)
                raise
        return "upgraded-pending-first-menu"
