#!/usr/bin/env python3
"""Create artifact-only .39 from exact .38 for one selected board. Never publish."""
import hashlib
from pathlib import Path
import re
import stat
import shutil
import subprocess
import sys
import tarfile
import tempfile

OLD="0.8.0.38"
NEW="0.8.0.39"
IGNORED_ZIP="usr/share/banana/peel3ds/Peel-3DS-v0.2.10-BananaOS-aarch64.zip"
LAUNCHER="usr/libexec/banana/peel-3ds"
VERS="etc/banana/version"
NEEDED=9*1024**3
BASE_SHA={
    "rgds":"2b49fd5e24d22d7801436b4482000dd1aedf4121a4dfdf974dd0ed1b1438e5a5",
    "rgds-plus":"c356fcff150c06f1504519c6ef54b9975853396aed5fc39c18bb8fdb0c07f0dd",
}
def fingerprint(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def checks(text):
    d={}
    for line in text.splitlines():
        h,n=line.split(None,1); n=n.lstrip("*")
        if not re.fullmatch("[0-9a-f]{64}",h) or not re.fullmatch("[a-zA-Z0-9_.-]+",n) or n in d:
            raise ValueError("unexpected member in checksum manifest")
        d[n]=h
    return d
def squash_metadata(image):
    stats=subprocess.check_output(["unsquashfs","-s",image],text=True)
    assert "Number of ids 1" in stats and "Number of xattr ids 0" in stats, stats
    metadata={}
    listing=subprocess.check_output(["unsquashfs","-lln",image],text=True)
    for line in listing.splitlines():
        m=re.fullmatch(r"([dl-][rwxstST-]{9})\s+(0/0)\s+(\d+)\s+\d{4}-\d{2}-\d{2} \d{2}:\d{2} (squashfs-root.*)",line)
        if not m: raise ValueError("Unrecognized type, owner or listing: "+line)
        mode,owner,size,loc=m.groups()
        # Ignore directory byte sizes (changed entries affect them). Keep
        # exact permission/type/uid/gid, regular size, and symlink text.
        name,arrow,target=loc.partition(" -> ") if mode.startswith("l") else (loc,"","")
        assert name not in metadata and (not mode.startswith("l") or arrow)
        metadata[name]=(mode,owner,None if mode.startswith("d") else size,target)
    return metadata

# These are the only two baseline-owned setuid files that extraction can
# demote when unsquashfs is run as the unprivileged hosted user. Never grant
# another privilege or use runner root to unpack/build the candidate.
RG_STOCK_SUID = {
    "bin/busybox": ("-rwsr-xr-x", 0o4755),
    "usr/libexec/dbus-daemon-launch-helper": ("-rwsr-x---", 0o4750),
}

def restore_exact_stock_suid(tree, original, image):
    root=tree.resolve(strict=True)
    for name,(mode,expected) in RG_STOCK_SUID.items():
        archived=original.get("squashfs-root/"+name)
        assert archived is not None and archived[:2]==(mode,"0/0"), (name,archived)
        path=root/name
        # Both files must be original regular files, never traversing a link.
        assert path.resolve(strict=True)==path, name
        actual=path.lstat()
        assert stat.S_ISREG(actual.st_mode) and str(actual.st_size)==archived[2], name
        raw=subprocess.check_output(["unsquashfs","-cat",image,name])
        assert len(raw)==actual.st_size, name
        original_sha=hashlib.sha256(raw).hexdigest()
        assert fingerprint(path)==original_sha, name
        perms=stat.S_IMODE(actual.st_mode)
        if perms!=expected:
            assert perms==(expected&~stat.S_ISUID), (name,oct(perms),oct(expected))
            path.chmod(expected,follow_symlinks=False)
            assert stat.S_IMODE(path.lstat().st_mode)==expected and fingerprint(path)==original_sha, name
            print("Restored exact recorded original mode",name,oct(expected))

def require_metadata_equal(candidate,original):
    changes=[]
    for path in sorted(candidate.keys()|original.keys()):
        before=original.get(path);after=candidate.get(path)
        if before==after:continue
        # Only this bounded diagnostic: path, type/mode, owner, size; no payload
        # or symlink targets are emitted, even when the target caused a mismatch.
        changes.append((path[:160],before[:3] if before else None,after[:3] if after else None))
    assert not changes, (f"recursive metadata mismatch ({len(changes)} paths); first eight",changes[:8])

def extracted_contents(tree):
    entries={};links={}
    for p in sorted(tree.rglob("*")):
        q=p.relative_to(tree).as_posix()
        if q in (IGNORED_ZIP,LAUNCHER,VERS) or p.is_symlink() or not p.is_file():continue
        st=p.stat()
        entries[q]=fingerprint(p)
        if st.st_nlink>1: links.setdefault((st.st_dev,st.st_ino),[]).append(q)
    return entries,sorted(tuple(sorted(v)) for v in links.values())

def main():
    board,original,updated,destination=sys.argv[1:]
    archive=Path(original).resolve(strict=True)
    new_launcher=Path(updated).resolve(strict=True)
    dest=Path(destination).resolve(strict=True)
    assert board in BASE_SHA and dest.is_dir() and shutil.disk_usage(dest).free>=NEEDED
    assert fingerprint(archive)==BASE_SHA[board], "not exact official published .38 OTA bytes"
    assert 'TAG = "v0.3.0"' in new_launcher.read_text() and 'rgds-opengl-only-v1' in new_launcher.read_text()
    assert 'if false; then # integrated RG DS trial uses OpenGL only' in new_launcher.read_text()
    old_name=f"banana-{board}-{OLD}.update"
    new_name=f"banana-{board}-{NEW}.update"
    assert not (dest/(new_name+".tar")).exists() and not (dest/f"SHA256SUMS-512-{board}.txt").exists()
    with tempfile.TemporaryDirectory(dir=dest,prefix=f"stage-{board}-") as tmp:
        tmp=Path(tmp); image=tmp/old_name
        with tarfile.open(archive,"r:") as tf:
            seen=set()
            for m in tf:
                if m.name.rstrip("/") == old_name:
                    assert m.isdir();continue
                path=Path(m.name)
                assert m.isfile() and len(path.parts)==2 and path.parts[0]==old_name and path.name not in seen
                seen.add(path.name)
                tf.extract(m,tmp,filter="data")
        assert (image/"VERSION").read_text().strip()==OLD and (image/"board").read_text().strip()==board
        assert (image/"boot-confirm").read_text().strip()=="banana-boot-trial-v1"
        recorded=checks((image/"sha256sums").read_text())
        assert set(recorded)|{"VERSION","board","sha256sums"}==seen, seen
        assert all(fingerprint(image/name)==expected for name,expected in recorded.items())
        oldfs=image/"rootfs.squashfs"; tree=tmp/"tree"
        stat=subprocess.check_output(["unsquashfs","-s",oldfs],text=True)
        assert "Compression zstd" in stat and "Block size 262144" in stat and "Number of ids 1" in stat
        old_meta=squash_metadata(oldfs)
        # Scope umask to the one verified original extractor process.
        # The caller and unrelated subprocesses keep their safe default.
        subprocess.run(["unsquashfs","-d",tree,"-no-progress","-processors","2",oldfs],umask=0,check=True)
        expected_contents=extracted_contents(tree)
        # Preserve the source file modes and exact board/root/update files.
        l=tree/LAUNCHER; v=tree/VERS; previous=tree/IGNORED_ZIP
        assert l.is_file() and not l.is_symlink() and 'TAG = "v0.2.10"' in l.read_text()
        assert v.is_file() and not v.is_symlink() and v.read_text().strip()==OLD
        assert (tree/"etc/banana/board").read_text().strip()==board
        assert previous.is_file() and not previous.is_symlink()
        assert fingerprint(previous)=="49c760d5dab6e52c8c15b4b6f804cd3a63ee3e098a78ae17b5646832efaaadc5"
        # Do not redistribute even the old seed anew. The unmodified .38
        # inactive slot plus already-installed user copy are both rollback paths.
        previous.unlink()
        l.write_bytes(new_launcher.read_bytes());v.write_text(NEW+"\n")
        restore_exact_stock_suid(tree,old_meta,oldfs)
        candidate=tmp/"new.squashfs"
        subprocess.run(["mksquashfs",tree,candidate,"-noappend","-comp","zstd","-Xcompression-level","8",
                        "-b","262144","-all-root","-no-progress","-processors","2"],check=True)
        assert 0<candidate.stat().st_size<=512*1024**2, "candidate cannot exceed either advertised 512 MiB slot"
        new_meta=squash_metadata(candidate)
        for rel in (LAUNCHER,VERS,IGNORED_ZIP):
            path="squashfs-root/"+rel
            original=old_meta.pop(path)
            if rel==IGNORED_ZIP:
                assert path not in new_meta
            else:
                actual=new_meta.pop(path)
                assert actual[:2]==original[:2], (rel,actual,original)
        require_metadata_equal(new_meta,old_meta)
        readback=tmp/"readback"
        subprocess.run(["unsquashfs","-d",readback,"-no-progress","-processors","2",candidate],check=True)
        assert extracted_contents(readback)==expected_contents, "unrelated file bytes or hardlink identity changed"
        print("Exact recursive mode/UID/GID/type/symlink and xattr-free device-node-free proof; unchanged files/hardlinks re-read")
        for n in (LAUNCHER,VERS):
            assert subprocess.check_output(["unsquashfs","-cat",candidate,n])==(tree/n).read_bytes()
        no_peel_payload=subprocess.check_output(["unsquashfs","-ls",candidate,"usr/share/banana/peel3ds"],text=True)
        assert ".zip" not in no_peel_payload and "libmali" not in no_peel_payload
        candidate.replace(oldfs); (image/"VERSION").write_text(NEW+"\n")
        new_hash=fingerprint(oldfs)
        recorded["rootfs.squashfs"]=new_hash
        (image/"sha256sums").write_text("".join(f"{h}  {n}\n" for n,h in recorded.items()))
        assert all(fingerprint(image/n)==h for n,h in recorded.items())
        assert fingerprint(archive)==BASE_SHA[board], "old delivery changed"
        renamed=tmp/new_name;image.rename(renamed)
        draft=tmp/(new_name+".tar")
        with tarfile.open(draft,"w") as tf:tf.add(renamed,arcname=new_name)
        h=fingerprint(draft);draft.replace(dest/draft.name)
        (dest/f"SHA256SUMS-512-{board}.txt").write_text(f"{h}  {draft.name}\n")
        print(f"{board} {OLD}->{NEW}; compressed system {oldfs.stat().st_size if oldfs.exists() else (renamed/'rootfs.squashfs').stat().st_size} B; root SHA256 {new_hash}; OTA SHA256 {h}")
if __name__=="__main__":main()
