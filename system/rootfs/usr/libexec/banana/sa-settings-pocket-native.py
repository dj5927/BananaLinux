#!/usr/bin/python3
"""Banana UI adapter for the Pocket Native v0.7.0 native TOML store."""
import argparse
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import tomllib
from native3ds_launcher import inspect070, pocket_runtime, LaunchError

GLOBAL, GAME = {}, {}
SCREEN = {'layout':'BigTop', 'swapped':False, 'filter':'',
          'small_corner':'BottomRight','small_size':35,'small_solid':75}
def row(scope,key,tab,ko,en,base,values):
    if isinstance(values, str):
        values=values.split()
    scope[key]=(tab,ko,en,base,values)
def on(scope,key,tab,ko,en,base=False):
    row(scope,key,tab,ko,en,base,[False,True])
def both(key,tab,ko,en,base,values):
    for scope in (GLOBAL,GAME): row(scope,key,tab,ko,en,base,values)
both('screens.layout','screen','화면 배치','Layout','BigTop','BigTop TopOnly SideBySide Original BigBeside Overlay Hybrid Custom')
both('screens.swapped','screen','상하 화면 바꾸기','Swap screens',False,[False,True])
both('screens.filter','screen','화면 필터','Screen filter','',['','LCD grid','Scanlines'])
both('screens.small_corner','screen','작은 화면 위치','Overlay corner','BottomRight','TopRight TopLeft BottomRight BottomLeft')
both('screens.small_size','screen','작은 화면 크기','Overlay size',35,list(range(15,76,5)))
both('screens.small_solid','screen','작은 화면 불투명도','Overlay opacity',75,list(range(0,101,5)))
both('frame_cap','run','프레임 제한','Frame cap',30,[20,30,60])
both('power','run','전원 모드','Power','Performance','Saver Balanced Performance')
for key,tab,ko,en,base,vals in [
    ('aspect','screen','화면 비율','Aspect','Original','Original Integer FourThree SixteenTen SixteenNine Stretch Crop'),
    ('widescreen','screen','와이드스크린','Widescreen','Auto','Auto On Off'),
    ('resolution','screen','내부 해상도','Internal resolution',1.0,[float(n) for n in range(1,11)]),
    ('stretched','screen','패널 채우기','Fill panels','Off','Off Top Bottom Both'),
    ('rotation','screen','화면 회전','Rotation','Auto','Auto Off Clockwise UpsideDown CounterClockwise'),
    ('smooth','screen','화면 보간 필터','Smooth scaling',True,[False,True]),
    ('interpolation','run','프레임 보간','Frame interpolation',False,[False,True]),
    ('fast_forward','run','빨리 감기 배율','Fast-forward speed',2,[2,3,4,1000]),
    ('show_fps','system','FPS 표시','Show FPS',False,[False,True]),
    ('show_clock','system','시계·배터리 표시','Show clock and battery',True,[False,True]),
    ('show_building','system','셰이더 작업 표시','Show shader progress',True,[False,True]),
    ('show_saving','system','저장 알림','Show saving',True,[False,True]),
    ('touch_controls','input','터치 버튼 표시','Touch controls',False,[False,True]),
    ('touch_speed','input','터치 커서 속도','Touch cursor speed','Normal','Slow Normal Fast'),
    ('cursor','input','터치 커서 표시','Touch cursor','Auto','Auto Shown Hidden'),
    ('buttons','input','버튼 표기','Button style','Nintendo','Nintendo Xbox'),
    ('left_stick','input','왼쪽 스틱','Left stick','CirclePad','CirclePad Dpad Touch CStick Off'),
    ('right_stick','input','오른쪽 스틱','Right stick','Cursor','Cursor CStick CirclePad Dpad Off'),
    ('dpad','input','십자키 기능','D-pad role','Dpad','Dpad CirclePad Touch'),
    ('left_invert','input','왼쪽 스틱 반전','Invert left stick','Off','Off X Y Both'),
    ('right_invert','input','오른쪽 스틱 반전','Invert right stick','Off','Off X Y Both'),
    ('left_dead_zone','input','왼쪽 스틱 데드존','Left stick dead zone',11,list(range(0,51))),
    ('right_dead_zone','input','오른쪽 스틱 데드존','Right stick dead zone',11,list(range(0,51))),
    ('reverse_tilt_x','input','기울기 좌우 반전','Invert tilt X',False,[False,True]),
    ('reverse_tilt_y','input','기울기 상하 반전','Invert tilt Y',False,[False,True]),
    ('local_wireless','system','로컬 무선 통신','Local wireless',False,[False,True]),
    ('room','system','온라인 방 모드','Online room mode','off','off join host'),
    ('play_coins','system','게임 코인','Play Coins',None,[0,10,25,50,100,150,200,250,300]),
]: row(GLOBAL,key,tab,ko,en,base,vals)

# RG DS only exposes GLES in this Linux build; importing Android GPU drivers is not applicable.
langs=['日本語','English','Français','Deutsch','Italiano','Español','简体中文','한국어','Nederlands','Português','Русский','繁體中文']
regions=['Japan','USA','Europe','Australia','China','Korea','Taiwan']
regions_ko=['일본','미국','유럽','호주','중국','한국','대만']
row(GAME,'language','system','게임 언어','Game language',None,list(range(len(langs))))
row(GAME,'region','system','게임 지역','Game region',None,list(range(len(regions))))
row(GAME,'advanced.frame_skip','advanced','프레임 스킵','Frame skip',3,list(range(0,9)))
for key,ko,en,initial in [
    ('unlock_frame_rate','프레임 제한 해제','Unlock frame rate',False),
    ('prewarm','셰이더 미리 준비','Shader prewarm',True),
    ('skip_bottom','하단 화면 건너뛰기','Skip bottom screen',True),
    ('skip_right_eye','오른쪽 눈 생략','Skip right eye',True),
    ('shown_only','보이는 화면만 그리기','Draw shown screens only',False),
    ('fast','속도 최적화','Speed hacks',True),
    ('quick_checks','빠른 셰이더 검사','Quick checks',True),
    ('half_precision','절반 정밀도','Half precision',True),
    ('plain_math','간소화 수학','Plain math',True),
    ('tile_copies','타일 복사','Tile copies',True),
    ('gpu_clears','GPU 지우기','GPU clears',True),
    ('gpu_arrays','GPU 배열','GPU arrays',True),
    ('trust_meshes','메시 재사용','Trust meshes',True),
    ('trust_textures','텍스처 재사용','Trust textures',True),
    ('small_cache','작은 캐시','Small cache',True),
    ('cull','화면 밖 그리기 생략','Cull',True),
    ('gpu_drawing','GPU 그리기','GPU drawing',True),
    ('gpu_vertices','GPU 정점','GPU vertices',True),
    ('gpu_transfers','GPU 전송','GPU transfers',True),
    ('gpu_texture_copies','GPU 텍스처 복사','GPU texture copies',True),
    ('in_place','제자리 렌더링','In-place rendering',True),
    ('past_drawing','이전 렌더 재사용','Reuse past drawing',True),
    ('etc1','ETC1 텍스처','ETC1 textures',True),
    ('etc1a4','ETC1A4 텍스처','ETC1A4 textures',True),
    ('generic_shaders','범용 셰이더','Generic shaders',False),
    ('generic_lighting','범용 조명','Generic lighting',False),
    ('draw_ranges','그리기 범위','Draw ranges',True),
    ('gpu_thread','GPU 별도 스레드','GPU thread',True),
    ('realtime_gpu','GPU 스레드 우선순위','GPU thread priority',False),
    ('exact_events','정확한 타이밍','Exact timing',False),
    ('read_ahead','미리 읽기','Read ahead',True),
    ('background_shaders','백그라운드 셰이더','Background shaders',True),
    ('stand_ins','임시 셰이더','Stand-in shaders',False),
    ('separable_shaders','분리형 셰이더','Separable shaders',False),
    ('second_core','두 번째 코어','Second core',False),
    ('third_core','세 번째 코어','Third core',False),
    ('new3ds','New 3DS 모드','New 3DS mode',False),
]:
    on(GAME,'advanced.'+key,'run' if key=='unlock_frame_rate' else 'system' if key=='new3ds' else 'advanced',ko,en,initial)

PAD_KEYS="A B X Y L R Select Start Off L2 R2 L3 R3 Up Down Left Right LeftStickUp LeftStickDown LeftStickLeft LeftStickRight RightStickUp RightStickDown RightStickLeft RightStickRight".split()
GAME_BUTTONS="A B X Y L R Start Select ZL ZR Up Down Left Right CircleUp CircleDown CircleLeft CircleRight CStickUp CStickDown CStickLeft CStickRight Touch Blow".split()
for control in GAME_BUTTONS:
    ko={'Touch':'터치','Blow':'마이크','CircleUp':'서클 패드 ↑','CircleDown':'서클 패드 ↓',
        'CircleLeft':'서클 패드 ←','CircleRight':'서클 패드 →','CStickUp':'C 스틱 ↑',
        'CStickDown':'C 스틱 ↓','CStickLeft':'C 스틱 ←','CStickRight':'C 스틱 →'}.get(control,'3DS '+control)
    row(GLOBAL,'mapping.'+control,'keys',ko,control,None,PAD_KEYS)
    row(GAME,'buttons.'+control,'keys',ko,control,None,PAD_KEYS)
SHORTCUT_DEFAULTS={'Menu':['FN','L3+R2'],'Quit':['FN+START','L3+START'],
                   'Swap':['FN+L1','L3+L1','L2'],'OneScreen':['FN+R1','L3+R1'],
                   'Layout':[],'Dpad':['FN+SELECT','L3+SELECT'],'RightStick':['R3'],
                   'Fps':[],'FastForward':[]}
SHORTCUT_NAMES={'Menu':'메뉴','Quit':'끝내기','Swap':'화면 바꾸기','OneScreen':'한 화면',
                'Layout':'화면 배치 전환','Dpad':'십자키 전환','RightStick':'오른쪽 스틱 전환',
                'Fps':'FPS 표시','FastForward':'빨리 감기'}
for key, default in SHORTCUT_DEFAULTS.items():
    opts=[[f'{prefix}+{btn}'] for prefix in ('FN','L3') for btn in ('A','B','X','Y','L1','R1','SELECT','START')]
    # Keep the hardware exit combo independent of the user menu.
    if key not in ('Menu','Quit'): opts.append([])
    row(GLOBAL,'shortcuts.'+key,'keys','단축키 · '+SHORTCUT_NAMES[key],key+' shortcut',default,opts)
def check_shortcuts(d,edited):
    combos=d.get('shortcuts',{})
    for key in edited:
        values=combos.get(key,SHORTCUT_DEFAULTS[key])
        for raw in values:
            tokens=frozenset(x.strip().upper() for x in raw.split('+'))
            for other,fallback in SHORTCUT_DEFAULTS.items():
                if other==key: continue
                if any(tokens==frozenset(x.strip().upper() for x in c.split('+')) for c in combos.get(other,fallback)):
                    raise ValueError('다른 단축키와 겹칩니다. (Shortcut already in use)')
def profile_of(title, runtime):
    if not title: return {}
    base=Path(os.environ.get('BANANA_POCKET_PROFILES',
        str(runtime/'titles') if runtime is not None else '/usr/lib/banana/3ds-native-070/titles'))
    return read(base/title.upper()/'profile.toml')
def profile_rows(rr,profile):
    for opt in profile.get('option',[]):
        if isinstance(opt,dict) and type(opt.get('name')) is str and opt['name']:
            n=opt['name']
            row(rr,'options.'+n,'advanced',n,n,bool(opt.get('default',False)),[False,True])

LABELS={'BigTop':'상단 크게','TopOnly':'상단만','SideBySide':'좌우','Original':'원본',
        'BigBeside':'한쪽 크게','Overlay':'겹쳐 표시','Hybrid':'혼합','Custom':'사용자 지정',
        'Saver':'절전','Balanced':'균형','Performance':'성능','Auto':'자동','Off':'끔','On':'켬',
        'Shown':'항상 표시','Hidden':'숨김','Clockwise':'오른쪽 90°','CounterClockwise':'왼쪽 90°',
        'UpsideDown':'180°','Stretch':'늘리기','Crop':'잘라내기','Integer':'정수 배율',
        'Top':'상단','Bottom':'하단','Both':'둘 다','off':'끔','join':'참가','host':'호스트',
        'Slow':'느림','Normal':'보통','Fast':'빠름',
        'LCD grid':'LCD 격자','Scanlines':'주사선','CirclePad':'서클 패드','Dpad':'십자키',
        'CStick':'C 스틱','Touch':'터치','Cursor':'커서','Up':'위','Down':'아래','Left':'왼쪽','Right':'오른쪽',
        'LeftStickUp':'왼쪽 스틱 ↑','LeftStickDown':'왼쪽 스틱 ↓','LeftStickLeft':'왼쪽 스틱 ←','LeftStickRight':'왼쪽 스틱 →',
        'RightStickUp':'오른쪽 스틱 ↑','RightStickDown':'오른쪽 스틱 ↓','RightStickLeft':'오른쪽 스틱 ←','RightStickRight':'오른쪽 스틱 →',
        'TopLeft':'왼쪽 위','TopRight':'오른쪽 위','BottomLeft':'왼쪽 아래','BottomRight':'오른쪽 아래'}
def code(v):
    if isinstance(v,list): return '|'.join(v) if v else 'disabled'
    if v is True: return 'on'
    if v is False: return 'off'
    if v is None: return 'auto'
    if v == '': return 'none'
    return str(v)
def label(key,v,ko):
    if isinstance(v,list): return ' / '.join(v) if v else ('할당 안 함' if ko else 'Unassigned')
    if v is True: return '켬' if ko else 'On'
    if v is False: return '끔' if ko else 'Off'
    if v is None: return '자동' if ko else 'Auto'
    if v == '': return '없음' if ko else 'None'
    if v == 1000: return '무제한' if ko else 'Unlimited'
    if key=='renderer': return {'gles':'OpenGL ES','vulkan':'Vulkan'}.get(v,str(v))
    if key=='resolution': return f'{v:g}×'
    if key=='language' and type(v) is int and 0 <= v < len(langs): return langs[v]
    if key=='region' and type(v) is int and 0 <= v < len(regions): return (regions_ko if ko else regions)[v]
    if key=='aspect': return {'FourThree':'4:3','SixteenNine':'16:9','SixteenTen':'16:10'}.get(v,LABELS.get(v,v) if ko else v)
    return str(LABELS.get(v,v) if ko else v)

def local_child(parent, name, create=False):
    p=parent/name
    if p.is_symlink() or (p.exists() and not p.is_dir()): raise ValueError('Invalid settings directory')
    if create: p.mkdir(exist_ok=True)
    return p
def read(p):
    if p.is_symlink(): raise ValueError('Invalid settings file')
    if not p.exists(): return {}
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('Invalid settings file')
        raw=f.read(256*1024+1)
    if len(raw)>256*1024: raise ValueError('Settings file too large')
    return tomllib.loads(raw.decode('utf-8'))
def quote(s):
    return json.dumps(s,ensure_ascii=False).replace(chr(127),r'\u007f')
def toml_value(v):
    if v is True: return 'true'
    if v is False: return 'false'
    if isinstance(v,str): return quote(v)
    if isinstance(v,(int,float)): return repr(v)
    if isinstance(v,(datetime.datetime,datetime.date,datetime.time)): return v.isoformat()
    if isinstance(v,list): return '['+', '.join(map(toml_value,v))+']'
    if isinstance(v,dict): return '{'+', '.join(quote(k)+' = '+toml_value(x) for k,x in v.items())+'}'
    raise ValueError('Unsupported existing TOML value')
def write(p,d):
    payload=''.join(quote(k)+' = '+toml_value(v)+'\n' for k,v in d.items())
    tomllib.loads(payload) # never replace a file with invalid TOML
    fd,n=tempfile.mkstemp(dir=p.parent,prefix='.banana-settings-')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write(payload);f.flush();os.fsync(f.fileno())
        os.replace(n,p)
    finally:
        Path(n).unlink(missing_ok=True)

def select_kit(a):
    ko = a.language == 'ko'
    if a.game:
        item=inspect070(a.game)
        if item is None: raise ValueError('Pocket Native 0.7.0 키트 게임에서만 열 수 있어요.' if ko else 'This requires a Pocket Native 0.7.0 kit game.')
        kit, title, _, _, _=item
        return kit,title
    roots=a.rom_root or [Path(os.environ.get('BANANA_ROMS',str(a.data.parent/'roms'))),Path('/run/sd2/roms')]
    kits=set()
    for root in roots:
        try:
            for platform in root.iterdir():
                if platform.name.casefold()!='3ds' or platform.is_symlink() or not platform.is_dir(): continue
                for kit in platform.iterdir():
                    if kit.name.casefold()=='pocket native' and not kit.is_symlink() and kit.is_dir():
                        kits.add(kit.resolve())
        except (FileNotFoundError,NotADirectoryError,PermissionError):
            continue  # A card may have been removed since the library scan.
    if a.kit:
        kit=a.kit.resolve()
        if kit not in kits:
            raise ValueError('설정을 열었던 Pocket Native 카드가 없습니다. 카드를 연결한 뒤 다시 열어 주세요.' if ko else
                             'The Pocket Native kit you opened is unavailable. Reconnect that card and reopen settings.')
        return kit,None
    if len(kits)>1:
        # An empty folder on another card is not an installed second kit.
        # If both cards have games, never guess which card should be changed.
        def playable(kit):
            try:
                for path in kit.iterdir():
                    if path.suffix.casefold()!='.sh': continue
                    try:
                        if inspect070(path): return True
                    except (LaunchError,OSError,ValueError):
                        continue
            except (FileNotFoundError,NotADirectoryError,PermissionError):
                pass
            return False
        active={kit for kit in kits if playable(kit)}
        if len(active)==1: kits=active
    if not kits:
        raise ValueError('ROM 카드의 roms/3ds/Pocket Native 폴더에 키트를 넣은 뒤 다시 열어 주세요.' if ko else
                         'Install the kit in roms/3ds/Pocket Native on a ROM card, then reopen settings.')
    if len(kits)!=1:
        raise ValueError('Pocket Native 폴더가 여러 개입니다. 원하는 카드의 게임에서 X → 공통 설정을 열어 주세요.' if ko else
                         'More than one Pocket Native folder: select a game on the intended card and use X → Kit defaults.')
    return next(iter(kits)),None

def value_at(d,k,fallback=None):
    root,sep,leaf=k.partition('.')
    if not sep: return d.get(root,fallback)
    if root not in d: return fallback
    if not isinstance(d[root],dict): raise ValueError('Invalid nested settings')
    return d[root].get(leaf,fallback)
def set_at(d,k,v):
    root,sep,leaf=k.partition('.')
    if not sep:
        if v is None: d.pop(root,None)
        else: d[root]=v
        return
    if v is None:
        if root in d:
            d[root].pop(leaf,None)
            if not d[root]: d.pop(root)
    else: d.setdefault(root,{})[leaf]=v
def screen_base(d):
    if 'screens' in d:
        if not isinstance(d['screens'],dict): raise ValueError('Invalid screen settings')
        return {**SCREEN,**d['screens']}
    return {**SCREEN,**{k:d[k] for k in ('layout','swapped') if k in d}}
def choices(kit,title,scope):
    rr=dict(scope)
    filters=['','LCD grid','Scanlines']
    local=kit/'filters'
    if local.is_dir() and not local.is_symlink():
        filters.extend(p.name for p in sorted(local.iterdir())[:128] if p.suffix.lower() in ('.glslp','.slangp','.glsl','.slang') and p.is_file() and not p.is_symlink())
    t,k,e,b,_=rr['screens.filter'];rr['screens.filter']=(t,k,e,b,filters)
    return rr
def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=('view','batch'));p.add_argument('--system',choices=('3ds_native',),required=True)
    p.add_argument('--data',type=Path,required=True);p.add_argument('--game',type=Path)
    p.add_argument('--pocket-global',action='store_true');p.add_argument('--language',default='ko');p.add_argument('--edits')
    p.add_argument('--rom-root',action='append',type=Path,default=[]);p.add_argument('--kit',type=Path)
    a=p.parse_args(); ko=a.language=='ko'
    kit,title=select_kit(a); common=not title or a.pocket_global
    cfg=local_child(kit,'config'); default=cfg/'settings.toml'
    target=default if common else local_child(local_child(kit,'saves'),title)/'settings.toml'
    rr=choices(kit,title,GLOBAL if common else GAME)
    version,runtime=pocket_runtime() or ('0.7',None)
    if version=='0.7.5':
        if 'resolution' in rr:
            t,k,e,b,vals=rr['resolution']; rr['resolution']=(t,k,e,b,[0.5,0.75,*vals])
        if 'frame_cap' in rr:
            t,k,e,_,vals=rr['frame_cap']; rr['frame_cap']=(t,k,e,60,vals)
        if common:
            on(rr,'carried_gl','system','동봉 OpenGL ES 드라이버','Bundled OpenGL ES driver',False)

    # Upstream Graphics API applies to the whole device/kit, not a title.
    # TOML uses lowercase renderer names; Auto leaves the key unset.
    if common and version=='0.7.1':
        row(rr,'renderer','system','그래픽 API','Graphics API',None,[None,'gles','vulkan'])
    profile={} if common else profile_of(title,runtime)
    profile_rows(rr,profile)
    def load_state():
        g=read(default); d=g if common else read(target)
        gs=screen_base(g)
        resolved=d
        if not common and 'screens' not in d and 'layout' in d:
            if (d['layout'],d.get('swapped',False)) != (g.get('layout','BigTop'),g.get('swapped',False)):
                resolved={**d,'screens':{**SCREEN,'layout':d['layout'],'swapped':d.get('swapped',False)}}
        advanced=profile.get('advanced',{})
        bases={}
        for key,(_,_,_,fallback,_) in rr.items():
            if key.startswith('screens.'): fallback=(SCREEN if common else gs)[key.split('.')[1]]
            elif not common and key.startswith('advanced.'): fallback=advanced.get(key.split('.')[1],fallback)
            elif not common and key.startswith('buttons.'): fallback=value_at(g,'mapping.'+key.split('.')[1],fallback)
            elif not common and key in ('frame_cap','power'): fallback=g.get(key,fallback)
            elif common and g.get('interpolate_to',0)>0 and key in ('frame_cap','interpolation'):
                fallback=True if key=='interpolation' else max(g.get(key,30),g['interpolate_to'])
            bases[key]=fallback
        return d,resolved,bases,gs
    if a.action=='batch':
        spec=json.loads(a.edits or '{}')
        if not isinstance(spec,dict) or not isinstance(spec.get('values'),dict) or type(spec.get('reset',False)) is not bool: raise ValueError('Invalid edit batch')
        decoded={}
        for key, val in spec['values'].items():
            if key not in rr: raise ValueError('Unknown setting')
            if val is None: decoded[key]=None;continue
            options={code(v):v for v in rr[key][4]}
            if type(val) is not str or val not in options: raise ValueError('Unsupported value')
            decoded[key]=options[val]
        if common: local_child(kit,'config',True)
        else: local_child(local_child(kit,'saves',True),title,True)
        path=target.parent/'.banana-settings.lock'
        with os.fdopen(os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600),'r+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            d,resolved,bases,gs=load_state()
            if spec.get('reset'):
                decoded={**{key:None for key in rr},**decoded}
            initial={'screens':dict(screen_base(d) if common else resolved.get('screens',gs)),
                     'advanced':{k.split('.')[1]:v for k,v in bases.items() if k.startswith('advanced.')}}
            touched=set()
            for key,v in decoded.items():
                head,sep,leaf=key.partition('.')
                if sep and head in initial:
                    if head not in d and (v is not None or (head=='screens' and 'screens' in resolved)):
                        d[head]=dict(initial[head])
                    if head not in d: continue
                    if spec.get('reset') and v is None: d[head].pop(leaf,None)
                    else: d[head][leaf]=bases[key] if v is None else v
                    touched.add(head)
                else:
                    set_at(d,key,v)
            if 'screens' in touched or (spec.get('reset') and any(x.startswith('screens.') for x in decoded)):
                d.pop('layout',None);d.pop('swapped',None)
            if common and any(k in decoded for k in ('interpolation','frame_cap')):
                if d.get('interpolate_to',0)>0 and not spec.get('reset'):
                    if 'interpolation' not in decoded: d['interpolation']=True
                    if 'frame_cap' not in decoded: d['frame_cap']=max(d.get('frame_cap',30),d['interpolate_to'])
                d.pop('interpolate_to',None)
            for head in touched:
                section=d.get(head,{})
                # When all known values are inherited, release the override instead
                # of pinning a snapshot. Unknown keys stay intact.
                if all(f'{head}.{k}' in bases and bases[f'{head}.{k}']==v for k,v in section.items()):
                    d.pop(head,None)
            check_shortcuts(d,[k.split('.')[1] for k,v in decoded.items() if k.startswith('shortcuts.') and v is not None])
            write(target,d)
    d,view,bases,_=load_state()
    opts=[]
    for key,(tab,kl,el,_,vals) in rr.items():
        base=bases[key]; curr=value_at(view,key,base); own=curr!=base or (not key.startswith(('screens.','advanced.')) and value_at(view,key) is not None)
        display=[(code(x),label(key,x,ko)) for x in vals]
        if not any(k==code(curr) for k,_ in display):
            display.append((code(curr),label(key,curr,ko)))
        detail='다음 게임 실행부터 적용해요.' if ko else 'Applies on the next launch.'
        if key=='renderer':
            detail=('키트 전체에 적용돼요. 자동은 엔진 기본값을 따르고, 변경 후 게임을 다시 시작해야 해요.' if ko else
                    'Applies to this whole kit. Auto follows the engine defaults. Restart the game after changing it.')
        if key=='screens.layout': detail='듀얼 패널은 게임과 펌웨어 출력 설정을 따릅니다. 사용자 지정 위치는 인게임에서 편집해요.' if ko else 'Dual-panel output follows the game and firmware. Edit custom positions in-game.'
        opts.append(dict(key=key,category=tab,label=kl if ko else el,help=detail,base=code(base),current=code(curr),own=own,values=display))
    notices = [
        ('system','온라인 방 주소·비밀번호','Room address and password'),
        ('input','화면 버튼 위치 편집','Edit on-screen controls'),
    ] if common else [
        ('run','상태 슬롯·저장·불러오기','State slot / save / load'),
        ('screen','사용자 지정 배치 편집','Edit custom positions'),
        ('advanced','모드·치트·아미보','Mods, cheats and amiibo'),
    ]
    for i,(tab,kl,el) in enumerate(notices):
        value='인게임 메뉴' if ko else 'In-game menu'
        opts.append(dict(key='notice'+str(i),category=tab,label=kl if ko else el,
                         help='게임 실행 후 Pocket Native 메뉴에서 설정해요.' if ko else 'Open the Pocket Native menu while in game.',
                         base=value,current=value,own=False,locked=True,values=[[value,value]]))
    print(json.dumps(dict(ok=True,name='Pocket Native '+version,kit=str(kit),frontend=('키트 공통 설정' if common else '게임별 설정') if ko else ('Kit defaults' if common else 'Per-game settings'),options=opts,modified=sum(x['own'] for x in opts)),ensure_ascii=False))

if __name__=='__main__':
    try: main()
    except (OSError,ValueError,TypeError,LaunchError,OverflowError,AttributeError) as e:
        print(json.dumps(dict(ok=False,error=str(e)),ensure_ascii=False))
        raise SystemExit(1)
