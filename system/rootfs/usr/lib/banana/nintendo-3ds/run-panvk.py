#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run exclusively on PanVK with the original failure diagnostics."""
import configparser
import hashlib
import re
import runpy
from contextlib import ExitStack
import os
import signal
import fcntl
import subprocess
import sys
import time
from pathlib import Path

cancel = False
def on_signal(_signum, _frame):
    global cancel
    cancel = True
def log(msg):
    print(f'SKULL SA: {msg}', file=sys.stderr, flush=True)
def report_child(child):
    rc = child.returncode if child.returncode is not None else 143
    if rc < 0:
        try:
            reason = signal.Signals(-rc).name
        except ValueError:
            reason = str(-rc)
        log(f'emulator terminated by {reason} ({rc})')
    else:
        log(f'emulator exit code={rc}')
    return rc
def describe_crash(text, maps):
    matches=re.findall(r'Unhandled SIG[A-Z]+ at pc (0x[0-9a-fA-F]+)',text)
    if not matches:
        return ''
    pc=int(matches[-1],16)
    for line in maps.splitlines():
        fields=line.split(None,5)
        if len(fields)<5:
            continue
        try:
            first,last=(int(x,16) for x in fields[0].split('-'))
            offset=int(fields[2],16)
        except ValueError:
            continue
        if first<=pc<last:
            filename=fields[5] if len(fields)>5 else '[anonymous]'
            return f'crash PC={pc:#x} module={filename} file_offset={offset+pc-first:#x}'
    return f'crash PC={pc:#x} (mapping unavailable)'
def append_failure_details():
    directory=os.environ.get('SKULL_SA_DIAG_DIR')
    source=os.environ.get('SKULL_SA_LOG_FILE')
    if not directory or not source:
        return
    try:
        sys.stderr.flush()
        text=Path(source).read_text(errors='replace')
        root=Path(directory)
        maps=root/'vulkan-maps.txt'
        description=describe_crash(text,maps.read_text(errors='replace') if maps.is_file() else '')
        if description:
            log(description)
        stage=root/'vulkan-stage.txt'
        if stage.is_file():
            log('last Vulkan stage='+stage.read_text(errors='replace').strip())
        if len(sys.argv)>=4:
            app = Path(sys.argv[-1])
            core = app/('engine/log/azahar_log.txt' if app.name == 'azahar' else 'Azahar/log/azahar_log.txt')
            if core.is_file():
                log('--- emulator core log (tail) ---')
                print(core.read_text(errors='replace')[-32768:],file=sys.stderr,flush=True)
        binary=Path(sys.argv[1])
        if binary.is_file():
            digest=hashlib.sha256()
            with binary.open('rb') as f:
                for chunk in iter(lambda:f.read(131072),b''):
                    digest.update(chunk)
            log('executed binary SHA256='+digest.hexdigest())
    except OSError as e:
        log('Cannot append failure details: '+str(e))
def save_log(rc):
    directory = os.environ.get('SKULL_SA_DIAG_DIR')
    source = os.environ.get('SKULL_SA_LOG_FILE')
    if not directory or not source:
        return
    try:
        sys.stderr.flush()
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        data = Path(source).read_bytes()[-2*1024*1024:]
        pending = root/'last-launch.log.tmp'
        pending.write_bytes(data)
        os.replace(pending, root/'last-launch.log')
        if rc not in (0, 143):
            failed = root/'last-failed-launch.log.tmp'
            failed.write_bytes(data)
            os.replace(failed, root/'last-failed-launch.log')
    except OSError as e:
        log(f'Cannot preserve launch log: {e}')

LOCK = Path('/run/banana/easyemu-gpu.lock')
DRM = Path('/sys/class/drm')
DEV = Path('/dev/dri')
DRIVER_SHA = {'panvk_icd.json': '3a7c2c7f96f0c722eba8a02c11368aa94863862f3506561d3759db66508709ee', 'libvulkan.so.1': '1384294a60185c780fb324dfa87fc3367bdd6e4f71a8307a52c329ca2bcafe0a', 'libudev.so.1': '00ba2f52e47dfbdd63b0ddcac557f0086df961ba6ac60ec44820fd1d7908a0f1', 'libcap.so.2': '1b6d3932cf8b60b2f27f80cdd26d9a296b8a9608fc02b4eccb8fb2fdab73fea2', 'libvulkan_panfrost.so': 'f5ffb3841fde8c23d2b2fcaf657abd8166d6731681ebe018bdda4728dbac7997', 'libvulkan.so': '1384294a60185c780fb324dfa87fc3367bdd6e4f71a8307a52c329ca2bcafe0a'}

def panfrost_ready(drm=DRM, dev=DEV):
    for node in drm.glob('renderD*'):
        driver = node / 'device/driver'
        if driver.is_symlink() and driver.resolve().name == 'panfrost' and (dev/node.name).exists():
            return True
    return False

def panvk_environment(parent, driver):
    for n, expected in DRIVER_SHA.items():
        p = driver/n
        with p.open('rb') as f:
            found = hashlib.file_digest(f, 'sha256').hexdigest()
        if found != expected:
            raise RuntimeError(f'PanVK file checksum mismatch: {n}')
    clean = {k:v for k,v in parent.items() if k not in {
        'LD_LIBRARY_PATH', 'LD_PRELOAD', 'LD_AUDIT', 'VK_ICD_FILENAMES',
        'VK_DRIVER_FILES', 'VK_ADD_DRIVER_FILES', 'VK_LOADER_DRIVERS_SELECT',
        'VK_LOADER_DRIVERS_DISABLE', 'VK_INSTANCE_LAYERS', 'VK_LAYER_PATH',
        'VK_ADD_LAYER_PATH', 'MESA_VK_DEVICE_SELECT', 'DRI_PRIME',
        'SKULL_SA_DRM_ACTIVE',
    }}
    icd = str(driver/'panvk_icd.json')
    clean.update(LD_LIBRARY_PATH=str(driver), VK_DRIVER_FILES=icd, VK_ICD_FILENAMES=icd,
                 PAN_I_WANT_A_BROKEN_VULKAN_DRIVER='1', SKULL_SA_OUTPUT='drm',
                 SKULL_EXPECT_MALI='1', SKULL_SA_GPU_TIMERS='0')
    return clean

# Frontend and launch use one path hash, choice precedence, and compatibility table.
_sa_options = runpy.run_path(str(Path(__file__).resolve().parents[3] /
                                 'libexec/banana/sa-settings-3ds.py'))
rom_profile = _sa_options['rom_profile']

def apply_stability(env, rom, data):
    settings = {'async_shader_compilation': True, 'disk_shader_cache': True,
                'mesa_shader_cache': True, 'use_skip_duplicate_frames': True}
    profile = 'default'
    read_keys = {key:key for key in settings}
    read_keys['use_disk_shader_cache'] = 'disk_shader_cache'
    def read_profile(path, sections):
        config = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(';', '#'))
        result = {}
        try:
            if path.is_file():
                with path.open(encoding='utf-8-sig') as f:
                    config.read_file(f)
        except (OSError, UnicodeError, configparser.Error) as exc:
            log(f'{path.name} not applied: {exc}')
            return result
        for section, label in sections:
            if not config.has_section(section):
                continue
            overrides = {}
            for external, target in read_keys.items():
                if external in config[section]:
                    try:
                        overrides[target] = config.getboolean(section,external)
                    except ValueError:
                        log(f'{path.name} ignored invalid {section}/{external}')
            if overrides:
                result[label] = overrides
        return result
    h = rom_profile(rom)
    env['SKULL_SA_EXPERIMENT_HOST_MMU'] = '0'
    try:
        data_defaults = data.parents[2]/'banana/emulator-defaults.conf' if len(data.parents) > 2 else Path('/data/banana/emulator-defaults.conf')
        defaults = Path(env.get('SKULL_SA_DEFAULTS', str(data_defaults)))
        if env.get('SKULL_SA_LOW_RAM') != '1':
            env['SKULL_SA_EXPERIMENT_HOST_MMU'] = _sa_options['host_memory'](rom, data, defaults)
        env['SKULL_SA_FRAME_PACING'] = _sa_options['frame_pacing'](rom, data, defaults)
        configured_reuse, reuse_safety_default = _sa_options['draw_reuse'](rom, data, defaults)
        if configured_reuse is not None:
            env['BANANA_3DS_LIST_REUSE'] = configured_reuse
        if reuse_safety_default:
            log('title compatibility: draw command reuse defaults to off')
    except (OSError, ValueError) as exc:
        log(f'Draw command reuse setting ignored: {exc}')
    list_reuse = env.get('BANANA_3DS_OPT1') != '0' and env.get('BANANA_3DS_LIST_REUSE') != '0'
    log(f'GPU draw command reuse={int(list_reuse)}')
    # Only consume a portable, explicitly copied settings file. Never touch the reference install.
    stem = Path(rom).stem
    sources = [
        (data/'stability.ini', [('graphics','graphics')]),
        (data/'lizahar-games'/(stem+'.ini'), [('graphics','Lizahar ROM INI')]),
        (data/'stability.ini', [('rom:'+h,h)]),
    ]
    for file, sections in sources:
        for section, values in read_profile(file, sections).items():
            settings.update(values)
            profile = section
    env['SKULL_SA_SKIP_DUPLICATES'] = str(int(settings['use_skip_duplicate_frames']))
    env['SKULL_SA_ASYNC_SHADER'] = str(int(settings['async_shader_compilation']))
    env['SKULL_SA_DISK_SHADER_CACHE'] = str(int(settings['disk_shader_cache']))
    env.pop('MESA_SHADER_CACHE_DIR',None)
    env.pop('MESA_SHADER_CACHE_DISABLE',None)
    if settings['mesa_shader_cache']:
        path = data/'cache/panvk-mesa-v1'
        try:
            path.mkdir(parents=True,exist_ok=True)
            env['MESA_SHADER_CACHE_DIR'] = str(path)
        except OSError as exc:
            log(f'PanVK cache directory unavailable; disabling Mesa disk cache: {exc}')
            settings['mesa_shader_cache'] = False
    if not settings['mesa_shader_cache']:
        env['MESA_SHADER_CACHE_DISABLE'] = 'true'
    log(f'ROM settings key={h}')
    return profile, settings

def lizahar_performance(env, path):
    switches = {'gpu_decoder_thread':'SKULL_LIZAHAR_GPU_THREAD',
                'shader_workers':'SKULL_LIZAHAR_SHADER_WORKERS'}
    values = dict.fromkeys(switches, True)
    cfg = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(';', '#'))
    try:
        if path.is_file():
            with path.open(encoding='utf-8-sig') as f:
                cfg.read_file(f)
    except (OSError, UnicodeError, configparser.Error) as exc:
        log(f'Lizahar performance config ignored: {exc}')
        cfg = configparser.ConfigParser(interpolation=None)
    if cfg.has_section('performance'):
        for key in switches:
            try:
                values[key] = cfg.getboolean('performance',key,fallback=True)
            except ValueError:
                log(f'Lizahar performance config ignored invalid {key}')
    for key, var in switches.items():
        env[var] = str(int(values[key]))
    return values

def main():
    if len(sys.argv) != 4:
        return 64
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, on_signal)
    rc, child, lock = 69, None, None
    paths = ExitStack()
    try:
        lock = LOCK.open('a+b')
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log('GPU is busy; close the other emulator and retry')
            rc = 75
            return rc
        if not panfrost_ready():
            log('Panfrost render device unavailable; leaving the kernel unchanged')
            return rc
        driver = Path(os.environ['SKULL_SA_PANVK_PATH'])
        env = panvk_environment(os.environ, driver)
        ini, settings = apply_stability(env, sys.argv[2], Path(sys.argv[3]))
        perf = lizahar_performance(env, Path(sys.argv[3])/'stability.ini')
        log('Lizahar port: '+', '.join(f'{k}={int(v)}' for k,v in perf.items()))
        log(f'stability profile={ini}; async={env["SKULL_SA_ASYNC_SHADER"]}; '
            f'engine disk cache={env["SKULL_SA_DISK_SHADER_CACHE"]}; '
            f'skip duplicate frames={env["SKULL_SA_SKIP_DUPLICATES"]}; '
            f'Mesa cache={settings["mesa_shader_cache"]}')
        log('graphics driver=panvk (Panfrost; no kernel module switch)')
        log(f'Vulkan ICD={env["VK_DRIVER_FILES"]}; output=dual DRM')
        if not cancel:
            cmd = sys.argv[1:]
            root = env.get('BANANA_AZAHAR_DATA_ROOT')
            if root:
                storage = runpy.run_path(str(Path(__file__).resolve().parents[3] /
                                             'libexec/banana/azahar-storage.py'))
                _, _, view = paths.enter_context(storage['engine_view'](Path(root)))
                cmd = [*cmd[:2], str(view)]
            child = subprocess.Popen(cmd, env=env)
            while child.poll() is None and not cancel:
                time.sleep(.08)
            rc = report_child(child)
            if cancel and child.poll() is None:
                rc = 143
    except (OSError, RuntimeError, ValueError) as e:
        log(str(e))
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(4)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        if lock is not None:
            lock.close()
        log(f'launch result={rc}')
        if child is not None and rc != 0:
            append_failure_details()
        save_log(rc)
        paths.close()
    return rc

if __name__ == '__main__':
    sys.exit(main())
