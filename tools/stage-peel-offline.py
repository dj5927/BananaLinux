#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage only the exact cleaned RG DS/Plus offline seed, never the official ZIP."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

if len(sys.argv) != 3:
    raise SystemExit("usage: stage-peel-offline.py ROOTFS_STAGING_DIRECTORY PACKAGE")
root = Path(sys.argv[1]).resolve(strict=True)
source = Path(sys.argv[2]).resolve(strict=True)
launcher = root / "usr/libexec/banana/peel-3ds"
integration = runpy.run_path(str(launcher))
boardpath=root/"etc/banana/board"
if not boardpath.is_file() or boardpath.read_text().strip() not in {"rgds","rgds-plus"}:
    raise SystemExit("This offline Peel seed may only be staged in an RG DS or RG DS Plus root.")
integration["verify_offline"](source)
dest = root / integration["BUNDLED"].relative_to("/")
dest.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".peel-stage-") as tmp:
    archive = Path(tmp) / dest.name
    shutil.copyfile(source, archive)
    archive.chmod(0o644)
    os.replace(archive, dest)
print(dest)
