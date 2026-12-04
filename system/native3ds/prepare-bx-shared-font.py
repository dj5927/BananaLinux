#!/usr/bin/env python3
"""Stage the exact installed SA BX/UX fallback font in a v56 source tree."""
import argparse
import hashlib
from pathlib import Path
import struct
import tarfile

MEMBER = "fonts/bx.bin"
BX_SHA256 = "e4994bf84a4e073b02531c291afee5c526e2313ef8c044e5dda923b5c3f5a72e"
BX_SIZE = 1_416_704
V56_SHA256 = "0f64799918fc84fdef3dd68bf162650a7337abf931dc809393b137c6973193bb"
FONT_PATH = "assets/fonts/banana-korean-shared.font"
MAGIC = bytes.fromhex("43464e54fffe1400")
FIXED_LOADER = b"3DS shared font: using built-in BX/UX"


def validate(blob):
    if len(blob) != BX_SIZE or hashlib.sha256(blob).hexdigest() != BX_SHA256:
        raise ValueError("SHA-256 mismatch on the SA BX/UX font")
    # Validate the on-disk BCFNT. The patched APT loader normalizes its
    # magic to CFNU only when publishing it in guest shared memory.
    word = lambda at: struct.unpack_from("<I", blob, at)[0]
    if blob[0x80:0x88] != MAGIC:
        raise ValueError("Invalid CFNT magic or byte order")
    if word(8) != BX_SIZE - 0x80 or word(0x8c) != BX_SIZE - 0x80:
        raise ValueError("Invalid shared-font length")
    names = {b"FINF": 0x1c, b"TGLP": 0x20, b"CWDH": 0x10, b"CMAP": 0x14}
    sections = {}
    at = 0x94
    for _ in range(word(0x90)):
        if at + 8 > len(blob):
            raise ValueError("Invalid CFNT section table")
        name, size = blob[at:at + 4], word(at + 4)
        if name not in names or size < names[name] or at + size > len(blob):
            raise ValueError("Invalid CFNT section")
        sections.setdefault(name, []).append((at, size))
        at += size
    if at != len(blob) or set(sections) != set(names):
        raise ValueError("Incomplete CFNT sections")
    finf, _ = sections[b"FINF"][0]
    tglp, tglp_size = sections[b"TGLP"][0]
    origin = (word(finf + 0x10) - tglp - 8) & 0xffffffff
    def target(pointer):
        return (pointer - origin) & 0xffffffff
    for p, name in ((0x10, b"TGLP"), (0x14, b"CWDH"), (0x18, b"CMAP")):
        if target(word(finf + p)) != sections[name][0][0] + 8:
            raise ValueError("Invalid FINF reference")
    if not tglp + 0x20 <= target(word(tglp + 0x1c)) < tglp + tglp_size:
        raise ValueError("Invalid glyph sheet reference")
    for name, index in ((b"CWDH", 0x0c), (b"CMAP", 0x10)):
        refs = {ptr + 8 for ptr, _ in sections[name]}
        for ptr, _ in sections[name]:
            next_ptr = word(ptr + index)
            if next_ptr and target(next_ptr) not in refs:
                raise ValueError("Invalid glyph section reference")


def load_from_sa(archive):
    with tarfile.open(archive, mode="r:*") as tar:
        matches = [m for m in tar if m.name == MEMBER]
        if len(matches) != 1 or not matches[0].isfile() or matches[0].size != BX_SIZE:
            raise ValueError("Expected exactly one regular BX/UX font in the SA runtime")
        blob = tar.extractfile(matches[0]).read()
    validate(blob)
    return blob


def check_binary(path, blob=None):
    binary = path.read_bytes()
    if binary[:6] != bytes.fromhex("7f454c460201") or binary[18:20] != bytes.fromhex("b700"):
        raise ValueError("Expected an ELF64 AArch64 executable")
    if FIXED_LOADER not in binary:
        raise ValueError("Missing Pocket Native shared-font loader fix; apply pocket-native-bx-loader-fix.patch and rebuild")
    count = 0
    at = binary.find(MAGIC)
    while at >= 0:
        if 0x80 <= at <= len(binary) - BX_SIZE + 0x80:
            candidate = binary[at - 0x80:at - 0x80 + BX_SIZE]
            if (candidate == blob if blob is not None else hashlib.sha256(candidate).hexdigest() == BX_SHA256):
                validate(candidate)
                count += 1
        at = binary.find(MAGIC, at + len(MAGIC))
    if count != 1:
        raise ValueError("Expected one byte-identical SA BX/UX font in the executable")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sa_runtime", type=Path, nargs="?", help="Azahar SA r19 runtime archive")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--source", type=Path, help="fresh, extracted v56 Pocket Native source")
    target.add_argument("--check-binary", type=Path, help="check the generated ARM64 executable")
    args = parser.parse_args()
    if args.source:
        if not args.sa_runtime:
            parser.error("--source requires the Azahar SA runtime archive")
        blob = load_from_sa(args.sa_runtime)
        slot = args.source / FONT_PATH
        if slot.is_symlink() or not slot.is_file():
            raise ValueError("Could not find the v56 shared-font source asset")
        old_sha = hashlib.sha256(slot.read_bytes()).hexdigest()
        if old_sha not in {V56_SHA256, BX_SHA256}:
            raise ValueError("Refusing to replace a shared-font asset other than v56")
        if old_sha == V56_SHA256:
            slot.write_bytes(blob)
    else:
        check_binary(args.check_binary, load_from_sa(args.sa_runtime) if args.sa_runtime else None)
    print(f"Pocket Native optional BX/UX font: {BX_SIZE} bytes, SHA-256 {BX_SHA256}")


if __name__ == "__main__":
    main()
