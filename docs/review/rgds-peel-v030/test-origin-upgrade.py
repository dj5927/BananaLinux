#!/usr/bin/env python3
from pathlib import Path
import hashlib,os,runpy,shutil,subprocess,sys,tempfile
from unittest.mock import patch

archive=Path(sys.argv[1]).resolve(strict=True)
path=Path(__file__).resolve().parent
tree=Path(sys.argv[2]).resolve(strict=True) if len(sys.argv)>2 else path/'tree'
tool=runpy.run_path(str(tree/'system/rootfs/usr/libexec/banana/peel-3ds'))
tool['verify'](archive)
for board in ('rgds','rgds-plus'):
 with tempfile.TemporaryDirectory(prefix='peel-pilot-',dir=path) as t:
  t=Path(t); data=t/'data'; run=t/'run'; run.mkdir()
  base=data/tool['BIN_DIR']; base.mkdir(parents=True)
  orig=data/'saves/3ds/azahar/nand/save.bin'; orig.parent.mkdir(parents=True)
  orig.write_bytes(b'prior save fixture only')
  prior=base/'runtime-v0.2.10'
  prior.mkdir(); (prior/'.banana-ready').write_text(tool['FALLBACKS'][0][1]+'\n')
  for f in tool['CURRENT_REQUIRED']|{'run-peel.banana-pinned'}:
   f=prior/f; f.parent.mkdir(parents=True,exist_ok=True); f.write_text('prior state')
  def network_unavailable(*args,**kwargs):
   raise subprocess.CalledProcessError(7,args[0])
  with patch.object(subprocess,'run',side_effect=network_unavailable):
   assert tool['provision'](data,run,board)==prior
  seed=base/tool['FILE']; seed.write_bytes(b'checksum mismatch synthetic')
  assert tool['provision'](data,run,board)==prior and not tool['app_path'](data).exists()
  seed.unlink()
  if board=="rgds":
   os.link(archive,seed)  # explicit copied ZIP workflow, no duplicate bytes
  else:
   # Exercise the actual HTTPS CLI output handoff with the already verified official
   # file; only network transport is mocked on the second board.
   def upstream(args,**kwargs):
    assert args[-1]==tool['URL'] and '--proto-redir' in args and str(tool['SIZE']) in args
    os.link(archive,args[args.index('--output')+1])
   with patch.object(subprocess,'run',side_effect=upstream):
    assert tool['installed'](tool['provision'](data,run,board))
  app=tool['provision'](data,run,board)
  assert tool['installed'](app) and tool['installed_app'](data,app)==app
  assert prior.is_dir() and tool['installed_app'](data,prior)==prior
  assert orig.read_bytes()==b'prior save fixture only'
  assert (app/'VERSION').read_text().strip()=='0.3.0'
  assert (app/'runtime/azahar_libretro.so').stat().st_size==32331656
  for f in ('runtime/vulkan.sh','runtime/vulkan','runtime/azahar_vulkan_libretro.so'):
   assert not (app/f).exists()
  launched=(app/'run-peel.banana-pinned').read_text()
  assert 'legacy/save' not in launched and 'add_override citra_use_virtual_sd enabled' in launched
  assert 'if false; then # integrated RG DS trial uses OpenGL only' in launched
  subprocess.run(['sh','-n',app/'run-peel.banana-pinned'],check=True)
  p=subprocess.run([sys.executable,'-B',app/'update.py','check'],capture_output=True,text=True,check=True)
  assert p.stdout.strip()=='current v0.3.0'
  for unsupported in ('duolite','other',''):
   try:tool['provision'](data,run,unsupported)
   except OSError as e:assert 'RG DS family' in str(e)
   else:raise AssertionError('unsupported board')
  print(board,'origin payload verified; install/reuse and prior-runtime fallback passed; RG OpenGL only; saves unchanged')
with tempfile.TemporaryDirectory(prefix='peel-stage-',dir=path) as t:
 t=Path(t)
 shutil.copytree(tree/'system/rootfs/usr',t/'usr')
 blocked=subprocess.run([sys.executable,'-B',tree/'tools/stage-peel-offline.py',t,archive],
                        capture_output=True,text=True)
 assert blocked.returncode and "origin-only" in blocked.stderr
 assert not (t/'usr/share/banana/peel3ds').exists()
print('release offline ZIP staging refused')
