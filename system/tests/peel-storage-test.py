#!/usr/bin/env python3
"""No real game storage. Optional official ZIP verification and private mounts."""
from pathlib import Path
import fcntl
import os
import runpy
import sys
import tempfile

root = Path(__file__).resolve().parents[1] / "rootfs/usr/libexec/banana/peel-3ds"
tool = runpy.run_path(str(root))

with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    data, run = temp/"data", temp/"run"
    run.mkdir()
    tool["register"](data)
    original=data/"store/tiles/Peel 3DS.sh"
    original.write_text("manual upstream install")
    other = data/"store/tiles/Other.sh"
    other.write_text("other app")
    tool["register"](data)
    assert original.read_text()=="manual upstream install" and other.read_text()=="other app"
    assert "peel-3ds library" in (data/"store/tiles/Peel 3DS (BananaOS).sh").read_text()
    mounts=tool["plan"](data)
    assert {src for src, dst in mounts} == {data/"saves/3ds/azahar"/name for name in ("nand","sdmc")}
    assert {dst for src, dst in mounts} == {data/"peel/save/Azahar"/name for name in ("nand","sdmc")}
    legacy=data/"saves/3ds/SkullAzaharSA-b2/Azahar"
    legacy.mkdir(parents=True)
    assert all(src.parent==legacy for src, dst in tool["plan"](data))
    unsafe=legacy/"sdmc"
    unsafe.rmdir()
    unsafe.symlink_to(data/"peel/save")
    try:
        tool["plan"](data)
    except OSError:
        pass
    else:
        raise AssertionError("unexpected symlink approval")
    with tool["STORAGE"]["session"](run) as fd:
        assert os.fstat(fd).st_ino==(run/"nintendo-3ds-session.lock").stat().st_ino
        with (run/"nintendo-3ds-session.lock").open("ab") as second:
            try:
                fcntl.flock(second,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                raise AssertionError("shared 3DS lock failed")
    if len(sys.argv)>1:
        seed=data/tool["BIN_DIR"]/tool["FILE"]
        seed.parent.mkdir(parents=True)
        seed.write_bytes(Path(sys.argv[1]).read_bytes())
        app=tool["provision"](data,run)
        assert tool["installed"](app) and tool["provision"](data,run)==app
        assert not (data/"store/apps/peel3ds").exists()
        if tool["TAG"] == "v0.2.10":
            assert os.access(app/"runtime/menutrim", os.X_OK)
            assert (app/"VERSION").read_text().strip()=="0.2.10"
            assert tool["FALLBACKS"][0][0]=="v0.2.9"
        assert (app/"runtime/cheats.db").stat().st_size > 0
        assert (app/"runtime/licenses/Sharkive-GPL-3.0.txt").is_file()
        assert (app/"tile.png").is_file()
        patched=(app/"run-peel.banana-pinned").read_text()
        assert "add_override citra_use_libretro_save_path " in patched
        assert "legacy/save" not in patched and "legacy/system" not in patched
        assert (app/"update.py").read_text()==tool["UPDATER"]
print("PASS Peel registration, exact ZIP, two folders, legacy path and shared 3DS lock")
