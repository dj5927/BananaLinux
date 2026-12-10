#!/usr/bin/env python3
"""Injected short writes and rename errors must never truncate a DS save."""
import os
from pathlib import Path
import subprocess
import tempfile

SCRIPT = Path(__file__).resolve().parents[1] / "rootfs/usr/libexec/banana/nds-saves"
old = bytes([0x17]) * 8192
new = bytes([0x59]) * 8192

def run(block, fault):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sd = root / "drastic/backup/test.dsv"
        sa = root / "saves/nds/test.sav"
        rom = root / "roms/nds/test.nds"
        for f in (sd, sa, rom):
            f.parent.mkdir(parents=True, exist_ok=True)
        if block == "seed":
            rom.with_suffix(".dsv").write_bytes(new)
        else:
            sd.write_bytes(old if block == "dsv" else new)
            sa.write_bytes(new if block == "dsv" else old)
            target = sd if block == "dsv" else sa
            os.utime(target, (1_000_000, 1_000_000))
        env = dict(os.environ, BANANA_ROOT=str(root))
        if fault:
            binpath = root / "bin"
            binpath.mkdir()
            cmd = binpath / fault
            cmd.write_text("#!/bin/sh\n" + {
                "cat": 'for s; do case "$s" in *.dsv|*.sav) printf x; exit 1;; esac; done\nexec /bin/cat "$@"\n',
                "cp": 'for s; do case "$s" in *.seed.*) printf x > "$s"; exit 1;; esac; done\nexec /bin/cp "$@"\n',
                "mv": 'for s; do case "$s" in *.sav.new|*.dsv.new) exit 1;; esac; done\nexec /bin/mv "$@"\n',
            }[fault])
            cmd.chmod(0o755)
            env["PATH"] = f"{binpath}:{env['PATH']}"
        ret = subprocess.run(["sh", str(SCRIPT), str(rom)], env=env, capture_output=True, text=True)
        if fault:
            assert ret.returncode == 2, (block, fault, ret)
            assert ret.stderr, (block, fault, ret)
            if block == "seed":
                assert not sd.exists() and not sa.exists()
                assert rom.with_suffix(".dsv").read_bytes() == new
            else:
                assert sd.read_bytes() == (old if block == "dsv" else new)
                assert sa.read_bytes() == (new if block == "dsv" else old)
        else:
            assert ret.returncode == 0, (block, ret)
            assert sd.read_bytes() == sa.read_bytes() == new

for side in ("sav", "dsv"):
    run(side, None)
    run(side, "cat")
    run(side, "mv")
run("seed", None)
run("seed", "cp")
print("PASS: DS shared saves, atomic imports, short writes and failed renames")
