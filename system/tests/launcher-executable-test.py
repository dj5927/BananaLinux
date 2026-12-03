"""Verify deployed launcher modes (pass an extracted or staged root)."""
from pathlib import Path
import re
import shlex
import stat
import sys

root = Path(sys.argv[1])
settings = root / 'etc/banana/systems.conf'
commands = {'/usr/libexec/banana/run-bananafront', '/usr/libexec/banana/run-duckstation',
            '/usr/libexec/banana/run-retroarch',
            '/usr/lib/banana/duckstation/duckstation-nogui'}
for cmd in re.findall(r'^\s*run\s*=\s*(.+)$', settings.read_text(), re.MULTILINE):
    argv = shlex.split(cmd)
    if argv and argv[0].startswith('/usr/libexec/banana/'):
        commands.add(argv[0])
for name in sorted(commands):
    path = root / name.lstrip('/')
    assert path.is_file() and path.stat().st_mode & stat.S_IXUSR, f'Not executable: {name}'
print(f'PASS {len(commands)} executable launchers')
