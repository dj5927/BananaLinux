#!/usr/bin/env python3
"""Browser SD swap guard, using only temporary disposable data and actual wrappers."""
import os, pathlib, subprocess, tempfile
S=pathlib.Path(__file__).resolve().parents[1]/'rootfs/usr/libexec'
with tempfile.TemporaryDirectory() as d:
 r=pathlib.Path(d); data=r/'data'; u=data/'roms/ports/BananaBrowser/userdata';u.mkdir(parents=True)
 home=data/'home';home.mkdir();apps=r/'apps';apps.mkdir();mod=r/'modules';(mod/'panfrost').mkdir(parents=True)
 script=r/'run-store-app'
 t=(S/'banana/run-store-app').read_text()
 script.write_text(t.replace('/data/home',str(home)))
 env={**os.environ,'BANANA_DATA':str(data),'BANANA_SYS_MODULE':str(mod),'BANANA_NOSWAP_BIN':str(S/'banana-noswap')+'/'}
 original=u/'settings.ini';original.write_text('keep=1')
 swap=u/'.banana_swapfile'
 def run(name,body,extra={}):
  p=apps/name;p.write_text('#!/bin/sh\n'+body);return subprocess.run(['sh',str(script),str(p)],env={**env,**extra},timeout=15,capture_output=True)
 swap.write_text('stale')
 a=run('OtherApp.sh','exit 0\n');assert a.returncode==0 and swap.read_text()=='stale'
 print('Other Store app leaves browser data alone: PASS')
 a=run('BananaBrowser.sh',f'test ! -e "{swap}" || exit 11\ndd if=/dev/zero of="{swap}" bs=1K count=1 2>/dev/null && exit 12\nfallocate -l 1K "{swap}" 2>/dev/null && exit 13\ndd if=/dev/zero of="{u}/normal.bin" bs=1K count=1 2>/dev/null || exit 14\ndd if=/dev/zero of="{u}/foo.banana_swapfile" bs=1K count=1 2>/dev/null || exit 15\nexit 0\n',{'BANANA_PROC_SWAPS':str(r/'made-up-swaps')})
 assert a.returncode==0,(a.returncode,a.stderr)
 assert not swap.exists() and (u/'normal.bin').stat().st_size==1024 and (u/'foo.banana_swapfile').stat().st_size==1024 and original.read_text()=='keep=1'
 print('Browser refuses only exact swapfile with or without kernel swap: PASS')
 swap.symlink_to(original)
 a=run('BananaBrowser.sh','exit 0\n');assert swap.is_symlink() and original.read_text()=='keep=1'
 print('Symlink untouched: PASS')
