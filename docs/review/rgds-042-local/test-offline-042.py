#!/usr/bin/env python3
"""Offline seed behavioral gates for both RG DS boards."""
import hashlib, os, pathlib, runpy, subprocess, tempfile, zipfile
from unittest.mock import patch
P=pathlib.Path('/mnt/g/RGDS-042-20261227/inputs')
S=pathlib.Path('/root/rgds042/source/system/rootfs/usr/libexec/banana')
seed=runpy.run_path(str(S/'seed-bananaplayer-kr.py'))
peel=runpy.run_path(str(S/'peel-3ds'))
z=P/'BananaPlayer_kr-0.9.12.2-Apps-SD.zip'
pz=P/'peel-seed-review'/peel['OFFLINE_FILE']
def forbidden(*a,**k): raise AssertionError("subprocess/network attempted")
for board in ('rgds','rgds-plus'):
 with tempfile.TemporaryDirectory(dir='/root/rgds042/tmp') as tmp:
  r=pathlib.Path(tmp); data=r/'data';data.mkdir();run=r/'run';run.mkdir()
  original=data/'store/apps/bananaplayer';original.mkdir(parents=True);(original/'sentinel').write_text('original')
  assert seed['seed'](data,z)=='installed Korean BananaPlayer 0.9.12.2'
  app=data/seed['APP']
  assert (app/'VERSION').read_text().strip()==seed['VERSION']
  assert (data/seed['TILE']).is_file() and (data/seed['BOX']).is_file()
  assert os.access(app/'launch.sh',os.X_OK) and os.access(app/'bin/banana-player_kr',os.X_OK)
  assert (original/'sentinel').read_text()=='original'
  assert seed['seed'](data,z)=='already seeded'
  save=data/'saves/3ds/azahar/nand/save.bin';save.parent.mkdir(parents=True);save.write_bytes(b'existing in-game save')
  old=data/peel['BIN_DIR']/'runtime-v0.3.0';old.mkdir(parents=True)
  (old/'.banana-ready').write_text(peel['V030_OFFLINE_SHA']+'\n'+peel['RG_OPENGL_RECEIPT']+'\n')
  for n in peel['OFFLINE_REQUIRED']|{'run-peel.banana-pinned'}:
   f=old/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'old runtime sentinel')
  bad=r/'bad.zip';bad.write_bytes(b'wrong')
  with patch.object(subprocess,'run',side_effect=forbidden):
   assert peel['provision'](data,run,board,bad)==old
   new=peel['provision'](data,run,board,pz)
   assert peel['installed'](new) and peel['provision'](data,run,board,pz)==new
   assert (new/'VERSION').read_text().strip()=='0.3.3'
   assert 'requested_renderer=opengl # integrated' in (new/'run-peel.banana-pinned').read_text()
   assert 'managed-by-bananaos-ota' in (new/'update.py').read_text()
   assert not (new/'runtime/vulkan').exists()
   assert (old/'runtime/peel').read_bytes()==b'old runtime sentinel' and save.read_bytes()==b'existing in-game save'
   assert peel['plan'](data)[0][0] == save.parent
   assert peel['installed_app'](data,old)==old
   # Missing seed on fresh card must not fall back to unverified manual package.
   try: peel['provision'](r/'blank',run,board,bad)
   except peel['OfflineSeedUnavailable']:pass
   else: raise AssertionError("bad package accepted")
  for f in [new/'run-peel.banana-pinned',new/'run-peel',app/'launch.sh']:
   subprocess.run(['bash','-n',str(f)],check=True)
  print(board,'Player default tile, Peel offline upgrade/reuse/fallback, saves preserved: PASS',flush=True)
with tempfile.TemporaryDirectory(dir='/root/rgds042/tmp') as tmp:
 r=pathlib.Path(tmp);app=r/seed['APP'];(app/'bin').mkdir(parents=True)
 (app/'launch.sh').write_text('existing'); (app/'bin/banana-player_kr').write_text('existing');(app/'VERSION').write_text('0.9.13')
 assert seed['seed'](r,z)=='existing KR player preserved'
 assert (app/'VERSION').read_text()=='0.9.13' and (app/'launch.sh').read_text()=='existing'
 print('manual newer install preserved: PASS')
with tempfile.TemporaryDirectory(dir='/root/rgds042/tmp') as tmp:
 r=pathlib.Path(tmp); bad=r/'bad.zip';bad.write_bytes(b'wrong')
 try:seed['seed'](r,bad)
 except ValueError:pass
 else:raise AssertionError('corrupt accepted')
 assert not (r/seed['APP']).exists() and not (r/seed['MARKER']).exists()
 print('bad archive rejected: PASS')
