"""Normalize retired DSCore and Nano DS selections; never open saves, states or profiles."""
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

GLOBAL = re.compile(rb'(?m)^([ \t]*nds_emulator[ \t]*=[ \t]*)(?:dscore|nanods)(?=[ \t\r]*$)')
GAME = re.compile(rb'(?m)^(?![ \t]*[#;])([^\r\n]+[ \t]*=[ \t]*)(?:dscore|nanods)(?=[ \t\r]*$)')

def migrate(path, pattern):
    if not path.is_file():
        return
    original = path.read_bytes()
    updated = pattern.sub(rb'\g<1>bananads', original)
    if original == updated:
        return
    mode = stat.S_IMODE(path.stat().st_mode)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.', delete=False) as out:
        temp = Path(out.name)
        try:
            os.fchmod(out.fileno(), mode)
            out.write(updated)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)

if __name__ == '__main__':
    base = Path(sys.argv[1])
    migrate(base / 'settings.conf', GLOBAL)
    migrate(base / 'nds-per-game.conf', GAME)
