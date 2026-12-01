#!/usr/bin/env python3
"""Bind both extlinux roots to the actual GPT UUIDs of a fresh full image."""
import importlib.util
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
from uuid import UUID

spec = importlib.util.spec_from_file_location("gpt", Path(__file__).with_name("image-protect-boot.py"))
gpt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gpt)


def layout(image):
    with image.open("rb") as f:
        h, entries, _, es = gpt.header(f, 1)
        backup = struct.unpack_from("<Q", h, 32)[0]
        _, mirror, _, mirror_es = gpt.header(f, backup)
        if mirror_es != es or mirror != entries:
            raise ValueError("GPT copies differ")
    roots = {}
    boot_byte = None
    for i in range(0, len(entries), es):
        e = entries[i:i+es]
        if not any(e[:16]):
            continue
        name = e[56:128].decode("utf-16-le").rstrip("\0")
        if name == "boot" and i == 0 and e[:16] == gpt.ESP:
            boot_byte = struct.unpack_from("<Q", e, 32)[0] * 512
        if name in ("banana-root-a", "banana-root-b"):
            slot = name[-1]
            if slot in roots or i != (1 if slot == "a" else 2)*es:
                raise ValueError("ambiguous root slot")
            roots[slot] = str(UUID(bytes_le=bytes(e[16:32])))
    if boot_byte is None or set(roots) != {"a", "b"} or len(set(roots.values())) != 2:
        raise ValueError("expected an ESP and two distinct A/B roots")
    return boot_byte, roots


def rewrite(text, roots):
    result = []
    seen = set()
    slot = None
    for line in text.splitlines(keepends=True):
        if match := re.fullmatch(r"LABEL\s+([ab])", line.strip()):
            slot = match[1]
        elif re.match(r"^\s*APPEND\s+", line):
            tokens = re.findall(r"(?<!\S)root=\S+", line)
            if slot is None or slot in seen or tokens not in (
                [f"root=PARTLABEL=banana-root-{slot}"],
                [f"root=PARTUUID={roots[slot]}"],
            ):
                raise ValueError("unexpected extlinux slot/root mapping")
            line = line.replace(tokens[0], f"root=PARTUUID={roots[slot]}", 1)
            seen.add(slot)
        result.append(line)
    if seen != {"a", "b"}:
        raise ValueError("missing root slot in extlinux.conf")
    return "".join(result)


def bind(image):
    if not image.is_file() or image.is_symlink():
        raise ValueError("expected a regular full image")
    offset, roots = layout(image)
    source = "::/extlinux/extlinux.conf"
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "extlinux.conf"
        cmd = ["mcopy", "-o", "-i", f"{image}@@{offset}"]
        subprocess.run([*cmd, source, f], check=True)
        original = f.read_text()
        fixed = rewrite(original, roots)
        if fixed != original:
            f.write_text(fixed)
            subprocess.run([*cmd, f, source], check=True)
        f.unlink()
        subprocess.run([*cmd, source, f], check=True)
        if f.read_text() != fixed or layout(image) != (offset, roots):
            raise ValueError("root configuration readback failed")
    print(f"{image}: verified SD roots A={roots['a']} B={roots['b']}")


if __name__ == "__main__":
    bind(Path(sys.argv[1]))
