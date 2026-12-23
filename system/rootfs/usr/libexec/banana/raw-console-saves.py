#!/usr/bin/python3
"""Opt-in, per-console raw saves only; not a migration or a state converter."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

# These pairs were checked for the libretro SAVE_RAM/RTC interface in both frontends.
# Alternate cores and archive members have no established portable file identity.
CORE_ROMS = {
    "nes": ("banananes", {".nes"}),
    "snes": ("snes9x", {".sfc", ".smc"}),
    "megadrive": ("picodrive", {".md", ".gen"}),
}
SAVE_EXT = {".srm", ".rtc"}
PATH_KEY = b"savefile_directory"
SAVE_KEYS = {PATH_KEY, b"sort_savefiles_enable", b"sort_savefiles_by_content_enable",
             b"savefiles_in_content_dir", b"savefile_use_sram"}
SETTING = re.compile(rb"^\s*([a-z_]+)\s*=\s*(.*?)\s*$")
MAX_SMALL = 2 * 1024 * 1024
MAX_ROM = 16 * 1024 * 1024


class Unsafe(OSError):
    """A relevant path cannot safely be used by either target frontend."""


def mode(path):
    try:
        return path.lstat().st_mode
    except FileNotFoundError:
        return 0


def ensure_path(path, kind, absent=False):
    # A reachable symlink anywhere in the path is not consent to use its target.
    for p in reversed(path.parents):
        if not stat.S_ISDIR(mode(p)):
            raise Unsafe(f"unsafe directory: {p}")
    m = mode(path)
    if not m and absent:
        return False
    if not kind(m):
        raise Unsafe(f"unsafe file type: {path}")
    return True


def read_small(p):
    if not ensure_path(p, stat.S_ISREG, absent=True):
        return b""
    with os.fdopen(os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise Unsafe(f"not a regular file: {p}")
        b = f.read(MAX_SMALL + 1)
    if len(b) > MAX_SMALL:
        raise Unsafe(f"unexpected file size: {p}")
    return b


def lines(text):
    for line in text.splitlines():
        match = SETTING.fullmatch(line)
        if match:
            yield match[1], match[2].removeprefix(b'"').removesuffix(b'"')


def cfg_allows(data, cfg, config_roots, template=Path("/etc/banana/retroarch.cfg")):
    if mode(cfg.parent):
        ensure_path(cfg.parent, stat.S_ISDIR)
    raw = read_small(cfg if mode(cfg) else template)
    selected = [v for k, v in lines(raw) if k == PATH_KEY]
    if selected != [os.fsencode(data / "saves")]:
        return False
    if re.search(rb"(?m)^\s*#include\b", raw):
        return False
    for k, v in lines(raw):
        if k in SAVE_KEYS - {PATH_KEY} and (k == b"savefile_use_sram" or v != b"false"):
            return False
        if k == b"config_directory" and v not in (b"default", os.fsencode(data / "retroarch/config")):
            return False
    todo = [Path(p) for p in config_roots if p]
    todo.append(data / "retroarch/config")
    count = 0
    while todo:
        p = todo.pop()
        # /run profiles only and the known card config subtree.
        if not mode(p):
            continue
        if stat.S_ISDIR(mode(p)):
            ensure_path(p, stat.S_ISDIR)
            for q in p.iterdir():
                count += 1
                if count > 4096:
                    return False
                if q.suffix == ".cfg" or stat.S_ISDIR(mode(q)) or stat.S_ISLNK(mode(q)):
                    todo.append(q)
        else:
            raw = read_small(p)
            if re.search(rb"(?m)^\s*#include\b", raw) or any(k in SAVE_KEYS for k, _ in lines(raw)):
                return False
    return True


def paired(data):
    p = data / "banana/romsync.json"
    if not mode(p):
        return False
    try:
        raw = json.loads(read_small(p))
        # Reserve grouping for profiles not managed by a remote sync. Romhost
        # can transfer nested names but not this selector's local ROM receipts;
        # RomM's download path is still flat (except for NDS).
        return not isinstance(raw, dict) or bool(raw.get("server") and raw.get("token"))
    except (OSError, ValueError):
        return True


def mkdir_safe(p):
    ensure_path(p, stat.S_ISDIR, absent=True)
    try:
        p.mkdir(mode=0o700)
    except FileExistsError:
        pass
    ensure_path(p, stat.S_ISDIR)


def verify_rom(data, run, system, rom):
    roots = [data / "roms"]
    marker = run / "sd2/roms"
    if mode(marker.parent) and mode(marker):
        other = Path(os.fsdecode(read_small(marker).strip()))
        if other != data / "roms":
            # The actual sd2 announcer can only name this filesystem mount.
            if other != run.parent / "sd2/roms":
                return None
            if not ensure_path(other, stat.S_ISDIR, absent=True):
                return None
            roots.append(other)
    in_system = False
    candidates = []
    inspected = 0
    for root in roots:
        if not ensure_path(root, stat.S_ISDIR, absent=True):
            continue
        folder = root / system
        if not ensure_path(folder, stat.S_ISDIR, absent=True):
            continue
        if rom.is_relative_to(folder):
            in_system = True
        todo = [folder]
        while todo:
            p = todo.pop()
            for q in p.iterdir():
                inspected += 1
                if inspected > 65536:
                    return None
                m = mode(q)
                if stat.S_ISLNK(m):
                    # Could conceal another same-named game, or a different ROM.
                    return None
                if stat.S_ISDIR(m):
                    todo.append(q)
                elif q.stem.casefold() == rom.stem.casefold():
                    candidates.append(q)
                    if len(candidates) > 1:
                        return None
    if not in_system or candidates != [rom] or not ensure_path(rom, stat.S_ISREG):
        return None
    h = hashlib.sha256()
    with os.fdopen(os.open(rom, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        a = os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode) or not 1 <= a.st_size <= MAX_ROM:
            return None
        length = 0
        for b in iter(lambda: f.read(256 * 1024), b""):
            length += len(b)
            if length > MAX_ROM:
                return None
            h.update(b)
        z = os.fstat(f.fileno())
    if length != a.st_size or (z.st_size, z.st_mtime_ns) != (a.st_size, a.st_mtime_ns):
        return None
    return h.hexdigest()


def matching_raw(folder, stem):
    for p in folder.iterdir():
        if p.stem.casefold() != stem or p.suffix.casefold() not in SAVE_EXT:
            continue
        ensure_path(p, stat.S_ISREG)
        yield p


def any_raw(folder, stem):
    # Exhaust the scan, including if a regular save appears before a symlink.
    return bool(list(matching_raw(folder, stem)))


def supported(system, core_path, rom):
    allowed = CORE_ROMS.get(system)
    if not allowed:
        return False
    core, exts = allowed
    return (core_path == f"/usr/lib/libretro/{core}_libretro.so" and rom.suffix.lower() in exts
            and rom.is_absolute() and ".." not in rom.parts)


def opted_in(data):
    settings = read_small(data / "banana/settings.conf")
    return [v for k, v in lines(settings) if k == b"console_raw_saves"] == [b"on"]


def receipt_path(data, system, stem):
    key = hashlib.sha256(f"{system}:{stem.casefold()}".encode("utf-8", "surrogateescape")).hexdigest()
    return data / "banana/raw-console-saves" / f"{key}.json"


def has_owned_raw(data, system, stem):
    p = receipt_path(data, system, stem)
    if not mode(p):
        return False
    ensure_path(p, stat.S_ISREG)
    group = data / "saves" / system
    return ensure_path(group, stat.S_ISDIR, absent=True) and any_raw(group, stem.casefold())


def policy(data, system, core_path, rom, cfg, template):
    if not supported(system, core_path, rom):
        return ""
    owned = has_owned_raw(data, system, rom.stem)
    if paired(data):
        if owned:
            raise Unsafe("a scoped save already exists; use an unpaired card until Home sync is compatible")
        return ""
    if not opted_in(data) and not owned:
        return ""
    # Turning the experiment off stops new reservations, not access to a
    # pre-existing, exactly owned save. select() proves its ROM and path again.
    if cfg_allows(data, cfg, (), template):
        return "candidate"
    if owned:
        raise Unsafe("a scoped save already exists; restore the previous save-directory settings before launching")
    return "override"


def select(data, run, system, core_path, rom, cfg, overrides, template=Path("/etc/banana/retroarch.cfg")):
    stem = rom.stem
    if not stem or stem.startswith(".") or any(ord(c) < 32 or ord(c) == 127 for c in rom.name):
        return None
    if policy(data, system, core_path, rom, cfg, template) != "candidate":
        return None
    owned = has_owned_raw(data, system, stem)
    try:
        override_safe = cfg_allows(data, cfg, overrides, template)
    except OSError:
        override_safe = False
    if not override_safe:
        if owned:
            raise Unsafe("a scoped save already exists; a game/core override prevents its normal route")
        return None
    saves = data / "saves"
    ensure_path(saves, stat.S_ISDIR)
    folded = stem.casefold()
    if any_raw(saves, folded):
        if owned:
            raise Unsafe("both flat and scoped raw saves exist; neither was opened automatically")
        return None
    # Old core directories, including renamed core labels, are never guessed.
    # Do not mistake another supported console's namespaced save as a flat/core one.
    for legacy in saves.iterdir():
        if legacy.name.casefold() in {*CORE_ROMS, "gba", "nds"}:
            continue
        m = mode(legacy)
        if stat.S_ISDIR(m) and any_raw(legacy, folded):
            raise Unsafe("existing core-folder raw save; use legacy layout without regrouping")
        if stat.S_ISLNK(m):
            return None
    try:
        digest = verify_rom(data, run, system, rom)
    except (Unsafe, OSError):
        digest = None
    if not digest:
        if owned:
            raise Unsafe("a scoped save already exists; this ROM path is no longer unambiguous")
        return None
    grouped = saves / system
    existing = ensure_path(grouped, stat.S_ISDIR, absent=True)
    current = any_raw(grouped, folded) if existing else False
    meta = data / "banana/raw-console-saves"
    mkdir_safe(meta)
    receipt = receipt_path(data, system, stem)
    target = json.dumps({"stem": stem, "sha256": digest}, sort_keys=True).encode("ascii") + b"\n"
    if mode(receipt):
        if read_small(receipt) != target:
            if owned:
                raise Unsafe("a scoped save belongs to different ROM bytes; it was not opened")
            return None
    elif current:
        if owned:
            raise Unsafe("existing save ownership became unavailable; nothing was opened")
        return None                                # existing without proof, never adopted
    else:
        if not opted_in(data) or paired(data):
            return None
        try:
            fd = os.open(receipt, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            if read_small(receipt) != target:
                return None
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(target)
                f.flush()
                os.fsync(f.fileno())
            sync_directory(meta)
    mkdir_safe(grouped)
    any_raw(grouped, folded)                        # recheck after opening the folder
    return grouped


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            os.fsync(fd)
        except OSError as err:
            if err.errno not in {errno.EINVAL, errno.ENOTSUP}:
                raise
            os.sync()   # some card filesystems do not implement directory fsync
    finally:
        os.close(fd)


def atomic(path, data):
    m = mode(path)
    if m and not stat.S_ISREG(m):
        raise Unsafe(f"unsafe config: {path}")
    fd, t = tempfile.mkstemp(prefix=".banana-console-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            if m and stat.S_IMODE(os.fstat(f.fileno()).st_mode) != stat.S_IMODE(m):
                os.fchmod(f.fileno(), stat.S_IMODE(m))
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(t, path)
        sync_directory(path.parent)
    finally:
        Path(t).unlink(missing_ok=True)


def guard(data, cfg, folder=None):
    marker = cfg.parent / ".banana-console-save-dir.keep"
    flat = os.fsencode(data / "saves")
    allowed = {os.fsencode(data / "saves" / s) for s in CORE_ROMS}
    if folder:
        dest = os.fsencode(folder)
        if dest not in allowed or mode(marker):
            raise Unsafe("unexpected pending save-directory guard")
        found = [l for l in read_small(cfg).splitlines(keepends=True)
                 if list(lines(l)) and list(lines(l))[0][0] == PATH_KEY]
        if len(found) != 1 or list(lines(found[0])) != [(PATH_KEY, flat)]:
            raise Unsafe("save config changed before launch")
        record = {"dir": os.fsdecode(dest), "line_hex": found[0].hex()}
        atomic(marker, json.dumps(record).encode("ascii") + b"\n")
        return
    if not mode(marker):
        return
    try:
        record = json.loads(read_small(marker))
        scoped = os.fsencode(record["dir"])
        replacement = bytes.fromhex(record["line_hex"])
        if scoped not in allowed or list(lines(replacement)) != [(PATH_KEY, flat)] \
                or replacement.splitlines(keepends=True) != [replacement]:
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise Unsafe("invalid save-directory guard") from exc
    original = read_small(cfg)
    kept = []
    at = None
    for line in original.splitlines(keepends=True):
        if list(lines(line)) == [(PATH_KEY, scoped)]:
            if at is None:
                at = len(kept)
        else:
            kept.append(line)
    if at is not None:
        # If a user set another explicit path since then, preserve it. Existing
        # global options and all savestate keys remain byte-for-byte.
        if not any(k == PATH_KEY for k, _ in lines(b"".join(kept))):
            if at < len(kept) and not replacement.endswith(b"\n"):
                replacement += b"\n"
            kept.insert(at, replacement)
        atomic(cfg, b"".join(kept))
    marker.unlink()
    sync_directory(marker.parent)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("policy", "select", "guard", "recover"))
    p.add_argument("--data", type=Path, default=Path("/data"))
    p.add_argument("--run", type=Path, default=Path("/run/banana"))
    p.add_argument("--template", type=Path, default=Path("/etc/banana/retroarch.cfg"))
    p.add_argument("--system", default="")
    p.add_argument("--core", default="")
    p.add_argument("--rom", type=Path, default=Path("."))
    p.add_argument("--override", action="append", default=[])
    p.add_argument("--folder", type=Path)
    args = p.parse_args()
    d = args.data
    cfg = d / "retroarch/retroarch.cfg"
    try:
        if args.action == "policy":
            # Read the untouched config before the legacy sort normalizer.
            print(policy(d, args.system, args.core, args.rom, cfg, args.template))
        elif args.action == "select":
            selected = select(d, args.run, args.system, args.core, args.rom, cfg, args.override, args.template)
            if selected:
                print(selected)
        else:
            if args.action == "guard" and not args.folder:
                p.error("guard needs --folder")
            guard(d, cfg, args.folder if args.action == "guard" else None)
    except (OSError, ValueError) as err:
        print(f"BananaOS: raw save path not safe: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
