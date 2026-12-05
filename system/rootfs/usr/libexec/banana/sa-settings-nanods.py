#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse,configparser,fcntl,hashlib,json,os,sys,tempfile
from decimal import Decimal
from pathlib import Path
def config(path):
    c=configparser.ConfigParser(interpolation=None,strict=False,inline_comment_prefixes=('#',';'))
    if path.is_file():c.read(path,encoding='utf-8')
    return c
def profile(data,game):
    b=data/'emulators/nanods/config/dsperate'
    if not game:return b/'dsperate.ini'
    if not os.path.isabs(game) or any(c in game for c in '\r\n\0'):raise ValueError('Invalid NDS game path')
    return b/'games'/(hashlib.sha256(os.fsencode(os.path.normpath(game))).hexdigest()+'.ini')
def atomic(dst,c):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=dst.parent,delete=False) as f:
        p=Path(f.name)
        try:
            c.write(f);f.flush();os.fsync(f.fileno());os.replace(p,dst)
        finally:p.unlink(missing_ok=True)
def catalog():
    names={'true':'켜기','false':'끄기','under':'안쪽','over':'바깥쪽','auto':'자동','adaptive':'적응형',
           'fixed':'고정','sharp_bilinear':'선명한 이중선형','bilinear':'이중선형','nearest':'최근접',
           'off':'끄기','none':'없음','left':'왼쪽','right':'오른쪽'}
    for ln in (Path(os.environ.get('BANANA_NANODS_SHARE','/usr/share/banana/nanods'))/'settings.tsv').read_text(encoding='utf-8').splitlines():
        group,_,k,label,default,kind,help=ln.split('\t')
        if kind.startswith('e:'):values=kind[2:].split('|')
        else:
            lo,hi,step=map(Decimal,kind[2:].split(':'))
            values=[format(lo+i*step,'f') for i in range(int((hi-lo)/step)+1)]
        labels={v:names.get(v,v) for v in values}
        if k=='emu.ff_speed':labels={v:'무제한' if v=='0' else v+'배' for v in values}
        if k=='video.screen_composition':labels={'auto':'자동 (화면 깨짐 방지)','compatible':'호환 합성','enhanced':'고해상도 합성'}
        if k=='video.gpu3d':labels={'false':'소프트웨어','true':'Vulkan (libMali)'}
        if k.startswith('pad.') and k[4:] in ('a','b','x','y','l','r','up','down','left','right','start','select'):
            labels={**labels,**{v:title for v,title in zip(
                ('a','b','x','y','leftshoulder','rightshoulder','+lefttrigger','+righttrigger','dpup','dpdown','dpleft','dpright','start','back','leftstick','rightstick'),
                ('B','A','Y','X','L1','R1','L2','R2','위','아래','왼쪽','오른쪽','START','SELECT','L3','R3')) if v in labels}}
        if k=='user.language':labels=dict(zip(values,['일본어','영어','프랑스어','독일어','이탈리아어','스페인어','한국어','중국어']))
        yield k,dict(key=k,label=label,category=group,default=default,help=help,values=list(labels.items()))
def main():
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=('view','batch','profile'))
    p.add_argument('--system',choices=('nds',),default='nds')
    p.add_argument('--data',type=Path,default=Path('/data/banana'))
    p.add_argument('--game',default='')
    p.add_argument('--edits',default='{}')
    a=p.parse_args();path=profile(a.data,a.game)
    if a.command=='profile':print(path);return
    rows=dict(catalog())
    if not a.game: rows.pop('video.screen_composition',None)
    if a.command=='batch':
        edit=json.loads(a.edits)
        if not isinstance(edit,dict) or set(edit)-{'values','reset'}:raise ValueError('Invalid edit')
        vals=edit.get('values',{}); reset=edit.get('reset',False)
        if not isinstance(vals,dict) or not isinstance(reset,bool):raise ValueError('Invalid edit')
        for k,v in vals.items():
            if k not in rows or (v is not None and (not isinstance(v,str) or v not in dict(rows[k]['values']))):
                raise ValueError('Unknown option or value')
        path.parent.mkdir(parents=True,exist_ok=True)
        with (path.parent/'.nanods.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            c=config(path)
            if reset:c.clear()
            for k,v in vals.items():
                section,opt=k.split('.',1)
                if v is None:
                    if c.has_section(section):c.remove_option(section,opt)
                else:
                    if not c.has_section(section):c.add_section(section)
                    c.set(section,opt,v)
            atomic(path,c)
    g=config(profile(a.data,'')); own=config(path); out=[]
    for k,r in rows.items():
        s,o=k.split('.',1);base=g.get(s,o,fallback=r['default']) if a.game and k!='video.screen_composition' else r['default']
        val=own.get(s,o,fallback=None);out.append(dict(r,base=base,current=val if val is not None else base,own=val is not None))
    n='Nano DS'
    print(json.dumps(dict(ok=True,system='nds',frontend='standalone',core='nanods',name=n,core_name=n,
                         modified=sum(r['own'] for r in out),options=out),ensure_ascii=False))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,configparser.Error) as e:
        print(json.dumps(dict(ok=False,error=str(e)),ensure_ascii=False));sys.exit(1)
