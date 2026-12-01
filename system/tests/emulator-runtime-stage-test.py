#!/usr/bin/env python3
"""Offline upgrade test against both real board OTA files, no hardware writes."""
from pathlib import Path
from importlib.machinery import SourceFileLoader
import importlib.util
import json
import shutil
import sys
import tempfile

root=Path(__file__).resolve().parents[1] / "rootfs/usr"
sys.path.insert(0,str(root/"libexec/banana"))
def module(name,filename):
    loader=SourceFileLoader(name,str(root/"libexec/banana"/filename))
    spec=importlib.util.spec_from_loader(name,loader)
    obj=importlib.util.module_from_spec(spec)
    loader.exec_module(obj)
    return obj

stage=module("stage","stage-emulator-runtimes")
azahar=module("azahar","nintendo-3ds-runtime.py")
easy=module("easyemu","easyemu-supervisor.py")
share=root/"share/banana"
azmeta=json.loads((share/"nintendo-3ds/runtime.json").read_text())
easymeta=json.loads((share/"easyemu/bundle.json").read_text())
version=sys.argv[2]
def no_network(*args,**kwargs):
    raise AssertionError("network/download attempted")
with tempfile.TemporaryDirectory() as workspace:
    for board in ["rgds","rgds-plus"]:
        data=Path(workspace)/board
        path=data/"banana/updates"/f"banana-{board}-{version}.update.tar"
        path.parent.mkdir(parents=True)
        shutil.copyfile(Path(sys.argv[1])/path.name,path)
        assert stage.stage(data,share,board,version)
        path.unlink()
        assert stage.stage(data,share,board,version)
        azdir=azahar.install(data,azmeta,curl="/nonexistent/offline-test")
        assert (azdir/"azahar").is_file()
        easy.subprocess.Popen=no_network
        archive=data/"updates"/("banana-easyemu-"+easymeta["version"]+".tar.gz")
        assert stage.digest(archive,easymeta["size"])==easymeta["sha256"]
        dest=easy.install_bundle(data,easymeta,print)
        assert (dest/"psp/PPSSPPSDL").is_file()
        assert (dest/"dreamcast/flycast").is_file()
        assert stage.stage(data,share,board,version)
        print(f"OFFLINE_ARCHIVES_AND_THREE_RUNTIME_INSTALLS_PASS {board}",flush=True)
