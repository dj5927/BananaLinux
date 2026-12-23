#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate the raw NDS save intersection from the two pinned source tables."""

import argparse
import collections
import hashlib
from pathlib import Path
import re

MELONDS_SHA = "181926d537700c58c899a0a931c478db012f31e111132138ce863a0ebdaa0f38"
NANODS_SHA = "e9a3d8c8d7eb59c2e8f8b5c8e5350bbb89ebc66fa70aeffc3965f6fa270081f2"
SIZES = (0, 512, 8192, 65536, 131072, 262144, 524288, 1048576)


def generate(melon, nano):
    m, n = melon.read_bytes(), nano.read_bytes()
    if hashlib.sha256(m).hexdigest() != MELONDS_SHA or hashlib.sha256(n).hexdigest() != NANODS_SHA:
        raise ValueError("Unexpected melonDS or NanoDS save source; audit the tables before repinning.")
    a = [tuple(int(x, 16) for x in t) for t in re.findall(
        rb"\{0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+),\s*0x([0-9A-Fa-f]+)\}", m)]
    b = [(int(x, 16), int(y)) for x, y in re.findall(
        rb"\{0x([0-9A-Fa-f]+),\s*(\d+)\}", n)]
    count_a = collections.Counter(t[0] for t in a)
    count_b = collections.Counter(t[0] for t in b)
    counterpart = {c: s for c, s in b if count_b[c] == 1}
    known = []
    for c, r, s in a:
        code = c.to_bytes(4, "little")
        if (count_a[c] == 1 and counterpart.get(c) == s and 1 <= s <= 7
                and re.fullmatch(rb"[A-Z0-9]{4}", code)
                and 0x100000 <= r <= 0x20000000 and r & (r - 1) == 0):
            known.append((code.decode(), r, SIZES[s]))
    header = ("# SPDX-License-Identifier: GPL-3.0-or-later\n"
              "# Derived from melonDS ROMList.cpp (Copyright 2016-2026 melonDS team) and\n"
              "# DSperate save_list.inc (Copyright 2026 DSperate contributors), supplied by Banana NanoDS 4.\n"
              "# Only identical retail raw EEPROM/Flash types 1..7 and nominal ROM sizes; no NAND.\n"
              "# melonDS 906e9ebb27da8c6a715cd7abab4abfe8a8d29427 ROMList.cpp sha256 " + MELONDS_SHA + "\n"
              "# NanoDS-4 save_list.inc sha256 " + NANODS_SHA + "\n"
              "# game code  ROM size (bytes)  raw save size (bytes)\n")
    return header + "".join(f"{c}\t{r}\t{s}\n" for c, r, s in sorted(known))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("melonds", type=Path)
    parser.add_argument("nanods", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(generate(args.melonds, args.nanods), encoding="ascii")
