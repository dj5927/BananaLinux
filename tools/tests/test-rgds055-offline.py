import argparse, hashlib, importlib.util, json, os, runpy, shutil, subprocess, sys, tarfile, tempfile, zipfile
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument("--work-parent",type=Path,required=True)
parser.add_argument("--work-prefix",default="rgds055-final-")
parser.add_argument("--scratch",type=Path,required=True)
args=parser.parse_args()
base=args.work_parent
sys.dont_write_bytecode=True
source=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path); mod=importlib.util.module_from_spec(spec); sys.modules[name]=mod; spec.loader.exec_module(mod); return mod
def sha(p): return hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
for board in ("rgds","rgds-plus"):
    work=base/(args.work_prefix+("plus" if board=="rgds-plus" else "rgds"))
    root=work/"root"
    upd=work/f"banana-{board}-0.8.0.55.update"
    assert (upd/"rootfs.squashfs").is_file()
    lib=root/"usr/libexec/banana"
    rel="usr/libexec/banana/rgds-offline-seed.py"
    assert sha(root/rel)==sha(source/"system/rootfs"/rel)
    s=load("seed_"+board,root/rel)
    manifest=json.loads((root/"etc/banana/rgds-offline-bundles.json").read_text())
    items=[x for x in manifest["bundles"] if board in x["boards"]]
    for core in ("kairo98","swanstation","mesen"):
        assert not (root/f"usr/lib/libretro/{core}_libretro.so").exists()
    for core in ("np2kai","pcsx_rearmed","fceumm","snes9x"):
        assert (root/f"usr/lib/libretro/{core}_libretro.so").exists()
    with tempfile.TemporaryDirectory(prefix="rgds055-qa-",dir=args.scratch) as td:
        td=Path(td); data=td/"data"; data.mkdir()
        updates=data/"updates"; updates.mkdir()
        # Build a payload-only OTA fixture using the actual final OTA members.
        with tarfile.open(updates/(upd.name+".tar"),"w") as tf:
            for m in items: tf.add(upd/m["name"],arcname=upd.name+"/"+m["name"])
        dest=s.stage(data,board,manifest,boot=td/"boot")
        for m in items:
            assert sha(dest/m["name"])==m["sha256"]
            if "previous_dir" in m:
                assert os.readlink(root/"usr/share/banana"/m["previous_dir"]/m["name"])=="/data/banana/offline-bundles/"+m["name"]
        if board=="rgds":
            s.install_twist(data,dest/s.TWIST)
            assert (data/"roms/ps2/bios").is_dir() and not list((data/"roms/ps2/bios").iterdir())
            with zipfile.ZipFile(dest/s.TWIST) as z:
                for i in z.infolist():
                    if not i.is_dir(): assert (data/i.filename).read_bytes()==z.read(i)
            bios=data/"roms/ps2/bios/user-fixture.bin"; bios.write_bytes(b"synthetic user-owned file")
            save=data/"2wist/save"; save.mkdir(exist_ok=True); (save/"fixture").write_bytes(b"save")
            s.install_twist(data,dest/s.TWIST)
            assert bios.read_bytes()==b"synthetic user-owned file" and (save/"fixture").read_bytes()==b"save"
            # Actual official menu self-test in target userspace, no DRM/game/BIOS.
            subprocess.run(["qemu-aarch64","-L",str(root),"-E","LD_LIBRARY_PATH=/lib:/usr/lib","-E","TWIST_HOME="+str(data/"2wist"),str(data/"2wist/menu/2wist-menu"),"--update-test"],check=True)
            print("official UI and assets exact; ARM64 update-test passed",flush=True)
        else:
            assert not (data/"2wist").exists() and not (dest/s.TWIST).exists()
        p=load("player_"+board,lib/"seed-bananaplayer-kr.py")
        p.seed(root=data,package=dest/"BananaPlayer_kr-0.9.12.2-Apps-SD.zip")
        assert (data/p.APP).is_dir() and (data/p.MARKER).exists()
        g=load("gba_"+board,lib/"seed-gbads.py")
        res=g.seed(root=str(td),package=dest/"gba-ds-v1.9.6-linux-aarch64.zip",store_dir=root/"usr/share/banana/apps/store")
        assert res.startswith("installed") and (data/"store/apps/gbads").is_dir() and (data/"store/data/.banana-gbads-seeded").exists(),res
        # Peel deliberately rejects symlinks; it must read both relocated
        # archives through the data directory without weakening storage checks.
        run=td/"run"; run.mkdir()
        peel=runpy.run_path(str(lib/"peel-3ds"))
        app=peel["provision"](data,run,board)
        assert peel["installed"](app)
        font=peel["installed_uxbx"](data)
        assert font and peel["valid_font"](font)
        # Independent blank B-slot first boot simulation.
        slot=td/"slot-b.img"
        with slot.open("wb") as f:
            f.seek(s.IMAGE_OFFSET); f.write(s.IMAGE_MAGIC)
            for m in items:
                with (upd/m["name"]).open("rb") as a: shutil.copyfileobj(a,f)
        data2=td/"fresh"; data2.mkdir()
        snd=s.stage(data2,board,manifest,boot=td/"boot",fresh_slot=slot)
        for m in items: assert sha(snd/m["name"])==m["sha256"]
        print(board,"fresh seeds and OTA preservation passed",flush=True)
