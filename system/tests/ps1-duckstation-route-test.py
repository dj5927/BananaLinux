"""Test actual PS1 launch dispatch with stub engines, never touching /data."""
from pathlib import Path
import os
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / 'rootfs/usr/libexec/banana/run-ps1'
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    for folder in ('data/banana', 'etc/banana', 'usr/lib/banana/duckstation',
                   'usr/lib/libretro', 'usr/libexec/banana'):
        (root / folder).mkdir(parents=True, exist_ok=True)
    launcher_dir = root / 'usr/libexec/banana'
    launcher = launcher_dir / 'run-ps1'
    launcher.write_text(src.read_text().replace('/data/', temp + '/data/')
                        .replace('/usr/', temp + '/usr/')
                        .replace('/etc/', temp + '/etc/'))
    (launcher_dir / 'emulator-defaults').write_text('emu_override() { :; }\n')
    for name in ('run-duckstation', 'run-retroarch'):
        p = launcher_dir / name
        p.write_text('#!/bin/sh\nprintf "<%s>\\n" "$@"\n')
        p.chmod(0o755)
    (root / 'usr/lib/libretro/pcsx_rearmed_libretro.so').touch()
    card = root / 'data/banana/settings.conf'
    stock = root / 'etc/banana/settings.conf'
    rom = 'name with spaces & punctuation.chd'
    def run():
        return subprocess.run(['sh', str(launcher), rom], text=True, capture_output=True)
    stock.write_text('core.psx = duckstation_sa\n')
    out = run()
    assert out.returncode == 69 and 'runtime is missing' in out.stderr and not out.stdout, out
    engine = root / 'usr/lib/banana/duckstation/duckstation-nogui'
    engine.touch()
    out = run()
    assert out.returncode == 69 and 'not executable' in out.stderr, out
    engine.chmod(0o755)
    out = run()
    assert out.returncode == 0 and out.stdout.splitlines() == ['run-ps1: DuckStation SA',f'<{rom}>'], out
    card.write_text('core.psx = pcsx_rearmed\n')
    out = run()
    assert out.returncode == 0 and out.stdout.splitlines() == ['<pcsx_rearmed>', f'<{rom}>'], out
    card.write_text('core.psx = duckstation_sa\n')
    out = run()
    assert out.returncode == 0 and out.stdout.splitlines() == ['run-ps1: DuckStation SA', f'<{rom}>'], out
print('PASS 5 PS1 launch routes')
