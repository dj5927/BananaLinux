#!/usr/bin/python3
"""Stage pinned offline installers outside the immutable system slot.
Never replace existing user apps, saved games, card settings or BIOS files.
The signed updater of 2wist remains upstream's own, unchanged.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import runpy
import shutil
import stat
import sys
import tarfile
import tempfile
import zipfile

MANIFEST = Path("/etc/banana/rgds-offline-bundles.json")
BOARDS = {"rgds", "rgds-plus"}
TWIST = "2wist-v0.1.9-BananaOS-RG-DS.zip"
IMAGE_OFFSET = 256 * 1024**2
IMAGE_MAGIC = b"BANANA-OFFLINE-055-V1\n"

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def safe_dir(root, path):
    """No links or traversal in owner files; card may be exFAT."""
    root = root.resolve()
    rel = path.relative_to(root)
    d = root
    for part in rel.parts:
        d = d / part
        if d.is_symlink() or (d.exists() and not d.is_dir()):
            raise ValueError("unsafe data directory: " + str(d))
        d.mkdir(exist_ok=True)
    return d

def matches(p, spec):
    return (not p.is_symlink() and p.is_file() and
            p.stat().st_size == spec["size"] and digest(p) == spec["sha256"])

def receipt_ok(dest, spec):
    receipt = dest.with_name("." + dest.name + ".verified")
    if not dest.is_symlink() and dest.is_file() and dest.stat().st_size == spec["size"] and not receipt.is_symlink():
        try:
            return receipt.read_text().strip() == f'{spec["sha256"]} {dest.stat().st_mtime_ns}'
        except OSError:
            return False
    return False

def write_receipt(dest, spec):
    receipt = dest.with_name("." + dest.name + ".verified")
    if receipt.is_symlink():
        raise ValueError("unsafe receipt")
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".receipt-", delete=False) as f:
        tmp = Path(f.name)
        f.write(f'{spec["sha256"]} {dest.stat().st_mtime_ns}\n'.encode())
        f.flush(); os.fsync(f.fileno())
    try:
        os.replace(tmp, receipt)
    finally:
        tmp.unlink(missing_ok=True)

def copy_verified(src, dest, spec):
    if dest.is_symlink():
        raise ValueError("unsafe seed destination")
    if dest.exists():
        if matches(dest, spec):
            write_receipt(dest, spec)
            return
        raise ValueError("existing conflicting installer preserved: " + str(dest))
    with tempfile.NamedTemporaryFile(dir=dest.parent,prefix=".seed-",delete=False) as f:
        tmp=Path(f.name)
        try:
            h=hashlib.sha256()
            remaining=spec["size"]
            while remaining:
                b=src.read(min(remaining,1024*1024))
                if not b:raise ValueError("short installer")
                remaining-=len(b);h.update(b);f.write(b)
            if src.read(1) or h.hexdigest()!=spec["sha256"]:
                raise ValueError("installer checksum/length mismatch")
            f.flush();os.fsync(f.fileno())
            # Do not replace files that appeared while seeding.
            if dest.exists() or dest.is_symlink():
                raise ValueError("installer destination appeared")
            os.replace(tmp,dest)
        finally:
            tmp.unlink(missing_ok=True)
    write_receipt(dest,spec)

class Limited:
    def __init__(self, src, size): self.src,self.left=src,size
    def read(self, n):
        n=min(n,self.left)
        if n<=0:return b""
        b=self.src.read(n);self.left-=len(b);return b

def stage_image(part, destdir, board, manifest, pending):
    if not part:return pending
    try:
        with part.open("rb") as f:
            if f.read(4)!=bytes(4):return pending
            f.seek(IMAGE_OFFSET)
            if f.read(len(IMAGE_MAGIC))!=IMAGE_MAGIC:return pending
            for spec in manifest["bundles"]:
                if board not in spec["boards"]:continue
                if spec in pending:
                    src=Limited(f,spec["size"])
                    copy_verified(src,destdir/spec["name"],spec)
                    pending.remove(spec)
                else:
                    f.seek(spec["size"],1)
    except FileNotFoundError:
        pass
    return pending

def stage(data, board, manifest, boot=Path("/boot"), fresh_slot=None):
    data=Path(data).resolve()
    if board not in BOARDS:raise ValueError("unsupported board")
    version=manifest["version"]
    if not re.fullmatch(r"0\.8\.\d+\.\d+",version):raise ValueError("bad version")
    destdir=safe_dir(data,data/"banana/offline-bundles")
    pending=[]
    for spec in manifest["bundles"]:
        if board not in spec["boards"]:continue
        name=spec["name"]
        if not re.fullmatch(r"[A-Za-z0-9_.-]+",name) or not re.fullmatch(r"[a-f0-9]{64}",spec["sha256"]) or not 0<spec["size"]<300_000_000:
            raise ValueError("invalid bundle pin")
        dest=destdir/name
        if receipt_ok(dest,spec):continue
        if matches(dest,spec):
            write_receipt(dest,spec);continue
        if dest.exists() or dest.is_symlink():
            raise ValueError("conflicting installer preserved: "+name)
        # Full-card images may preinstall this exact directory. Also reuse an
        # independently verified cache from older OTA releases when available.
        for candidate in (data/"banana/updates"/name,data/"updates"/name,boot/"banana-offline-bundles"/name):
            if matches(candidate,spec):
                with candidate.open("rb") as s:copy_verified(s,dest,spec)
                break
        else:pending.append(spec)
    if pending and fresh_slot:
        pending=stage_image(Path(fresh_slot),destdir,board,manifest,pending)
    if pending:
        stem=f"banana-{board}-{version}.update"
        for parent in (data/"banana/updates",data/"updates"):
            # Manual, already-extracted official update directory is also usable.
            for spec in list(pending):
                candidate=parent/stem/spec["name"]
                if matches(candidate,spec):
                    with candidate.open("rb") as src:copy_verified(src,destdir/spec["name"],spec)
                    pending.remove(spec)
            if not pending:break
            ota=parent/(stem+".tar")
            if not ota.is_file() or ota.is_symlink():continue
            with tarfile.open(ota,"r:") as tf:
                remaining=[]
                for spec in pending:
                    try:
                        member=tf.getmember(stem+"/"+spec["name"])
                        if not member.isfile() or member.size!=spec["size"]:raise ValueError("invalid OTA member")
                        with tf.extractfile(member) as src:copy_verified(src,destdir/spec["name"],spec)
                        print("offline seed ready:",spec["name"],flush=True)
                    except KeyError:
                        remaining.append(spec)
                pending=remaining
            if not pending:break
    if pending:raise FileNotFoundError("missing pinned offline bundles: "+", ".join(x["name"] for x in pending))
    return destdir

def install_twist(data, archive):
    """Keep official payload byte-for-byte; update known older installed versions with upstream recovery."""
    data=Path(data).resolve()
    safe_dir(data,data/"roms/ps2/bios")
    home=data/"2wist"
    if home.is_symlink():raise ValueError("unsafe 2wist folder")
    valid_existing=all((home/n).is_file() and not (home/n).is_symlink()
                       for n in ("app/2wist","menu/2wist-menu","menu/2wist-id"))
    if home.exists() and not home.is_dir():raise ValueError("2wist home conflict")
    if not valid_existing and home.exists() and any((home/n).exists() or (home/n).is_symlink() for n in ("app","menu")):
        raise ValueError("partial existing 2wist installation preserved; repair from official ZIP")
    tilepaths={"store/tiles/2wist.sh","store/tiles/media/box/2wist.png","store/tiles/media/label/2wist.png"}
    def upgrade_existing():
        tool=runpy.run_path(str(Path(__file__).resolve().with_name("2wist-019-upgrade.py")))
        outcome=tool["upgrade"](data, archive)
        print("2wist offline update:", outcome, flush=True)
    if valid_existing and all((data/n).is_file() for n in tilepaths):
        upgrade_existing()
        return
    if archive.stat().st_size != 24082619 or digest(archive) != "3c516681de958235086adf90c7332fe3ebba567a28877aa94fbc2576cccd2140":
        raise ValueError("official 2wist archive checksum mismatch")
    with tempfile.TemporaryDirectory(prefix=".2wist-install-",dir=data) as td:
        temp=Path(td)
        with zipfile.ZipFile(archive) as z:
            infos=z.infolist()
            if len(infos)>256 or sum(x.file_size for x in infos)>200_000_000:raise ValueError("oversized 2wist archive")
            seen=set()
            for i in infos:
                n=i.filename
                p=PurePosixPath(n)
                if (p.is_absolute() or ".." in p.parts or "\\" in n or ":" in n or n in seen or
                    not (n.startswith("2wist/") or n in tilepaths)):
                    raise ValueError("unsafe 2wist archive path")
                seen.add(n)
                mode=i.external_attr>>16
                if stat.S_ISLNK(mode):raise ValueError("unexpected 2wist symlink")
                target=temp.joinpath(*p.parts)
                if i.is_dir():
                    target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with z.open(i) as src,target.open("xb") as f:shutil.copyfileobj(src,f)
                target.chmod(0o755 if mode&0o111 else 0o644)
        for required in ("2wist/app/2wist","2wist/menu/2wist-menu","2wist/menu/2wist-id","2wist/VERSION",*tilepaths):
            if not (temp/required).is_file():raise ValueError("missing official payload: "+required)
        if (temp/"2wist/VERSION").read_text().strip()!="0.1.9":raise ValueError("wrong 2wist release")
        if not valid_existing:
            if not home.exists():
                os.replace(temp/"2wist",home)
            else:
                # Only create absent program components; preserve saves and metadata.
                for p in (temp/"2wist").iterdir():
                    dest=home/p.name
                    if not dest.exists() and not dest.is_symlink():os.replace(p,dest)
        for n in tilepaths:
            dest=data/n
            safe_dir(data,dest.parent)
            if not dest.exists() and not dest.is_symlink():os.replace(temp/n,dest)
    if valid_existing:
        upgrade_existing()
    else:
        print("2wist original UI installed",flush=True)

def main():
    board=Path("/etc/banana/board").read_text().strip()
    if board not in BOARDS:return
    data=Path("/data")
    if board=="rgds":safe_dir(data.resolve(),data.resolve()/"roms/ps2/bios")
    manifest=json.loads(MANIFEST.read_text())
    dest=stage(data,board,manifest,fresh_slot=sys.argv[1] if len(sys.argv)>1 else None)
    if board=="rgds":install_twist(data,dest/TWIST)

if __name__=="__main__":
    main()
