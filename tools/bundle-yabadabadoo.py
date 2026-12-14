#!/usr/bin/env python3
"""Install the hash-pinned optional armhf Saturn runtime in a Buildroot target."""
import hashlib
import pathlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request

target, cache = map(pathlib.Path, sys.argv[1:3])
record = pathlib.Path(__file__).resolve().parents[1] / "release-source/yabadabadoo/runtime.sha256"
expected, name = record.read_text().split()
url = "https://github.com/dj5927/BananaLinux/releases/download/v0.7.33/" + name
cache.mkdir(parents=True, exist_ok=True)
asset = cache / name

def check(p):
    return p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest() == expected

if not check(asset):
    with tempfile.NamedTemporaryFile(dir=cache) as part:
        with urllib.request.urlopen(url,timeout=30) as response:
            while chunk := response.read(1024*1024):
                part.write(chunk)
        part.flush()
        temp=pathlib.Path(part.name)
        if not check(temp):
            raise SystemExit("Yabadabadoo runtime checksum does not match")
        shutil.copyfile(temp, asset)
dest=target/"usr/lib/banana/yabadabadoo"
dest.mkdir(parents=True,exist_ok=True)
with tarfile.open(asset,"r:gz") as bundle:
    for item in bundle.getmembers():
        name=pathlib.PurePosixPath(item.name)
        if name.is_absolute() or ".." in name.parts or not (item.isfile() or item.isdir()):
            raise SystemExit("Unexpected member in Yabadabadoo runtime")
    bundle.extractall(dest,filter="data")
