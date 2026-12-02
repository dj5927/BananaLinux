#!/usr/bin/env python3
"""Run actual DSCore audio and paired-present regressions: SOURCE_DSCORE WORK_DIR.

SOURCE_DSCORE is the patched repository's dscore directory. Requires g++,
SDL2 development headers, and optionally aarch64-linux-gnu-g++/qemu-aarch64.
The full retained QA runners, results and both-board integration logs are
included in the corresponding-source test archive.
"""
import pathlib,subprocess,sys,shutil
source=pathlib.Path(sys.argv[1]).resolve()/'src/frontend/sdl'
work=pathlib.Path(sys.argv[2]).resolve();work.mkdir(parents=True,exist_ok=True)
tests=pathlib.Path(__file__).parent
text=(source/'display.cpp').read_text()
begin=text.index('bool Display::draw_async(');end=text.index('\nbool Display::draw_renderer_async(',begin)
driver=(tests/'dscore-ff-present-driver.cpp.in').read_text().replace('// INSERT_ACTUAL_DRAW_ASYNC',text[begin:end])
(work/'present.cpp').write_text(driver)
for compiler,runner in [('g++',[]),('aarch64-linux-gnu-g++',['qemu-aarch64','-L','/usr/aarch64-linux-gnu'])]:
 if not shutil.which(compiler) or (runner and not shutil.which(runner[0])):continue
 for name,file in [('present',work/'present.cpp'),('queue',tests/'dscore-ff-queue-test.cpp')]:
  exe=work/(compiler+'-'+name)
  subprocess.run([compiler,'-std=c++17','-O2','-pthread','-I'+str(source),str(file),'-o',str(exe)],check=True)
  subprocess.run([*runner,str(exe)],check=True)
print('DSCore FF paired-present and audio queue regressions passed')
