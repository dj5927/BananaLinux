#!/usr/bin/env python3
"""Launch the Nintendo DS core with BananaOS's exclusive, reversible Mali lease."""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from port_gpu import PortGPU

RESTART = 75
STARTUP_VULKAN_FAILED = 76
TRUE = {'1','on','yes','true'}


def ini_graphics(path):
    result = {}
    section = ''
    try:
        with Path(path).open(encoding='utf-8', errors='replace') as f:
            for line in f:
                line=line.strip()
                if line.startswith('[') and line.endswith(']'):
                    section=line[1:-1].strip()
                elif '=' in line and section=='video' and not line.startswith(('#',';')):
                    key,val=line.split('=',1)
                    key=key.strip()
                    if key in ('gpu3d','render_scale','rga_scaling','screen_composition'):
                        result[key]=re.split(r'(?:^|\s)[#;]',val.strip(),maxsplit=1)[0].strip()
    except FileNotFoundError:
        pass
    return result


def settings(config, rom, xdg):
    opts=ini_graphics(config)
    games=Path(xdg)/'dsperate/games'
    # Upstream prioritizes the ROM-specific file after its game-code file.
    # For ZIP it only looks up the filename before boot, matching this switch.
    p=Path(rom)
    if p.suffix.lower()!='.zip':
        with p.open('rb') as f:
            f.seek(12)
            code=f.read(4)
        if len(code)==4:
            key=''.join(chr(n) if 32<=n<127 and n!=47 else '_' for n in code)
            opts.update(ini_graphics(games/(key+'.ini')))
    override=os.environ.get('BANANA_NANODS_PROFILE')
    opts.update(ini_graphics(override or games/(p.stem+'.ini')))
    scale=opts.get('render_scale','2')
    return (opts.get('gpu3d','true').lower() in TRUE,
            scale if scale in ('1','2','3','4','5') else '1',
            opts.get('rga_scaling','true').lower() in TRUE,
            ini_graphics(override or games/(p.stem+'.ini')).get('screen_composition','auto'))


def session(binary, rom, args, config, data='/data', run_dir='/run/banana',
            gpu_factory=PortGPU, spawn=subprocess.Popen):
    stop=False
    child=None
    close_failed=False
    restarts=0
    base=os.environ.copy()
    def info(*values):
        print('Nano DS GPU:',*values,flush=True)
    def handler(sig,frame):
        nonlocal stop
        stop=True
    def execute(use_mali, scale, rga, compatible, fallback=False):
        nonlocal child,close_failed
        gpu=None; gpu_log=None
        with tempfile.TemporaryDirectory(prefix='dscore-display-',dir=run_dir) as tmp:
            ready=Path(tmp)/'ready'
            env=base.copy()
            env.update(BANANA_DSCORE_SUPERVISED='1',DS_GPU3D='1' if use_mali else '0',
                       RGDS_VK_SCALE=scale)
            env.pop('BANANA_NANODS_NATIVE_COMPOSE',None)
            composition = 'compatible' if compatible is True else compatible
            if composition in ('compatible', 'auto'):
                env['BANANA_NANODS_NATIVE_COMPOSE'] = '1' if composition == 'compatible' else 'auto'
            if use_mali:
                info('screen composition:', composition)
            env.pop('BANANA_DSCORE_VK_READY',None)
            env.pop('BANANA_DSCORE_RGA',None)
            if rga:
                env['BANANA_DSCORE_RGA']='1'
                # Load the matching image's module if udev/mdev didn't already.
                try:
                    subprocess.run(['modprobe','rockchip-rga'],timeout=4,check=False)
                except (OSError,subprocess.TimeoutExpired) as e:
                    info('RGA module load:',e)
            env['BANANA_DSCORE_GPU_ACTIVE']='mali' if use_mali else 'fallback' if fallback else 'panfrost'
            try:
                if use_mali:
                    # DSCore opens both KMS/SDL panels itself, then dlopens Vulkan
                    # for offscreen 3D. Preserve BananaOS SDL (like the port path).
                    gpu_log=os.fdopen(os.dup(sys.stderr.fileno()),'wb',buffering=0)
                    gpu=gpu_factory(data,'nanods',info,gpu_log,run_dir=Path(run_dir))
                    gpu.driver='mali'
                    env=gpu.start(env,lambda: stop)
                    env['BANANA_DSCORE_VK_READY']=str(ready)
                    if stop:return 0,False
                    info('launch renderer=Vulkan 3D (libMali)', 'scale='+scale)
                    result=wait_child(env)
                    return result,ready.exists()
                else:
                    if Path('/sys/module/mali_kbase').exists():
                        raise RuntimeError('Mali graphics lease still active')
                    info('launch renderer=Software 3D (Panfrost)')
                    return wait_child(env),False
            except (OSError,RuntimeError,ValueError) as e:
                info(type(e).__name__+':',e)
                return 1,ready.exists()
            finally:
                if child is not None and child.poll() is None:
                    child.terminate()
                    try: child.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
                child=None
                if gpu is not None:
                    try:gpu.close()
                    except (OSError,RuntimeError) as e:
                        close_failed=True
                        info('driver restore failed:',e)
                if gpu_log is not None:gpu_log.close()
    def wait_child(env):
        nonlocal child
        child=spawn([binary,rom,*args],env=env)
        while not stop:
            code=child.poll()
            if code is not None:return code
            time.sleep(.1)
        return 0
    prev={sig:signal.signal(sig,handler) for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
    try:
        Path(run_dir).mkdir(parents=True,exist_ok=True)
        while not stop:
            mali,scale,rga,compatible=settings(config,rom,base.get('XDG_CONFIG_HOME',str(Path(config).parent.parent)))
            rc,ready=execute(mali,scale,rga,compatible)
            if close_failed:return 1
            if stop:return 0
            if mali and rc not in (0,RESTART) and (rc==STARTUP_VULKAN_FAILED or not ready):
                info('Vulkan startup failed; trying software after driver restore')
                rc,_=execute(False,'1',rga,True,fallback=True)
            if rc!=RESTART:return rc if rc>=0 else 128-rc
            restarts+=1
            if restarts>64:return 1
        return 0
    finally:
        for sig,fn in prev.items():signal.signal(sig,fn)


if __name__=='__main__':
    if len(sys.argv)<5:sys.exit(2)
    sys.exit(session(*sys.argv[1:3],sys.argv[4:],sys.argv[3],run_dir=os.environ.get('BANANA_DSCORE_RUN','/run/banana')))
