import os, pathlib, shutil, subprocess, tempfile
SOURCE=pathlib.Path(__file__).resolve().parents[2]/"system/rootfs/usr/libexec/banana"
def qa():
  with tempfile.TemporaryDirectory(prefix="easyrpg-gbk-qa-") as td:
    root=pathlib.Path(td)
    launcher=root/'launcher'
    launcher.mkdir()
    for name in ('run-rpg','emulator-defaults'):
      shutil.copy2(SOURCE/name, launcher/name)
    data=root/'data'
    (data/'banana').mkdir(parents=True)
    runtime=root/'runtime'
    for system, exe in (('easyrpg','easyrpg-player'),('mkxp','mkxp-z')):
      path=runtime/system/exe
      path.parent.mkdir(parents=True)
      path.write_text('#!/bin/sh\nprintf "text=%s\\nfilename=%s\\n" "$BANANA_RPG_ENCODING" "$BANANA_RPG_FILENAME_ENCODING" > "$QA_RECEIPT"\nprintf "%s\\n" "$@" >> "$QA_RECEIPT"\n')
      path.chmod(0o755)
    # Main launcher delegates MKXP to supervisor; fixture observes only exported
    # values, never executes an actual game or mutates existing configuration.
    supervisor=launcher/'mkxp-supervisor.py'
    supervisor.write_text('import os,pathlib\npathlib.Path(os.environ["QA_RECEIPT"]).write_text("text="+os.environ["BANANA_RPG_ENCODING"]+"\\nfilename="+os.environ["BANANA_RPG_FILENAME_ENCODING"]+"\\n")\n')
    game=root/'game'
    game.mkdir()
    (game/'RPG_RT.ldb').write_bytes(b'test')
    (game/'Game.ini').write_bytes(b'test')
    env=dict(PATH=os.environ.get('PATH','/usr/bin:/bin'),HOME=str(root),LANG='C.UTF-8',BANANA_RPG_DATA=str(data),BANANA_RPG_RUNTIME=str(runtime),SDL_VIDEODRIVER='dummy',BANANA_RPG_LOG='0',QA_RECEIPT=str(root/'receipt'))
    configs=data/'banana'/'emulator-defaults.conf'
    overrides=data/'banana'/'rpg-per-game.conf'
    def run(sys, text, filename, want_text, want_filename, per_game=None):
      configs.write_text(f'{sys}.encoding = {text}\n{sys}.filename_encoding = {filename}\n')
      key=f'{sys}/{game}'.encode().hex()
      if per_game: overrides.write_text(''.join(f'{key}.{k} = {v}\n' for k,v in per_game.items()))
      else: overrides.write_text('')
      entry=game/('RPG_RT.ldb' if sys=='easyrpg' else 'Game.ini')
      result=subprocess.run([str(launcher/'run-rpg'),sys,str(entry)],env=env,capture_output=True,text=True)
      assert result.returncode==0,(result.returncode,result.stdout,result.stderr)
      lines=(root/'receipt').read_text().splitlines()
      assert lines[:2]==[f'text={want_text}',f'filename={want_filename}'], lines
      if sys=='easyrpg':
        ix=lines.index('--encoding') if '--encoding' in lines else None
        assert (lines[ix+1] if ix is not None else '')==want_text,lines
    run('easyrpg','936','936','936','GBK')
    run('easyrpg','936','inherit','936','GBK')
    run('easyrpg','936','auto','936','')
    run('easyrpg','949','936','949','GBK')
    run('easyrpg','932','auto','932','')
    run('easyrpg','949','inherit','949','949')
    run('easyrpg','65001','inherit','65001','65001')
    run('easyrpg','auto','auto','','')
    run('easyrpg','999','999','','')
    run('easyrpg','949','949','936','GBK',{'encoding':'936','filename_encoding':'936'})
    run('easyrpg','936','936','932','932',{'encoding':'932','filename_encoding':'932'})
    run('mkxp','936','936','','')
    run('mkxp','949','936','949','949')
    run('mkxp','932','inherit','932','932')
    print('Actual run-rpg entrypoint 14 scenarios PASS')
if __name__=='__main__':qa()
