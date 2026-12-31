#!/usr/bin/env python3
"""Reproducible RG DS .55 patch release from the exact .54 OTA artifacts.
All writes go to a fresh build workspace; original firmware and user data are untouched.
"""
import argparse, hashlib, json, os, pathlib, shutil, stat, struct, subprocess, tarfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OVERLAY=ROOT/"system/rootfs"
MANIFEST=OVERLAY/"etc/banana/rgds-offline-bundles.json"
VERSION="0.8.0.55"
BASE="0.8.0.54"
BOARDS=("rgds","rgds-plus")
# Exact checksums are verified against receipts in the base directory.
DROP=["usr/lib/libretro/kairo98_libretro.so","usr/lib/libretro/swanstation_libretro.so",
      "usr/lib/libretro/mesen_libretro.so","usr/lib/libretro/mesen-s_libretro.so",
      "usr/share/banana/kairo98","usr/share/banana/swanstation-options.tsv",
      "usr/libexec/banana/swanstation-config.py"]
PATCHES=[
 "etc/init.d/rcS","etc/banana/rgds-offline-bundles.json","etc/banana/tube-runtime-pin.json",
 "usr/libexec/banana/rgds-offline-seed.py","usr/libexec/banana/data-layout",
 "usr/libexec/banana/easyemu-supervisor.py","usr/libexec/banana/emulator-defaults",
 "usr/libexec/banana/run-bananafront","usr/libexec/banana/run-retroarch","usr/libexec/banana/run-ps1",
 "usr/libexec/banana/peel-3ds","usr/libexec/banana/sa_controller_profiles.py","usr/libexec/banana/stage-emulator-runtimes","usr/libexec/banana/tube/runtime_mount.py",
 "usr/libexec/banana/tube/runtime_seed.py",
]
IMAGE_OFFSET=256*1024**2
IMAGE_MAGIC=b"BANANA-OFFLINE-055-V1\n"

def digest(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(p,m):
 if not p.is_file() or p.stat().st_size!=m["size"] or digest(p)!=m["sha256"]:
  raise ValueError("wrong artifact "+str(p))
def items(board):
 return [m for m in json.loads(MANIFEST.read_text())["bundles"]
         if ("rgds" if board=="universal" else board) in m["boards"]]
def move_aside(root,rel,hold):
 p=root/rel
 if p.exists() or p.is_symlink():
  dst=hold/rel;dst.parent.mkdir(parents=True,exist_ok=True)
  if dst.exists() or dst.is_symlink():raise ValueError("backup collision "+str(dst))
  p.rename(dst)
def relocate(root,payload,hold,board,input_dir):
 payload.mkdir(parents=True,exist_ok=True)
 for m in items(board):
  name=m["name"];dst=payload/name
  rel=("usr/share/banana/"+m["previous_dir"]+"/"+name) if "previous_dir" in m else None
  original=root/rel if rel else None
  candidates=[p for p in (original,input_dir/name if input_dir else None,dst) if p is not None and p.is_file() and not p.is_symlink()]
  if not candidates:raise FileNotFoundError(name)
  candidate=candidates[0];verify(candidate,m)
  if dst.exists():verify(dst,m)
  else:shutil.copyfile(candidate,dst);verify(dst,m)
  if original is not None:
   if original.is_symlink():
    if os.readlink(original)!="/data/banana/offline-bundles/"+name:raise ValueError("unexpected seed link")
   else:
    move_aside(root,rel,hold)
    original.parent.mkdir(parents=True,exist_ok=True)
    original.symlink_to("/data/banana/offline-bundles/"+name)
 for rel in DROP:move_aside(root,rel,hold)

def seed_image(image,payload,board):
 table=json.loads(subprocess.check_output(["sfdisk","--json",str(image)]))["partitiontable"]
 parts=table["partitions"]
 if table["label"]!="gpt" or [p["name"] for p in parts]!=["boot","banana-root-a","banana-root-b"] or parts[1]["size"]!=parts[2]["size"]:
  raise ValueError("fresh A/B image required")
 off=parts[2]["start"]*table["sectorsize"];span=parts[2]["size"]*table["sectorsize"]
 ms=items(board);n=len(IMAGE_MAGIC)+sum(m["size"] for m in ms)
 if IMAGE_OFFSET+n>span:raise ValueError("offline seed exceeds empty slot B")
 for m in ms:verify(payload/m["name"],m)
 with image.open("r+b") as f:
  f.seek(off)
  if f.read(4096)!=bytes(4096):raise ValueError("slot B is populated")
  f.seek(off+IMAGE_OFFSET);left=n
  while left:
   k=min(left,1048576)
   if f.read(k)!=bytes(k):raise ValueError("slot B seed region occupied")
   left-=k
  f.seek(off+IMAGE_OFFSET);f.write(IMAGE_MAGIC)
  for m in ms:
   with (payload/m["name"]).open("rb") as src:shutil.copyfileobj(src,f)
  f.flush();os.fsync(f.fileno());f.seek(off+IMAGE_OFFSET)
  if f.read(len(IMAGE_MAGIC))!=IMAGE_MAGIC:raise ValueError("seed marker")
  for m in ms:
   h=hashlib.sha256();remain=m["size"]
   while remain:
    block=f.read(min(remain,1048576))
    if not block:raise ValueError("short readback")
    h.update(block);remain-=len(block)
   if h.hexdigest()!=m["sha256"]:raise ValueError("seed readback mismatch")

def extract_baseline(base_dir,board,dst):
 source=base_dir/f"banana-{board}-{BASE}.update.tar"
 receipt=json.loads((base_dir/f"{board}-receipt.json").read_text())
 if digest(source)!=receipt["sha256"]:raise ValueError("baseline OTA checksum")
 stem=f"banana-{board}-{BASE}.update"
 with tarfile.open(source,"r:") as t:
  sizes={}
  for m in t:
   if m.isdir() and m.name==stem:continue
   parts=Path(m.name).parts
   if len(parts)!=2 or parts[0]!=stem or not m.isfile() or parts[1] in sizes:
    raise ValueError("unsafe OTA member "+m.name)
   sizes[parts[1]]=m.size
   with t.extractfile(m) as f,(dst/parts[1]).open("xb") as o:shutil.copyfileobj(f,o)
 for name,sha in receipt["sums"].items():
  if digest(dst/name)!=sha:raise ValueError("baseline member checksum "+name)
 return receipt

def package(base,board,work,out,upstream,ui):
 work.mkdir(parents=True)
 original=work/"baseline";original.mkdir()
 receipt=extract_baseline(base,board,original)
 root=work/"root"
 subprocess.run(["unsquashfs","-no-progress","-processors","4","-d",str(root),str(original/"rootfs.squashfs")],check=True)
 overlay_hold=work/"retired"
 new=work/f"banana-{board}-{VERSION}.update";new.mkdir()
 for p in original.iterdir():
  if p.name not in {"rootfs.squashfs","sha256sums","VERSION"}:shutil.copyfile(p,new/p.name)
 relocate(root,new,overlay_hold,board,upstream)
 for rel in PATCHES:
  p=OVERLAY/rel;dst=root/rel
  dst.parent.mkdir(parents=True,exist_ok=True)
  mode=stat.S_IMODE(dst.stat().st_mode) if dst.exists() else (0o755 if rel.startswith("usr/libexec") else 0o644)
  data=p.read_bytes().replace(b"\r\n",b"\n")
  dst.write_bytes(data);dst.chmod(mode)
 # Preserve .54 Tube runtime data and exact same candidate; new pin accepts .55 archive.
 (root/"etc/banana/version").write_text(VERSION+"\n")
 p=root/"usr/lib/os-release"
 p.write_text(p.read_text().replace(BASE,VERSION).replace("0.8.0.53",VERSION))
 with ui.open("rb") as f:
  h=f.read(20)
  if h[:4]!=b"\x7fELF" or struct.unpack_from("<H",h,18)[0]!=183:raise ValueError("expected ARM64 UI")
 shutil.copyfile(ui,root/"usr/bin/banana-ui");(root/"usr/bin/banana-ui").chmod(0o755)
 for rel in DROP:
  assert not (root/rel).exists() and not (root/rel).is_symlink()
 for m in items(board):
  if "previous_dir" in m:
   p=root/"usr/share/banana"/m["previous_dir"]/m["name"]
   assert p.is_symlink() and os.readlink(p)=="/data/banana/offline-bundles/"+m["name"]
  verify(new/m["name"],m)
 assert (new/"2wist-v0.1.6-BananaOS-RG-DS.zip").exists()==(board=="rgds")
 subprocess.run(["mksquashfs",str(root),str(new/"rootfs.squashfs"),"-comp","zstd","-b","262144",
                 "-Xcompression-level","15","-all-root","-noappend","-no-progress","-processors","4"],check=True)
 size=(new/"rootfs.squashfs").stat().st_size
 if not 0<size<=512*1024**2:raise ValueError("system exceeds slot size")
 (new/"VERSION").write_text(VERSION+"\n")
 sums={}
 for p in sorted(new.iterdir()):
  if p.name not in ("VERSION","board","sha256sums"):sums[p.name]=digest(p)
 (new/"sha256sums").write_text("".join(f"{h}  {n}\n" for n,h in sums.items()))
 # All other baseline assets remain exact, including .54 Tube verity image and kernel.
 for n,h in receipt["sums"].items():
  if n!="rootfs.squashfs":assert sums[n]==h,(board,n)
 out.mkdir(parents=True,exist_ok=True)
 archive=out/(new.name+".tar")
 if archive.exists():raise FileExistsError(archive)
 with tarfile.open(archive,"x:") as t:t.add(new,arcname=new.name)
 result={"board":board,"version":VERSION,"base_sha256":receipt["sha256"],"rootfs_size":size,
         "rootfs_sha256":sums["rootfs.squashfs"],"free_bytes":512*1024**2-size,
         "size":archive.stat().st_size,"sha256":digest(archive),"sums":sums,
         "retired_cores":DROP,"offline_payloads":[m["name"] for m in items(board)]}
 (out/f"{board}-receipt.json").write_text(json.dumps(result,indent=2)+"\n")
 (out/f"SHA256SUMS-512-{board}.txt").write_text(f'{result["sha256"]}  {archive.name}\n')
 print(board,"rootfs MiB",size/1048576,"free MiB",(512*1024**2-size)/1048576,flush=True)

def main():
 p=argparse.ArgumentParser()
 sub=p.add_subparsers(dest="mode",required=True)
 v=sub.add_parser("ota")
 v.add_argument("--base",type=Path,required=True);v.add_argument("--work",type=Path,required=True)
 v.add_argument("--output",type=Path,required=True);v.add_argument("--upstream",type=Path,required=True)
 v.add_argument("--ui",type=Path,required=True);v.add_argument("--board",choices=BOARDS,required=True)
 v=sub.add_parser("relocate")
 v.add_argument("root",type=Path);v.add_argument("payload",type=Path);v.add_argument("hold",type=Path);v.add_argument("board");v.add_argument("inputs",type=Path)
 v=sub.add_parser("seed-image")
 v.add_argument("image",type=Path);v.add_argument("payload",type=Path);v.add_argument("board")
 v=sub.add_parser("add-payload")
 v.add_argument("update",type=Path);v.add_argument("payload",type=Path);v.add_argument("board")
 a=p.parse_args()
 if a.mode=="ota":package(a.base,a.board,a.work,a.output,a.upstream,a.ui)
 elif a.mode=="relocate":relocate(a.root,a.payload,a.hold,a.board,a.inputs)
 elif a.mode=="seed-image":seed_image(a.image,a.payload,a.board)
 elif a.mode=="add-payload":
  for m in items(a.board):
   verify(a.payload/m["name"],m);shutil.copyfile(a.payload/m["name"],a.update/m["name"])
   with (a.update/"sha256sums").open("a") as f:f.write(f'{m["sha256"]}  {m["name"]}\n')
if __name__=="__main__":main()
