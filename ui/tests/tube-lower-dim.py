#!/usr/bin/env python3
"""Extract actual UI policy and run the controller with synthetic backlight files.
Usage: python3 ui/tests/tube-lower-dim.py OUTPUT_DIRECTORY
Requires ARM64 compiler and qemu-aarch64. Never opens the real backlight.
"""
import pathlib, subprocess, sys
root=pathlib.Path(__file__).resolve().parents[2]
out=pathlib.Path(sys.argv[1]).resolve()
out.mkdir(parents=True,exist_ok=True)
s=(root/'ui/src/main.cpp').read_text()
start=s.index('struct BottomIdle\n')
fragment=s[start:s.index('\n};',start)+3]
branch='if (tubePanel && tubePanel->capturing()) bottomIdle.activity(t);\n\t\t\telse bottomIdle.tick(t);'
assert s.count(branch)==1
assert 'bottomIdle.setOwned(panel && gameScreen == 0 && !disp.easyPspDuoLeased(), nowMs());' in s
assert 'rename("/run/banana/game.pid.new", "/run/banana/game.pid")' in s
assert 'unlink("/run/banana/game.pid");' in s
assert '!dimmed && !game && !lid_closed' in (root/'system/bananad/bananad.c').read_text()
(out/'bottom-idle-extracted.hpp').write_text(fragment+'\n')
(out/'tube-dim-branch.hpp').write_text(branch+'\n')
for w,h in ((640,480),(1024,768)):
    d=out/f'{w}x{h}';d.mkdir(exist_ok=True)
    subprocess.run(['aarch64-linux-gnu-g++','-std=c++17','-O2','-pthread','-I'+str(root/'ui/src'),'-I'+str(out),f'-DWIDTH={w}',f'-DHEIGHT={h}',str(root/'ui/tests/tube-lower-dim.cpp'),'-o',str(d/'check')],check=True)
    result=subprocess.run(['qemu-aarch64','-L','/usr/aarch64-linux-gnu',str(d/'check'),str(d)],check=True,capture_output=True,text=True)
    (d/'log').write_text(result.stdout)
    print(f'{w}x{h}: {result.stdout.strip()}')
