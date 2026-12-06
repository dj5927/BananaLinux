#!/usr/bin/env python3
"""BananaOS session adapter for the Pirry Saturn standalone engine."""
import fcntl
import json
import os
from pathlib import Path
import re
import select
import signal
import stat
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from sa_controller_profiles import game_key, resolved
from sa_quick import QuickBridge

EXT = {".chd", ".cue", ".iso", ".m3u"}

def make_inputs(home):
    dest = home / ".emulationstation"
    dest.mkdir()
    root = ET.Element("inputList")
    pad = ET.SubElement(root, "inputConfig", type="joystick", deviceName="retrogame_joypad")
    for name, raw in {"b":0, "a":1, "x":2, "y":3, "leftshoulder":4, "rightshoulder":5,
                      "lefttrigger":6, "righttrigger":7, "select":8, "start":9,
                      "up":13, "down":14, "left":15, "right":16}.items():
        ET.SubElement(pad, "input", name=name, type="button", id=str(raw), value="1")
    ET.ElementTree(root).write(dest / "es_input.cfg", encoding="utf-8")

def prepare(data, run, rom, game):
    opts = resolved(data/"banana","saturn",game)
    home = run / "home"
    native = home / ".yabasanshiro"
    states = data / "states/saturn"
    saves = data / "saves/saturn"
    for d in (native, states, saves):
        d.mkdir(parents=True, exist_ok=True)
    make_inputs(home)
    cfg = native / "banana.config"
    cfg.write_text(json.dumps({"Resolution":int(opts["resolution"]), "Aspect rate":int(opts["aspect"]),
        "frame skip":opts["frameskip"]=="on","Use compute shader":opts["compute"]=="on",
        "interlace half":int(opts["interlace"]=="on"),"cd volume":int(opts["cdda"]),
        "sfx volume":int(opts["effects"]),"state path":str(states)}),encoding="utf-8")
    (native/"default.config").write_text(json.dumps({"sound dsp":int(opts["dsp"]=="on")}),encoding="utf-8")
    bios = next((p for d in (data/"bios/saturn",data/"bios") for n in ("saturn_bios.bin","sega_101.bin","mpr-17933.bin")
                 if (p:=d/n).is_file() and p.stat().st_size==524288),None)
    if opts["bios"]=="real" and not bios:
        raise ValueError("Saturn BIOS file missing (bios/saturn)")
    env = os.environ.copy()
    for k in ("LD_PRELOAD","LD_LIBRARY_PATH","VK_DRIVER_FILES","VK_ICD_FILENAMES","SDL_KMSDRM_DEVICE_INDEX"):
        env.pop(k,None)
    env.update(HOME=str(home), SDL_VIDEODRIVER="kmsdrm",SDL_AUDIODRIVER="alsa",
               SDL_KMSDRM_FIRST=env.get("BANANA_TOP","DSI-2"), XDG_RUNTIME_DIR="/run",
               BANANA_SATURN_CONFIG=str(cfg),BANANA_SATURN_BACKUP=str(saves/"backup.bin"),
               BANANA_SATURN_READY=str(run/"ready"),BANANA_SATURN_RESET=str(run/"reset"),
               BANANA_SATURN_FPS=str(run/"fps"),
               BANANA_SA_QUIT_FILE=str(run/"quit"),BANANA_SA_MENU_FILE=str(run/"menu"))
    # Use Banana's installed Hangul font, independent of the Saturn BIOS language.
    try:
        settings = (data/"banana/settings.conf").read_text(encoding="utf-8",errors="replace")
    except OSError:
        settings = ""
    langs = re.findall(r"^\s*language[ \t]*=[ \t]*([^\s#]+)",settings,re.MULTILINE)
    env.pop("BANANA_SATURN_OSD_KOREAN_FONT",None)
    if not langs or langs[-1] == "ko":
        env["BANANA_SATURN_OSD_KOREAN_FONT"] = "/usr/share/banana/rnds/fonts/fusion-pixel-12px-proportional-zh_hans.ttf"
    args = ["-b",str(bios)] if bios and opts["bios"]!="hle" else []
    return env, args + ["-i",str(rom)]

def run(rom, data=Path("/data"), runtime=Path("/run/banana"), engine="/usr/lib/banana/saturn/yabasanshiro"):
    logs = data/"banana/logs"
    logs.mkdir(parents=True,exist_ok=True)
    status = os.environ.get("BANANA_EASY_STATUS_FILE","")
    def report(phase, detail=""):
        if re.fullmatch(r"/run/banana/mkxp-status-[0-9]+",status):
            tmp=Path(status+".saturn")
            tmp.write_text(phase+"\n"+detail+"\n")
            tmp.replace(status)
    stop=False
    def halt(*_):
        nonlocal stop
        stop=True
    for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,halt)
    with (logs/"saturn.log").open("wb",buffering=0) as log, tempfile.TemporaryDirectory(prefix="sat-",dir=runtime) as tmp:
        work=Path(tmp)
        def msg(s): log.write((str(s)+"\n").encode("utf-8","replace"))
        child=quick=fd=None
        try:
            report("starting")
            if not rom.is_absolute() or not rom.is_file() or rom.suffix.lower() not in EXT:
                raise ValueError("Invalid disc path")
            if len(os.fsencode(rom))>=256:
                raise ValueError("Disc path is too long")
            key=game_key("saturn",str(rom),os.environ.get("BANANA_GAME_KEY",""))
            env, args=prepare(data,work,rom,key)
            lease=env.get("BANANA_DRM_LEASE_FD")
            passed=()
            if lease:
                n=int(lease)
                if n<3: raise ValueError("Invalid DRM lease")
                os.fstat(n)
                passed=(n,)
                env["LD_LIBRARY_PATH"]="/usr/lib/banana/ports/lib"
            elif Path("/usr/libexec/banana/one-panel").is_file():
                # This fallback only runs when Banana has released both panels.
                subprocess.run(["sh","-c",". /usr/libexec/banana/one-panel; one_panel_dark top"],check=False)
            fifo=os.environ.get("BANANA_RA_CMD")
            if fifo:
                fd=os.open(fifo,os.O_RDWR|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
                if not stat.S_ISFIFO(os.fstat(fd).st_mode):
                    raise ValueError("Invalid game command channel")
            quick=QuickBridge(runtime,lambda detail: report("running",detail),msg)
            env.update(quick.env())
            msg(f"Saturn SA: OpenGL ES + KMSDRM; game={rom}, lease={bool(lease)}")
            child=subprocess.Popen([engine,*args],env=env,cwd=work,pass_fds=passed,stdout=log,stderr=subprocess.STDOUT)
            ready=False
            deadline=time.monotonic()+45
            buf=b""
            while child.poll() is None and not stop:
                quick.poll()
                if not ready and (work/"ready").is_file():
                    ready=True
                    report("running")
                    msg("Game boot completed")
                if not ready and time.monotonic()>deadline:
                    raise RuntimeError("Saturn startup timeout")
                if fd is None:
                    time.sleep(.05)
                    continue
                if select.select([fd],[],[],.05)[0]:
                    try: buf+=os.read(fd,4096)
                    except BlockingIOError: continue
                    chunks=buf.split(b"\n")
                    buf=chunks.pop()[-4096:]
                    for cmd in chunks:
                        cmd=cmd.strip()
                        if cmd==b"QUIT": stop=True
                        elif cmd==b"MENU_TOGGLE" and ready: (work/"menu").touch()
                        elif cmd==b"RESET" and ready: (work/"reset").touch()
                        elif cmd==b"TOGGLE_FPS" and ready: (work/"fps").touch()
                        elif ready: quick.command(cmd)
            if stop: return 0
            if not ready or child.returncode: raise RuntimeError("Saturn exited with status "+str(child.returncode))
            return 0
        except (ValueError,OSError,RuntimeError) as e:
            msg(e);report("failed","See game log");return 1
        finally:
            if child and child.poll() is None:
                (work/"quit").touch()
                try: child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    try: child.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        child.kill();child.wait()
            if quick: quick.close()
            if fd is not None: os.close(fd)
            if not os.environ.get("BANANA_DRM_LEASE_FD"):
                marker=runtime/"panel-off"
                try:
                    bl=marker.read_text().strip()
                    if re.fullmatch(r"/sys/class/backlight/[^/]+",bl):
                        marker.unlink()
                        (Path(bl)/"bl_power").write_text("0")
                except OSError: pass

if __name__=="__main__":
    raise SystemExit(run(Path(sys.argv[1])) if len(sys.argv)==2 else 2)
