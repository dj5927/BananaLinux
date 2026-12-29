"""Check both approved stock package pairs; customized/newer apps take the stock path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy, sys, zipfile

old, new = map(Path,sys.argv[1:3])
ns=runpy.run_path(str(Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana/run-gbads"))
choose=ns["choose"]
with TemporaryDirectory() as tmp:
    root=Path(tmp)
    b191=root/"hotkey-191"; b196=root/"hotkey-196"
    for b in (b191,b196):
        b.write_text("fixture\\n");b.chmod(0o755)
    for archive,binary in ((old,b191),(new,b196)):
        app=root/archive.stem; app.mkdir()
        with zipfile.ZipFile(archive) as z:
            for name in ("launch.sh","gba-ds"):
                (app/name).write_bytes(z.read("gba-ds/"+name))
        launch=app/"launch.sh"
        argv,env=choose([str(launch),"resume"],app=app,binary=b191,binary196=b196)
        assert argv[:2]==["/bin/bash","-c"] and env["BANANA_GBADS_HOTKEY_BINARY"]==str(binary)
        assert env["GBADS_BANANA_STANDARD_HOTKEYS"]=="1" and env["GBADS_HOME"]==str(app)
        assert argv[-2:]==[str(launch),"resume"]
        (app/"gba-ds").write_bytes(b"new or customized")
        argv,env=choose([str(launch)],app=app,binary=b191,binary196=b196)
        assert argv==["/bin/bash",str(launch)]
print("PASS exact 1.9.1/1.9.6 hotkey pairs; custom binary retains stock launcher")
