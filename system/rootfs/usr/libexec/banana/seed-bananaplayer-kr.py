#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seed the Korean BananaPlayer in Apps, independently of the Store original."""
import fcntl
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tempfile
import zipfile

VERSION = "0.9.12.2"
SHA = "596c62b9ab2ce448ae4df3197bfe89e67ae59c2658b12b82745e11656285496b"
PACKAGE = Path("/usr/share/banana/offline-apps/BananaPlayer_kr-0.9.12.2-Apps-SD.zip")
APP = "store/apps/bananaplayer_kr"
TILE = "store/tiles/바나나플레이어.sh"
BOX = "store/tiles/media/box/바나나플레이어.png"
MARKER = "store/data/.banana-bananaplayer-kr-seeded-0.9.12.2"

def checked(root, rel):
    p = root
    for component in PurePosixPath(rel).parts:
        if component in ("", ".", "..", "/") or "\\" in component:
            raise ValueError("unsafe path")
        p = p / component
        if p.is_symlink():
            raise ValueError("symlink in store path")
    return p

def directory(root, rel):
    p = checked(root, rel)
    p.mkdir(parents=True, exist_ok=True)
    if not p.is_dir():
        raise ValueError("not a directory")
    return p

def register(root, name, content, mode):
    dest = checked(root, name)
    if dest.exists():
        if not dest.is_file():
            raise ValueError("not a regular tile")
        return
    directory(root, str(PurePosixPath(name).parent))
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".banana-player-kr-tile-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            tmp.chmod(mode)
            if not dest.exists():
                tmp.rename(dest)
        finally:
            tmp.unlink(missing_ok=True)

def seed(root=Path("/data"), package=PACKAGE):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("data unavailable")
    directory(root, "store/data")
    lockfile = checked(root, "store/data/.lock")
    with lockfile.open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        marker = checked(root, MARKER)
        if marker.is_file():
            return "already seeded"
        dest = checked(root, APP)
        # Respect a manually installed copy, including a newer version.
        installed = dest.exists()
        if installed:
            if not dest.is_dir():
                raise ValueError("invalid existing KR app")
            if not checked(root, APP+"/launch.sh").is_file() or not checked(root, APP+"/bin/banana-player_kr").is_file():
                raise ValueError("incomplete existing KR app; preserved")
        with package.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
                raise ValueError("KR player package checksum mismatch")
        with zipfile.ZipFile(package) as z:
            entries = z.infolist()
            if len(entries) != 137 or sum(x.file_size for x in entries) != 73531872:
                raise ValueError("wrong package shape")
            seen = set()
            for m in entries:
                n = m.filename.rstrip("/")
                p = PurePosixPath(n)
                if (p.is_absolute() or "\\" in n or ".." in p.parts or not n or n in seen
                    or (n != APP and not n.startswith(APP+"/") and n not in (TILE, BOX))
                    or stat.S_ISLNK(m.external_attr>>16)
                    or (not m.is_dir() and stat.S_IFMT(m.external_attr>>16) not in (0, stat.S_IFREG))):
                    raise ValueError("unexpected package member")
                seen.add(n)
            if not {APP+"/launch.sh",APP+"/bin/banana-player_kr",APP+"/VERSION",TILE,BOX} <= seen:
                raise ValueError("incomplete KR package")
            if z.read(APP+"/VERSION").decode().strip() != VERSION:
                raise ValueError("version mismatch")
            if not installed:
                apps = directory(root,"store/apps")
                with tempfile.TemporaryDirectory(prefix=".banana-player-kr-",dir=apps) as stage:
                    stage = Path(stage)
                    for m in entries:
                        n=m.filename.rstrip("/")
                        if n==APP or not n.startswith(APP+"/"):
                            continue
                        rel=n[len(APP)+1:]
                        out=checked(stage,rel)
                        if m.is_dir():
                            out.mkdir(parents=True,exist_ok=True)
                        else:
                            out.parent.mkdir(parents=True,exist_ok=True)
                            with z.open(m) as src,out.open("xb") as dst:
                                shutil.copyfileobj(src,dst)
                            out.chmod(0o755 if rel in ("launch.sh","bin/banana-player_kr") else 0o644)
                    # Commit only complete app; never merge into an existing folder.
                    if dest.exists() or dest.is_symlink():
                        raise ValueError("app installed concurrently")
                    stage.rename(dest)
            register(root,TILE,z.read(TILE),0o755)
            register(root,BOX,z.read(BOX),0o644)
            marker.touch(exist_ok=False)
        return "existing KR player preserved" if installed else "installed Korean BananaPlayer "+VERSION

if __name__ == "__main__":
    try:
        print(seed())
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as e:
        print("BananaPlayer KR seed:",e,file=sys.stderr)
        sys.exit(1)
