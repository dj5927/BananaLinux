#!/usr/bin/env python3
"""PokeDaisy launcher: both board-independent screen paths and second SD marker."""
import os, pathlib, tempfile, subprocess
S=pathlib.Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana/run-pokedaisy'
with tempfile.TemporaryDirectory() as d:
 r=pathlib.Path(d); data=r/'data'; app=data/'store/apps/pokedaisy'; app.mkdir(parents=True); stock=r/'lib-pokedaisy'; stock.mkdir()
 data2=r/'sd2-roms'; (data2/'nds').mkdir(parents=True); (data/'roms/gba').mkdir(parents=True)
 run=r/'run';run.mkdir();(run/'roms').write_text(str(data2)+'\n')
 one=r/'one-panel';one.write_text(f'one_panel_dark() {{ echo dark >> "{r}/panel.log"; }}\none_panel_restore() {{ echo restore >> "{r}/panel.log"; }}\n')
 text=S.read_text().replace('/run/banana/sd2/roms',str(run/'roms')).replace('/usr/libexec/banana/one-panel',str(one)).replace('/usr/lib/pokedaisy',str(stock)).replace('/data/',str(data)+'/')
 script=r/'run-pokedaisy';script.write_text(text)
 executable=app/'pokedaisy-linux'
 def set_app(path,dual):
  p=path/'pokedaisy-linux'
  p.write_text("#!/bin/sh\n"+("# POCKET_SECOND_SCREEN\n" if dual else "")+f'screen=$(printenv "POCKET_SECOND_""SCREEN" || :)\nprintf "%s|%s|%s" "$screen" "$SDL_VIDEODRIVER" "$POCKET_ROM_DIRS" > "{r}/launch.log"\n')
  p.chmod(0o755)
 def launch():
  return subprocess.run(['sh',str(script)],timeout=15,capture_output=True)
 set_app(app,False); a=launch();assert a.returncode==0,(a.returncode,a.stderr)
 assert (r/'panel.log').read_text()=='dark\nrestore\n'
 assert (r/'launch.log').read_text().endswith(str(data/'roms/gba')+':'+str(data2/'nds'))
 print('Single screen + TF2 ROM path: PASS')
 (r/'panel.log').write_text('')
 set_app(app,True);set_app(stock,False)
 a=launch();assert a.returncode==0,(a.returncode,a.stderr)
 assert (r/'panel.log').read_text()=='restore\n'
 assert (r/'launch.log').read_text().startswith('below|offscreen|')
 assert (data/'apps/pokedaisy/saves').is_dir()
 print('New dual-screen Store app preferred, same save path: PASS')
