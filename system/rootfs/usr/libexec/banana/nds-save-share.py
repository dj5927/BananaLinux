#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Select the existing BananaDS raw-save pathname for a proven NTR cartridge.

Never read emulator states, copy/migrate game data, or run the DraStic converter.
Unknown existing files remain where they are and NanoDS uses its private path.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import unicodedata

ROM_SUFFIXES = {".nds", ".dsi", ".cia", ".zip", ".7z"}
TABLE = Path("/usr/share/banana/nds-save-compat-v1.tsv")
OWNER_DIR = ".banana-nds-rom-owners-v1"
MAX_ENTRIES = 32768
CONFLICT = 42


class Unproven(Exception):
    pass


class OwnershipConflict(Exception):
    pass


def folded(value):
    # Reject aliases even when the active filesystem is case-sensitive; a card
    # may be FAT/exFAT or read on another computer.
    return unicodedata.normalize("NFC", value).casefold()


def file_stat(path):
    try:
        result = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(result.st_mode):
        raise Unproven("symlink or non-regular file")
    return result


def valid_dir(path):
    if path.resolve(strict=True) != path or not path.is_dir():
        raise Unproven("redirected directory")


def structural_record(rom, table):
    valid_dir(rom.parent)
    if rom.suffix.lower() != ".nds":
        raise Unproven("not a plain DS cartridge")
    fd = os.open(rom, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        s = os.fstat(stream.fileno())
        if not stat.S_ISREG(s.st_mode):
            raise Unproven("not a regular cartridge")
        header = stream.read(0x160)
        if (len(header) < 0x160 or header[0x12] != 0
                or int.from_bytes(header[0x20:0x24], "little") < 0x4000):
            raise Unproven("DSi/non-retail or truncated header")
        # Header CRC catches malformed dumps even if the game code looks plausible.
        crc = 0xFFFF
        for value in header[:0x15E]:
            crc ^= value
            for _ in range(8):
                crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
        if crc != int.from_bytes(header[0x15E:0x160], "little"):
            raise Unproven("invalid cartridge header checksum")
        code = header[0x0C:0x10].decode("ascii", errors="replace")
        matches = []
        with table.open(encoding="ascii") as source:
            for line in source:
                fields = line.split()
                if len(fields) == 3 and fields[0] == code:
                    matches.append(tuple(map(int, fields[1:])))
        if len(matches) != 1 or matches[0][0] != s.st_size:
            raise Unproven("unverified cartridge size/chip combination")
        sz = matches[0][1]
        if sz not in {512, 8192, 65536, 131072, 262144, 524288, 1048576}:
            raise Unproven("unverified raw save chip")
        stream.seek(0)
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        current = file_stat(rom)
        key = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        if current is None or key(s) != key(after) or key(s) != key(current):
            raise Unproven("cartridge changed during verification")
        return {"format": 1, "name": rom.stem, "code": code,
                "rom_sha256": digest.hexdigest(), "save_bytes": sz}


def unique_cartridge(rom, data, sd2):
    # Only the same two active library roots. Seeing an alias/archive with the
    # same basename is sufficient to decline; archive members are not guessed.
    seen_roots = set()
    seen = 0
    count = 0
    wanted = folded(rom.stem)
    for root in [data / "roms/nds", sd2 / "nds"]:
        if not root.exists() and not root.is_symlink():
            continue
        valid_dir(root)
        st = root.stat()
        identity = (st.st_dev, st.st_ino)
        if identity in seen_roots:
            continue
        seen_roots.add(identity)
        pending = [root]
        while pending:
            path = pending.pop()
            with os.scandir(path) as entries:
                for entry in entries:
                    count += 1
                    if count > MAX_ENTRIES:
                        raise Unproven("could not bound the cartridge inventory")
                    if entry.is_symlink():
                        raise Unproven("linked cartridge inventory")
                    if entry.is_dir(follow_symlinks=False):
                        pending.append(Path(entry.path))
                        continue
                    candidate = Path(entry.path)
                    if (candidate.suffix.lower() in ROM_SUFFIXES and
                            folded(candidate.stem) == wanted):
                        if candidate != rom or not entry.is_file(follow_symlinks=False):
                            raise Unproven("duplicate cartridge/archive basename on active storage")
                        seen += 1
    if seen != 1:
        raise Unproven("cartridge is outside the known DS library roots")


def owner_load(path):
    s = file_stat(path)
    if s is None:
        return None
    if s.st_size > 2048:
        raise Unproven("invalid local owner receipt")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise Unproven("non-regular local owner receipt")
        try:
            return json.loads(stream.read(2049))
        except (ValueError, UnicodeError) as exc:
            raise Unproven("invalid local owner receipt") from exc


def tag_fresh(path, record):
    if not path.parent.exists():
        valid_dir(path.parent.parent.parent)
        path.parent.parent.mkdir(mode=0o755, exist_ok=True)
        valid_dir(path.parent.parent)
        path.parent.mkdir(mode=0o755, exist_ok=True)
    valid_dir(path.parent)
    # Exclusive creation even on exFAT. A torn receipt fails closed; don't
    # replace it and don't use hard links, which FAT/exFAT do not support.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        json.dump(record, stream, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def unsafe_legacy_present(rom, save_root):
    # Old engines chose these locations using the absolute ROM spelling; a
    # match here is evidence of possible progress, not of the ROM's contents.
    key = hashlib.sha256(os.fsencode(str(rom))).hexdigest()
    for family in ("nanods", "dscore-latest", "dscore"):
        base = save_root / family / key
        for name in ("game.sav", "game.sav.bak", "game.sav.tmp"):
            f = base / name
            if f.is_symlink() or f.exists():
                return True
    return False


def compatible_drastic(path, length, expected):
    # Consult (do not run or change) nds-saves' existing DeSmuME footer rule.
    if length <= 122:
        return length == expected
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        actual = os.fstat(stream.fileno())
        if not stat.S_ISREG(actual.st_mode) or actual.st_size != length:
            return False
        stream.seek(-16, os.SEEK_END)
        if stream.read(16) != b"|-DESMUME SAVE-|":
            return length == expected
        stream.seek(-36, os.SEEK_END)
        padded = int.from_bytes(stream.read(4), "little")
        return (padded if 0 < padded <= length - 40 else length - 122) == expected


def stock_save_config(data):
    # The wrapper fixes save.dir, but its env file can override it and
    # BananaDS itself supports a per-game directory. Do not make a claim
    # unless the stock engine will actually use this pathname.
    env_keys = {"BANANADS_SAVE_DIR", "BANANADS_SAVE_PER_GAME_FOLDER"}
    for key in env_keys:
        if os.environ.get(key):
            raise Unproven("custom BananaDS save settings")
    for config, keys in ((data / "banana/bananads.env", env_keys),
                         (data / "bananads/bananads.conf", {"save.per_game_folder"})):
        s = file_stat(config)
        if s is None:
            continue
        if s.st_size > 1024 * 1024:
            raise Unproven("could not verify BananaDS save settings")
        fd = os.open(config, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "r", encoding="utf-8", errors="replace") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise Unproven("could not verify BananaDS save settings")
            for line in stream:
                if line.partition("=")[0].strip() in keys:
                    raise Unproven("custom BananaDS save settings")


def partials(candidate):
    return any(candidate.with_name(candidate.name + suffix).exists()
               or candidate.with_name(candidate.name + suffix).is_symlink()
               for suffix in (".tmp", ".new", ".bak.new"))


def select(rom, data, sd2, table, role):
    save_root = data / "saves/nds"
    if (not rom.is_absolute() or not rom.stem or rom.stem.startswith(".")
            or any(ord(ch) < 32 for ch in rom.name) or len(os.fsencode(rom.stem)) > 230):
        return None
    if not save_root.exists() and not save_root.is_symlink():
        # data-layout prepares the standard save parent. Don't create anything
        # for an unknown cartridge. Only tag_fresh creates the known owner.
        valid_dir(save_root.parent)
    else:
        valid_dir(save_root)
    owner_path = save_root / OWNER_DIR
    if owner_path.exists() or owner_path.is_symlink():
        valid_dir(owner_path)
    owner = owner_path / (hashlib.sha256(folded(rom.stem).encode()).hexdigest() + ".json")
    candidate = save_root / (rom.stem + ".sav")
    try:
        receipt = owner_load(owner)
    except Unproven as exc:
        if role == "stock" and (candidate.exists() or candidate.is_symlink()):
            raise OwnershipConflict("invalid local owner receipt; keep the existing save") from exc
        raise
    try:
        prior = file_stat(candidate)
    except Unproven as exc:
        if role == "stock" and receipt is not None:
            raise OwnershipConflict("owned save is not a regular file; leave it untouched") from exc
        raise
    drastic = data / "drastic/backup" / (rom.stem + ".dsv")
    if receipt is None:
        # Existing unowned progress is never promoted. Reject before touching
        # the library or hashing a large game on the handheld's SD.
        if (prior is not None or drastic.exists() or drastic.is_symlink()
                or rom.with_suffix(".dsv").exists() or rom.with_suffix(".dsv").is_symlink()
                or unsafe_legacy_present(rom, save_root)
                or partials(candidate)
                or candidate.with_name(candidate.name + ".bak").exists()
                or candidate.with_name(candidate.name + ".bak").is_symlink()):
            raise Unproven("existing progress has no proven owner; no files imported")
        stock_save_config(data)
    try:
        unique_cartridge(rom, data, sd2)
        record = structural_record(rom, table)
    except (Unproven, OSError, ValueError) as exc:
        if role == "stock" and receipt is not None:
            raise OwnershipConflict("would reuse another title's owned shared save; keep the old file") from exc
        raise
    if receipt is not None and receipt != record:
        if role == "stock":
            raise OwnershipConflict("would reuse another title's owned shared save; keep the old file")
        raise Unproven("local save owner is a different cartridge")
    if receipt is None:
        tag_fresh(owner, record)
    else:
        stock_save_config(data)
    if prior is not None and prior.st_size != record["save_bytes"]:
        message = "shared save size does not match the two engines' raw save chip"
        if role == "stock":
            raise OwnershipConflict(message + "; keep the existing save")
        raise Unproven(message)
    if partials(candidate) or partials(drastic):
        raise (OwnershipConflict if role == "stock" else Unproven)(
            "shared slot has an existing temporary file; keep it for recovery")
    try:
        dsv = file_stat(drastic)
    except Unproven as exc:
        if role == "stock":
            raise OwnershipConflict("owned DraStic slot is not a regular file; leave it untouched") from exc
        raise
    if role != "nano":
        # A stock launcher with a registered raw slot still calls nds-saves in
        # exactly the same way. Guard it only against an unsafe proposed import
        # (legacy unregistered slots are never claimed or newly gated).
        if dsv is not None and (prior is None or dsv.st_mtime_ns > prior.st_mtime_ns):
            if not compatible_drastic(drastic, dsv.st_size, record["save_bytes"]):
                raise OwnershipConflict("newer DraStic file has an unverified raw size; no save replaced")
        return None
    if unsafe_legacy_present(rom, save_root):
        raise Unproven("existing private-engine progress retained")
    if dsv is not None and (prior is None or dsv.st_mtime_ns > prior.st_mtime_ns):
        raise Unproven("DraStic save may be newer; use the existing BananaDS conversion first")
    return candidate


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("stock", "nano"):
        return 2
    role, name = sys.argv[1:]
    try:
        data = Path(os.environ.get("BANANA_NDS_SHARE_DATA", "/data"))
        sd2 = Path(os.environ.get("BANANA_NDS_SHARE_SD2", "/run/sd2/roms"))
        tbl = Path(os.environ.get("BANANA_NDS_SHARE_TABLE", TABLE))
        if Path(os.environ.get("BANANA_NDS_SHARE_RUN", "/run/banana")).joinpath("data-failed").exists():
            raise Unproven("data volume not mounted")
        result = select(Path(name), data, sd2, tbl, role)
        if result is not None:
            print(result)
    except OwnershipConflict as exc:
        print(f"nds-save-share: {exc}", file=sys.stderr)
        return CONFLICT
    except (Unproven, OSError, ValueError) as exc:
        if role == "nano":
            print(f"nds-save-share: {exc}; keeping NanoDS's usual private save path", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
