#!/usr/bin/env python3
"""Repack verified RGDS .55 OTA as a local .56 test; never writes a physical device."""
import argparse, hashlib, json, os, pathlib, shutil, stat, subprocess, tarfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("--base",type=Path,required=True)
p.add_argument("--source",type=Path,required=True)
p.add_argument("--baseline-text",type=Path,required=True)
p.add_argument("--binaries",type=Path,required=True)
p.add_argument("--store-cli",type=Path,required=True)
p.add_argument("--scratch",type=Path,required=True)
p.add_argument("--out",type=Path,required=True)
p.add_argument("--payload-scratch",type=Path,required=True)
p.add_argument("--resume", action="store_true")
args=p.parse_args()
def sha(path):
 with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def run(*cmd): subprocess.run([str(c) for c in cmd],check=True)
ver="0.8.0.56"
scripts=["etc/init.d/rcK","etc/init.d/rcS","etc/banana/sleep.d/10-wifi","usr/bin/banana-ui-session","usr/libexec/banana/bluetooth","usr/libexec/banana/update"]
scripts += ['usr/libexec/banana/pocket_native075_runtime.py', 'usr/libexec/banana/mdcompanion071_runtime.py', 'usr/libexec/banana/stage-emulator-runtimes', 'usr/libexec/banana/tube/runtime_seed.py', 'etc/banana/tube-runtime-pin.json', 'etc/banana/rgds-offline-bundles.json']
binaries={"usr/bin/banana-ui":"banana-ui","usr/bin/banana-bshare":"banana-bshare","usr/bin/banana-scrape":"banana-scrape","usr/bin/banana-fetch":"banana-fetch","usr/sbin/bananad":"bananad"}
def replace(root,rel,data):
 f=root/rel
 assert f.is_file() and not f.is_symlink(),rel
 st=f.stat()
 tmp=f.with_name(f.name+".backport-new")
 with tmp.open("xb") as o: o.write(data)
 os.chmod(tmp,stat.S_IMODE(st.st_mode)); os.chown(tmp,st.st_uid,st.st_gid)
 os.replace(tmp,f)
for board in ("rgds","rgds-plus"):
 receipt=json.loads((args.base/f"{board}-receipt.json").read_text())
 old=args.base/f"banana-{board}-0.8.0.55.update.tar"
 assert sha(old)==receipt["sha256"],board
 work=args.scratch/board
 work.mkdir(parents=True,exist_ok=args.resume)
 payload=args.payload_scratch/board; payload.mkdir(parents=True,exist_ok=args.resume)
 olddir=payload/"old"; olddir.mkdir(exist_ok=args.resume)
 oldprefix=old.name[:-4]
 with tarfile.open(old,"r:") as t:
  for m in t.getmembers():
   if m.isdir(): continue
   assert m.isfile() and m.name.startswith(oldprefix+"/"),m.name
   name=m.name[len(oldprefix)+1:]
   assert "/" not in name and name and name not in (".","..")
   if args.resume and (olddir/name).exists(): continue
   with t.extractfile(m) as f, (olddir/name).open("xb") as o: shutil.copyfileobj(f,o,2**20)
 for n,h in receipt["sums"].items(): assert sha(olddir/n)==h,(board,n)
 assert (olddir/"board").read_text().strip()==board
 assert (olddir/"VERSION").read_text().strip()=="0.8.0.55"
 root=work/"root"
 if not (args.resume and root.exists()): run("unsquashfs","-processors","3","-d",root,olddir/"rootfs.squashfs")
 changes={}
 for rel in scripts:
  baseline=(args.baseline_text/rel).read_bytes()
  assert (root/rel).read_bytes()==baseline,(board,rel,"actual .55 differs from source")
  changes[rel]=(args.source/"system/rootfs"/rel).read_bytes().replace(b"\r\n",b"\n")
 for rel,name in binaries.items():
  data=(args.binaries/name).read_bytes()
  assert data[:4]==b"\x7fELF" and data[4:6]==b"\x02\x01" and data[18:20]==b"\xb7\x00",name
  changes[rel]=data
 cat="usr/share/banana/apps/store/catalog.json"
 assert (root/cat).read_bytes()==(args.baseline_text/"store/catalog.json").read_bytes(),(board,cat)
 changes[cat]=(args.source/"store/catalog.json").read_bytes()
 changes["usr/share/banana/apps/store/rocknixds-store"]=args.store_cli.read_bytes()
 assert (root/"etc/banana/version").read_text().strip()=="0.8.0.55"
 changes["etc/banana/version"]=(ver+"\n").encode()
 for rel,data in changes.items(): replace(root,rel,data)
 dest=payload/f"banana-{board}-{ver}.update"
 dest.mkdir()
 for f in olddir.iterdir():
  if f.name not in ("rootfs.squashfs","sha256sums","VERSION"):
   shutil.copyfile(f,dest/f.name)
 (dest/"VERSION").write_text(ver+"\n")
 run("mksquashfs",root,dest/"rootfs.squashfs","-comp","zstd","-b","262144","-Xcompression-level","15","-all-root","-noappend","-no-progress","-processors","3")
 size=(dest/"rootfs.squashfs").stat().st_size
 assert size<=512*1024**2
 sums={f.name:sha(f) for f in sorted(dest.iterdir()) if f.name not in ("VERSION","board","sha256sums")}
 for n,h in receipt["sums"].items():
  if n!="rootfs.squashfs": assert sums[n]==h,(board,n)
 for rel,data in changes.items():
  assert subprocess.check_output(["unsquashfs","-cat",str(dest/"rootfs.squashfs"),rel])==data,(board,rel)
 (dest/"sha256sums").write_text("".join(f"{h}  {n}\n" for n,h in sums.items()))
 args.out.mkdir(parents=True,exist_ok=True)
 archive=args.out/(dest.name+".tar")
 with tarfile.open(archive,"x:") as t: t.add(dest,arcname=dest.name)
 with tarfile.open(archive) as t:
  for n,h in sums.items():
   with t.extractfile(dest.name+"/"+n) as f: assert hashlib.file_digest(f,"sha256").hexdigest()==h,(board,n)
  assert (dest.name+"/2wist-v0.1.6-BananaOS-RG-DS.zip" in t.getnames())==(board=="rgds")
 result={"board":board,"version":ver,"base_sha256":receipt["sha256"],"size":archive.stat().st_size,"sha256":sha(archive),"rootfs_size":size,"free_bytes":512*1024**2-size,"sums":sums,"changed_root_files":{k:hashlib.sha256(v).hexdigest() for k,v in changes.items()}}
 (args.out/f"{board}-receipt.json").write_text(json.dumps(result,indent=2)+"\n")
 (args.out/f"SHA256SUMS-512-{board}.txt").write_text(f"{result['sha256']}  {archive.name}\n")
 print(board,"test OTA all hashes passed; free MiB",result["free_bytes"]/1048576,flush=True)
