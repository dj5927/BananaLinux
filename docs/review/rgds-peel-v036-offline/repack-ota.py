#!/usr/bin/env python3
"""Build the exact RGDS/Plus 0.8.3.6 OTA from verified public 0.8.0.56 packages."""
import argparse, hashlib, json, os, re, stat, shutil, subprocess, tarfile, tempfile
from pathlib import Path

BASE="0.8.0.56"; NEW="0.8.3.6"
ROOT=Path(__file__).resolve().parents[3]
PATCHES=(
 "usr/libexec/banana/peel-3ds",
 "usr/libexec/banana/rgds-offline-seed.py",
 "usr/libexec/banana/mdcompanion071_runtime.py",
 "usr/libexec/banana/pocket_native075_runtime.py",
 "usr/libexec/banana/stage-emulator-runtimes",
 "usr/libexec/banana/tube/runtime_seed.py",
 "etc/banana/rgds-offline-bundles.json",
 "etc/banana/tube-runtime-pin.json",
)
ADDED_HELPER="usr/libexec/banana/2wist-019-upgrade.py"
OLD_SEED="Peel-3DS-v0.3.4-rgds-opengl-offline-only.zip"
SOURCE_SEED="Peel-3DS-v0.3.6-rgds-opengl-offline-only.zip"
OLD_TWIST="2wist-v0.1.6-BananaOS-RG-DS.zip"
NEW_TWIST="2wist-v0.1.9-BananaOS-RG-DS.zip"
def sha(p):
 with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def run(*cmd): subprocess.run([str(c) for c in cmd],check=True)
def manifest(root):
 result={}
 for where,dirs,files in os.walk(root,followlinks=False):
  for name in dirs+files:
   p=Path(where)/name;st=p.lstat();key=p.relative_to(root).as_posix()
   mode=stat.S_IFMT(st.st_mode)|stat.S_IMODE(st.st_mode)
   value=os.readlink(p) if stat.S_ISLNK(mode) else sha(p) if stat.S_ISREG(mode) else st.st_rdev if not stat.S_ISDIR(mode) else None
   result[key]=(mode,st.st_uid,st.st_gid,value)
 return result
def replace(root,rel,data):
 p=root/rel; assert p.is_file() and not p.is_symlink(),rel
 st=p.stat();tmp=p.with_name(p.name+".peel036-new")
 with tmp.open("xb") as f:f.write(data)
 os.chmod(tmp,stat.S_IMODE(st.st_mode));os.chown(tmp,st.st_uid,st.st_gid)
 os.replace(tmp,p)
def source_file(rel):
 return (ROOT/"system/rootfs"/rel).read_bytes().replace(b"\r\n",b"\n")
def old_source(rel):
 return subprocess.check_output(["git","-C",str(ROOT),"show","ff2c0b0:system/rootfs/"+rel]).replace(b"\r\n",b"\n")
def verify_tar(p,stem,receipt):
 assert sha(p)==receipt["sha256"],p
 with tarfile.open(p,"r:") as t:
  for name,h in receipt["sums"].items():
   item=t.getmember(stem+"/"+name);assert item.isfile()
   with t.extractfile(item) as f:assert hashlib.file_digest(f,"sha256").hexdigest()==h,(p,name)
def main():
 p=argparse.ArgumentParser();p.add_argument("--base",type=Path,required=True);p.add_argument("--oldpayload",type=Path,required=True);p.add_argument("--audit",type=Path,required=True);p.add_argument("--scratch",type=Path,required=True);p.add_argument("--board",choices=("rgds","rgds-plus"),required=True);a=p.parse_args()
 board=a.board;stem=f"banana-{board}-{BASE}.update";newstem=f"banana-{board}-{NEW}.update"
 receipt=json.loads((a.base/f"{board}-receipt.json").read_text()); assert receipt["version"]==BASE
 verify_tar(a.base/(stem+".tar"),stem,receipt)
 old=a.oldpayload/board/stem
 for n,h in receipt["sums"].items():assert sha(old/n)==h,(board,n)
 assert (old/"board").read_text().strip()==board and (old/"VERSION").read_text().strip()==BASE
 pin=json.loads((a.audit/"seed-pin.json").read_text());seed=a.audit/SOURCE_SEED
 assert pin["name"]==SOURCE_SEED and pin["size"]==seed.stat().st_size and pin["sha256"]==sha(seed)
 out=a.audit/"PRIVATE-TEST-OTA";out.mkdir(exist_ok=True);payload=a.audit/"payload"/board/newstem;payload.mkdir(parents=True)
 a.scratch.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix=f"peel036-{board}-",dir=a.scratch) as temp:
  root=Path(temp)/"root"
  run("unsquashfs","-no-progress","-processors","4","-d",root,old/"rootfs.squashfs")
  old_manifest=manifest(root)
  assert (root/"etc/banana/version").read_text().strip()==BASE
  changes={}
  for rel in PATCHES:
   assert (root/rel).read_bytes()==old_source(rel),(board,rel,"baseline root/source mismatch")
   changes[rel]=source_file(rel)
  changes["etc/banana/version"]=(NEW+"\n").encode()
  rel="usr/lib/os-release";osrel=(root/rel).read_text()
  assert re.search(r'^ID=bananaos$',osrel,re.M)
  osrel=re.sub(r'^VERSION="[^"]+"$',f'VERSION="{NEW}"',osrel,flags=re.M)
  osrel=re.sub(r'^VERSION_ID=[^\n]+$',f'VERSION_ID={NEW}',osrel,flags=re.M)
  osrel=re.sub(r'^PRETTY_NAME="BananaOS [^"]+"$',f'PRETTY_NAME="BananaOS {NEW}"',osrel,flags=re.M)
  assert f'VERSION_ID={NEW}' in osrel
  changes[rel]=osrel.encode()
  for rel,data in changes.items():replace(root,rel,data)
  assert not (root/ADDED_HELPER).exists()
  changes[ADDED_HELPER]=source_file(ADDED_HELPER)
  (root/ADDED_HELPER).write_bytes(changes[ADDED_HELPER]);(root/ADDED_HELPER).chmod(0o644)
  linkrel="usr/share/banana/peel3ds/"+SOURCE_SEED;oldlink=root/("usr/share/banana/peel3ds/"+OLD_SEED)
  assert oldlink.is_symlink() and os.readlink(oldlink)=="/data/banana/offline-bundles/"+OLD_SEED
  (root/linkrel).symlink_to("/data/banana/offline-bundles/"+SOURCE_SEED)
  after=manifest(root);diff={k for k in set(old_manifest)|set(after) if old_manifest.get(k)!=after.get(k)}
  assert diff==set(changes)|{linkrel},(board,sorted(diff))
  for rel in changes:
   if rel!=ADDED_HELPER:assert old_manifest[rel][:3]==after[rel][:3]
  print(board,"exact root delta",sorted(diff),flush=True)
  for f in old.iterdir():
   if f.name not in ("rootfs.squashfs","sha256sums","VERSION",OLD_SEED,OLD_TWIST):
    shutil.copyfile(f,payload/f.name)
  shutil.copyfile(seed,payload/seed.name);(payload/"VERSION").write_text(NEW+"\n")
  if board=="rgds":
   twist=a.audit/"2wist-019"/NEW_TWIST;twistpin=json.loads((a.audit/"2wist-019/pin.json").read_text());assert twistpin["name"]==NEW_TWIST and twist.stat().st_size==twistpin["size"] and sha(twist)==twistpin["sha256"]
   shutil.copyfile(twist,payload/NEW_TWIST)
  run("mksquashfs",root,payload/"rootfs.squashfs","-comp","zstd","-b","262144","-Xcompression-level","15","-all-root","-noappend","-no-progress","-processors","4")
  size=(payload/"rootfs.squashfs").stat().st_size;assert 0<size<=512*1024**2
  for rel,data in changes.items():assert subprocess.check_output(["unsquashfs","-cat",str(payload/"rootfs.squashfs"),rel])==data,rel
  listing=subprocess.check_output(["unsquashfs","-l",str(payload/"rootfs.squashfs")]).decode()
  assert "squashfs-root/"+linkrel in listing
 sums={f.name:sha(f) for f in sorted(payload.iterdir()) if f.name not in ("VERSION","board","sha256sums")}
 for n,h in receipt["sums"].items():
  if n not in ("rootfs.squashfs",OLD_SEED,OLD_TWIST):assert sums[n]==h,(board,n)
 assert OLD_SEED not in sums and sums[SOURCE_SEED]==pin["sha256"]
 assert OLD_TWIST not in sums and (NEW_TWIST in sums)==(board=="rgds")
 if board=="rgds":assert sums[NEW_TWIST]==twistpin["sha256"]
 (payload/"sha256sums").write_text("".join(f"{h}  {n}\n" for n,h in sums.items()))
 archive=out/(newstem+".tar")
 with tarfile.open(archive,"x:") as t:t.add(payload,arcname=newstem)
 result={"board":board,"version":NEW,"base_sha256":receipt["sha256"],"size":archive.stat().st_size,"sha256":sha(archive),"rootfs_size":size,"free_bytes":512*1024**2-size,"sums":sums,"changed_root_files":{k:hashlib.sha256(v).hexdigest() for k,v in changes.items()},"added_root_symlink":linkrel}
 verify_tar(archive,newstem,result)
 (out/f"{board}-receipt.json").write_text(json.dumps(result,indent=2)+"\n")
 (out/f"SHA256SUMS-512-{board}.txt").write_text(f"{result['sha256']}  {archive.name}\n")
 print(board,"PASS root MiB",size/1048576,"free MiB",(512*1024**2-size)/1048576,"archive SHA",result["sha256"],flush=True)
if __name__=="__main__":main()
