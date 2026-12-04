#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""BananaDS gameplay controls and optional fast-forward audio."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
# Same bounded, atomic key/value storage as the other standalone UI.
STORE=runpy.run_path(str(HERE/'sa-settings-duck.py'))
NATIVE='native'
BUTTONS={
    'a':'A','b':'B','x':'X','y':'Y','up':'위','down':'아래','left':'왼쪽','right':'오른쪽',
    'l':'L','r':'R','start':'START','select':'SELECT','l2':'L2','r2':'R2','l3':'L3','r3':'R3',
}
PITCH='kms.ff_pitch'
PITCH_VALUES={'on':'On','off':'Off'}
TARGETS={NATIVE:'기존 값', 'none':'사용 안 함', **dict(list(BUTTONS.items())[:12])}


OPTIONS={**dict.fromkeys(BUTTONS,TARGETS),PITCH:PITCH_VALUES}
DEFAULTS={**dict.fromkeys(BUTTONS,NATIVE),PITCH:'on'}


def settings(args):
    data=args.data
    glob=data/'bananads-pad.conf'
    if args.game:
        if not os.path.isabs(args.game) or any(c in args.game for c in '\r\n\0'):
            raise ValueError('Invalid BananaDS game path')
        key=hashlib.sha256(os.fsencode(os.path.normpath(args.game))).hexdigest()
        scope=data/'bananads-games'/(key+'.conf')
    else:
        scope=glob

    def load(path):
        return {k:v for k,v in STORE['read_conf'](path).items() if k in OPTIONS and v in OPTIONS[k]}

    if args.command=='batch':
        batch=json.loads(args.edits)
        if not isinstance(batch,dict) or set(batch)-{'reset','values'}:
            raise ValueError('Invalid settings batch')
        changes=batch.get('values', {})
        reset=batch.get('reset',False)
        if not isinstance(changes,dict) or not isinstance(reset,bool):
            raise ValueError('Invalid settings batch')
        for k,v in changes.items():
            if k not in OPTIONS or (v is not None and (not isinstance(v,str) or v not in OPTIONS[k])):
                raise ValueError('Unknown BananaDS option or value')
        if reset: changes={**dict.fromkeys(OPTIONS),**changes}
        if changes:
            data.mkdir(parents=True,exist_ok=True)
            with (data/'.bananads-pad.lock').open('ab') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                STORE['patch_conf'](scope,changes)
    base=DEFAULTS.copy()
    inherited=load(glob) if args.game else {}
    base.update(inherited)
    own=load(scope)
    rows=[{'key':k,'label':label+' 버튼','category':'input','default':NATIVE,
           'base':base[k],'current':own.get(k,base[k]),'own':k in own,
           'help':'게임에 전달할 버튼입니다. F 핫키나 메뉴 버튼은 바뀌지 않습니다.',
           'values':list(TARGETS.items())} for k,label in BUTTONS.items()]
    rows.append({'key':PITCH,'label':'Fast-forward sound','category':'audio','default':DEFAULTS[PITCH],
                 'base':base[PITCH],'inherited':PITCH in inherited, 'current':own.get(PITCH,base[PITCH]),'own':PITCH in own,
                 'help':'2배·3배에서만 적용됩니다. 음높이는 유지하지만 음악 진행은 빨라집니다. 게임을 다시 시작해야 적용됩니다.',
                 'values':list(PITCH_VALUES.items())})
    return {'ok':True,'system':'nds','frontend':'standalone','core':'bananads',
            'name':'BananaDS','core_name':'BananaDS','modified':len(own),'options':rows}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=('view','batch','launch','sound'))
    p.add_argument('--system',default='nds',choices=('nds',))
    p.add_argument('--data',type=Path,default=Path('/data/banana'))
    p.add_argument('--game',default='')
    p.add_argument('--edits',default='{}')
    p.add_argument('--value',choices=('inherit','on','off'))
    p.add_argument('--output',type=Path)
    p.add_argument('--core',default='bananads')
    p.add_argument('--systems',default='')
    p.add_argument('--language',default='ko')
    args=p.parse_args(argv)
    try:
        if args.command=='sound':
            if args.value is not None:
                args.command='batch'
                args.edits=json.dumps({'values':{PITCH:None if args.value=='inherit' else args.value}})
            row=settings(args)['options'][-1]
            print(row['current'] if row['own'] else 'inherit',row['base'])
            return 0
        result=settings(args)
        if args.command=='launch':
            rows=result['options']
            env=['BANANADS_INPUT_'+row['key'].upper()+'='+row['current']
                 for row in rows if row['key'] in BUTTONS and row['current']!=NATIVE]
            pitch=rows[-1]
            if pitch['own'] or pitch['inherited']:
                env.append('BANANADS_KMS_FF_PITCH='+pitch['current'])
            print(' '.join(env))
            return 0
    except (OSError,ValueError) as e:
        if args.command=='launch':
            print(str(e),file=sys.stderr);return 1
        result={'ok':False,'error':str(e)}
    out=json.dumps(result,ensure_ascii=False)+'\n'
    if args.output: STORE['write_atomic'](args.output,out.encode('utf-8'))
    else: print(out,end='')
    return 0 if result['ok'] else 1


if __name__=='__main__':
    sys.exit(main())
