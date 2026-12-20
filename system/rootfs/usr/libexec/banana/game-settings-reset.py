#!/usr/bin/python3
"""Reset one library game's overrides without loading an emulator or a core."""
import argparse,fcntl,hashlib,json,os,re,stat,tempfile,time,uuid
from pathlib import Path
import runpy

LIMIT=8*1024*1024
# Native RetroArch profiles are scoped to display names, not IDs. Only inspect
# known core directories for this platform; custom-core files without a verified
# display name are left alone, while BananaOS profiles can always be reset.
RA_NAMES={
 'gba':{'gpSP','mGBA','BananaGBA','VBA-M','VBA Next','Meteor'},
 'gb':{'Gambatte','mGBA','Gearboy','TGB Dual','TGBDual'},
 'gbc':{'Gambatte','mGBA','Gearboy','TGB Dual','TGBDual'},
 'nes':{'BananaNES','FCEUmm','Nestopia','Mesen','QuickNES'},
 'snes':{'Snes9x','BananaSNES','Snes9x 2010','Snes9x 2005 Plus','Snes9x 2005','Snes9x 2002','bsnes','bsnes-mercury','Mesen-S'},
 'megadrive':{'PicoDrive','Genesis Plus GX','Genesis Plus GX Wide','BlastEm'},
 'dos':{'DOSBox-pure','DOSBox Pure'},
 'c64':{'VICE x64sc','VICE x64','VICE x64 accurate'},
 'pcengine':{'Beetle PCE Fast','Beetle PCE','Mednafen PCE Fast'},
 'pc98':{'Neko Project II kai','Neko Project II Kai','NP2kai','Kairo98'},
 'pcenginecd':{'Beetle PCE Fast','Beetle PCE','Mednafen PCE Fast'},
 'wonderswan':{'Beetle Cygne','Beetle WonderSwan','Mednafen WonderSwan'},
 'wonderswancolor':{'Beetle Cygne','Beetle WonderSwan','Mednafen WonderSwan'},
 'msx':{'blueMSX','fMSX'},
 'ngp':{'Beetle NeoPop','RACE','Mednafen Neo Geo Pocket'},
 'ngpc':{'Beetle NeoPop','RACE','Mednafen Neo Geo Pocket'},
 'zxspectrum':{'Fuse'},
 'psx':{'PCSX-ReARMed','PCSX ReARMed','SwanStation','Beetle PSX','Beetle PSX HW'},
 'n64':{'Mupen64Plus-Next','ParaLLEl N64','ParaLLEl N64 (OpenGL)'},
 'fbneo':{'FinalBurn Neo'},
 'pico-8':{'fake-08','Fake-08','FAKE-08'},
}
DS_ROM={'.nds','.dsi','.ids','.srl','.app','.zip'}
DS_PROFILE_FIELDS=('','-shader','-3d','-res','-mic','-timing','-cpu')

def ds_code(path):
    with path.open('rb') as f:
        f.seek(12)
        code=f.read(4)
    if len(code)!=4:return None
    return ''.join(chr(c) if 32<=c<127 and c!=47 else '_' for c in code)

def digest(s): return hashlib.sha256(os.fsencode(s)).hexdigest()
def fnv(s):
    h=14695981039346656037
    for b in os.fsencode(s):h=((h^b)*1099511628211)&0xffffffffffffffff
    return f'{h:016x}'

class Reset:
    def __init__(self,data,system,game,key='',rom_name=''):
        self.data=Path(data).resolve();self.root=self.data.parent
        if not re.fullmatch(r'[A-Za-z0-9_-]+',system):raise ValueError('Invalid platform')
        if not game or '\x00' in game or '\n' in game:raise ValueError('Invalid game path')
        self.system=system;self.game=os.path.normpath(game);self.rom=Path(game)
        self.name=rom_name or self.rom.name;self.key=key
        self.changes={};self.shared=False;self._library_roots=None
        if Path(self.name).name!=self.name or self.name in ('.','..'):
            raise ValueError('Invalid ROM name')

    def guard(self,p):
        # Check every ancestor, not just the final file. An alias into another
        # game's data is unsafe even when it resolves under the data partition.
        p=Path(p);relative=p.relative_to(self.root);part=self.root
        for name in relative.parts:
            part=part/name
            if part.is_symlink():raise ValueError('Game settings path is not a private data file')

    def read(self,p):
        p=Path(p);self.guard(p)
        if not p.exists():return None
        if not p.is_file() or p.stat().st_size>LIMIT:raise ValueError('Invalid game settings file')
        return p.read_bytes()

    def remove(self,p):
        p=Path(p)
        if self.read(p) is not None:self.changes[p]=None

    def filter_lines(self,p,predicate):
        p=Path(p);old=self.read(p)
        if old is None:return
        lines=old.decode('utf-8',errors='surrogateescape').splitlines(keepends=True)
        kept=[]
        for line in lines:
            field=line.rsplit(' = ',1)[0] if ' = ' in line and not line.startswith('#') else None
            if field is None or not predicate(field):kept.append(line)
        new=''.join(kept).encode('utf-8',errors='surrogateescape')
        if new!=old:self.changes[p]=new

    def section(self,p,section):
        p=Path(p);old=self.read(p)
        if old is None:return
        keep=[];drop=False
        for line in old.decode('utf-8',errors='surrogateescape').splitlines(keepends=True):
            m=re.match(r'\s*\[([^]]+)\]',line)
            if m:drop=m[1].casefold()==section.casefold()
            if not drop:keep.append(line)
        new=''.join(keep).encode('utf-8',errors='surrogateescape')
        if old!=new:self.changes[p]=new

    def roots(self):
        if self._library_roots is not None:return self._library_roots
        # The launcher may select the built-in data card or the removable one.
        # Derive the current library root as well for non-standard mounts.
        paths=[self.root/'roms']
        if self.root==Path('/data'):paths.append(Path('/run/sd2/roms'))
        paths.extend(p for p in self.rom.parents if p.name.casefold()=='roms')
        self._library_roots=list(dict.fromkeys(p.resolve() for p in paths if p.is_dir()))
        return self._library_roots

    def is_shared(self, identity, kind):
        def fail(error):raise error
        scanned=0
        try:
            target=self.rom.resolve()
            roots=self.roots()
            if kind.startswith('nds'):
                folders={'nds'}
                for root in roots:
                    if target.is_relative_to(root):
                        rel=target.relative_to(root)
                        if len(rel.parts)>1:folders.add(rel.parts[0])
                roots=[root/folder for root in roots for folder in folders if (root/folder).is_dir()]
            for root in roots:
                for directory,dirs,files in os.walk(root,followlinks=False,onerror=fail):
                    scanned+=len(dirs)+len(files)
                    if scanned>200000:return True
                    directory=Path(directory)
                    if kind=='ra' and any(d.casefold()==identity for d in dirs):return True
                    for name in files:
                        p=directory/name
                        if kind=='nds-name':
                            if name.casefold()!=identity:continue
                        elif kind=='nds-ini':
                            if p.suffix.casefold() not in DS_ROM:continue
                            if p.stem.casefold()==identity:
                                pass
                            elif len(identity)==4:
                                # A compressed ROM can use the same in-game code,
                                # but UI does not have a code identity for ZIPs.
                                if p.suffix.casefold()=='.zip':return True
                                if (ds_code(p) or '').casefold()!=identity:continue
                            else:continue
                        elif p.stem.casefold()!=identity:continue
                        if p.resolve()!=target:return True
        except OSError:
            return True  # an unreadable library can't establish unique ownership
        return False

    def remove_unique(self,paths,identity,kind):
        candidates=[p for p in paths if self.read(p) is not None]
        if not candidates:return
        if self.is_shared(identity.casefold(),kind):
            self.shared=True;return
        self.changes.update((p,None) for p in candidates)

    def plan(self):
        # Full-path identities; remove every installed/previous core's scope, even
        # malformed JSON or a missing core, without touching platform defaults.
        if self.system in ("nes", "megadrive", "psx", "pc98", "gba"):
            identity=self.system+":"+os.fsencode(self.game).hex()
            self.filter_lines(self.data/"ra-game-cores.conf",lambda k:k==identity)
        if self.system=='gba':
            legacy=self.data/'gba-per-game.conf'
            target=os.fsencode(self.name)
            if any(b' = ' in line and line.rsplit(b' = ',1)[0]==target
                   for line in (self.read(legacy) or b'').splitlines()):
                if self.is_shared(self.name.casefold(),'nds-name'):
                    # Keep a shared legacy row for other copies; this path now follows global.
                    self.shared=True
                    modern=self.data/'ra-game-cores.conf'
                    prior=self.changes.get(modern,self.read(modern)) or b''
                    self.changes[modern]=(prior.rstrip(b'\n')+b'\n' if prior else b'')+os.fsencode(identity)+b' = inherit\n'
                else:
                    self.filter_lines(legacy,lambda k:k==self.name)
        profiles=self.data/'ra-settings/games'/self.system
        self.guard(profiles)
        for p in profiles.glob('*/'+digest(self.game)+'.json'):self.remove(p)
        # A native filename can apply to multiple games or even another folder.
        # Keep shared defaults, unknown core directories, and ambiguous stems.
        if self.system=='pc98':
            self.remove(self.data/'kyuhachix'/'profiles'/(digest(str(self.rom.resolve()))+'.json'))
        if self.system in RA_NAMES:
            conf=self.root/'retroarch/config';stem=self.rom.stem
            paths=[]
            for core in RA_NAMES[self.system]:
                if stem.casefold() in {core.casefold(),self.rom.parent.name.casefold()}:continue
                paths.extend(conf/core/(stem+ext) for ext in ('.cfg','.opt','.glslp','.slangp'))
                paths.append(conf/'remaps'/core/(stem+'.rmp'))
            self.remove_unique(paths,stem,'ra')
        if self.key:
            prefix=os.fsencode(self.key).hex()+'.'
            self.filter_lines(self.data/'rpg-per-game.conf',lambda k:k.startswith(prefix))
        if self.system=='nds':
            self.remove(self.data/'bananads-games'/(digest(self.game)+'.conf'))
            self.remove(self.data/'emulators/nanods/config/dsperate/games'/(digest(os.path.normpath(self.game))+'.ini'))
            self.remove(self.data/'emulators/dscore-0942/profiles'/(digest(os.path.normpath(self.game))+'.json'))
            legacy=[self.data/('nds-per-game'+field+'.conf') for field in DS_PROFILE_FIELDS]
            # Don't scan a large card if there are no matching legacy rows.
            legacy=[p for p in legacy if any(
                line.rsplit(b' = ',1)[0]==os.fsencode(self.name) and b' = ' in line
                for line in (self.read(p) or b'').splitlines())]
            if legacy and self.is_shared(self.name.casefold(),'nds-name'):self.shared=True
            else:
                for p in legacy:self.filter_lines(p,lambda k:k==self.name)
            games=self.data/'emulators/dscore/config/dsperate/games'
            stem=Path(self.name).stem
            self.remove_unique([games/(stem+'.ini')],stem,'nds-ini')
            if self.rom.suffix.casefold()!='.zip' and self.rom.is_file():
                code=ds_code(self.rom)
                if code and code!=stem:self.remove_unique([games/(code+'.ini')],code,'nds-ini')
        if self.system=='psx':
            self.remove(self.data/'duckstation-games'/(digest(self.game)+'.conf'))
        if self.system=='n3ds':
            storage=runpy.run_path(str(Path(__file__).with_name('azahar-storage.py')))
            sa=storage['settings_root'](self.root);ident=fnv(self.game)
            self.remove(sa/'profiles'/(ident+'.conf'))
            self.remove(sa/'profiles'/(ident+'.list-reuse.conf'))
            self.remove_unique([sa/'lizahar-games'/(self.rom.stem+'.ini')],self.rom.stem,'3ds')
            self.section(sa/'stability.ini','rom:'+ident)
        return self.changes

    @staticmethod
    def replace(p,content,mode):
        fd,n=tempfile.mkstemp(prefix='.game-reset-',dir=p.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(content);f.flush();os.fsync(f.fileno())
            os.chmod(n,mode);os.replace(n,p)
        finally:
            if os.path.exists(n):os.unlink(n)

    def commit(self):
        self.data.mkdir(parents=True,exist_ok=True)
        store=self.data/'ra-settings';self.guard(store);store.mkdir(exist_ok=True)
        own_lock=self.data/'.game-settings-reset.lock';ra_lock=store/'.lock'
        self.guard(own_lock);self.guard(ra_lock)
        with own_lock.open('a') as own,ra_lock.open('a') as ra:
            fcntl.flock(own,fcntl.LOCK_EX);fcntl.flock(ra,fcntl.LOCK_EX)
            self.plan()
            if not self.changes:return {'ok':True,'changed':0,'shared':self.shared}
            backup=self.data/'game-settings-backups'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
            self.guard(backup);backup.mkdir(parents=True,mode=0o700)
            originals={};manifest=[]
            # Preserve every original before changing any target; a full disk or
            # unreadable file cannot leave a partially reset scope.
            for i,p in enumerate(self.changes):
                old=self.read(p);mode=stat.S_IMODE(p.stat().st_mode)
                if old is None:raise OSError('Game settings changed during reset')
                originals[p]=(old,mode)
                dest=backup/str(i)
                with dest.open('xb') as f:os.fchmod(f.fileno(),0o600);f.write(old);f.flush();os.fsync(f.fileno())
                manifest.append({'path':str(p),'backup':str(i),'mode':mode,'sha256':hashlib.sha256(old).hexdigest()})
            with (backup/'manifest.json').open('x') as f:
                os.fchmod(f.fileno(),0o600)
                f.write(json.dumps({'game':self.game,'system':self.system,'files':manifest},indent=2)+'\n')
                f.flush();os.fsync(f.fileno())
            changed=[]
            try:
                for p,new in self.changes.items():
                    changed.append(p)
                    if new is None:p.unlink()
                    else:self.replace(p,new,originals[p][1])
            except BaseException:
                for p in reversed(changed):self.replace(p,*originals[p])
                raise
            return {'ok':True,'changed':len(changed),'backup':str(backup),'shared':self.shared}

def main():
    p=argparse.ArgumentParser();p.add_argument('--system',required=True);p.add_argument('--game',required=True)
    p.add_argument('--data',default='/data/banana');p.add_argument('--key',default='');p.add_argument('--rom-name',default='')
    a=p.parse_args()
    try:result=Reset(a.data,a.system,a.game,a.key,a.rom_name).commit()
    except (OSError,ValueError) as e:result={'ok':False,'error':str(e)}
    print(json.dumps(result,ensure_ascii=False));return 0 if result['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
