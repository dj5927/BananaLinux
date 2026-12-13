#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Banana settings adapter for the two standalone 3DS emulators."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile

HERE = Path(__file__).resolve().parent
ON = (("on","켜기"),("off","끄기"))
FLAG = (("1","켜기"),("0","끄기"))
def choices(*xs):
    return tuple((x,x) for x in xs)
def scale(*xs):
    return tuple((x,x+"×") for x in xs)

# Values and scope match Peel v0.1.4 standalone/settings.h and play-card/lab.h.
PEEL = (
 ("peel_resolution","내부 해상도","quick","1",scale("0.75","1","1.25","1.5","1.75","2")),
 ("peel_screen_fit","상단 화면 맞춤","quick","aspect",(("aspect","비율 유지"),("stretch","늘리기"),("crop","좌우 자르기"),("half","중간"))),
 ("peel_upscaling","업스케일링","quick","off",(("off","끄기"),("sgsr1","SGSR 1"),("sgsr1_edge","SGSR 1 Edge"))),
 ("peel_frameskip","자동 프레임 건너뛰기","quick","on",ON),
 ("peel_fps","FPS 표시","quick","off",ON),
 ("peel_dynamic_scale","자동 배율 (1×에서만)","quick","fixed",(("fixed","고정 배율"),("bottom","하단만 자동"),("dual","두 화면 자동"))),
 ("peel_sharpness","SGSR 선명도","screen","100",choices("50","100","150","200")),
 ("peel_texture_sampling","텍스처 필터링","screen","GameControlled",(("GameControlled","게임 기본값"),("NearestNeighbor","최근접"),("Linear","선형"))),
 ("peel_render_pace","30 FPS 렌더링","advanced","auto",(("off","끄기"),("auto","자동"),("2","절반 고정"))),
 ("peel_shader_freeze","셰이더 컴파일","advanced","wait",(("wait","완료까지 대기"),("skip","일부 그리기 생략"))),
 ("peel_accurate_mul","정밀 곱셈","advanced","off",ON),
 ("peel_shader_cache","셰이더 캐시 한도","advanced","2G",choices("512M","1G","2G")),
 ("language","Peel 인터페이스 언어","system","system",(("system","시스템 기본값"),("en","English"),("ko","한국어"),("zh-cn","简体中文"),("zh-hant","繁體中文"))),
 ("peel_language","3DS 언어","system","English",choices("English","Korean","Japanese","French","German","Italian","Spanish","Dutch","Portuguese","Russian","Simplified Chinese","Traditional Chinese")),
 ("peel_region","3DS 지역","system","Auto",choices("Auto","Japan","USA","Europe","Australia","China","Korea","Taiwan")),
 ("peel_model","본체 모델","system","new",(("new","New 3DS"),("old","Original 3DS"))),
 ("peel_cpu_clock","에뮬레이션 CPU 클럭","system","100",choices("50","75","100","125","150")),
 ("peel_right_stick","오른쪽 스틱","input","c_stick_and_touchscreen",(("c_stick_and_touchscreen","둘 다"),("touchscreen_pointer","터치 포인터"),("c_stick","C-Stick"))),
 ("peel_deadzone","스틱 데드존","input","15",choices("0","5","10","15","20","25","30","35")),
 ("peel_mic","마이크","input","none",(("none","끄기"),("static_noise","잡음"))),
)
# Native Lizahar Config::Store keys plus global-only controls written by its F menu.
LIZ = (
 ("video.resolution","내부 해상도","quick","1",scale("1","1.25","1.5","1.75","2","2.25","2.5","2.75","3","3.25","3.5","3.75","4")),
 ("display.layout","화면 배치","quick","auto",(("auto","자동"),("dual","듀얼 화면"),("stacked","위아래 배치"),("side","좌우 배치"),("large","큰 화면"),("hybrid","혼합"),("single_top","상단만"),("single_bottom","하단만"))),
 ("display.swap","화면 맞바꾸기","quick","0",FLAG),
 ("video.show_fps","FPS 표시","quick","1",FLAG),
 ("video.driver","그래픽 드라이버","advanced","mali",(("mali","Mali"),("panvk","PanVK"),("system","시스템 기본값"))),
 ("graphics.use_native_execution","네이티브 실행","advanced","1",FLAG),
 ("graphics.use_shader_jit","셰이더 JIT","advanced","1",FLAG),
 ("graphics.shaders_accurate_mul","정밀 곱셈","advanced","1",FLAG),
 ("system.new_3ds","New 3DS 모드","system","0",FLAG),
 ("system.cpu_clock","에뮬레이션 CPU 클럭","system","100",choices("50","75","100","125","150","175","200")),
)
LIZ_GLOBAL={"video.show_fps","video.driver"}

def peel_profile(data, rom, sd2_file=Path("/run/banana/sd2/roms")):
    """Match Peel's FNV-1a on 'SD n  /  relative/path.ext' (not ROM basename)."""
    data, rom = Path(data), Path(rom)
    first = data.parent/"roms"
    roots=[("SD 1",first)]
    try:
        second=Path(sd2_file.read_text(encoding="utf-8").splitlines()[0])
        if second.is_absolute() and second.resolve()!=first.resolve():
            roots.append(("SD 2",second))
    except (OSError, IndexError, UnicodeError):
        pass
    target=rom.resolve()
    source="BananaOS  /  "+str(target)
    for card, root in roots:
        try:
            source=card+"  /  "+str(target.relative_to((root/"3ds").resolve()))
            break
        except ValueError:
            continue
    result=14695981039346656037
    for c in os.fsencode(source):
        result=((result ^ c)*1099511628211)&0xffffffffffffffff
    return data.parent/"peel/games"/(str(result)+".conf")

def checked(path):
    for p in (path,*path.parents):
        if p.is_symlink():
            raise OSError("설정 경로가 심볼릭 링크입니다.")
    if path.exists() and not stat.S_ISREG(path.stat().st_mode):
        raise OSError("설정 파일을 읽을 수 없습니다.")
    return path

def records(lines, ini):
    section=""
    for i,line in enumerate(lines):
        t=re.split(r"[;#]",line,1)[0].strip() if ini else line.strip()
        if not t or t.startswith(("#",";")): continue
        if ini and t.startswith("[") and t.endswith("]"):
            section=t[1:-1].strip()
        elif "=" in t:
            k,v=(x.strip() for x in t.split("=",1))
            if not ini or section:
                yield i,(section+"." if ini else "")+k,v.strip("\"'")

def get_text(path, fallback=None):
    try:
        return checked(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return checked(fallback).read_text(encoding="utf-8") if fallback else ""

def atomic(path,text):
    checked(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
            tmp=Path(f.name)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)

def patch(original, edits, ini):
    lines=original.splitlines()
    positions={}
    for i,k,_ in records(lines,ini):
        positions.setdefault(k,[]).append(i)
    for k,value in edits.items():
        key=k.rsplit(".",1)[-1] if ini else k
        existing=positions.get(k,())
        for i in existing:
            lines[i]=None
        if value is None: continue
        if existing:
            lines[existing[-1]]=f"{key} = {value}"
        else:
            if ini:
                group=k.split(".",1)[0]
                heads=[(n,m.group(1).strip()) for n,line in enumerate(lines) if line is not None
                       and (m:=re.match(r"^\s*\[([^\]]+)\]\s*(?:[;#].*)?$",line))]
                start=next((n for n,name in reversed(heads) if name==group),None)
                if start is None:
                    lines+=["","["+group+"]"]
                else:
                    end=next((n for n,_ in heads if n>start),len(lines))
                    lines.insert(end,f"{key} = {value}")
                    # Inserting a row changes existing line offsets.
                    positions={}
                    for i,t,_ in records([line or "" for line in lines],ini):
                        positions.setdefault(t,[]).append(i)
                    continue
            lines.append(f"{key} = {value}")
    return "\n".join(x for x in lines if x is not None)+"\n"

def run(a, cover_liz=True):
    data=Path(a.data)
    root=data/"emulators/lizahar3dsen" if cover_liz else data.parent/"peel"
    glob=root/("a3ds.ini" if cover_liz else "settings.conf")
    rom=Path(a.game) if a.game else None
    if rom and not rom.is_absolute():
        raise ValueError("절대 게임 경로가 필요합니다.")
    target=((root/"games"/(rom.stem+".ini")) if cover_liz else peel_profile(data,rom)) if rom else glob
    template=Path("/usr/lib/banana/lizahar3dsen/a3ds.ini")
    if not template.is_file():
        template=HERE.parents[1]/"lib/banana/lizahar3dsen/a3ds.ini"
    fallback=template if cover_liz else None
    schema=LIZ if cover_liz else PEEL
    entries={row[0]:row for row in schema if (not rom or row[0] not in (LIZ_GLOBAL if cover_liz else {"language"}))
             and (rom or row[0]!="peel_dynamic_scale")}
    defaults=dict((k,v) for _,k,v in records(get_text(glob,fallback).splitlines(),cover_liz))
    own_text=get_text(target,fallback if not rom else None)
    own=dict((k,v) for _,k,v in records(own_text.splitlines(),cover_liz))
    had_file=target.is_file()
    if a.action=="batch":
        req=json.loads(a.edits or "{}")
        if not isinstance(req,dict): raise ValueError("설정 목록을 읽을 수 없습니다.")
        sets, reset=req.get("values",{}),req.get("reset",False)
        if not isinstance(sets,dict) or not isinstance(reset,bool):
            raise ValueError("설정 변경값이 올바르지 않습니다.")
        edits={k:None for k in entries} if reset else {}
        edits.update(sets)
        for k,value in edits.items():
            if k not in entries or (value is not None and value not in dict(entries[k][4])):
                raise ValueError("지원하지 않는 설정값입니다.")
        if not cover_liz:
            if edits.get("peel_dynamic_scale") in ("bottom","dual"):
                val=edits.get("peel_resolution",own.get("peel_resolution"))
                if (val or defaults.get("peel_resolution","1"))!="1":
                    raise ValueError("자동 배율은 내부 해상도 1×에서만 켤 수 있습니다.")
            if edits.get("peel_dynamic_scale")=="fixed":
                edits["peel_dynamic_scale"]=None
            if edits.get("language")=="system":
                edits["language"]=None  # Match native Peel: inherit BananaOS locale.
        if edits:
            atomic(target,patch(own_text,edits,cover_liz))
        a.action="view"
        return run(a,cover_liz)
    opts=[]
    for key,label,cat,factory,values in entries.values():
        mapping=dict(values)
        base=defaults.get(key,factory) if rom and key!="peel_dynamic_scale" else factory
        cur=own.get(key,base)
        # Keep custom driver names/numeric values visible without rewriting them.
        for v in (base,cur):
            if v not in mapping: mapping[v]=v
        opts.append(dict(key=key,label=label,category=cat,base=base,current=cur,own=had_file and key in own,
                         help="에뮬레이터 자체 설정에 저장합니다. 다음 실행부터 적용됩니다.",values=list(mapping.items())))
    return dict(ok=True,name="Lizahar3DSEN" if cover_liz else "Peel 3DS",
                modified=sum(x["own"] for x in opts),options=opts)

def main(cover_liz=True):
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("view","batch"))
    p.add_argument("--system",required=True,choices=("n3ds",))
    p.add_argument("--data",required=True)
    for name in ("game","key","value","edits"): p.add_argument("--"+name)
    a=p.parse_args()
    try:
        if a.action=="batch":
            root=Path(a.data)
            lock=checked(root/".n3ds-settings.lock")
            with lock.open("ab") as f:
                fcntl.flock(f,fcntl.LOCK_EX)
                result=run(a,cover_liz)
        else:
            result=run(a,cover_liz)
    except (OSError,ValueError,TypeError,KeyError) as e:
        result=dict(ok=False,error=str(e))
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["ok"] else 1

if __name__=="__main__":
    raise SystemExit(main())

