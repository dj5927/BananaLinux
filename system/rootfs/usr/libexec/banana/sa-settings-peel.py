#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import runpy

raise SystemExit(runpy.run_path(str(Path(__file__).with_name("sa-settings-lizahar.py")))["main"](False))
