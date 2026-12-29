#!/usr/bin/python3
"""Run compiled Pocket Native folders as a native BananaOS platform."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import signal
import struct
import subprocess
import sys
import tempfile
import tarfile
import time
import zipfile

class LaunchError(Exception):
    pass

# Keep each compiled game's matching engine, menu, title profiles and power
# helper together. Old folders and new kits can use different code ABIs.
LEGACY_RUNTIME = Path('/usr/lib/banana/3ds-native')
KIT_RUNTIME = Path('/usr/share/pocket-native-banana-menu')
REFRESH_RUNTIME = Path('/usr/lib/banana/3ds-native-066')

def is_kit(platform):
    return platform.name.casefold() == 'pocket-native'

def recomp_abi(path):
    # Read the exported constant from ELF, never dlopen or execute the converted game.
    try:
        size = path.stat().st_size
        with path.open('rb') as f:
            def read_at(off, count):
                if off > size or count > size - off:
                    raise ValueError('truncated ELF')
                f.seek(off)
                result = f.read(count)
                if len(result) != count:
                    raise ValueError('truncated ELF')
                return result

            h = read_at(0, 64)
            if h[:7] != b'\x7fELF\x02\x01\x01' or struct.unpack_from('<HH', h, 16) != (3, 183):
                return None
            shoff = struct.unpack_from('<Q', h, 40)[0]
            shsize, shcount = struct.unpack_from('<HH', h, 58)
            if not shoff or shsize != 64 or not 1 <= shcount <= 4096:
                return None
            fmt = '<IIQQQQIIQQ'
            sections = tuple(struct.iter_unpack(fmt, read_at(shoff, shsize * shcount)))
            for _, typ, _, _, offset, count, link, _, _, width in sections:
                if typ != 11 or link >= len(sections) or width != 24 or count > 16 * 1024 * 1024 or count % 24:
                    continue
                _, stype, _, _, stroff, strlen, *_ = sections[link]
                if stype != 3 or strlen > 4 * 1024 * 1024:
                    continue
                strings = read_at(stroff, strlen)
                name = strings.find(b'\0recomp_abi\0') + 1
                if not name:
                    continue
                for st_name, info, _, section, address, length in struct.iter_unpack('<IBBHQQ', read_at(offset, count)):
                    if st_name != name or info & 15 != 1 or length != 4 or not 0 < section < len(sections):
                        continue
                    _, kind, _, base, start, extent, *_ = sections[section]
                    if kind == 1 and base <= address and address + 4 <= base + extent:
                        return struct.unpack('<I', read_at(start + address - base, 4))[0]
    except (OSError, ValueError, struct.error):
        return None
    return None


def runtime_for(platform, code=None):
    override = os.environ.get('BANANA_NATIVE_RUNTIME')
    if override:
        return Path(override)
    default = KIT_RUNTIME if is_kit(platform) else LEGACY_RUNTIME
    abi = recomp_abi(code) if code is not None else None
    if abi == 8 and os.access(REFRESH_RUNTIME/'pocket-native', os.X_OK):
        return REFRESH_RUNTIME
    if abi == 7 and os.access(KIT_RUNTIME/'pocket-native', os.X_OK):
        return KIT_RUNTIME
    return default

def one_file(folder, wanted):
    matches=[p for p in folder.iterdir() if p.name.casefold()==wanted.casefold()]
    if len(matches)!=1:
        raise LaunchError(wanted+' 파일이 없거나 대소문자가 겹칩니다. 컴파일된 게임 폴더 전체를 복사하세요.')
    path=matches[0]
    if path.is_symlink() or not path.is_file():
        raise LaunchError(wanted+' 파일을 읽을 수 없습니다.')
    return path

def validate_code(path):
    size=path.stat().st_size
    with path.open('rb') as f:
        h=f.read(64)
        if len(h)!=64 or h[:7]!=b'\x7fELF\x02\x01\x01':
            raise LaunchError('title.so가 올바른 64비트 Linux 컴파일 파일이 아닙니다.')
        kind,machine=struct.unpack_from('<HH',h,16)
        if kind!=3 or machine!=183:
            raise LaunchError('이 기기용 ARM64 컴파일 파일이 아닙니다. Linux ARM64로 다시 변환하세요.')
        phoff=struct.unpack_from('<Q',h,32)[0]
        phsize,phcount=struct.unpack_from('<HH',h,54)
        if phsize!=56 or not 1<=phcount<=128 or phoff+phsize*phcount>size:
            raise LaunchError('title.so가 손상되었거나 복사가 끝나지 않았습니다.')
        loads=[];dynamic=None
        f.seek(phoff)
        for _ in range(phcount):
            p=struct.unpack('<IIQQQQQQ',f.read(phsize))
            typ,_,off,vaddr,_,filesz,memsz,_=p
            if off+filesz>size or filesz>memsz:
                raise LaunchError('title.so의 일부가 없습니다. 폴더를 다시 복사하세요.')
            if typ==1:loads.append((vaddr,off,filesz))
            if typ==2:dynamic=(off,filesz)
        if not loads or dynamic is None:
            raise LaunchError('title.so에 실행할 코드가 없습니다.')
        off,length=dynamic
        if length>1024*1024 or length%16:
            raise LaunchError('title.so의 형식이 올바르지 않습니다.')
        f.seek(off);tags=[]
        for _ in range(length//16):
            tag,value=struct.unpack('<qQ',f.read(16))
            if tag==0:break
            tags.append((tag,value))
        strings=next((v for t,v in tags if t==5),None)
        count=next((v for t,v in tags if t==10),0)
        names=[]
        if strings is not None and 0<count<=4*1024*1024:
            for address,start,filesz in loads:
                if address<=strings and strings+count<=address+filesz:
                    f.seek(start+strings-address);table=f.read(count)
                    for tag,value in tags:
                        if tag==1 and value<len(table):
                            names.append(table[value:].split(b'\0',1)[0].decode('ascii','replace'))
                    break
        if any(n in ('libc.so','liblog.so','libandroid.so','libc++_shared.so') for n in names):
            raise LaunchError('Android용 컴파일 파일입니다. Linux ARM64용 폴더를 사용하세요.')
        return names

KIT_LINE = re.compile(r'(?m)^\s*exec\s+"\$\(dirname "\$0"\)/pocket-native/run\.sh"\s+"?([0-9a-fA-F]{16})"?(?=\s|$)')


def kit_game(launcher):
    # A kit launcher is a data record. Never source a user-provided script.
    platform = launcher.parent
    allowed = (platform.name.casefold() == 'pocket native'
               and platform.parent.name.casefold() == '3ds'
               and platform.parent.parent.name.casefold() == 'roms')
    allowed = allowed or any(d.name.casefold() == '3ds_native' for d in platform.parents) or platform.name.casefold() == '3ds_native'
    if not allowed or launcher.is_symlink() or launcher.stat().st_size > 65536:
        raise LaunchError('Pocket Native 변환 키트 폴더를 확인하세요.')
    with launcher.open(encoding='utf-8-sig') as stream:
        records = KIT_LINE.findall(stream.read(65537))
    if len(records) != 1:
        raise LaunchError('Pocket Native 변환 키트의 게임 실행 파일이 아닙니다.')
    kit = platform/'pocket-native'
    games = kit/'games'
    choices = [p for p in games.iterdir() if p.name.casefold() == records[0].casefold()]
    if kit.is_symlink() or games.is_symlink() or len(choices) != 1 or choices[0].is_symlink():
        raise LaunchError('변환된 게임 폴더가 없거나 중복됩니다.')
    return choices[0], kit/'config'


def inspect(path):
    original = Path(path)
    if original.is_symlink():
        raise LaunchError('게임 폴더 또는 실행 파일이 올바르지 않습니다.')
    try:
        folder = original.resolve(strict=True)
    except OSError:
        raise LaunchError('게임 폴더가 없습니다. SD 카드를 확인하세요.')
    if folder.is_file() and folder.suffix.casefold() == '.sh':
        folder, config = kit_game(folder)
        platform = config.parent
    else:
        platform = next((p for p in folder.parents if p.name.casefold() == '3ds_native'), None)
        if platform is None:
            raise LaunchError('변환 키트는 roms/3ds/Pocket Native, 기존 게임 폴더는 roms/3DS_NATIVE에 넣으세요.')
    if not folder.is_dir():
        raise LaunchError('일반 ROM 대신 컴파일된 게임 폴더를 선택하세요.')
    rom=one_file(folder,'game.3ds');code=one_file(folder,'title.so')
    if rom.stat().st_size<0x200:raise LaunchError('game.3ds가 비어 있거나 복사가 끝나지 않았습니다.')
    needed=validate_code(code)
    return folder,platform,rom,code,needed

V070_ARCHIVE = 'pocket-native-handheld-0.7.0-aarch64.zip'
V070_DIGEST = 'd187062a5a536b3c2ded5dbed35c4de49d198a45d24d575f2899e872b3842009'
V070_SIZE = 3670742
V070_LINE = re.compile(r'(?m)^[ \t]*exec[ \t]+(?:bash[ \t]+)?"\$d/engine/run"[ \t]+([0-9A-Fa-f]{16})[ \t\r]*$')

def inspect070(path):
    """Return v0.7 metadata without executing the card launcher or migrating."""
    p = Path(path)
    if p.suffix.casefold() != '.sh' or not p.is_file() or p.is_symlink():
        return None
    p = p.resolve(strict=True)
    shelf = p.parent
    if [x.name.casefold() for x in (shelf, shelf.parent, shelf.parent.parent)] != ['pocket native', '3ds', 'roms']:
        return None
    if p.stat().st_size > 8192:
        return None
    launcher = p.read_text(encoding='utf-8-sig')
    matches = V070_LINE.findall(launcher)
    if not matches:
        return None
    if len(matches) != 1 or KIT_LINE.search(launcher):
        raise LaunchError('Pocket Native 실행 파일에 게임 항목이 중복됩니다.')
    title_id = matches[0]
    games = shelf/'games'
    if games.is_symlink():
        raise LaunchError('Pocket Native games 폴더가 올바르지 않습니다.')
    choices = [x for x in games.iterdir() if x.name.casefold() == title_id.casefold()]
    if len(choices) != 1 or choices[0].is_symlink() or not choices[0].is_dir():
        raise LaunchError('Pocket Native 0.7.0 게임 폴더가 없거나 중복됩니다.')
    game = choices[0]
    code = one_file(game, 'title.so')
    validate_code(code)
    if recomp_abi(code) not in (None, 8, 9):
        raise LaunchError('Pocket Native 0.7.0 키트로 이 게임을 다시 빌드하세요.')
    roms = shelf/'roms'
    if roms.is_symlink() or not roms.is_dir():
        raise LaunchError('Pocket Native roms 폴더가 올바르지 않습니다.')
    rom = one_file(roms, title_id+'.3ds')
    if rom.stat().st_size < 0x200:
        raise LaunchError('원본 게임 파일 복사가 끝나지 않았습니다.')
    canonical_id = rom.stem
    return shelf, canonical_id, game, code, rom

def unpack070(shelf, dest):
    archive = shelf / V070_ARCHIVE
    try:
        with os.fdopen(os.open(archive, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),
                       'rb') as f:
            payload = f.read(V070_SIZE + 1)
    except OSError:
        raise LaunchError('Pocket Native 0.7.0 공식 ARM64 ZIP을 Pocket Native 폴더에 넣어 주세요.')
    if len(payload) != V070_SIZE or hashlib.sha256(payload).hexdigest() != V070_DIGEST:
        raise LaunchError('Pocket Native 0.7.0 공식 ARM64 ZIP이 아니거나 손상됐습니다.')
    # Read the same verified bytes; do not reopen a mutable file on the SD card.
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        for item in z.infolist():
            rel = Path(item.filename)
            if not rel.parts or rel.parts[0] != 'engine' or '..' in rel.parts:
                raise LaunchError('Pocket Native 공식 ZIP 구조가 올바르지 않습니다.')
            if item.is_dir() or rel.name in ('run', 'migrate', '3ds'):
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as f:
                f.write(z.read(item))
            target.chmod(0o700 if rel.name in ('pocket-native','power') else 0o600)
    return dest / 'engine'

BASE_DATA = Path('/data')
FONT_KEY = 'BANANA_3DS_SHARED_FONT'
FONT_OPT_IN = 'BANANA_3DS_UXBX'

def game_font_for_launch(launcher, env, *, data_root=BASE_DATA, helper_dir=None):
    # Only the selected game's stored setting can authorize this runtime
    # override. Do not inherit a stale font request or read one from the kit.
    env.pop(FONT_KEY, None)
    env.pop(FONT_OPT_IN, None)
    if helper_dir is None:
        helper_dir = Path(__file__).resolve().parent
    try:
        opts = runpy.run_path(str(helper_dir/'sa-settings-lizahar.py'))
        if opts['peel_font_choice'](data_root/'banana', Path(launcher)) != 'uxbx':
            return 'default'
        env[FONT_OPT_IN] = '1'
        font = runpy.run_path(str(helper_dir/'peel-3ds'))['installed_uxbx'](data_root)
        if font is not None:
            env[FONT_KEY] = str(font)
            return 'uxbx'
    except (OSError, ValueError, ImportError):
        pass
    return 'uxbx (installed fallback unavailable)' if FONT_OPT_IN in env else 'default'

POCKET_RUNTIMES = (
    ('0.7.5', 'BANANA_NATIVE_RUNTIME_075', Path('/usr/lib/banana/3ds-native-075')),
    ('0.7.1', 'BANANA_NATIVE_RUNTIME_071', Path('/usr/lib/banana/3ds-native-071')),
    ('0.7.0', 'BANANA_NATIVE_RUNTIME_070', Path('/usr/lib/banana/3ds-native-070')),
)


def pocket_runtime():
    # Development/fixture overrides are checked before installed runtimes.
    for version, key, _ in POCKET_RUNTIMES:
        override = os.environ.get(key)
        if override:
            return version, Path(override)
    # 0.7.5 is larger than the original 512MiB rootfs. Provision the
    # exact pinned archive from the retained OTA without touching the user's games.
    try:
        from pocket_native075_runtime import provision
        return '0.7.5', provision()
    except (OSError, ValueError, KeyError, ImportError, RuntimeError, tarfile.TarError) as error:
        print(f'Pocket Native 0.7.5 runtime: {error}', file=sys.stderr)
    for version, _, runtime in POCKET_RUNTIMES:
        binary = runtime/'pocket-native'
        if binary.is_file() and os.access(binary, os.X_OK):
            return version, runtime
    return None


def launch070(item, launcher, forward_child, interrupted):
    # 0.7.1 is compatible with the same compiled game kit. Never retry a
    # failed 0.7.1 game on 0.7.0; the two versions have separate state files.
    selected = pocket_runtime()
    if selected:
        version, runtime = selected
        return run070(item, launcher, runtime, forward_child, interrupted, version=version)
    raise LaunchError('Pocket Native 엔진이 없습니다. BananaOS 업데이트를 확인하세요.')

def pause_language():
    selected = os.environ.get('BANANA_POCKET_UI_LANGUAGE')
    if selected in ('ko', 'en'):
        return selected
    for path in (Path('/data/banana/settings.conf'), Path('/data/settings.conf')):
        try:
            with path.open(encoding='utf-8') as settings:
                for line in settings.read(65536).splitlines():
                    key, eq, value = line.partition('=')
                    if eq and key.strip() == 'language':
                        return 'ko' if value.strip() == 'ko' else 'en'
        except (OSError, UnicodeError):
            pass
    return 'en'

def run070(item, launcher, runtime, forward_child, interrupted, *, version='0.7.0'):
    shelf, title_id, game, code, rom = item
    binary = runtime/'pocket-native'
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise LaunchError(f'Pocket Native {version} 엔진을 실행할 수 없습니다.')
    saves, data, config = shelf/'saves', shelf/'saves'/title_id, shelf/'config'
    for folder in (saves, data, config):
        if folder.is_symlink():
            raise LaunchError('Pocket Native 저장 폴더가 올바르지 않습니다.')
        folder.mkdir(exist_ok=True)
    env = os.environ.copy()
    for key in ('ZAKURO_KMS_SINGLE', 'ZAKURO_PROBE_NO_WATCH'):
        env.pop(key, None)
    env.update(ZAKURO_FAST='1', ZAKURO_KMS='1', ZAKURO_ROOT=str(shelf), ZAKURO_DATA=str(data),
               ZAKURO_KMS_TOP=env.get('BANANA_TOP','DSI-2'), ZAKURO_RECOMPILED=str(code),
               ZAKURO_SHADER_MANIFEST=str(data/'shaders.txt'), ZAKURO_VERTEX_LIST=str(game/'vertex'/'vertex.txt'),
               POCKET_NATIVE_CONFIG=str(config), POCKET_NATIVE_TITLES=str(runtime/'titles'),
               POCKET_NATIVE_POWER=str(runtime/'power'), BANANA_POCKET_PAUSE=pause_language())
    env.pop('BANANA_POCKET_ENGINE_DIR',None)
    if version == '0.7.5':
        env['BANANA_POCKET_ENGINE_DIR']=str(runtime)
    env.setdefault('XDG_RUNTIME_DIR','/run')
    env.setdefault('HOME','/data/home')
    env.setdefault('MESA_SHADER_CACHE_DIR','/data/cache/pocket-native/mesa')
    env.setdefault('MESA_SHADER_CACHE_MAX_SIZE','512M')
    env.setdefault('TERM','linux')
    drops = data/'drops.txt'
    if drops.is_file() and not drops.is_symlink():
        with drops.open(encoding='utf-8') as stream:
            env['ZAKURO_DROP_DRAWS'] = stream.read(65536)
    game_font = game_font_for_launch(launcher, env)
    logpath = data/'log.txt'
    quick_restarts = 0
    try:
        with os.fdopen(os.open(logpath, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644), 'w', encoding='utf-8', buffering=1) as log:
            log.write(f'3DS_NATIVE BananaOS / Pocket Native {version}\n')
            log.write(f'game_font={game_font}\n')
            while not interrupted:
                start = time.monotonic()
                proc = subprocess.Popen([str(binary),str(rom)],cwd=game,env=env,stdout=log,stderr=subprocess.STDOUT)
                forward_child(proc)
                if interrupted and proc.poll() is None:
                    proc.send_signal(interrupted[-1])
                status = proc.wait()
                log.write('exit='+str(status)+'\n')
                if status != 3 or interrupted:
                    break
                quick_restarts = quick_restarts + 1 if time.monotonic()-start<2 else 0
                if quick_restarts>=3:
                    raise LaunchError('게임 재시작이 반복됩니다. saves의 log.txt를 확인하세요.')
            else:
                status = 128+interrupted[-1]
    finally:
        power = runtime/'power'
        if power.is_file() and os.access(power, os.X_OK):
            try:
                subprocess.run([str(power),'normal'],cwd=game,env=env,timeout=5,check=False,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except (OSError,subprocess.TimeoutExpired):
                pass
    if status and not interrupted:
        raise LaunchError(f'Pocket Native {version} 게임을 실행하지 못했습니다. saves의 log.txt를 확인하세요.')
    return 128+interrupted[-1] if interrupted else 0


def report_error(message):
    print('3DS_NATIVE: '+message,file=sys.stderr,flush=True)
    run=Path(os.environ.get('BANANA_NATIVE_RUN','/run/banana'))
    try:
        run.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',prefix='3ds-native-',dir=run,delete=False) as f:
            f.write(message.replace('\n',' ')[:300]+'\n');f.flush();os.fsync(f.fileno());name=f.name
        os.replace(name,run/'3ds-native.error')
    except OSError:pass

def environment(folder,platform,rom,code,runtime,title=None):
    data=folder/'data'
    config=platform/'config' if is_kit(platform) else platform/'.banana'/'config'
    if data.is_symlink() or config.is_symlink():raise LaunchError('게임 저장 폴더가 올바르지 않습니다.')
    data.mkdir(exist_ok=True);config.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy()
    for key in ('ZAKURO_RECOMPILED','ZAKURO_DATA','ZAKURO_KMS_SINGLE','ZAKURO_PROBE_NO_WATCH'):
        env.pop(key,None)
    env.update(ZAKURO_FAST='1',ZAKURO_KMS='1',ZAKURO_DATA=str(data),
               ZAKURO_RECOMPILED=str(code),ZAKURO_SHADER_MANIFEST=str(data/'shaders.txt'),
               ZAKURO_VERTEX_LIST=str(folder/'vertex'/'vertex.txt'),
               POCKET_NATIVE_TITLES=str(runtime/'titles'),POCKET_NATIVE_CONFIG=str(config),
               POCKET_NATIVE_POWER=str(runtime/'power.sh'))
    if is_kit(platform):
        env['ZAKURO_KMS_TOP']=env.get('BANANA_TOP','DSI-2')
        if Path('/run').is_dir():
            env.setdefault('XDG_RUNTIME_DIR','/run')
        env.setdefault('TERM','linux')
        env.setdefault('MESA_SHADER_CACHE_DIR','/data/cache/pocket-native/mesa')
        env.setdefault('MESA_SHADER_CACHE_MAX_SIZE','512M')
    env.setdefault('BANANA_NATIVE_TITLE',title or folder.name)
    drops=data/'drops.txt'
    if drops.is_file():env['ZAKURO_DROP_DRAWS']=drops.read_text(encoding='utf-8')[:65536]
    return env

def protect_low_memory_precache(folder, env):
    # Match BananaLinux v0.6.0's low-memory safeguard without overwriting
    # a user's already set-aside precache list.
    raw = Path('/proc/meminfo').read_text(encoding='ascii')
    found = re.search(r'^MemTotal:\s+(\d+)', raw, flags=re.MULTILINE)
    total = int(found[1]) if found else 0
    source = folder/'vertex'/'precache.txt'
    if env.get('POCKET_NATIVE_PRECACHE') or total >= 2_000_000 or not source.is_file() or source.is_symlink():
        return None
    dest = source.with_name('precache.txt.off')
    if os.path.lexists(dest):
        fd, name = tempfile.mkstemp(prefix='precache.txt.off.', dir=source.parent)
        os.close(fd)
        dest = Path(name)
    source.rename(dest)
    return f'precache set aside ({total} KiB RAM): {dest.name}'


def manager075(forward_child, interrupted):
    version, runtime = pocket_runtime() or (None, None)
    if version != '0.7.5':
        raise LaunchError('Pocket Native 0.7.5 runtime is not installed. Keep the 0.8.0.51 OTA file and retry.')
    # The manager is opt-in. It does not run a migration on launch or replace
    # the engine in an existing game shelf.
    primary = Path('/data/roms/3ds/Pocket Native')
    second = Path('/run/banana/sd2/roms')
    try:
        alt = Path(second.read_text().strip())/'3ds'/'Pocket Native'
    except OSError:
        alt = None
    shelf = Path(os.environ.get('BANANA_NATIVE_MANAGER_SHELF') or
                 (alt if alt is not None and alt.is_dir() and not primary.is_dir() else primary))
    for p in [shelf, shelf/'games', shelf/'roms', shelf/'saves', shelf/'config', shelf/'config'/'manage']:
        if p.is_symlink() or (p.exists() and not p.is_dir()):
            raise LaunchError('Pocket Native manager folder is not a regular directory.')
        p.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for key in ('ZAKURO_KMS_SINGLE','ZAKURO_PROBE_NO_WATCH','ZAKURO_RECOMPILED','ZAKURO_DROP_DRAWS'):
        env.pop(key,None)
    env.update(ZAKURO_FAST='1', ZAKURO_KMS='1', ZAKURO_ROOT=str(shelf),
               ZAKURO_DATA=str(shelf/'config'/'manage'),
               ZAKURO_KMS_TOP=env.get('BANANA_TOP','DSI-2'),
               POCKET_NATIVE_CONFIG=str(shelf/'config'), POCKET_NATIVE_TITLES=str(runtime/'titles'),
               POCKET_NATIVE_POWER=str(runtime/'power'), BANANA_POCKET_PAUSE=pause_language(),
               BANANA_POCKET_ENGINE_DIR=str(runtime))
    env.setdefault('HOME','/data/home')
    env.setdefault('XDG_RUNTIME_DIR','/run')
    env.setdefault('TERM','linux')
    env.setdefault('MESA_SHADER_CACHE_DIR','/data/cache/pocket-native/mesa')
    next_file=runtime/'next'
    try:
        while not interrupted:
            if next_file.is_symlink():
                raise LaunchError('Invalid Pocket Native launch marker.')
            next_file.unlink(missing_ok=True)
            proc=subprocess.Popen([str(runtime/'pocket-native'),'--manage'],
                                  cwd=runtime, env=env)
            forward_child(proc)
            if interrupted and proc.poll() is None:
                proc.send_signal(interrupted[-1])
            status=proc.wait()
            if status != 4 or interrupted:
                return 128+interrupted[-1] if interrupted else status
            if not next_file.is_file() or next_file.is_symlink() or next_file.stat().st_size>64:
                raise LaunchError('Invalid Pocket Native game selection.')
            title=next_file.read_text().strip().casefold()
            next_file.unlink()
            if not re.fullmatch(r'[0-9a-f]{16}',title):
                raise LaunchError('This manager launch type is not supported by BananaOS.')
            selected=None
            for entry in shelf.iterdir():
                if not entry.is_file() or entry.is_symlink() or entry.suffix.casefold()!='.sh':
                    continue
                try:
                    item=inspect070(entry)
                except (OSError,ValueError,LaunchError):
                    continue
                if item is not None and item[1].casefold()==title:
                    if selected is not None:
                        raise LaunchError('Duplicate Pocket Native game launchers.')
                    selected=(entry,item)
            if selected is None:
                raise LaunchError('The selected game has no valid ARM64 game launcher.')
            game_entry,item=selected
            run070(item, str(game_entry), runtime, forward_child, interrupted, version=version)
        return 128+interrupted[-1]
    finally:
        if (runtime/'power').is_file():
            try:
                subprocess.run([str(runtime/'power'),'normal'], cwd=runtime, env=env,
                               timeout=5, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except (OSError,subprocess.TimeoutExpired):
                pass

def main(argv):
    if len(argv)!=1:
        report_error('컴파일된 게임 폴더를 선택하세요.');return 64
    child=None
    interrupted=[]
    def forward(sig,frame):
        interrupted.append(sig)
        if child is not None and child.poll() is None:child.send_signal(sig)
    for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,forward)
    def register_child(proc):
        nonlocal child
        child = proc
    try:
        if argv[0]=="--manage":
            return manager075(register_child, interrupted)
        v070 = inspect070(argv[0])
        if v070 is not None:
            return launch070(v070, argv[0], register_child, interrupted)
        raise LaunchError('Pocket Native 0.7.0용 Linux ARM64 게임을 roms/3ds/Pocket Native에 넣으세요. 기존 세이브 파일은 변경하지 않았습니다.')
    except (LaunchError,OSError,ValueError) as error:
        report_error(str(error));return 1

if __name__=='__main__':sys.exit(main(sys.argv[1:]))
