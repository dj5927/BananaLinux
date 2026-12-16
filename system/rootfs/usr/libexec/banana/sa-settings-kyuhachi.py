#!/usr/bin/env python3
import argparse, fcntl, hashlib, json, os, tempfile, unicodedata
from pathlib import Path

RULES={
 "bios":("system","auto",("BIOS 폴더","BIOS folder"),{"auto":("게임 이름으로 자동","Match game name"),"shared":("공용 PC-98 폴더","Shared PC-98 folder")}),
 "shader":("screen","nearest",("화면 필터","Video filter"),{"nearest":("선명한 픽셀","Nearest"),"sharp":("샤프","Sharp"),"crt":("CRT","CRT")}),
 "fit":("screen","43",("화면 비율","Aspect ratio"),{"43":("4:3","4:3"),"int":("정수 배율","Integer scale"),"1610":("16:10","16:10")}),
 "ems":("system","auto",("EMS 확장 메모리","EMS expanded memory"),{"auto":("자동","Auto"),"on":("켜기","On"),"off":("끄기","Off")}),
}
# Values use the native Kyuhachi schema; profiles still preserve the two scopes.
def labels(*pairs):
 return {str(i):v for i,v in enumerate(pairs)}
def nums(lo,hi,step=1,suffix=""):
 return {str(i):(f"{i}{suffix}",f"{i}{suffix}") for i in range(lo,hi+1,step)}
def add(key,cat,default,ko,en,vals):
 RULES[key]=(cat,str(default),(ko,en),vals)
onoff=labels(("끄기","Off"),("켜기","On"))
for key,ko,en in [
 ("scan","주사선","Scanlines"),("mask","RGB 마스크","RGB mask"),
 ("glow","빛 번짐 (무거움)","Glow (heavy)"),("bleed","RGB 번짐","Color bleed"),("curve","화면 곡률","Curvature")]:
 add(key,"screen","auto",ko,en,{"auto":("필터 기본값","Filter default"),**nums(0,10)})
add("overlay","screen","off","오버레이 이미지","Overlay image",{
 "off":("끄기","Off"),"crt-gray":("회색 CRT","Gray CRT"),"crt-navy":("남색 CRT","Navy CRT")})
add("vpos","screen",0,"화면 상하 위치","Vertical position",labels(("자동 / 가운데","Auto / center"),("위","Top"),("아래","Bottom")))
add("vofs","screen",32,"화면 세로 이동","Vertical offset",{
 str(i+32):(f"{i:+d} px",f"{i:+d} px") for i in range(-32,33,4)})
add("persist","screen",0,"잔상 지속","Phosphor persistence",labels(*[(str(i)+" ms",str(i)+" ms") for i in (0,8,12,18,27,40)]))
for key,ko,en in [("bgm","음악","Music"),("se","효과음","Sound effects"),("vo","음성·PCM","Voice / PCM")]:
 add(key,"audio",8,ko,en,nums(0,8))
for key,ko,en in [("vol_fm","FM 음원","FM"),("vol_ssg","SSG 음원","SSG"),("vol_ssgv","SSG 음성","SSG voice"),("vol_rhy","FM 리듬","FM rhythm"),("vol_adp","ADPCM 음성","ADPCM voice"),("vol_p86","PCM86 음원","PCM86"),("vol_cd","CD 오디오","CD audio"),("vol_midi","MIDI 음원","MIDI")]:
 add(key,"audio",100,ko,en,nums(0,100,5,"%"))
rooms=labels(("끄기","Off"),("약하게","Low"),("보통","Normal"),("강하게","High"))
add("midi_reverb","audio",2,"MIDI 잔향","MIDI reverb",rooms)
add("midi_chorus","audio",2,"MIDI 코러스","MIDI chorus",rooms)
add("dsnd","audio",2,"디스크 구동음","Disk drive sounds",labels(("끄기","Off"),("탐색 소리만","Seek only"),("모두 재생","All")))
add("dvol","audio",1,"디스크 구동음 크기","Disk sound volume",nums(0,8))
add("fmresp","system",0,"FM 보드 응답","FM board response",labels(("자동","Auto"),("항상 FF","Always FF"),("상태값 사용","Use status")))
add("cpuspd","run","auto","PC-98 CPU 속도","Guest CPU speed",{"auto":("게임 기본값","Game default"),**labels(("표준 · 4500","Standard · 4500"),("빠름 · 12000","Fast · 12000"),("매우 빠름 · 24000","Very fast · 24000"),("최대","Maximum"))})
add("bmult","run",1,"배속 배율","Fast-forward speed",labels(*[(f"{v}×",f"{v}×") for v in (2,3,4,6,8)]))
add("bmode","run",2,"배속 동작","Fast-forward mode",labels(("누르는 동안","Hold"),("누를 때 전환","Toggle"),("둘 다","Both")))
add("bsound","run",2,"배속 중 소리","Fast-forward audio",labels(("끄기","Mute"),("음높이 상승","Raise pitch"),("음높이 유지","Keep pitch")))
add("bosd","run",1,"배속 표시","Show fast-forward indicator",onoff)
add("fpsd","run",0,"FPS 표시","Show FPS",onoff)
roles=labels(("끄기","Off"),("방향키","D-pad"),("마우스","Mouse"))
zones=labels(("기본","Default"),("작게","Small"),("보통","Medium"),("크게","Large"))
for side,default,ko,en in [("l",1,"왼쪽","Left"),("r",2,"오른쪽","Right")]:
 add("stk_"+side,"input",default,ko+" 스틱 기능",en+" stick role",roles)
 add("dz_"+side,"input",0,ko+" 스틱 데드존",en+" stick dead zone",zones)
add("stk_sp","input",2,"스틱 마우스 감도","Stick mouse sensitivity",{"1":("낮음","Low"),"2":("보통","Normal"),"3":("높음","High")})
binding={"auto":("에뮬레이터 기본값","Emulator default"),"none":("할당 안 함","Unassigned"),
 "space":("스페이스","Space"),"enter":("엔터","Enter"),"esc":("Esc","Esc"),"tab":("Tab","Tab"),
 "caps":("Caps Lock","Caps Lock"),"shift":("Shift","Shift"),"ctrl":("Ctrl","Ctrl"),
 "up":("위","Up"),"down":("아래","Down"),"left":("왼쪽","Left"),"right":("오른쪽","Right"),
 "mouse_left":("마우스 왼쪽 클릭","Left mouse click"),"mouse_right":("마우스 오른쪽 클릭","Right mouse click")}
for key in "abcdefghijklmnopqrstuvwxyz0123456789": binding[key]=(key.upper(),key.upper())
for n in range(1,11): binding[f"f{n}"]=(f"F{n}",f"F{n}")
for token,name,ko in [
 ("east","Face · East","페이스 버튼 · 오른쪽"),("south","Face · South","페이스 버튼 · 아래"),("north","Face · North","페이스 버튼 · 위"),("west","Face · West","페이스 버튼 · 왼쪽"),
 ("start","START","START"),("l1","L1","L1"),("r1","R1","R1"),("l2","L2","L2"),("r2","R2","R2"),
 ("l3","L3","L3"),("r3","R3","R3"),("up","D-pad ↑","십자키 ↑"),("down","D-pad ↓","십자키 ↓"),
 ("left","D-pad ←","십자키 ←"),("right","D-pad →","십자키 →")]:
 add("pad_"+token,"keys","auto",ko,name,binding)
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
def firmware(data,game,mode):
 def fold(name): return unicodedata.normalize("NFC",name).casefold()
 roots=[data.parent/"bios"/"np2kai",Path("/run/sd2/bios/np2kai")]
 if game and game.is_relative_to("/run/sd2/roms"): roots.reverse()
 roots=[r for r in roots if r.is_dir() and not r.is_symlink() and not r.parent.is_symlink()]
 groups=[]
 if game and mode=="auto":
  name=fold(game.stem)
  for r in roots:
   groups.extend(sorted((x for x in r.iterdir() if fold(x.name)==name and not x.is_symlink() and x.is_dir()),key=lambda x:(x.name!=game.stem,x.name)))
 groups+=roots
 rules={"font.rom":("fontrom",288768),"font.bmp":("fontbmp",524350),"sound.rom":("soundrom",16384)}
 result={}
 # Read only supported images; never change the user's shared BIOS folder.
 for group in groups:
  local={}
  for x in sorted(group.iterdir(),key=lambda p:(p.name.casefold(),p.name)):
   if x.is_symlink() or not x.is_file() or any(ord(c)<32 or 0xd800<=ord(c)<=0xdfff for c in str(x)): continue
   rule=rules.get(x.name.casefold())
   if not rule or x.stat().st_size!=rule[1]:continue
   if rule[0]=="fontbmp":
    with x.open("rb") as stream:
     if stream.read(2)!=b"BM":continue
   local.setdefault(rule[0],str(x))
  if not ("fontbmp" in result or "fontrom" in result):
   kind="fontbmp" if "fontbmp" in local else "fontrom"
   if kind in local:result[kind]=local[kind]
  if "soundrom" in local:result.setdefault("soundrom",local["soundrom"])
  if ("fontbmp" in result or "fontrom" in result) and "soundrom" in result:break
 return result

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
  for k,v in firmware(a.data,a.game,current.get("bios",base.get("bios","auto"))).items():print(k+"="+v)
  return
 i=0 if a.language=="ko" else 1
 help=("다음 게임 실행부터 적용합니다.","Applies on next launch.")[i]
 opts=[]
 bios_help=("게임과 같은 이름의 폴더를 먼저 사용합니다. 지원 파일: FONT.BMP, FONT.ROM, SOUND.ROM. 시스템 BIOS는 내장형입니다. 다음 실행부터 적용합니다.","Looks for the game folder first. Supports FONT.BMP, FONT.ROM and SOUND.ROM. The system BIOS is built in. Applies on next launch.")[i]
 for k,(cat,factory,label,values) in RULES.items():
  inherited=base.get(k,factory)
  detail=(
   ("이 버튼이 게임에 보낼 PC-98 키를 골라요. F 조합은 그대로예요. 재실행 후 적용됩니다.","Choose the PC-98 key this button sends. F shortcuts are unchanged. Applies on next launch.")[i]
   if cat=="keys" else
   ("PC-98 안의 CPU 속도입니다. 프레임이 느려지거나 게임 속도가 바뀌면 게임 기본값으로 돌리세요.","Changes emulated CPU cycles. Revert to the game default if game speed or performance changes.")[i]
   if k=="cpuspd" else
   ("4:3과 16:10에 적용합니다. 정사각 화면에서는 자동이 위쪽입니다. 다음 실행부터 적용합니다.", "Applies to 4:3 and 16:10. Auto moves the picture to the top on square displays. Applies on next launch.")[i] if k in ("vpos","vofs") else bios_help if k=="bios" else help)
  opts.append(dict(key=k,label=label[i],help=detail,category=cat,base=inherited,current=current.get(k,inherited),own=k in current,values=[[v,l[i]] for v,l in values.items()]))
 print(json.dumps(dict(ok=True,name="Kyuhachi X (SA)",options=opts,modified=len(current)),ensure_ascii=False))
if __name__=="__main__":
 try:main()
 except (OSError,ValueError,TypeError) as e:print(json.dumps(dict(ok=False,error=str(e))));raise SystemExit(1)

