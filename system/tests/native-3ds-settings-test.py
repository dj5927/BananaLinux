import argparse, contextlib, hashlib, json, os, runpy, subprocess, sys, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana"
API=runpy.run_path(str(ROOT/"sa-settings-lizahar.py"))
peel=API["peel_profile"]

def cfg(data, liz, game=None, values=None, reset=False):
    argv=["view" if values is None else "batch","--system","n3ds","--data",str(data)]
    if game: argv+=["--game",str(game)]
    if values is not None: argv+=["--edits",json.dumps(dict(values=values,reset=reset))]
    r=subprocess.run([sys.executable,str(ROOT/("sa-settings-lizahar.py" if liz else "sa-settings-peel.py")),*argv],capture_output=True,text=True)
    doc=json.loads(r.stdout)
    return doc,{row["key"]:row for row in doc.get("options",[])}

def fnv(key):
    n=0xcbf29ce484222325
    for b in key.encode(): n=((n^b)*0x100000001b3)%(2**64)
    return str(n)+".conf"

with tempfile.TemporaryDirectory() as temp:
    base=Path(temp)
    data=base/"banana";data.mkdir()
    sd=base/"roms/3ds/한글 A"
    sd.mkdir(parents=True)
    rom=sd/"Game.cci";rom.touch()
    sd2=base/"other/media/roms"
    (sd2/"3ds").mkdir(parents=True)
    rom2=sd2/"3ds/Game.cci";rom2.touch()
    m=base/"sd2map";m.write_text(str(sd2)+"\n")
    profiles=base/"peel/games";profiles.mkdir(parents=True)
    p=peel(data,rom,m)
    assert p.name==fnv("SD 1  /  한글 A/Game.cci")
    assert peel(data,rom2,m).name==fnv("SD 2  /  Game.cci")
    assert len({p,peel(data,rom2,m),peel(data,base/"roms/3ds/Game.cci",m)})==3
    p.write_text("# stock Peel profile\npeel_frameskip = off\nunknown = preserve\n")
    assert cfg(data,False,rom)[1]["peel_frameskip"]["current"]=="off"
    assert cfg(data,False,None,{"peel_resolution":"1.5"})[0]["ok"]
    assert cfg(data,False,None,{"language":"ko"})[0]["ok"]
    assert cfg(data,False,None,{"language":"system"})[0]["ok"]
    assert "language =" not in (base/"peel/settings.conf").read_text()
    assert cfg(data,False,rom)[1]["peel_resolution"]["current"]=="1.5"
    assert not cfg(data,False,rom,{"peel_dynamic_scale":"dual"})[0]["ok"]
    assert cfg(data,False,rom,{"peel_resolution":"1","peel_dynamic_scale":"dual"})[0]["ok"]
    assert "peel_dynamic_scale = dual" in p.read_text()
    assert cfg(data,False,rom,{"peel_frameskip":None})[1]["peel_frameskip"]["current"]=="on"
    assert "unknown = preserve" in p.read_text()
    assert cfg(data,False,rom,{},True)[0]["ok"] and "unknown = preserve" in p.read_text()
    from unittest.mock import patch
    launcher=runpy.run_path(str(ROOT/"peel-3ds"))
    run=base/"run";run.mkdir()
    globals_=launcher["mounted_launch"].__globals__
    globals_["RUN"]=run
    globals_["plan"]=lambda _data: []
    with launcher["STORAGE"]["session"](run) as lockfd:
        for incoming in ({},{"PEEL_GAME_SETTINGS":str(p)}):
            with patch.object(os,"execve") as child, patch.dict(os.environ,incoming,clear=True):
                launcher["mounted_launch"](str(rom),-1,lockfd,base)
            assert child.call_args.args[2]["PEEL_GAME_SETTINGS"]==str(p)
    old=base/"banana/emulators/lizahar3dsen"
    assert cfg(data,True,None,{"video.resolution":"2","video.driver":"panvk"})[0]["ok"]
    text=(old/"a3ds.ini").read_text()
    assert text.count("[video]")==1 and "[hotkeys]" in text and "driver = panvk" in text
    assert cfg(data,True,rom)[1]["video.resolution"]["current"]=="2"
    assert "video.driver" not in cfg(data,True,rom)[1]
    assert cfg(data,True,rom,{"video.resolution":"1.5","display.swap":"1","system.cpu_clock":"125"})[0]["ok"]
    liz=old/"games/Game.ini"
    assert "[video]\nresolution = 1.5" in liz.read_text()
    assert "[display]\nswap = 1" in liz.read_text() and "[system]\ncpu_clock = 125" in liz.read_text()
    assert cfg(data,True,rom,{"video.resolution":None})[1]["video.resolution"]["current"]=="2"
    assert "unknown = preserve" in p.read_text()
    assert not cfg(data,True,rom,{"video.driver":"mali"})[0]["ok"]
print("PASS 3DS native stores, inheritance, scope, and SD1/SD2 Peel identity")

