#!/usr/bin/python3
"""BananaOS libretro settings: inspect installed cores, edit scoped profiles, prepare launches.

No RetroArch process or ROM is started when viewing or editing settings. Core metadata
is collected in a bounded child process, outside banana-ui. Existing emulator files
are read only; launch overlays are disposable and scoped to the chosen system/core/game.
"""
import argparse
import contextlib
import ctypes as C
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import unicodedata

VERSION = 1
METADATA_SCHEMA = 2
PAD_BUTTONS = ('b','y','select','start','up','down','left','right','a','x','l','r','l2','r2','l3','r3')
PAD_DEVICE = 'input_libretro_device_p1'
PAD_STICK = 'input_player1_analog_dpad_mode'
STICK_ENV = {'0':'off','1':'left','2':'right','3':'left_forced','4':'right_forced'}
STICK_CHOICES = [('stock','Default'),('0','Off'),('1','Left stick'),('2','Right stick'),
                 ('3','Left stick (forced)'),('4','Right stick (forced)')]
FORCE_ANALOG_OPTIONS = {'swanstation_Controller1_ForceAnalog'}
DEFAULTS = {'gba':'gpsp','gb':'gambatte','gbc':'gambatte','nes':'banananes',
 'snes':'snes9x','megadrive':'picodrive','dos':'dosbox_pure','c64':'vice_x64sc',
 'pcengine':'mednafen_pce_fast','pcenginecd':'mednafen_pce_fast',
 'pc98':'np2kai',
 'wonderswan':'mednafen_wswan','wonderswancolor':'mednafen_wswan','msx':'bluemsx',
 'ngp':'mednafen_ngp','ngpc':'mednafen_ngp','zxspectrum':'fuse',
 'psx':'pcsx_rearmed','n64':'mupen64plus_next','fbneo':'fbneo','pico-8':'fake08'}
BF_SYSTEMS = set('gb gbc gba megadrive pico-8 nes snes fbneo dos pcengine pcenginecd pc98 wonderswan wonderswancolor msx ngp ngpc'.split())
SAFE = re.compile(r'^[A-Za-z0-9_.:+-]+$')
ROOT = Path(os.environ.get('BANANA_RA_ROOT','/'))
PCE_CARD = 'pcecd.system_card'
PC98_BIOS = 'pc98.bios_folder'
PC98_SHARED = 'shared'
PC98_CORES = {'np2kai','kairo98'}
PC98_FILES = {'bios.rom','bios9821.rom','itf.rom','sound.rom','font.bmp','font.rom',
              '2608_bd.wav','2608_sd.wav','2608_top.wav','2608_hh.wav','2608_tom.wav','2608_rim.wav','ym2608_adpcm_rom.bin'}
PCE_CORE_BIOS = 'pce_fast_cdbios'
PCE_CARD_AUTO = 'auto'
PCE_CARD_SHARED = 'shared'
PCE_CARD_LIMIT = 2*1024*1024
LEGACY={'ra.ra_shader':'ra_shader','ra.ra_border':'ra_border','ra.audio_latency':'ra_audio_latency','ra.video_vsync':'ra_vsync'}

def system_path(p):
    return ROOT / str(p).lstrip('/')

def digest(s):
    return hashlib.sha256(os.fsencode(s)).hexdigest()

def load_json(p, fallback=None):
    try:
        if p.stat().st_size > 8*1024*1024:
            raise ValueError('Settings file is too large')
        return json.loads(p.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {} if fallback is None else fallback

def atomic_json(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.'+p.name+'.',dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(value,f,ensure_ascii=False,indent=2)
            f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(name,p)
        d=os.open(p.parent,os.O_DIRECTORY)
        try: os.fsync(d)
        finally: os.close(d)
    finally:
        if os.path.exists(name): os.unlink(name)

def read_cfg(p):
    result={}
    try:
        if p.stat().st_size > 8*1024*1024: return result
        for line in p.read_text(encoding='utf-8',errors='replace').splitlines():
            m=re.match(r'^\s*([A-Za-z0-9_.:+-]+)\s*=\s*(.*?)\s*$',line)
            if not m: continue
            value=m[2]
            if value.startswith('"'):
                # RetroArch escapes quotes/backslashes; do not interpret shell or C escapes.
                m2=re.match(r'^"((?:\\.|[^"\\])*)"\s*(?:#.*)?$',value)
                if not m2: continue
                value=re.sub(r'\\(["\\])',r'\1',m2[1])
            else: value=value.split('#',1)[0].strip()
            result[m[1]]=value
    except FileNotFoundError: pass
    return result

def cfg_text(values):
    out=[]
    for key,value in values.items():
        if not SAFE.fullmatch(key): raise ValueError('Invalid option key')
        value=str(value)
        if any(c in value for c in '\r\n\x00'): raise ValueError('Invalid option value')
        out.append(key+' = "'+value.replace('\\','\\\\').replace('"','\\"')+'"\n')
    return ''.join(out)

def write_cfg(p,values):
    p.parent.mkdir(parents=True,exist_ok=True)
    # Only used for a private, freshly-created /run overlay, never a user's config.
    if p.is_symlink(): p.unlink()
    p.write_text(cfg_text(values),encoding='utf-8')

def patch_cfg(p,changes):
    """Change only explicitly-owned keys, preserving comments and unknown lines."""
    p.parent.mkdir(parents=True,exist_ok=True)
    try: lines=p.read_text(encoding='utf-8').splitlines(keepends=True)
    except FileNotFoundError: lines=[]
    lines=[line for line in lines if not (m:=re.match(r'^\s*([A-Za-z0-9_.:+-]+)\s*=',line)) or m[1] not in changes]
    if lines and not lines[-1].endswith('\n'): lines[-1]+='\n'
    content=''.join(lines)+''.join(k+' = '+v+'\n' for k,v in changes.items() if v is not None)
    fd,name=tempfile.mkstemp(prefix='.'+p.name,dir=p.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            f.write(content);f.flush();os.fsync(f.fileno())
        os.replace(name,p)
    finally:
        if os.path.exists(name): os.unlink(name)

@contextlib.contextmanager
def edit_transaction(settings):
    """Restore defaults if a multi-file edit fails after the first write."""
    paths=[settings.scope]
    if not settings.game: paths += [settings.data/'emulator-defaults.conf',settings.data/'settings.conf']
    backups=[]
    with (settings.store/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            for p in paths:
                if p.exists():
                    fd,n=tempfile.mkstemp(prefix='.ra-rollback-',dir=p.parent)
                    backup=Path(n);backups.append((p,backup))
                    with os.fdopen(fd,'wb') as f:
                        f.write(p.read_bytes());f.flush();os.fsync(f.fileno())
                    backup.chmod(p.stat().st_mode & 0o777)
                else: backups.append((p,None))
            try:
                yield lock
            except BaseException:
                for p,backup in reversed(backups):
                    if backup is None:
                        if p.exists(): p.unlink()
                    elif not p.exists() or p.read_bytes()!=backup.read_bytes():
                        os.replace(backup,p)
                raise
        finally:
            for p,backup in backups:
                if backup is not None and backup.exists(): backup.unlink()

def text(ptr):
    return ptr.decode('utf-8',errors='replace') if ptr else ''

# ABI structures from the public libretro API. The official value array is 128 entries.
class Value(C.Structure): _fields_=[('value',C.c_char_p),('label',C.c_char_p)]
class V1(C.Structure):
    _fields_=[('key',C.c_char_p),('desc',C.c_char_p),('info',C.c_char_p),('values',Value*128),('default',C.c_char_p)]
class V2(C.Structure):
    _fields_=[('key',C.c_char_p),('desc',C.c_char_p),('desc_categorized',C.c_char_p),
     ('info',C.c_char_p),('info_categorized',C.c_char_p),('category_key',C.c_char_p),
     ('values',Value*128),('default',C.c_char_p)]
class Category(C.Structure): _fields_=[('key',C.c_char_p),('desc',C.c_char_p),('info',C.c_char_p)]
class OptionsV2(C.Structure): _fields_=[('categories',C.POINTER(Category)),('definitions',C.POINTER(V2))]
class IntlV1(C.Structure): _fields_=[('us',C.POINTER(V1)),('local',C.POINTER(V1))]
class IntlV2(C.Structure): _fields_=[('us',C.POINTER(OptionsV2)),('local',C.POINTER(OptionsV2))]
class Variable(C.Structure): _fields_=[('key',C.c_char_p),('value',C.c_char_p)]
class ControllerDescription(C.Structure):
    _fields_=[('desc',C.c_char_p),('id',C.c_uint)]
class ControllerInfo(C.Structure):
    _fields_=[('types',C.POINTER(ControllerDescription)),('num_types',C.c_uint)]
class SystemInfo(C.Structure):
    _fields_=[('name',C.c_char_p),('version',C.c_char_p),('extensions',C.c_char_p),('fullpath',C.c_bool),('block_extract',C.c_bool)]
class GameInfo(C.Structure): _fields_=[('path',C.c_char_p),('data',C.c_void_p),('size',C.c_size_t),('meta',C.c_char_p)]
ENV=C.CFUNCTYPE(C.c_bool,C.c_uint,C.c_void_p)
LOG=C.CFUNCTYPE(None,C.c_int,C.c_char_p)

def probe(core, output, language, game=''):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU,(4,4))
    resource.setrlimit(resource.RLIMIT_FSIZE,(8*1024*1024,8*1024*1024))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    options={}; categories={}; pointers=[]; controllers={}
    def copy_defs(defs,local=None,v2=False):
        if not defs: return
        loc={}
        if local:
            for i in range(8192):
                d=local[i]
                if not d.key: break
                loc[text(d.key)]=d
        for i in range(8192):
            d=defs[i]
            if not d.key: break
            key=text(d.key)
            if not SAFE.fullmatch(key): continue
            l=loc.get(key,d)
            vals=[]
            for j,v in enumerate(d.values):
                if v.value is None: break
                label=l.values[j].label if l.values[j].value==v.value else None
                vals.append([text(v.value),text(label or v.label or v.value)])
            if not vals: continue
            options[key]={'key':key,'label':text(l.desc or d.desc or d.key),
             'help':text(l.info or d.info),'category':text(d.category_key) if v2 else '',
             'values':vals,'default':text(d.default) or vals[0][0]}
    @LOG
    def quiet_log(level,fmt): pass
    @ENV
    def environment(cmd,data):
        try:
            cmd &= ~0x10000  # libretro's experimental bit
            if cmd in (3,74): C.cast(data,C.POINTER(C.c_bool))[0]=True; return True
            if cmd==52: C.cast(data,C.POINTER(C.c_uint))[0]=2; return True
            if cmd==39: C.cast(data,C.POINTER(C.c_uint))[0]={'ko':10,'ja':1,'en':0,'zh-cn':12}.get(language,0); return True
            if cmd==27: C.cast(data,C.POINTER(C.c_void_p))[0]=C.cast(quiet_log,C.c_void_p).value; return True
            if cmd==53: copy_defs(C.cast(data,C.POINTER(V1))); return True
            if cmd==54:
                d=C.cast(data,C.POINTER(IntlV1)).contents; copy_defs(d.us,d.local); return True
            if cmd in (67,68):
                if cmd==68:
                    d=C.cast(data,C.POINTER(IntlV2)).contents
                    us=d.us.contents; local=d.local.contents if d.local else None
                else: us=C.cast(data,C.POINTER(OptionsV2)).contents; local=None
                for cset in [us.categories,local.categories if local else None]:
                    if cset:
                        for i in range(512):
                            c=cset[i]
                            if not c.key: break
                            categories[text(c.key)]=text(c.desc or c.key)
                copy_defs(us.definitions,local.definitions if local else None,True); return True
            if cmd==16:
                ds=C.cast(data,C.POINTER(Variable))
                for i in range(8192):
                    d=ds[i]
                    if not d.key: break
                    key=text(d.key); desc,sep,raw=text(d.value).partition(';')
                    vals=raw.strip().split('|')
                    if sep and SAFE.fullmatch(key) and vals:
                        options[key]={'key':key,'label':desc,'help':'','category':'',
                         'values':[[v,v] for v in vals],'default':vals[0]}
                return True
            if cmd==15:
                d=C.cast(data,C.POINTER(Variable)).contents
                o=options.get(text(d.key))
                if o:
                    b=o['default'].encode(); pointers.append(b); d.value=b; return True
                return False
            if cmd==17: C.cast(data,C.POINTER(C.c_bool))[0]=False; return True
            if cmd in (9,30,31):
                b=os.fsencode(str(output.parent));pointers.append(b)
                C.cast(data,C.POINTER(C.c_char_p))[0]=b;return True
            if cmd==35:
                if not data: return False
                first=C.cast(data,C.POINTER(ControllerInfo))[0]
                if first.types and 0 < first.num_types <= 128:
                    for i in range(first.num_types):
                        t=first.types[i]
                        name=text(t.desc)
                        if name and 0 < t.id <= 65535:
                            controllers[str(t.id)]=name[:96]
                return True
            if cmd in (1,8,10,11,12,18,21,32,34,36,37,44,55,69,70): return True
            if cmd==51: return True
        except Exception: return False
        return False
    lib=C.CDLL(str(core),mode=os.RTLD_LOCAL|os.RTLD_NOW)
    lib.retro_set_environment.argtypes=[ENV]
    lib.retro_set_environment(environment)
    info=SystemInfo();lib.retro_get_system_info.argtypes=[C.POINTER(SystemInfo)]
    lib.retro_get_system_info(C.byref(info))
    # Most cores publish options in set_environment. Older cores may do so in init.
    # Never load user content, run a frame, or open a RetroArch frontend.
    name=text(info.name)
    if not options and hasattr(lib,'retro_init'):
        video=C.CFUNCTYPE(None,C.c_void_p,C.c_uint,C.c_uint,C.c_size_t)(lambda *a:None)
        sample=C.CFUNCTYPE(None,C.c_int16,C.c_int16)(lambda *a:None)
        batch=C.CFUNCTYPE(C.c_size_t,C.c_void_p,C.c_size_t)(lambda p,n:n)
        poll=C.CFUNCTYPE(None)(lambda:None)
        state=C.CFUNCTYPE(C.c_int16,C.c_uint,C.c_uint,C.c_uint,C.c_uint)(lambda *a:0)
        for fn,cb in [('video_refresh',video),('audio_sample',sample),('audio_sample_batch',batch),('input_poll',poll),('input_state',state)]:
            if hasattr(lib,'retro_set_'+fn):
                setter=getattr(lib,'retro_set_'+fn);setter.argtypes=[type(cb)];setter(cb)
        lib.retro_init()
        if not options and hasattr(lib,'retro_load_game') and (name=='FCEUmm' or name=='FinalBurn Neo'):
            if name=='FCEUmm':
                # Original, minimal NROM program; no user ROM or copyrighted content.
                data=bytearray(b'NES\x1a'+bytes([1,1])+bytes(10)+bytes(16384+8192))
                data[16:20]=b'\x78\xd8\x4c\x00';data[20]=0x80
                for at in (16+0x3ffa,16+0x3ffc,16+0x3ffe): data[at:at+2]=b'\x00\x80'
                file=output.parent/'metadata.nes';file.write_bytes(data)
            else:
                import zipfile
                stem=Path(game).stem if game else 'sf2'
                if not re.fullmatch(r'[A-Za-z0-9_+-]+',stem): stem='sf2'
                file=output.parent/(stem+'.zip')
                # FBNeo publishes the driver's metadata before checking ROM contents.
                # Only an empty private archive is supplied, never a user's game.
                with zipfile.ZipFile(file,'w'): pass
                data=file.read_bytes()
            buffer=C.create_string_buffer(bytes(data));pointers.append(buffer)
            gi=GameInfo(os.fsencode(file),C.cast(buffer,C.c_void_p),len(data),None)
            lib.retro_load_game.argtypes=[C.POINTER(GameInfo)];lib.retro_load_game.restype=C.c_bool
            lib.retro_load_game(C.byref(gi))
    if name=='FinalBurn Neo' and not game:
        options={k:v for k,v in options.items() if not k.startswith(('fbneo-dipswitch-','fbneo-cheat-','fbneo-ips-','fbneo-romdata-'))}
    result={'name':text(info.name),'version':text(info.version),'categories':categories,'options':list(options.values()),'controllers':list(map(list,controllers.items())),'schema':METADATA_SCHEMA}
    if not result['name'] or '/' in result['name'] or result['name'] in ('.','..'):
        raise ValueError('Invalid core library name')
    atomic_json(output,result)

class Settings:
    def __init__(self,args):
        self.args=args
        self.data=Path(args.data)
        self.ra=self.data.parent/'retroarch'
        self.store=self.data/'ra-settings'
        self.system=args.system
        if self.system not in DEFAULTS: raise ValueError('This system does not use a libretro core')
        self.global_cfg=read_cfg(system_path('/etc/banana/settings.conf'))
        self.global_cfg.update(read_cfg(self.data/'settings.conf'))
        self.emu=read_cfg(self.data/'emulator-defaults.conf')
        core=args.core or self.global_cfg.get('core.'+self.system,'')
        if not core:
            # Read the same merged systems.conf banana-ui uses, including custom core defaults.
            section=''
            for p in [system_path('/etc/banana/systems.conf'),Path(args.systems)]:
                try:
                    for line in p.read_text().splitlines():
                        if line.strip().startswith('['): section=line.strip()[1:-1]
                        if section==self.system:
                            m=re.match(r'\s*run\s*=.*?/run-(?:retroarch|bananafront)\s+([a-z0-9_-]+)\s',line)
                            if m: core=m[1]
                except FileNotFoundError: pass
        self.core_id=core or DEFAULTS[self.system]
        if self.core_id=='duckstation_sa': raise ValueError('This emulator has its own standalone settings')
        if not re.fullmatch(r'[a-z0-9_-]+',self.core_id): raise ValueError('Invalid core identifier')
        dirs=os.environ.get('BANANA_RA_CORE_DIRS')
        dirs=[Path(x) for x in dirs.split(os.pathsep)] if dirs else [system_path('/usr/lib/libretro'),self.ra/'cores']
        self.core=next((d/(self.core_id+'_libretro.so') for d in dirs if (d/(self.core_id+'_libretro.so')).is_file()),None)
        if self.core is None: raise ValueError('The selected core is not installed')
        self.game=os.path.normpath(args.game) if args.game else ''
        self.scope=self.store/'defaults'/self.system/(self.core_id+'.json')
        if self.game: self.scope=self.store/'games'/self.system/self.core_id/(digest(self.game)+'.json')
        self.base_scope=self.store/'defaults'/self.system/(self.core_id+'.json')
        self.meta=self.metadata()
        self.name=self.meta['name']
        self.config=self.ra/'config'
        cf=read_cfg(self.ra/'retroarch.cfg')
        self.frontend='retroarch'
        front=self.emu.get(self.system+'.ra_frontend','inherit')
        if front=='inherit': front=self.global_cfg.get('ra_frontend','auto')
        if self.system not in ('n64','psx') and (front=='bananafront' or (front=='auto' and self.system in BF_SYSTEMS)):
            if cf.get('cheevos_hardcore_mode_enable')!='true' or front=='bananafront': self.frontend='bananafront'

    def metadata(self):
        st=self.core.stat()
        game_key=self.game if self.core_id in ('fceumm','banananes','fbneo') else ''
        cache=self.data/'cache'/'ra-options'/(digest(str(self.core)+':'+str(st.st_mtime_ns)+':'+str(st.st_size)+':'+self.args.language+':'+game_key)+'.json')
        known=load_json(cache)
        if known.get('schema')==METADATA_SCHEMA and known.get('name') and isinstance(known.get('options'),list): return known
        cache.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='probe-',dir=cache.parent) as folder:
            out=Path(folder)/'options.json'
            cmd=[sys.executable,str(Path(__file__).resolve()),'probe','--core',str(self.core),'--output',str(out),'--language',self.args.language]
            if game_key: cmd+=['--game',game_key]
            env={k:v for k,v in os.environ.items() if not k.startswith('BANANAFRONT_RA_')}
            result=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,timeout=7)
            if result.returncode or not out.exists(): raise ValueError('Core options could not be read')
            known=load_json(out)
        if not known.get('name'): raise ValueError('Core options could not be read')
        atomic_json(cache,known)
        return known

    def profile(self,p):
        d=load_json(p)
        if d and (d.get('version')!=VERSION or d.get('system')!=self.system or d.get('core')!=self.core_id):
            raise ValueError('Unsupported settings profile')
        if p==self.scope and self.game and d and d.get('game')!=self.game:
            raise ValueError('Game profile does not match')
        values=d.get('values',{})
        if not isinstance(values,dict) or any(not isinstance(v,str) for v in values.values()):
            raise ValueError('Invalid settings profile')
        return d

    def parallel_gles(self):
        return (self.system=='n64' and self.core_id=='parallel_n64'
                and self.core==system_path('/usr/lib/libretro/parallel_n64_libretro.so'))

    def normalize_parallel_plugin(self,core):
        """The pinned ARM64 GLES2 build advertises GLideN64 but doesn't link it."""
        key='parallel-n64-gfxplugin'
        if self.parallel_gles() and core.get(key) in ('gliden64','parallel'):
            core[key]='glide64'

    def original(self,include_game=True):
        front=read_cfg(system_path('/etc/banana/retroarch.cfg'))
        front.update(read_cfg(self.ra/'retroarch.cfg'))
        # The legacy launcher writes these globals before native core/game overrides.
        latency=self.global_cfg.get('ra_audio_latency')
        if latency in ('32','64','128'): front['audio_latency']=latency
        vsync=self.global_cfg.get('ra_vsync')
        if vsync in ('on','off'): front['video_vsync']='true' if vsync=='on' else 'false'
        front['savestate_auto_load']=front.get('savestate_auto_save','false')
        if include_game and self.game:
            for key,field in [('audio_latency','ra_audio_latency'),('video_vsync','ra_vsync'),('video_scale_integer','video_scale_integer'),('savestate_auto_save','savestate_auto_save')]:
                value=self.emu.get(self.system+'.'+field,'inherit')
                if value!='inherit': front[key]={'on':'true','off':'false'}.get(value,value)
            if self.emu.get(self.system+'.savestate_auto_save','inherit')!='inherit':front['savestate_auto_load']=front['savestate_auto_save']
        # The included ParaLLEl GLES core defaults to a low-cost native render
        # target. Card core options and game options always take precedence.
        core=read_cfg(system_path('/usr/share/banana/n64-parallel.opt')) if self.parallel_gles() else {}
        core.update(read_cfg(Path(front.get('core_options_path',str(self.ra/'retroarch-core-options.cfg')))))
        core.update(read_cfg(self.config/self.name/(self.name+'.opt')))
        front.update(read_cfg(self.config/self.name/(self.name+'.cfg')))
        if include_game and self.game:
            for stem in [Path(self.game).parent.name,Path(self.game).stem]:
                core.update(read_cfg(self.config/self.name/(stem+'.opt')))
                front.update(read_cfg(self.config/self.name/(stem+'.cfg')))
        self.normalize_parallel_plugin(core)
        return {'core.'+k:v for k,v in core.items()}|{'ra.'+k:v for k,v in front.items()}

    def builtin(self,k,default):
        v=self.emu.get(self.system+'.'+k,'inherit') if self.game else 'inherit'
        return self.global_cfg.get(k,default) if v=='inherit' else v

    def platform_values(self):
        values={}
        for o in self.frontend_options():
            key=o['key']
            if key.startswith('job.'):
                field=key[4:]+'.'+self.system
                card=read_cfg(self.data/'settings.conf')
                if field not in card: continue
                v=card[field]
                if v in [x[0] for x in o['values']]: values[key]=v
                continue
            if not key.startswith('ra.'): continue
            field=LEGACY.get(key,key[3:])
            v=self.emu.get(self.system+'.'+field,'inherit')
            if v=='inherit': continue
            if field=='ra_vsync': v={'on':'true','off':'false'}.get(v,v)
            if v in [x[0] for x in o['values']]: values[key]=v
        old_stick=self.emu.get(self.system+'.'+PAD_STICK)
        if old_stick in STICK_ENV:
            values['ra.'+PAD_STICK]=old_stick
        return values

    def managed_platform_values(self):
        tracked=set()
        for p in (self.store/'defaults'/self.system).glob('*.json'):
            try:
                d=load_json(p)
                tracked.update(k for k in d.get('frontend',[]) if isinstance(k,str))
            except (ValueError,OSError,TypeError): continue
        return {k:v for k,v in self.platform_values().items() if k in tracked}

    def remap_defaults(self):
        remap={}
        if self.frontend=='retroarch':
            for stem in [self.name,Path(self.game).parent.name if self.game else '',Path(self.game).stem if self.game else '']:
                if stem: remap.update(read_cfg(self.config/'remaps'/self.name/(stem+'.rmp')))
        return remap

    def gamepad_options(self):
        remap=self.remap_defaults()
        buttons=[(str(i),n.upper()) for i,n in enumerate(PAD_BUTTONS)]
        rows=[]
        types=list(self.meta.get('controllers',[]))
        if self.frontend=='bananafront':
            # The BananaFront gameplay input path handles Joypad and Analog,
            # not emulated mice, lightguns, keyboards or touch devices here.
            types=[(v,n) for v,n in types if int(v)&255 in (1,5)]
        if len(types)>1 or types and types[0][0]!='1':
            types=list(dict(types).items())
            if not any(v=='1' for v,_ in types):
                types.insert(0,('1','RetroPad'))
            base_device=remap.get(PAD_DEVICE,self.original(False).get('ra.'+PAD_DEVICE,'1'))
            rows.append({'key':'map.'+PAD_DEVICE,'label':'Gamepad type','category':'input',
                         'default':base_device if self.frontend=='retroarch' and base_device in dict(types) else '1',
                         'values':types,'help':'Select the controller connected to port 1. Only devices reported by this core are available.','origin':'remap'})
        if self.system != 'n64':  # Preserve native analog controls and N64 core options.
            base_stick=remap.get(PAD_STICK,'stock')
            rows.append({'key':'map.'+PAD_STICK,'label':'Analog stick to D-pad','category':'input',
                         'default':base_stick if base_stick in STICK_ENV else 'stock',
                         'values':STICK_CHOICES,'help':'Use a stick as the direction buttons. This is separate from forcing a DualShock into analog mode.','origin':'remap'})
        for ident,name in enumerate(PAD_BUTTONS):
            key='input_player1_btn_'+name
            base=remap.get(key,str(ident))
            rows.append({'key':'map.'+key,'label':name.upper()+' button','category':'input',
             'default':base if base in dict(buttons) or base=='-1' else str(ident),'values':buttons+[('-1','Disabled')],
             'help':'Map this RetroPad input to a core button. Hardware hotkeys remain unchanged.','origin':'remap'})
        return rows

    def pce_card_supported(self):
        return bool(self.game and self.system=='pcenginecd' and self.core_id=='mednafen_pce_fast')

    def pce_cards(self):
        """Return ordinary, raw card files from the designated folders, not arbitrary paths."""
        if not self.pce_card_supported(): return {}
        records={}
        for index,folder in enumerate(self.pce_card_roots()):
            try:
                if folder.is_symlink() or folder.parent.is_symlink(): continue
                candidates=sorted(folder.iterdir(),key=lambda p:(p.name.casefold(),p.name))
            except OSError: continue
            for path in candidates:
                if (path.name.startswith('.') or path.suffix.lower() in ('.zip','.7z','.gz','.xz','.rar')
                    or any(ord(c)<32 or 0xd800<=ord(c)<=0xdfff for c in path.name)):
                    continue
                try: st=path.lstat()
                except OSError: continue
                if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= PCE_CARD_LIMIT: continue
                # Store an identifier, never an editable file path, in the game profile.
                token='card:'+digest(str(index)+'/'+path.name)
                label=path.name if index==0 else path.name+' ('+('SD / ' if index>=2 else '')+folder.name+')'
                records[token]=(path,label)
        return records

    def pce_card_roots(self):
        bios=self.data.parent/'bios'
        sd=system_path('/run/sd2/bios')
        # The order is also part of persisted manual choice IDs: do not reorder.
        return (bios/'pcenginecd',bios/'pcecd',sd/'pcenginecd',sd/'pcecd')

    def pce_auto_card(self, cards, original, backend):
        roots=self.pce_card_roots()
        game=Path(self.game)
        sd_roms=Path('/run/sd2/roms')
        if game.is_relative_to(sd_roms) or game.is_relative_to(system_path(sd_roms)):
            roots=roots[2:]+roots[:2]
        base=game.stem
        if not base: return None
        def folded(name):
            return unicodedata.normalize('NFC',name).casefold()
        target=folded(base)
        for root in roots:
            local=[(path,label) for path,label in cards.values() if path.parent==root]
            full=[(path,label) for path,label in local if folded(path.name)==target]
            stems=[(path,label) for path,label in local if folded(path.stem)==target]
            # A card whose complete filename matches also supports extensionless
            # cards and games with a dotted filename. Do not guess if ambiguous.
            for candidates in (full,stems):
                if not candidates: continue
                exact=[c for c in candidates if (c[0].name if candidates is full else c[0].stem)==base]
                return exact[0] if len(exact)==1 else candidates[0] if len(candidates)==1 else None
        # syscard3.pce in a system-specific folder is a fallback for the
        # standard card only. Never guess an arbitrarily named patched card.
        if original.get('core.'+PCE_CORE_BIOS, 'System Card 3') != 'System Card 3':
            return None
        shared=self.pce_shared_root(original,backend)/'syscard3.pce'
        try:
            if shared.is_file() and 0 < shared.stat().st_size <= PCE_CARD_LIMIT and os.access(shared,os.R_OK):
                return None
        except OSError:
            pass
        for root in roots:
            stock=[c for c in cards.values() if c[0].parent==root and folded(c[0].name)=='syscard3.pce']
            exact=next((c for c in stock if c[0].name=='syscard3.pce'),None)
            if exact or len(stock)==1:
                return exact or stock[0]
        return None

    def pce_shared_root(self, original, backend):
        shared=self.data.parent/'bios'
        configured=original.get('ra.system_directory')
        if backend=='retroarch' and configured and Path(configured).is_absolute():
            shared=Path(configured)
            if not shared.is_relative_to(ROOT): shared=system_path(shared)
        return shared

    def pce_card_stage(self, stage, card, original, backend):
        """Snapshot the selected card under the core's stock filename for this launch only."""
        try:
            directory=os.open(card.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                fd=os.open(card.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
                with os.fdopen(fd,'rb') as f:
                    st=os.fstat(f.fileno())
                    if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= PCE_CARD_LIMIT: return None
                    contents=f.read(PCE_CARD_LIMIT+1)
                    if len(contents)!=st.st_size: return None
            finally: os.close(directory)
        except OSError:
            # A removable card can disappear between reading the choice and launch.
            return None
        bios=stage/'pce-cd-bios';bios.mkdir()
        shared=self.pce_shared_root(original,backend)
        try: siblings=list(shared.iterdir())
        except OSError: siblings=[]
        for path in siblings:
            if path.name!='syscard3.pce': (bios/path.name).symlink_to(path)
        (bios/'syscard3.pce').write_bytes(contents)
        return bios

    def pc98_files(self, folder):
        try:
            if folder.is_symlink() or folder.parent.is_symlink(): return {}
            files={}
            for p in sorted(folder.iterdir(), key=lambda p:(p.name != p.name.lower(),p.name)):
                name=p.name.lower()
                if name in PC98_FILES:
                    st=p.lstat()
                    if stat.S_ISREG(st.st_mode) and 0 < st.st_size <= 16*1024*1024:
                        files.setdefault(name,p)
            return files
        except OSError:
            return {}

    def pc98_roots(self):
        return (self.data.parent/'bios'/'np2kai', system_path('/run/sd2/bios/np2kai'))

    @staticmethod
    def pc98_folder_name(name):
        return unicodedata.normalize('NFC',name).casefold()

    def pc98_folders(self, aliases=None):
        if not (self.game and self.system=='pc98' and self.core_id in PC98_CORES): return {}
        groups={}
        game=Path(self.game)
        sd_roms=Path('/run/sd2/roms')
        prefer_sd=game.is_relative_to(sd_roms) or game.is_relative_to(system_path(sd_roms))
        for index,root in enumerate(self.pc98_roots()):
            try:
                if root.is_symlink() or root.parent.is_symlink(): continue
                choices=sorted(root.iterdir(), key=lambda p:(self.pc98_folder_name(p.name),p.name))
            except OSError: continue
            for folder in choices:
                if (folder.name.startswith('.') or any(ord(c)<32 or 0xd800<=ord(c)<=0xdfff for c in folder.name)):
                    continue
                files=self.pc98_files(folder)
                if not files: continue
                token='folder:'+digest(str(index)+'/'+folder.name)
                has_font=any(name in files for name in ('font.bmp','font.rom'))
                rank=(not has_font, index!=int(prefer_sd), folder.name!=game.stem, folder.name)
                groups.setdefault(self.pc98_folder_name(folder.name),[]).append((rank,token,folder))
        found={}
        for name,entries in sorted(groups.items()):
            _,token,folder=min(entries)
            # Same logical folder on both storage devices appears just once. Retain the source
            # marker for an SD-only selection, but not for a group we've collapsed.
            sd_only=folder.parent==self.pc98_roots()[1] and len({p.parent for _,_,p in entries})==1
            found[token]=(folder,folder.name+(' (SD)' if sd_only else ''))
            if aliases is not None:
                for _,old,_folder in entries:
                    aliases[old]=token
        return found

    def pc98_auto_folder(self, folders):
        """Use the same ranked candidate shown in the list, matched to the ROM stem."""
        target=self.pc98_folder_name(Path(self.game).stem)
        return next(((p,label) for p,label in folders.values() if self.pc98_folder_name(p.name)==target),None)

    def pc98_bios_selection(self, defaults, own):
        if PC98_BIOS in own: return own[PC98_BIOS]
        if self.core_id=='kairo98' and self.game:
            legacy=self.scope.parent.parent/'np2kai'/self.scope.name
            try:
                existing=self.profile(legacy).get('values',{}).get(PC98_BIOS)
                if existing is not None: return existing
            except (OSError, ValueError):
                pass
        return defaults.get(PC98_BIOS,'auto')

    def pc98_stage(self, stage, selected):
        # NP2kai always appends /np2kai to the frontend's system directory.
        # A selected font set must never inherit the other font format from defaults.
        common=self.pc98_files(self.pc98_roots()[0])
        files=self.pc98_files(selected) if selected else {}
        if not files and selected: print('PC-98 BIOS folder unavailable; using defaults',file=sys.stderr)
        if any(k in files for k in ('font.bmp','font.rom')):
            common.pop('font.bmp',None)
            common.pop('font.rom',None)
        common.update(files)
        bios=stage/'pc98-bios'
        folder=bios/'np2kai';folder.mkdir(parents=True)
        for name,p in common.items():
            try:
                directory=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
                try:
                    fd=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=directory)
                    with os.fdopen(fd,'rb') as src:
                        st=os.fstat(src.fileno())
                        if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= 16*1024*1024: continue
                        (folder/name).write_bytes(src.read(16*1024*1024))
                finally: os.close(directory)
            except OSError:
                continue
        return bios

    def frontend_options(self):
        def o(key,label,category,base,values,help):
            return {'key':'ra.'+key,'label':label,'category':category,'default':base,
             'values':[[str(v),str(n)] for v,n in values],'help':help,'origin':'frontend'}
        yn=[('false','Off'),('true','On')]
        base=self.original(False)
        def inherit(key,field,default):
            if self.frontend=='bananafront': return self.builtin(field,read_cfg(self.ra/'retroarch.cfg').get(key,default))
            return base.get('ra.'+key,default)
        shaders=[('off','Off'),('sharp','Sharp pixels'),('lcd','LCD'),('crt','CRT')]
        # This image forces SwanStation to Vulkan; the bundled presets are GLSL.
        if self.frontend=='retroarch' and self.core_id=='swanstation': shaders=[('off','Off')]
        common=[
         o('ra_shader','Shader','screen',self.builtin('ra_shader','off'),shaders,'Choose the installed screen effect for this scope.'),
         o('ra_border','Screen border','screen',self.builtin('ra_border','off'),[('off','Off'),('on','On')],'Fill the space around the game with the platform border.'),
         o('video_scale_integer','Integer scaling','screen',inherit('video_scale_integer','video_scale_integer','false'),yn,'Enlarge the picture by whole pixels.'),
         o('audio_latency','Audio latency','audio',inherit('audio_latency','ra_audio_latency','64'),[(v,v+' ms') for v in ['32','64','128']],'Lower values reduce delay but may cause crackling.'),
         o('savestate_auto_save','Save state on exit','run',inherit('savestate_auto_save','savestate_auto_save','false'),yn,'Save an automatic state when this game exits.'),
         o('savestate_auto_load','Load state on start','run',inherit('savestate_auto_load','savestate_auto_save','false'),yn,'Resume from the automatic state on the next start.')]
        if self.pce_card_supported():
            ko=self.args.language=='ko'
            cards=self.pce_cards()
            matched=self.pce_auto_card(cards,self.original(True),self.frontend)
            auto=('자동' if ko else 'Automatic') + (' · '+matched[1] if matched else '')
            common.insert(0,{'key':PCE_CARD,'label':'시스템카드' if ko else 'System Card',
                'category':'run','default':PCE_CARD_AUTO,'origin':'frontend',
                'values':[[PCE_CARD_AUTO,auto],[PCE_CARD_SHARED,'공용 BIOS만' if ko else 'Shared BIOS only']]
                         +[[k,label] for k,(_,label) in cards.items()],
                'help': ('자동은 게임명과 같은 카드를 우선 찾고, 공용 카드가 없으면 시스템 폴더의 syscard3.pce를 찾습니다.'
                         if ko else 'Automatic prefers a game-named card, then checks the system folders when the shared System Card 3 is missing.')})
        if self.system=='pc98' and (self.core_id=='kairo98' or (self.game and self.core_id=='np2kai')):
            ko=self.args.language=='ko'
            folders=self.pc98_folders()
            matched=self.pc98_auto_folder(folders) if self.game else None
            auto=('자동' if ko else 'Automatic') + (' · '+matched[1] if matched else '')
            common.insert(0,{'key':PC98_BIOS,'label':'BIOS 폴더' if ko else 'BIOS folder',
                'category':'run','default':'auto','origin':'frontend',
                'values':[['auto',auto],[PC98_SHARED,'공용 BIOS만' if ko else 'Shared BIOS only']]
                         +[[k,label] for k,(_,label) in folders.items()],
                'help': ('자동은 확장자를 뺀 게임 파일명과 같은 BIOS 폴더를 씁니다.'
                         if ko else 'Automatic matches the BIOS folder to the game filename without its extension.')})
        image=read_cfg(system_path('/etc/banana/settings.conf'))
        for button in ['l2','r2','l3','r3']:
            key='ra_btn_'+button
            common.append({'key':'job.'+key,'label':button.upper()+' action','category':'input',
             'default':self.global_cfg.get(key+'.'+self.system,image.get(key+'.'+self.system,'game')),
             'values':[[v,n] for v,n in [('game','Game button'),('ff','Fast-forward'),('save','Save state'),('load','Load state'),('menu','Menu'),('pause','Pause'),('screenshot','Screenshot'),('none','Disabled')]],
             'help':'Choose this button action without changing F hotkeys.','origin':'frontend'})
        if self.frontend=='bananafront': return common + self.gamepad_options()
        common += [
         o('video_smooth','Bilinear filtering','screen',base.get('ra.video_smooth','false'),yn,'Smooth fractional enlargement. Off keeps pixels crisp.'),
         o('aspect_ratio_index','Aspect ratio','screen',base.get('ra.aspect_ratio_index','22'),[('22','Core provided'),('0','4:3'),('1','16:9'),('21','Square pixels'),('24','Full screen')],'Choose the game picture shape.'),
         o('video_vsync','VSync','screen',base.get('ra.video_vsync','true'),yn,'Synchronize presentation with the display refresh.'),
         o('audio_sync','Audio synchronization','audio',base.get('ra.audio_sync','true'),yn,'Keep audio timing synchronized with emulation.'),
         o('audio_volume','Game volume','audio',base.get('ra.audio_volume','0.000000'),[(str(v),str(v)+' dB') for v in [-18,-12,-6,0,3]],'Change emulator volume without changing system volume.'),
         o('audio_resampler_quality','Resampler quality','audio',base.get('ra.audio_resampler_quality','2'),[('0','Lowest'),('1','Lower'),('2','Normal'),('3','Higher'),('4','Highest')],'Audio resampling quality; higher values require more CPU.'),
         o('fastforward_ratio','Fast-forward limit','run',base.get('ra.fastforward_ratio','0.000000'),[('0','Unlimited'),('2','2x'),('3','3x'),('4','4x')],'Maximum speed while fast-forward is active.'),
         o('fps_show','Show FPS','run',base.get('ra.fps_show','false'),yn,'Show the emulator frame rate.'),
         o('input_turbo_period','Turbo period','input',base.get('ra.input_turbo_period','6'),[(str(v),str(v)+' frames') for v in [2,4,6,8,12]],'Repeat interval for a turbo-enabled button.')]
        return common + self.gamepad_options()

    def options(self):
        out=self.frontend_options()
        for d in self.meta['options']:
            v=dict(d);v['key']='core.'+d['key'];v['category']='core/'+(d['category'] or self.guess_category(d))
            if d['key'] in FORCE_ANALOG_OPTIONS:
                v.update(category='input',label='Force analog mode',
                         help='Start the supported analog controller in analog mode. Does not change the direction buttons or F hotkeys.')
            v['origin']='core';out.append(v)
        return out

    @staticmethod
    def guess_category(d):
        key=(d['key']+' '+d['label']).lower()
        if 'dipswitch' in key: return 'DIP switches'
        for group,words in [('video',('video','palette','color','colour','filter','crop','overscan','render','dither','resolution','blend')),
          ('audio',('audio','sound','music','spu','volume')),('input',('input','button','controller','pad','mouse','keyboard','sensor','rumble')),
          ('performance',('cpu','clock','frameskip','frame skip','thread','dynarec','drc','jit','latency')),
          ('system',('bios','boot','region','model','system','language','machine'))]:
            if any(w in key for w in words): return group
        return 'other'

    def view(self):
        original=self.original(bool(self.game))
        defaults=self.profile(self.base_scope).get('values',{}) if self.game else {}
        own=self.profile(self.scope).get('values',{})
        platform=self.platform_values()
        if self.game: defaults={**self.managed_platform_values(),**defaults}
        else: own={**{k:v for k,v in platform.items() if not k.startswith('job.')},**own}
        for values in (defaults,own):
            legacy_stick=values.get('ra.'+PAD_STICK)
            if legacy_stick in STICK_ENV:
                values.setdefault('map.'+PAD_STICK,legacy_stick)
        rows=[]
        for d in self.options():
            v=dict(d); k=d['key']
            base=defaults.get(k,original.get(k,d['default']))
            # Legacy Banana presentation settings override the raw RetroArch template.
            if self.frontend=='bananafront' and k in ('ra.audio_latency','ra.video_scale_integer','ra.savestate_auto_save','ra.savestate_auto_load') and k not in defaults:
                base=d['default']
            current=own.get(k,base)
            if k in (PCE_CARD,PC98_BIOS):
                base=PCE_CARD_AUTO
                current=own.get(k,PCE_CARD_AUTO)
                if k==PC98_BIOS and self.core_id=='kairo98' and self.game:
                    base=self.pc98_bios_selection(defaults,{})
                    current=own.get(k,base)
                if k==PC98_BIOS and current not in (PCE_CARD_AUTO,PC98_SHARED):
                    aliases={}
                    self.pc98_folders(aliases)
                    current=aliases.get(current,current)
                # If the file is removed, show the effective default; do not expose the hash.
                if current not in [x[0] for x in d['values']]: current=PCE_CARD_AUTO
            if k.startswith('ra.'):
                for val in [x[0] for x in d['values']]:
                    try:
                        if float(base)==float(val): base=val
                        if float(current)==float(val): current=val
                    except ValueError: pass
            v.update(base=base,current=current,own=k in own)
            if current not in [x[0] for x in v['values']]: v['values']=[*v['values'],[current,current]]
            rows.append(v)
        return {'ok':True,'system':self.system,'core':self.core_id,'name':self.name,'frontend':self.frontend,
         'game':self.game,'scope':str(self.scope),'options':rows,'categories':self.meta['categories'],
         'modified':len(own),'version':self.meta.get('version','')}

    def edit(self,key=None,value=None,reset=False,changes=None):
        changes=({key:value} if key is not None else {}) if changes is None else changes
        if not isinstance(changes,dict) or not isinstance(reset,bool): raise ValueError('Invalid settings batch')
        allowed={o['key']:o for o in self.options()}
        for k,v in changes.items():
            if k not in allowed: raise ValueError('This core or frontend does not provide that option')
            if v is not None and (not isinstance(v,str) or v not in [x[0] for x in allowed[k]['values']]):
                raise ValueError('Invalid option value')
        self.scope.parent.mkdir(parents=True,exist_ok=True)
        self.store.mkdir(parents=True,exist_ok=True)
        with edit_transaction(self) as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            d=self.profile(self.scope) or {'version':VERSION,'system':self.system,'core':self.core_id,'game':self.game,'values':{}}
            if reset:
                d['values']={}
                d['frontend']=[]
                if not self.game:
                    patch_cfg(self.data/'emulator-defaults.conf',{self.system+'.'+LEGACY.get(o['key'],o['key'][3:]):None for o in self.frontend_options() if o['key'].startswith('ra.')})
            for key,value in changes.items():
                if not self.game and key.startswith('ra.'):
                    field=LEGACY.get(key,key[3:])
                    v={'true':'on','false':'off'}.get(value,value) if field=='ra_vsync' else value
                    patch_cfg(self.data/'emulator-defaults.conf',{self.system+'.'+field:v})
                    d['values'].pop(key,None)
                elif value is None or (key in (PCE_CARD,PC98_BIOS) and value==PCE_CARD_AUTO):
                    d['values'].pop(key,None)
                    if key=='map.'+PAD_STICK:
                        d['values'].pop('ra.'+PAD_STICK,None)
                else:
                    d['values'][key]=value
                if not self.game and key.startswith('ra.'):
                    managed=set(d.get('frontend',[]))
                    if value is None: managed.discard(key)
                    else: managed.add(key)
                    d['frontend']=sorted(managed)
            atomic_json(self.scope,d)
            self.emu=read_cfg(self.data/'emulator-defaults.conf')
            self.global_cfg=read_cfg(system_path('/etc/banana/settings.conf'))
            self.global_cfg.update(read_cfg(self.data/'settings.conf'))
        return self.view()

    def prepare(self,run,backend):
        defaults={**self.managed_platform_values(),**self.profile(self.base_scope).get('values',{})}
        own=self.profile(self.scope).get('values',{}) if self.game else {}
        allowed={o['key']:o for o in self.options()}
        swan=(backend=='retroarch' and self.system=='psx' and self.core_id=='swanstation')
        values={}
        for profile in [defaults,own]:
            profile=dict(profile)
            legacy_stick=profile.get('ra.'+PAD_STICK)
            if legacy_stick in STICK_ENV:
                profile.setdefault('map.'+PAD_STICK,legacy_stick)
            for k,v in profile.items():
                if k in allowed and v in [x[0] for x in allowed[k]['values']]: values[k]=v
        # The selected card can only come from this ROM's own settings.
        values.pop(PCE_CARD,None)
        chosen=None
        if self.pce_card_supported():
            cards=self.pce_cards()
            selection=own.get(PCE_CARD)
            if selection!=PCE_CARD_SHARED:
                effective=self.original(True)
                if 'core.'+PCE_CORE_BIOS in values:
                    effective['core.'+PCE_CORE_BIOS]=values['core.'+PCE_CORE_BIOS]
                chosen=cards.get(selection) or self.pce_auto_card(cards,effective,backend)
        values.pop(PC98_BIOS,None)
        is_pc98=self.system=='pc98' and self.core_id in PC98_CORES
        chosen98=None
        if is_pc98:
            aliases={}
            folders=self.pc98_folders(aliases)
            selection=self.pc98_bios_selection(defaults,own)
            if selection!=PC98_SHARED:
                chosen98=folders.get(aliases.get(selection,selection)) or self.pc98_auto_folder(folders)
        if not values and chosen is None and not (is_pc98 or swan or self.parallel_gles()): return {'ok':True,'active':False}
        run=Path(run);run.mkdir(parents=True,exist_ok=True)
        stage=Path(tempfile.mkdtemp(prefix='ra-profile-',dir=run))
        config=stage/'config';config.mkdir()
        # Preserve all native override/shader/remap paths via links; replace only files
        # for this launch in the new tree. Never follow a link when writing an overlay.
        if self.config.exists():
            for p in self.config.iterdir():
                if p.name not in (self.name,'remaps'): (config/p.name).symlink_to(p, target_is_directory=p.is_dir())
        cdir=config/self.name;cdir.mkdir()
        source=self.config/self.name
        if source.exists():
            for p in source.iterdir(): (cdir/p.name).symlink_to(p,target_is_directory=p.is_dir())
        original=self.original(True)
        core={k[5:]:v for k,v in original.items() if k.startswith('core.')}
        core.update({k[5:]:v for k,v in values.items() if k.startswith('core.')})
        self.normalize_parallel_plugin(core)
        bios=self.pce_card_stage(stage,chosen[0],original,backend) if chosen else None
        if bios: core[PCE_CORE_BIOS]='System Card 3'
        if is_pc98: bios=self.pc98_stage(stage,chosen98[0] if chosen98 else None)
        stem=Path(self.game).stem if self.game else self.name
        write_cfg(cdir/(stem+'.opt'),core)
        write_cfg(cdir/(self.name+'.opt'),core)
        # Both frontends use this native per-core/game .opt directory.
        front={k[3:]:v for k,v in values.items() if k.startswith('ra.') and k not in ('ra.ra_shader','ra.ra_border')}
        if bios: front['system_directory']=str(bios)
        if swan:
            # Use the stock lightweight menu as the fallback. When a leased
            # panel supplies Banana's menu, never open a competing RA menu
            # from an old per-game or directory override.
            front['menu_driver']='rgui'
            if os.environ.get('BANANA_SWAN_MENU')=='1' and os.environ.get('BANANA_DRM_LEASE_FD'):
                front.update(input_menu_toggle_btn='31', input_menu_toggle_axis='nul',
                             input_menu_toggle_mbtn='nul', input_menu_toggle='nul',
                             input_menu_toggle_gamepad_combo='0', input_desktop_menu_toggle='nul',
                             input_desktop_menu_toggle_btn='31', input_desktop_menu_toggle_axis='nul')
        if 'ra.ra_shader' in values:
            shader={'sharp':'interpolation/sharp-bilinear-simple','lcd':'handheld/zfast-lcd','crt':'crt/zfast-crt'}.get(values['ra.ra_shader'])
            front['video_shader_enable']='true' if shader else 'false'
            front['auto_shaders_enable']='false'
            if shader: front['video_shader']=str(system_path('/usr/share/libretro/shaders/glsl')/(shader+'.glslp'))
        front['rgui_config_directory']=str(config)
        front['core_options_path']=str(stage/'core-options.cfg')
        front['config_save_on_exit']='false'
        write_cfg(stage/'core-options.cfg',core)
        native={}
        for n in [self.name,Path(self.game).parent.name if self.game else '',stem]:
            if n: native.update(read_cfg(self.config/self.name/(n+'.cfg')))
        native.update(front)
        if os.environ.get('BANANA_DRM_LEASE_FD'):
            native['video_monitor_index']='1'
            native['stdin_cmd_enable']='true'
        resume=system_path('/run/banana/resume-once')
        if os.environ.get('BANANA_RA_FORCE_LOAD')=='1' or (resume.is_file() and resume.read_text().strip()==self.game):
            native['savestate_auto_load']='true'
            front['savestate_auto_load']='true'
        write_cfg(cdir/(stem+'.cfg'),native)
        maps={k[4:]:v for k,v in values.items() if k.startswith('map.') and v!='stock'}
        remaps=config/'remaps';remaps.mkdir()
        existing=self.config/'remaps'
        if existing.exists():
            for p in existing.iterdir():
                if p.name!=self.name: (remaps/p.name).symlink_to(p,target_is_directory=p.is_dir())
        rdir=remaps/self.name;rdir.mkdir()
        if (existing/self.name).exists():
            for p in (existing/self.name).iterdir(): (rdir/p.name).symlink_to(p)
        if maps:
            rmp={}
            for n in [self.name,Path(self.game).parent.name if self.game else '',stem]:
                if n: rmp.update(read_cfg(existing/self.name/(n+'.rmp')))
            rmp.update(maps);write_cfg(rdir/(stem+'.rmp'),rmp)
        front['input_remapping_directory']=str(remaps)
        front['input_remap_binds_enable']='true'
        write_cfg(stage/'frontend.cfg',front)
        # A shell-sourceable file contains only quoted paths and our validated values.
        shell={'BANANA_RA_PROFILE_ACTIVE':'1','BANANA_RA_PROFILE_CONFIG':str(config),
         'BANANA_RA_PROFILE_APPEND':str(stage/'frontend.cfg')}
        if bios and backend=='bananafront': shell['BANANA_RA_PROFILE_BIOS']=str(bios)
        if backend=='bananafront':
            if any(k.startswith('input_player1_btn_') for k in maps):
                shell['BANANA_RA_GAMEPAD_MAP']=','.join(
                    maps.get('input_player1_btn_'+name,str(ident)) for ident,name in enumerate(PAD_BUTTONS))
            if PAD_DEVICE in maps:
                shell['BANANA_RA_GAMEPAD_TYPE']=maps[PAD_DEVICE]
            if PAD_STICK in maps:
                shell['BANANA_RA_GAMEPAD_ANALOG']=STICK_ENV[maps[PAD_STICK]]
        if backend=='bananafront' and 'ra.video_scale_integer' in values:
            data=stage/'bananafront';data.mkdir()
            src=self.data.parent/'bananafront'
            if src.exists():
                for p in src.iterdir():
                    if p.name!='picture.conf': (data/p.name).symlink_to(p,target_is_directory=p.is_dir())
            picture=read_cfg(src/'picture.conf')
            picture['scale.'+self.system]='integer' if values['ra.video_scale_integer']=='true' else 'fit'
            write_cfg(data/'picture.conf',picture)
            shell['BANANA_RA_PROFILE_BF_DATA']=str(data)
        for k,v in values.items():
            if k.startswith('ra.'): shell['BANANA_RA_'+k[3:].upper()]=v
            elif k.startswith('job.'): shell['BANANA_RA_'+k[4:].upper()]=v
        (stage/'env').write_text(''.join(k+'='+shlex.quote(v)+'\n' for k,v in shell.items()))
        return {'ok':True,'active':True,'env':str(stage/'env'),'stage':str(stage),'frontend':backend}

def parser():
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=['probe','view','set','unset','reset','batch','prepare'])
    p.add_argument('--system',default='');p.add_argument('--core',default='')
    p.add_argument('--game',default='');p.add_argument('--data',default=str(system_path('/data/banana')))
    p.add_argument('--systems',default=str(system_path('/run/banana/systems.conf')))
    p.add_argument('--language',default='ko');p.add_argument('--output',default='')
    p.add_argument('--key',default='');p.add_argument('--value',default='')
    p.add_argument('--edits',default='{}')
    p.add_argument('--run',default=str(system_path('/run/banana')))
    p.add_argument('--frontend',choices=['retroarch','bananafront'],default='retroarch')
    p.add_argument('--shell',action='store_true')
    return p

def main():
    a=parser().parse_args()
    if a.command=='probe': probe(Path(a.core),Path(a.output),a.language,a.game);return 0
    try:
        needed=False
        if a.command=='prepare':
            store=Path(a.data)/'ra-settings'
            game=os.path.normpath(a.game) if a.game else ''
            # Auto BIOS and the bundled ParaLLEl compatibility profile also
            # apply to cards that have never saved a BananaOS profile.
            needed=bool(game) and (
                (a.system=='n64' and a.core=='parallel_n64' and
                 system_path('/usr/lib/libretro/parallel_n64_libretro.so').is_file()) or
                (a.system=='pc98' and a.core in PC98_CORES) or
                (a.system=='pcenginecd' and a.core=='mednafen_pce_fast') or
                (a.system=='psx' and a.core=='swanstation' and a.frontend=='retroarch'))
            profiles=[store/'defaults'/a.system/(a.core+'.json')]
            if game:profiles.append(store/'games'/a.system/a.core/(digest(game)+'.json'))
            for p in profiles:
                if p.is_file() and load_json(p).get('values'):needed=True
            for p in (store/'defaults'/a.system).glob('*.json'):
                try:
                    if load_json(p).get('frontend'):needed=True
                except (OSError,ValueError):
                    if p in profiles:raise
        if a.command=='prepare' and not needed:
            # Unedited scopes retain the original launcher with no core probing or cache work.
            if a.shell: return 0
            print(json.dumps({'ok':True,'active':False}));return 0
        # The actual launcher's backend is authoritative (Auto may have fallen back).
        s=Settings(a)
        if a.command=='prepare': s.frontend=a.frontend
        if a.command=='view': result=s.view()
        elif a.command=='set': result=s.edit(a.key,a.value)
        elif a.command=='unset': result=s.edit(a.key,None)
        elif a.command=='reset': result=s.edit(reset=True)
        elif a.command=='batch':
            edits=json.loads(a.edits)
            if not isinstance(edits,dict) or set(edits)-{'reset','values'}: raise ValueError('Invalid settings batch')
            result=s.edit(reset=edits.get('reset',False),changes=edits.get('values',{}))
        else: result=s.prepare(a.run,a.frontend)
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        result={'ok':False,'error':str(e)}
    if a.shell:
        if result['ok']:
            if result.get('active'): print(result['env'])
        else: print(result['error'],file=sys.stderr)
    elif a.output: atomic_json(Path(a.output),result)
    else: print(json.dumps(result,ensure_ascii=False))
    return 0 if result['ok'] else 1

if __name__=='__main__': sys.exit(main())
