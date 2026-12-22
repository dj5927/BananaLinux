#!/usr/bin/env python3
"""Apply actual artifact to unprivileged regular-file mock A/B slots."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,tarfile,tempfile
import re

stock,origin,candidate,scratch=map(lambda p:Path(p).resolve(strict=True),sys.argv[1:5])
board=sys.argv[5]
assert board in ("rgds","rgds-plus")
other="rgds" if board=="rgds-plus" else "rgds-plus"
base="banana-"+board+"-0.8.0."
assert origin.name==base+"39.update.tar" and candidate.name==base+"40.update.tar"
dtb="rk3568-anbernic-rg-ds"+("-plus" if board=="rgds-plus" else "")+".dtb"
def digest(path,n=None):
    h=hashlib.sha256()
    with path.open("rb") as file:
        if n is None:return hashlib.file_digest(file,"sha256").hexdigest()
        while n:
            chunk=file.read(min(n,1024*1024));assert chunk
            h.update(chunk);n-=len(chunk)
    return h.hexdigest()
def hashes(archive,stem):
    with tarfile.open(archive,"r:") as tf:
        assert tf.extractfile(stem+"/board").read().decode().strip()==board
        version=stem.split("-")[-1].split(".update")[0]
        assert tf.extractfile(stem+"/VERSION").read().decode().strip()==version
        assert tf.extractfile(stem+"/boot-confirm").read().strip()==b"banana-boot-trial-v1"
        sums=dict((n,h) for h,n in (l.split(None,1) for l in tf.extractfile(stem+"/sha256sums").read().decode().splitlines()))
        assert all(re.fullmatch("[0-9a-f]{64}",h) for h in sums.values())
        return sums, tf.getmember(stem+"/rootfs.squashfs").size
oldname=origin.name[:-4]; newname=candidate.name[:-4]
orig,old_size=hashes(origin,oldname); new,new_size=hashes(candidate,newname)
assert 0<old_size<=512*1024**2 and 0<new_size<=512*1024**2
assert set(orig)==set(new) and orig["rootfs.squashfs"]!=new["rootfs.squashfs"]
assert all(new[n]==h for n,h in orig.items() if n!="rootfs.squashfs")
sumfile=candidate.parent/f"SHA256SUMS-512-{board}.txt"
line=sumfile.read_text().split()
assert line==[digest(candidate),candidate.name]
with tempfile.TemporaryDirectory(prefix="real-ab-proof-",dir=scratch) as location:
 t=Path(location); data=t/"data"; run=t/"run"; boot=t/"boot"; bins=t/"bin"
 for p in (data/"updates",run,boot/"a",boot/"b",boot/"extlinux",t/"dev",bins):
    p.mkdir(parents=True)
 for k in ("2","3"):
    b=t/f"sys/class/block/mmcblk0p{k}";b.mkdir(parents=True)
    (b/"size").write_text(str(512*2048))
    (b/"uevent").write_text("PARTNAME=banana-root-"+("a" if k=="2" else "b")+"\n")
 extlinux=boot/"extlinux/extlinux.conf"
 extlinux.write_text((stock/"buildroot/board/rgds/extlinux.conf.in").read_text().replace("@DTB@",dtb[:-4]))
 a=t/"dev/mmcblk0p2"; inactive=t/"dev/mmcblk0p3"
 with tarfile.open(origin,"r:") as tf:
    for f in ("Image",dtb):
        with (boot/"a"/f).open("wb") as o:shutil.copyfileobj(tf.extractfile(oldname+"/"+f),o)
        shutil.copy2(boot/"a"/f,boot/"b"/f)
    with a.open("wb") as o:
        shutil.copyfileobj(tf.extractfile(oldname+"/rootfs.squashfs"),o)
        o.truncate(512*1024**2)
 with inactive.open("wb") as f:
    f.write(b"untouched target sentinel");f.truncate(512*1024**2)
 assert digest(a,old_size)==orig["rootfs.squashfs"]
 (run/"disk").write_text(str(t/"dev/mmcblk0"));(run/"slot").write_text("a\n")
 for f in ("mount","sync"):
    p=bins/f;p.write_text("#!/bin/sh\nexit 0\n");p.chmod(0o755)
 script=t/"update"; raw=(stock/"system/rootfs/usr/libexec/banana/update").read_text()
 assert hashlib.sha256(raw.encode()).hexdigest()=="c590a3fd1dd3a69052ebdaa71b27fd7f35f715496de8fd2877fc9e2a751e067d"
 script.write_text(raw.replace("/boot/",str(boot)+"/").replace("/sys/class/block/",str(t/"sys/class/block")+"/").replace("/proc/sys/vm/drop_caches","/dev/null").replace('[ -b "$PART" ]','[ -f "$PART" ]'))
 local_sums=t/f"SHA256SUMS-{board}.txt";shutil.copyfile(sumfile,local_sums)
 feed=t/"releases.json";feed.write_text(json.dumps([dict(tag_name="v0.8.0.40",draft=False,prerelease=True,body="Artifact-only trial",
  assets=[dict(size=p.stat().st_size,browser_download_url=p.as_uri()) for p in (candidate,local_sums)])],indent=2))
 settings=data/"settings.conf";settings.write_text("update_prerelease = off\n")
 env=dict(os.environ,PATH=str(bins)+":"+os.environ["PATH"],BANANA_RUN=str(run),BANANA_DATA=str(data),
 BANANA_BOARD=board,BANANA_VERSION="0.8.0.39",BANANA_UPDATE_FEED=feed.as_uri())
 def invoke(*argv,mode=board,want=True):
    p=subprocess.run(["dash",script,*argv],env=dict(env,BANANA_BOARD=mode),text=True,capture_output=True)
    assert (p.returncode==0)==want,(p.args,p.returncode,p.stdout,p.stderr)
    return p
 invoke("check"); check=data/"updates/.check"
 assert candidate.name not in check.read_text()
 settings.write_text("update_prerelease = on\n")
 invoke("check")
 assert candidate.name in check.read_text(),check.read_text()
 invoke("apply",str(candidate),mode=other,want=False)
 assert "DEFAULT a" in extlinux.read_text() and inactive.open("rb").read(25)==b"untouched target sentinel"
 size=t/"sys/class/block/mmcblk0p3/size";size.write_text(str((new_size-1)//512))
 invoke("apply",str(candidate),want=False)
 assert "DEFAULT a" in extlinux.read_text() and inactive.open("rb").read(25)==b"untouched target sentinel"
 size.write_text(str(512*2048))
 invoke("apply",str(candidate))
 assert "DEFAULT b" in extlinux.read_text() and digest(inactive,new_size)==new["rootfs.squashfs"]
 assert digest(a,old_size)==orig["rootfs.squashfs"]
 for f in ("Image",dtb):
    assert digest(boot/"a"/f)==orig[f] and digest(boot/"b"/f)==new[f]
 invoke("switch","a")
 assert "DEFAULT a" in extlinux.read_text() and digest(a,old_size)==orig["rootfs.squashfs"]
 print(board,"actual .40 tar accepted only for correct board/channel; exact target root and boot files read back; .39 preserved and switch back passed")
