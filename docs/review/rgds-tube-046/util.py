#!/usr/bin/env python3
"""Build both RGDS 0.8.0.45 OTA files from exact 0.8.0.44, using reviewed explicit modifications only."""
import hashlib,json,os,shutil,stat,subprocess,sys,tarfile
from pathlib import Path
P=Path('/root/rgds0445-easyrpg-20261229')
OLD=Path('/root/rgds0438-mkxp-only-20261229')
OLDOUT=Path('/mnt/g/RGDS-MKXP-0.8.0.44')
OUT=Path('/mnt/g/RGDS-EasyRPG-0.8.0.45')
NEW='0.8.0.45'
PIN={'rgds':('c6455ca599281d00c735d54db7ab9c0404016205264e7e6f69580d0d6d73ae56','2652ec38caee9e42088ae041303fdc316655541ddbd79c6d5f59041b0b76b01a'),'rgds-plus':('fdd3046086b947678a60c184700b8c312a1c3ed7120e04932f76bcc8a80c2196','b0c67e31a8948a1771b5735b202c568182a4ba8f79ae9aa775386f3c27f248da')}
def h(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*cmd,**kw):return subprocess.run(list(map(str,cmd)),check=True,**kw)
def inv(root):
    out={}
    for p in root.rglob('*'):
        s=p.lstat();v=(stat.S_IMODE(s.st_mode),s.st_uid,s.st_gid)
        x=tuple((n,os.getxattr(p,n,follow_symlinks=False)) for n in sorted(os.listxattr(p,follow_symlinks=False)))
        if p.is_symlink():v=('link',*v,os.readlink(p),x)
        elif p.is_dir():v=('dir',*v,x)
        elif p.is_file():v=('file',*v,h(p),x)
        else:raise RuntimeError(p)
        out[p.relative_to(root).as_posix()]=v
    return out
def delta(a,b):return {k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)}
