#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a deterministic, separately pinned, RG DS OpenGL-only Peel seed."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zipfile
import zlib

UPSTREAM_SHA = "d0a2a8aeb5392bee83d35950750ac6df9e4e7ca2312047ad4e3738ec8423d389"
UPSTREAM_SIZE = 63483678
PREFIX = "store/apps/peel3ds/"
EPOCH = (1980, 1, 1, 0, 0, 0)
ART = {"icon.png": (96,96), "logo.png": (256,128), "tile.png": (64,64)}
EXECUTABLE = {"library", "play.sh", "run-peel", "runtime/peel", "runtime/menutrim"}
OMIT = {"icon.png", "logo.png", "tile.png", "update.py", "runtime/peel-cia", "runtime/azahar_vulkan_libretro.so", "runtime/vulkan.sh"}
# In particular no renderer driver outside this allowlist can enter the seed.
DISCLAIMER = """Peel 3DS v0.3.0, RG DS/Plus OpenGL-only BananaOS repack, not the official upstream ZIP.
The combined emulator is GPL-3.0; individual terms are in runtime/licenses.
No changes to official retained executable or data bytes; no original Peel
artwork or Vulkan runtime. Plain dual-screen artwork is supplied by BananaOS.
Terms and copyright: THIRD-PARTY-NOTICES.txt and other original notices.
See AVAILABLE-SOURCES.json for exact corresponding sources and RG packaging.
"""
SOURCE_INFO = {
    "release": "https://github.com/ievy3/Peel-3DS/releases/tag/v0.3.0",
    "upstreamCommit": "bd43ac7abb739ad0d6fd209972f8c581490348d3",
    "upstreamCorrespondingSource": "https://github.com/ievy3/Peel-3DS/releases/download/v0.3.0/Peel-3DS-v0.3.0-source.tar.gz",
    "upstreamSourceSha256": "303c66e3338fe23d584dd3a5107d1940c7a215b4247d03b459fa83937156268d",
    "OpenGLMesaSource": "standalone/mesa/sources.lock and standalone/mesa/source.sh in upstream source",
    "OpenDSPSource": "https://github.com/Cellenseres/OpenDSP/tree/f115ee7564f1d09a3110bda4bdbd70a8d4cb7a63",
    "packagingSource": "https://github.com/dj5927/BananaLinux",
}
def identity(path):
    with path.open("rb") as f:
        return path.stat().st_size, hashlib.file_digest(f,"sha256").hexdigest()
def png_chunk(t,b):
    return struct.pack(">I",len(b))+t+b+struct.pack(">I",zlib.crc32(t+b))
def art(w,h):
    """Original abstract stacked screen pictogram, no font or upstream inputs."""
    def rgba(x,y):
        u=x/w;v=y/h
        if ((.12 < u < .88 and .14 < v < .51) or (.22 < u < .78 and .59 < v < .86)):
            if ((.16 < u < .84 and .18 < v < .47) or (.26 < u < .74 and .63 < v < .82)):
                return (41,78,105,255)
            return (151,233,208,255)
        return (20,39,58,255)
    raw=b"".join(b"\0"+bytes(c for x in range(w) for c in rgba(x,y)) for y in range(h))
    # A hand-written uncompressed zlib block stream gives identical bytes
    # without depending on the host zlib compression heuristic or font stack.
    encoded=b"\x78\x01"
    for x in range(0,len(raw),65535):
        b=raw[x:x+65535]; last=x+len(b)==len(raw)
        encoded+=bytes([last])+struct.pack("<HH",len(b),len(b)^65535)+b
    encoded+=struct.pack(">I",zlib.adler32(raw))
    return b"\x89PNG\r\n\x1a\n"+png_chunk(b"IHDR",struct.pack(">2I5B",w,h,8,6,0,0,0))+png_chunk(b"IDAT",encoded)+png_chunk(b"IEND",b"")
def jdata(data):
    return (json.dumps(data,ensure_ascii=True,sort_keys=True,indent=2)+"\n").encode()
def generate(official, manifest, output):
    if identity(official)!=(UPSTREAM_SIZE,UPSTREAM_SHA):
        raise SystemExit("wrong upstream size or SHA")
    rows=json.loads(manifest.read_text())
    if not rows or any(name in OMIT or name.startswith("runtime/vulkan/") or name.startswith("/") or ".." in name.split("/") for name in rows):
        raise SystemExit("invalid offline allowlist")
    output.parent.mkdir(parents=True,exist_ok=True)
    created=False
    try:
        with zipfile.ZipFile(official) as origin, zipfile.ZipFile(output,"x",compression=zipfile.ZIP_STORED) as clean:
            created=True
            if len(origin.infolist())!=65 or len(set(origin.namelist()))!=65:
                raise ValueError("unexpected official entry shape")
            runtime=json.loads(origin.read(PREFIX+"runtime/peel-runtime.json"))
            if runtime.get("builtin_keyblob") is not False:
                raise ValueError("unapproved bundled keys")
            if runtime.get("core_sha256")!=rows["runtime/azahar_libretro.so"]["sha256"]:
                raise ValueError("core hash differs from upstream provenance")
            if runtime.get("frontend_sha256",{}).get("light")!=rows["runtime/peel"]["sha256"]:
                raise ValueError("frontend hash differs from upstream provenance")
            def emit(name,raw):
                info=zipfile.ZipInfo(PREFIX+name,EPOCH)
                info.create_system=3
                info.external_attr=(0o100755 if name in EXECUTABLE else 0o100644)<<16
                clean.writestr(info,raw,compress_type=zipfile.ZIP_STORED)
            for name in sorted(rows.keys()|ART.keys()|{"runtime/licenses/RG-OPENGL-REPACK.txt","runtime/licenses/AVAILABLE-SOURCES.json"}):
                if name in ART:
                    raw=art(*ART[name])
                elif name=="runtime/licenses/RG-OPENGL-REPACK.txt":
                    raw=DISCLAIMER.encode()
                elif name=="runtime/licenses/AVAILABLE-SOURCES.json":
                    raw=jdata(SOURCE_INFO)
                else:
                    row=rows[name]
                    if not row["license"] or not row["source"]:
                        raise ValueError(f"missing reviewed source terms: {name}")
                    raw=origin.read(PREFIX+name)
                    if (len(raw),hashlib.sha256(raw).hexdigest())!=(row["size"],row["sha256"]):
                        raise ValueError(f"incorrect reviewed member: {name}")
                emit(name,raw)
    except Exception:
        # Never remove a preexisting user output (the caller rejects it first).
        if created: output.unlink(missing_ok=True)
        raise
    return identity(output)
def main():
    p=argparse.ArgumentParser();p.add_argument("official",type=Path);p.add_argument("manifest",type=Path);p.add_argument("output",type=Path);o=p.parse_args()
    if o.output.exists() or o.output.is_symlink():
        p.error("new output path only")
    size,sha=generate(o.official,o.manifest,o.output)
    print(f"{size} {sha}  {o.output.name}")
if __name__=="__main__":
    main()
