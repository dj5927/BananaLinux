"""Offline seed and Store identity checks with the original pinned package."""
import json
import runpy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

zipfile, store = map(Path, sys.argv[1:])
seed=runpy.run_path(str(Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana/seed-gbads.py"))["seed"]
with TemporaryDirectory() as d:
    root=Path(d)
    (root/"data/store/tiles").mkdir(parents=True)
    assert seed(d, zipfile, store)=="installed GBA DS 1.9.1"
    app=root/"data/store/apps/gbads"
    assert (app/"states/prefs.cfg").read_text()=="language = ko\nlanguage_asked = 1\n"
    assert (root/"data/store/tiles/GBADS.sh").exists()
    assert not (root/"data/banana/systems.conf").exists()
    assert (app/"gba-ds").stat().st_mode & 0o111
    pm=runpy.run_path(str(store/"rocknixds-store"))
    catalog=json.loads((store/"catalog.json").read_text())
    row=next(a for a in catalog["apps"] if a["id"]=="gbads")
    assert pm["installed_version"](row)=="1.9.1"
    (app/"licenses/README.txt").write_text("GBA DS 1.9.2 is free software\n")
    assert pm["installed_version"](row)=="1.9.2"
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
