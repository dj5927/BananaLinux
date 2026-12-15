#!/usr/bin/env python3
import argparse, fcntl, hashlib, json, os, tempfile
from pathlib import Path

RULES={
 "shader":("screen","nearest",("화면 필터","Video filter"),{"nearest":("선명한 픽셀","Nearest"),"sharp":("샤프","Sharp"),"crt":("CRT","CRT")}),
 "fit":("screen","43",("화면 비율","Aspect ratio"),{"43":("4:3","4:3"),"int":("정수 배율","Integer scale"),"1610":("16:10","16:10")}),
 "ems":("system","auto",("EMS 확장 메모리","EMS expanded memory"),{"auto":("자동","Auto"),"on":("켜기","On"),"off":("끄기","Off")}),
}
def read(p):
 if not p.exists(): return {}
 if not p.is_file() or p.stat().st_size>16384: raise ValueError("Invalid profile")
 d=json.loads(p.read_text())
 if not isinstance(d,dict): raise ValueError("Invalid profile")
 return {k:v for k,v in d.items() if k in RULES and isinstance(v,str) and v in RULES[k][3]}
def write(p,d):
 if not d:
  p.unlink(missing_ok=True); return
 with tempfile.NamedTemporaryFile(mode="w",dir=p.parent,delete=False) as fp:
  temp=fp.name
  try:
   json.dump(d,fp); fp.flush();os.fsync(fp.fileno());os.replace(temp,p)
  finally:
   if os.path.exists(temp): os.unlink(temp)
def main():
 p=argparse.ArgumentParser()
 p.add_argument("action",choices=("view","batch","launch"));p.add_argument("--system",choices=("pc98",),required=True)
 p.add_argument("--data",type=Path,required=True);p.add_argument("--game",type=Path);p.add_argument("--language",default="ko");p.add_argument("--edits")
 a=p.parse_args(); folder=a.data/"kyuhachix"/"profiles"
 default=folder/"default.json"
 game=folder/(hashlib.sha256(os.fsencode(a.game.resolve())).hexdigest()+".json") if a.game else None
 own=game or default
 if a.action=="batch":
  spec=json.loads(a.edits)
  if not isinstance(spec,dict) or not isinstance(spec.get("values",{}),dict):raise ValueError("Invalid edits")
  changes=spec.get("values",{})
  for k,v in changes.items():
   if k not in RULES or (v is not None and (not isinstance(v,str) or v not in RULES[k][3])):raise ValueError("Unknown setting")
  folder.mkdir(parents=True,exist_ok=True)
  with (folder/".lock").open("a") as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   d={} if spec.get("reset") is True else read(own)
   for k,v in changes.items():
    if v is None:d.pop(k,None)
    else:d[k]=v
   write(own,d)
 base=read(default) if game else {}
 current=read(own)
 if a.action=="launch":
  for k,rule in RULES.items():print(k+"="+current.get(k,base.get(k,rule[1])))
  return
 i=0 if a.language=="ko" else 1
 help=("다음 게임 실행부터 적용합니다.","Applies on next launch.")[i]
 opts=[]
 for k,(cat,factory,label,values) in RULES.items():
  inherited=base.get(k,factory)
  opts.append(dict(key=k,label=label[i],help=help,category=cat,base=inherited,current=current.get(k,inherited),own=k in current,values=[[v,l[i]] for v,l in values.items()]))
 print(json.dumps(dict(ok=True,name="Kyuhachi X (SA)",options=opts,modified=len(current)),ensure_ascii=False))
if __name__=="__main__":
 try:main()
 except (OSError,ValueError,TypeError) as e:print(json.dumps(dict(ok=False,error=str(e))));raise SystemExit(1)

