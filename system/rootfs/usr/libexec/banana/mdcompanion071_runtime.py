#!/usr/bin/python3
"""Provision the pinned MD Companion 0.71 KR runtime, never modify a game folder."""
from pathlib import Path, PurePosixPath
import fcntl
import hashlib
import json
import os
import shutil
import tarfile
import tempfile

NAME = "banana-mdcompanion-0.71-kr-aarch64.tar.gz"
VERSION = "0.71-kr"
def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def safe_directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f"unsafe runtime directory: {path.name}")
    path.mkdir(parents=True, exist_ok=True)
    return path

def plain(path):
    return not path.is_symlink() and path.is_file()

def stamps(root, files):
    if not root.is_dir() or root.is_symlink():
        return None
    result={}
    for name,item in files.items():
        path=root/name
        if any(p.is_symlink() for p in [path,*path.parents] if p==root or root in p.parents) or not plain(path):
            return None
        st=path.stat()
        if st.st_size!=item["size"]:
            return None
        result[name]=[st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino]
    return result

def validated(root, meta, receipt):
    current=stamps(root,meta["files"])
    if current is None:
        return False
    record={"archive":meta["sha256"],"files":current}
    try:
        if not receipt.is_symlink() and json.loads(receipt.read_text())==record:
            return True
    except (OSError,ValueError):
        pass
    if not verify(root,meta["files"]):
        return False
    # The receipt is volatile (one boot only). Normal launches avoid re-reading
    # 117MB from SD; changed filesystem metadata triggers the full hash check.
    with tempfile.NamedTemporaryFile(mode="w",dir=receipt.parent,prefix=".md071-verified-",delete=False) as out:
        tmp=Path(out.name)
        try:
            json.dump(record,out); out.flush(); os.fsync(out.fileno())
            tmp.replace(receipt)
        finally:
            tmp.unlink(missing_ok=True)
    return True

def manifest_path():
    return Path("/usr/share/banana/mdcompanion071/runtime.json")

def verify(root, files):
    if not root.is_dir() or root.is_symlink():
        return False
    for name, item in files.items():
        path = root / name
        if any(p.is_symlink() for p in [path, *path.parents] if p == root or root in p.parents):
            return False
        if not plain(path) or path.stat().st_size != item["size"] or sha(path) != item["sha256"]:
            return False
    return True

def provision(data=Path("/data"), run=Path("/run/banana"), meta=None, board=None, version=None):
    data,run=Path(data),Path(run)
    meta = json.loads(manifest_path().read_text()) if meta is None else meta
    board = board or Path("/etc/banana/board").read_text().strip()
    version = version or Path("/etc/banana/version").read_text().strip()
    if board not in ("rgds", "rgds-plus") or version not in ("0.8.0.52", "0.8.0.53", "0.8.0.54", "0.8.0.55", "0.8.0.56", "0.8.3.6", "0.8.3.7"):
        raise ValueError("wrong firmware board/version")
    if meta["version"] != VERSION or meta["name"] != NAME:
        raise ValueError("wrong MD Companion runtime version")
    files=meta["files"]
    for name,item in files.items():
        p=PurePosixPath(name)
        if not name or p.is_absolute() or ".." in p.parts or name != p.as_posix() or item["size"] < 0:
            raise ValueError("invalid runtime manifest")
    if not {"mdcompanion", "LICENSE.txt", "NOTICES.txt", "VERSION", "Pretendard-OFL.txt"} <= files.keys():
        raise ValueError("incomplete runtime manifest")
    safe_directory(data/"banana"); safe_directory(data/"banana"/"runtimes")
    cache=safe_directory(data/"banana"/"updates")
    parent=data/"banana"/"runtimes"
    dest=parent/"mdcompanion-071-kr"
    safe_directory(run)
    lock=run/"mdcompanion071.lock"
    work=None
    with open(lock,"a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        receipt=run/"mdcompanion071-verified.json"
        if validated(dest,meta,receipt):
            return dest
        if dest.exists() or dest.is_symlink():
            raise ValueError("existing MD Companion 0.71 KR runtime is modified; not replacing it")
        bundle=cache/NAME
        if not plain(bundle) or bundle.stat().st_size != meta["size"] or sha(bundle) != meta["sha256"]:
            # If the boot-time cache is not ready, obtain the exact extra from the
            # retained OTA. No network, no user-provided executable scripts.
            stem=f"banana-{board}-{version}.update"
            ota=cache/(stem+".tar")
            if not plain(ota):
                raise ValueError("MD Companion 0.71 KR OTA asset not available")
            with tarfile.open(ota,"r:") as t:
                member=t.getmember(stem+"/"+NAME)
                if not member.isfile() or member.size != meta["size"]:
                    raise ValueError("wrong runtime OTA member")
                with tempfile.NamedTemporaryFile(dir=cache,prefix=".md071-",delete=False) as output:
                    tmp=Path(output.name)
                    try:
                        with t.extractfile(member) as source:
                            shutil.copyfileobj(source,output,1024*1024)
                        output.flush(); os.fsync(output.fileno())
                        if tmp.stat().st_size != meta["size"] or sha(tmp)!=meta["sha256"]:
                            raise ValueError("runtime archive hash mismatch")
                        if bundle.exists() or bundle.is_symlink():
                            if not plain(bundle) or bundle.stat().st_size!=meta["size"] or sha(bundle)!=meta["sha256"]:
                                raise ValueError("existing runtime archive is modified; not replacing it")
                        else:
                            tmp.replace(bundle)
                    finally:
                        tmp.unlink(missing_ok=True)
        work=Path(tempfile.mkdtemp(prefix=".md071-",dir=parent))
        try:
            with tarfile.open(bundle,"r:gz") as t:
                members=t.getmembers()
                if len(members)!=len(files) or {m.name for m in members} != set(files):
                    raise ValueError("unexpected runtime archive members")
                for m in members:
                    item=files[m.name]
                    if not m.isfile() or m.size != item["size"]:
                        raise ValueError("wrong runtime file")
                    p=work/m.name
                    p.parent.mkdir(parents=True,exist_ok=True)
                    with t.extractfile(m) as source, p.open("xb") as out:
                        shutil.copyfileobj(source,out,1024*1024)
                    if sha(p)!=item["sha256"]:
                        raise ValueError("runtime file hash mismatch")
                    p.chmod(0o755 if item["executable"] else 0o644)
            if not verify(work,files):
                raise ValueError("runtime verification failed")
            work.rename(dest)
            if not validated(dest,meta,receipt):
                raise ValueError("installed runtime verification failed")
        finally:
            if work.exists():
                shutil.rmtree(work)
        return dest
