#!/usr/bin/env python3
"""Build a private BananaOS trial runtime from the exact upstream asset and custom ELF."""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile

RELEASE = "0.3.2-banana-r3"
UPSTREAM = "e0b241b37166b418a1d3a71752a19594f2cc517c23f0ceccf6138366bfd00150"
prefix = ("runtime", "0.3.2")
keep_dirs = {"lib", "defaults", "licenses"}
keep_files = {"mali_kbase.ko", "VERSION"}


def prepare(archive, exe, out):
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != UPSTREAM:
            raise ValueError("EasyCast 0.3.2 원본 체크섬 불일치")
    with exe.open("rb") as f:
        h = f.read(20)
    if h[:6] != b"\x7fELF\x02\x01" or h[18:20] != b"\xb7\x00":
        raise ValueError("ARM64 Linux 바이너리가 아닙니다.")
    out.mkdir(parents=True, exist_ok=True)
    dest = out / ("runtime-" + RELEASE)
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=out, prefix=".duo-") as d:
        tmp = Path(d)
        with tarfile.open(archive, "r:gz") as t:
            seen = set()
            for m in t:
                parts = PurePosixPath(m.name).parts
                if parts[:2] != prefix or len(parts) < 3:
                    continue
                rel = parts[2:]
                if not (rel[0] in keep_dirs or (len(rel) == 1 and rel[0] in keep_files)):
                    continue
                if not m.isfile() or ".." in parts or rel in seen or m.size > 100_000_000:
                    raise ValueError("런타임 파일 확인 실패: " + m.name)
                seen.add(rel)
                path=tmp.joinpath(*rel)
                path.parent.mkdir(parents=True, exist_ok=True)
                with t.extractfile(m) as src, path.open("xb") as dst:
                    shutil.copyfileobj(src,dst)
        for n in ("mali_kbase.ko","lib/libSDL2-2.0.so.0","lib/libMaliVulkan.so.1","lib/mali.json","defaults/emu.cfg","defaults/SDL_retrogame_joypad.cfg"):
            if not (tmp/n).is_file():
                raise ValueError("런타임 파일 누락: " + n)
        shutil.copyfile(exe,tmp/"flycast")
        (tmp/"flycast").chmod(0o755)
        files=sorted(p for p in tmp.rglob("*") if p.is_file())
        with (tmp/"SHA256SUMS").open("w",encoding="ascii") as sums:
            for p in files:
                with p.open("rb") as f:
                    sums.write(hashlib.file_digest(f,"sha256").hexdigest()+"  "+p.relative_to(tmp).as_posix()+"\n")
        (tmp/".ready").write_text(RELEASE+"\n",encoding="ascii")
        os.rename(tmp,dest)
    return dest


if __name__ == "__main__":
    p=argparse.ArgumentParser(description="BananaOS EasyCast Duo 시험 런타임 준비")
    for n in ("archive","binary","destination"):p.add_argument(n,type=Path)
    opts=p.parse_args()
    print(prepare(opts.archive,opts.binary,opts.destination))
