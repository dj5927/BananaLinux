#!/usr/bin/env python3
"""Use unchanged production check/apply/switch on sparse regular files."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,tarfile,tempfile

stock=Path(sys.argv[1]).resolve(strict=True)
keep=Path(sys.argv[2]).resolve(strict=True)
update=stock/'system/rootfs/usr/libexec/banana/update'
dtb={k:"rk3568-anbernic-rg-ds"+("-plus" if k=="rgds-plus" else "")+".dtb" for k in ("rgds","rgds-plus")}
H=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def package(parent,board,bad=False):
    basename="banana-"+board+"-0.8.0.39.update"
    d=parent/basename;d.mkdir()
    for f,v in {"Image":"fixture kernel "+board,dtb[board]:"fixture dtb "+board,
      "VERSION":"0.8.0.39\n","board":board+"\n","rootfs.squashfs":"Peel v0.3.0 mock root\n"}.items():
      (d/f).write_text(v)
    (d/"sha256sums").write_text("".join(f"{H(d/n)}  {n}\n" for n in ("Image",dtb[board],"rootfs.squashfs")))
    p=parent/(basename+".tar")
    with tarfile.open(p,"w") as f:f.add(d,arcname=basename)
    sums=parent/f"SHA256SUMS-{board}.txt"
    sums.write_text(f"{H(p)}  {p.name}\n")
    return p,sums
for board in dtb:
 with tempfile.TemporaryDirectory(dir=keep,prefix=f"ab-{board}-") as t:
    t=Path(t); data=t/"data"; run=t/"run"; old=t/"boot"; bins=t/"bin"
    for p in (data/"updates",run,old/"a",old/"b",old/"extlinux",t/"dev",bins,t/"sys/class/block/mmcblk0p2",t/"sys/class/block/mmcblk0p3",t/"assets"):
        p.mkdir(parents=True)
    ext=(stock/"buildroot/board/rgds/extlinux.conf.in").read_text().replace("@DTB@",dtb[board][:-4])
    extconfig=old/"extlinux/extlinux.conf";extconfig.write_text(ext)
    for slot in ("a","b"):
        (old/slot/"Image").write_text("unchanged "+slot)
        (old/slot/dtb[board]).write_text("old dtb")
    for k in ("2","3"):
        p=t/f"dev/mmcblk0p{k}"; p.write_bytes(b"old disk slot")
        p.open("ab").truncate(512*2**20)
        (t/f"sys/class/block/mmcblk0p{k}/size").write_text(str(512*2048))
        (t/f"sys/class/block/mmcblk0p{k}/uevent").write_text("PARTNAME=banana-root-"+("a" if k=="2" else "b")+"\n")
    (run/"disk").write_text(str(t/"dev/mmcblk0")); (run/"slot").write_text("a\n")
    for f in ("mount","sync"):
        p=bins/f;p.write_text("#!/bin/sh\nexit 0\n");p.chmod(0o755)
    u=t/"update"
    s=update.read_text().replace("/boot/",str(old)+"/").replace("/sys/class/block/",str(t/"sys/class/block")+"/").replace("/proc/sys/vm/drop_caches","/dev/null").replace('[ -b "$PART" ]','[ -f "$PART" ]')
    u.write_text(s)
    candidates=[package(t/"assets",x) for x in dtb]
    feed=t/"assets/releases.json"; feed.write_text(json.dumps([dict(tag_name="v0.8.0.39",draft=False,prerelease=True,body="Peel origin-only QA",
          assets=[dict(size=p.stat().st_size,browser_download_url=p.as_uri()) for pairs in candidates for p in pairs])],indent=2))
    (data/"settings.conf").write_text("update_prerelease = on\n")
    env=dict(os.environ,PATH=str(bins)+":"+os.environ["PATH"],BANANA_RUN=str(run),BANANA_DATA=str(data),
             BANANA_BOARD=board,BANANA_VERSION="0.8.0.38",BANANA_UPDATE_FEED=feed.as_uri())
    def entry(*args,ok=True): 
        p=subprocess.run(["dash",u,*args],env=env,text=True,capture_output=True)
        if ok: assert p.returncode==0,(args,p.stderr,p.stdout,(run/"update-status").read_text() if (run/"update-status").exists() else None)
        return p
    target=candidates[list(dtb).index(board)][0]
    wrong=candidates[1-list(dtb).index(board)][0]
    entry("check")
    check=(data/"updates/.check").read_text()
    assert "0.8.0.39" in check and target.name in check and wrong.name not in check,check
    assert entry("apply",str(wrong),ok=False).returncode!=0
    assert "DEFAULT a" in extconfig.read_text()
    sz=t/"sys/class/block/mmcblk0p3/size"
    sz.write_text("0")
    assert entry("apply",str(target),ok=False).returncode!=0
    assert "DEFAULT a" in extconfig.read_text() and (old/"b/Image").read_text()=="unchanged b"
    sz.write_text(str(512*2048))
    entry("apply",str(target))
    assert "DEFAULT b" in extconfig.read_text() and (old/"b/Image").read_text()=="fixture kernel "+board
    assert (old/"a/Image").read_text()=="unchanged a"
    entry("switch","a")
    assert "DEFAULT a" in extconfig.read_text()
    print(board,".38 -> .39 own trial manifest; wrong device and oversize reject; inactive-slot apply/rollback")
