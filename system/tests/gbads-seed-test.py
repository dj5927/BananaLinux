"""Offline seed and Store identity checks with both exact upstream packages."""
import json
import runpy
import sys
import zipfile as zipmod
import os
from pathlib import Path
from tempfile import TemporaryDirectory

zipfile, store, oldzip = map(Path, sys.argv[1:])
seed=runpy.run_path(str(Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana/seed-gbads.py"))["seed"]
with TemporaryDirectory() as d:
    root=Path(d)
    (root/"data/store/tiles").mkdir(parents=True)
    assert seed(d, zipfile, store)=="installed GBA DS 1.9.6"
    app=root/"data/store/apps/gbads"
    assert (app/"states/prefs.cfg").read_text()=="language = ko\nlanguage_asked = 1\n"
    assert (root/"data/store/tiles/GBADS.sh").exists()
    assert not (root/"data/banana/systems.conf").exists()
    assert (app/"gba-ds").stat().st_mode & 0o111
    pm=runpy.run_path(str(store/"rocknixds-store"))
    catalog=json.loads((store/"catalog.json").read_text())
    row=next(a for a in catalog["apps"] if a["id"]=="gbads")
    assert pm["installed_version"](row)=="1.9.6"
    (app/"licenses/README.txt").write_text("GBA DS 1.9.7 is free software\n")
    assert pm["installed_version"](row)=="1.9.7"
    prefs=app/"states/prefs.cfg"
    prefs.write_text("language = ja\n")
    assert seed(d,zipfile,store)=="already seeded"
    assert prefs.read_text()=="language = ja\n"
    (app/"gba-ds").unlink() # Store removal leaves user state.
    assert seed(d,zipfile,store)=="already seeded"
    assert not (app/"gba-ds").exists()
with TemporaryDirectory() as d:
    root=Path(d)
    app=root/"data/store/apps/gbads"
    app.mkdir(parents=True)
    (app/"gba-ds.cfg").write_text("language = en\n")
    assert seed(d,zipfile,store)=="existing GBA DS preserved"
    assert (app/"gba-ds.cfg").read_text()=="language = en\n"
print("PASS stock Store layout, Korean default, observed future version, previous preferences, and uninstall")


def old_fixture(root):
    base=root/"data/store"
    (base/"tiles").mkdir(parents=True)
    data=base/"data"; data.mkdir()
    (data/".banana-gbads-seeded").touch()
    app=base/"apps/gbads"; app.mkdir(parents=True)
    with zipmod.ZipFile(oldzip) as z:
        for item in z.infolist():
            if item.filename.startswith("gba-ds/") and not item.is_dir():
                target=app/item.filename.removeprefix("gba-ds/")
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(z.read(item))
    (app/"gba-ds").chmod(0o755)
    (app/"states").mkdir(); (app/"states/prefs.cfg").write_bytes(b"language = ja\n")
    (app/"states/keep.state").write_bytes(b"saved state")
    (app/"patches/user").mkdir(parents=True);(app/"patches/user/test.ips").write_bytes(b"user patch")
    (app/"gba-ds.cfg").write_bytes(b"user config\n")
    (app/"user-note.txt").write_bytes(b"unknown user data")
    return app,data

with TemporaryDirectory() as d:
    app,data=old_fixture(Path(d))
    old=app/"gba-ds"; oldbin=old.read_bytes()
    assert seed(d,zipfile,store)=="updated GBA DS 1.9.6"
    assert app.is_dir() and (app/"gba-ds").read_bytes()!=oldbin
    for rel,value in (("states/prefs.cfg",b"language = ja\n"),("states/keep.state",b"saved state"),
                      ("patches/user/test.ips",b"user patch"),("gba-ds.cfg",b"user config\n"),("user-note.txt",b"unknown user data")):
        assert (app/rel).read_bytes()==value,rel
        assert (data/".gbads-before-1.9.6"/rel).read_bytes()==value,rel
    assert not (data/".gbads-upgrade-pending").exists()
    assert seed(d,zipfile,store)=="already seeded"
    assert (data/".gbads-before-1.9.6/gba-ds").read_bytes()==oldbin
    (app/"gba-ds").unlink()
    assert seed(d,zipfile,store)=="already seeded" and not (app/"gba-ds").exists()
with TemporaryDirectory() as d:
    app,data=old_fixture(Path(d))
    (app/"launch.sh").write_text("modified\n")
    assert seed(d,zipfile,store)=="already seeded" and (app/"launch.sh").read_text()=="modified\n"
with TemporaryDirectory() as d:
    app,data=old_fixture(Path(d))
    (app/"gamecontrollerdb.txt").write_text("custom controller database\n")
    assert seed(d,zipfile,store)=="custom GBA DS preserved" and (app/"gamecontrollerdb.txt").read_text()=="custom controller database\n"
    assert not (data/".gbads-before-1.9.6").exists()
with TemporaryDirectory() as d:
    app,data=old_fixture(Path(d))
    (data/".gbads-upgrade-pending").touch()
    os.replace(app,data/".gbads-before-1.9.6")
    assert seed(d,zipfile,store)=="updated GBA DS 1.9.6" and (app/"states/keep.state").read_bytes()==b"saved state"
print("PASS exact old offline upgrade, backup, user files, customized app refusal, interrupted swap recovery")
