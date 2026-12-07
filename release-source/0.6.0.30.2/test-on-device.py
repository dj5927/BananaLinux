import importlib.machinery, importlib.util, json, hashlib, os, subprocess, sys, tempfile
from pathlib import Path
w = Path(sys.argv[1])
d = Path("/mnt/d/GPT/BananaOS-perfect-overlays")
lib = w / "system/rootfs/usr/libexec/banana"
loader = importlib.machinery.SourceFileLoader("overlay", str(lib / "perfect-overlay-download"))
spec = importlib.util.spec_from_loader(loader.name, loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
expected = {
    "640x480":{"gb":"80 24 480 432", "gbc":"80 24 480 432","gba":"80 80 480 320"},
    "1024x768":{"gb":"112 24 800 720", "gbc":"112 24 800 720","gba":"32 64 960 640"},
}
hosts={
 "rgds":Path("/var/tmp/banana-perfect-rgds.94vXNO/root"),
 "rgds-plus":Path("/var/tmp/banana-perfect-rgds-plus.2v0jbD/root"),
}
def choose(mode,name,root,show_path=True):
    p=subprocess.run(["sh","-c",'. "$1"; shift; perfect_border "$@"', "test",
                      str(lib/"perfect-border.sh"),mode,name,str(root)]+(["path"] if show_path else []),
                     capture_output=True,text=True,check=True)
    return p.stdout.strip()
with tempfile.TemporaryDirectory(prefix="banana-overlay-menutest-") as tmp:
    tmp=Path(tmp)
    # First test direct upstream downloads with checksum verification, exact same fetch path as the settings action.
    cached = {}
    def upstream(url, out):
        if url not in cached:
            mod.fetch(url,out)
            cached[url]=out.read_bytes()
        else:
            out.write_bytes(cached[url])
    for board, root in hosts.items():
        def fit(src,dst,mode,name):
            subprocess.run(["qemu-aarch64","-L",str(root),str(w/"ui/perfect-overlay-fit"),
                            str(src),str(dst),mode,name],check=True,timeout=12)
        dest=tmp/board/"perfect"
        owned=dest/"640x480"
        owned.mkdir(parents=True)
        (owned/"gb.png").write_bytes(b"existing custom artwork")
        (owned/"gb.cfg").write_text("existing custom configuration")
        (dest/"gba.style").write_text("sp\n")
        assert mod.install(dest,upstream,fit)=="ok"
        assert mod.install(dest,lambda *_: (_ for _ in ()).throw(AssertionError("unexpected network")),fit)=="already"
        assert (owned/"gb.png").read_bytes()==b"existing custom artwork"
        assert (owned/"gb.cfg").read_text()=="existing custom configuration"
        assert (dest/"gba.style").read_text()=="sp\n"
        managed=dest/("downloaded-"+mod.COMMIT[:12])
        assert choose("640x480","gb",dest).endswith("gb "+str(dest))
        for mode in mod.MODES:
            for name,geo in expected[mode].items():
                active="gba-sp" if name=="gba" else name
                assert choose(mode,name,dest,False) == geo+" "+active
                if (mode,name)!=("640x480","gb"):
                    assert choose(mode,name,dest).endswith(active+" "+str(managed))
            width,height=map(int,mode.split("x"))
            for name in mod.FILES:
                raw=(managed/mode/(name+".png")).read_bytes()
                assert raw[:8] == b"\x89PNG\r\n\x1a\n"
                assert int.from_bytes(raw[16:20],"big")==width and int.from_bytes(raw[20:24],"big")==height
                ref=d/"perfect"/mode/(name+".png")
                if ref.is_file():
                    try:
                        from PIL import Image
                    except ImportError:
                        continue
                    a=Image.open(managed/mode/(name+".png")).convert("RGBA")
                    b=Image.open(ref).convert("RGBA")
                    assert a.tobytes()==b.tobytes(), (board,mode,name)
        (dest/"gb.style").write_text("original\n")
        try:
            choose("640x480","gb",dest)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("factory override lost")
        print(f"PASS {board}: upstream hash, native converter, managed fallback, custom preservation, retry",flush=True)
    broken=tmp/"broken"
    assert mod.install(broken,lambda url,f: f.write_bytes(b"corrupt"),fit)=="integrity"
    assert not list(broken.glob("downloaded-*"))
    assert not list(broken.glob(".download-*"))
    offline=tmp/"offline"
    def none(*_):
        raise subprocess.CalledProcessError(28,"curl")
    assert mod.install(offline,none,fit)=="network"
    assert not list(offline.glob("downloaded-*"))
    print("PASS network error and checksum failure leave no installed files",flush=True)
