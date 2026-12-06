#!/usr/bin/python3
"""Convert a BananaOS physical-button profile into mkxp-z v3 binding records."""
import os
import re
import struct
import sys
import tempfile
from pathlib import Path

# Source tuples are SDL type, button/axis code, axis direction.
SOURCES = (
    (2,11,0),(2,12,0),(2,13,0),(2,14,0),
    (2,0,0),(2,1,0),(2,2,0),(2,3,0),
    (2,9,0),(2,10,0),(3,4,1),(3,5,1),(2,7,0),(2,8,0),(2,4,0),(2,6,0),
    (3,1,0),(3,1,1),(3,0,0),(3,0,1),(3,3,0),(3,3,1),(3,2,0),(3,2,1))
TARGETS = (2,4,6,8,11,12,13,14,15,16,17,18,21,22,23,25,26,27,28,29)

def encode(profile, layout, version):
    if not re.fullmatch(r"v1(?:,[0-9a-f]{5}){24}", profile) or version not in (1,2,3):
        raise ValueError("invalid MKXP gamepad profile")
    tokens = profile.split(",")[1:]
    records = []
    for (kind, code, axis), token in zip(SOURCES,tokens):
        mask = int(token,16)
        if kind == 2 and layout == "xbox" and code < 4:
            code ^= 1
        records.extend((kind,code,axis,target) for i,target in enumerate(TARGETS) if mask & (1 << i))
    # Valid non-zero record count even when every pad input is unassigned.
    if not records:
        records = [(0,0,0,0)]
    return struct.pack("<3I",3,version,len(records))+b"".join(struct.pack("<4I",*r) for r in records)

def write(folder, profile, layout):
    tap, sep, hold = profile.partition(":")
    if not sep:
        hold = "v1" + ",00000" * len(SOURCES)
    blobs = [(kind,ver,encode(bind,layout,ver))
             for kind,bind in (("",tap),("hold-",hold)) for ver in (1,2,3)]
    folder = Path(folder)
    folder.mkdir(mode=0o700,exist_ok=True)
    for kind, version, blob in blobs:
        fd, temp = tempfile.mkstemp(dir=folder,prefix=".keys-")
        try:
            with os.fdopen(fd,"wb") as f:
                f.write(blob)
            os.replace(temp,folder/(kind+"keybindings.mkxp"+str(version)))
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

if __name__ == "__main__":
    try:
        write(*sys.argv[1:])
    except (ValueError,OSError,TypeError) as e:
        sys.exit(str(e))
