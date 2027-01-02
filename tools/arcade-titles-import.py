#!/usr/bin/env python3
"""Convert a supplied arcaderoms.xml to Banana's read-only set-name table."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET


def convert(xml):
    root = ET.parse(xml).getroot()
    if root.tag != "roms":
        raise ValueError("expected <roms>")
    rows = {}
    for rom in root:
        if rom.tag != "rom" or rom.get("bios") == "true":
            continue
        key = rom.get("id", "").strip().lower()
        name = rom.get("name", "").strip()
        if not key or not name:
            continue
        if any(c in key + name for c in "\t\r\n") or key in rows:
            raise ValueError(f"invalid or duplicate set: {key!r}")
        rows[key] = name
    return "".join(f"{key}\t{rows[key]}\n" for key in sorted(rows)).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = convert(args.input)
    args.output.write_bytes(data)
    print(f"{data.count(bytes([10]))} set names, {len(data)} bytes")
