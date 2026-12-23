#!/usr/bin/python3
"""System folders for fresh native saves. Legacy save trees stay authoritative."""
import hashlib
import os
from pathlib import Path
import re
import stat
import sys


def save_dir(data, legacy, relative, log, alias=None):
    target = data / relative
    try:
        mode = legacy.lstat().st_mode
    except FileNotFoundError:
        mode = None
    if mode is not None:
        # A custom directory link or installed SD bind still owns this profile.
        if stat.S_ISLNK(mode):
            if not legacy.is_dir():
                raise OSError(f"Invalid existing save directory: {legacy}")
            log(f"Keeping existing save directory: {legacy}")
            return legacy
        if not stat.S_ISDIR(mode):
            raise OSError(f"Invalid existing save directory: {legacy}")
        # eMMC binds the old engine path onto saves/psx or states/psx.
        # A nested duckstation dir there is the new target, not old data.
        aliased = alias is not None and alias.is_dir() and legacy.samefile(alias)
        if any(not aliased or entry.name != target.name for entry in legacy.iterdir()):
            log(f"Keeping existing save directory: {legacy}")
            return legacy
    # On a fresh profile never route engine writes through a stale link to
    # another emulator/card. Only create the requested part of the media tree.
    parent = data
    for part in relative.parts:
        parent /= part
        parent.mkdir(exist_ok=True)
        if parent.is_symlink() or not parent.is_dir():
            raise OSError(f"Invalid system save directory: {parent}")
    return target


def kyuhachi_states(data, key, log):
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise ValueError("Invalid Kyuhachi disk identity")
    legacy = data / "banana/kyuhachix/games" / key / "saves"
    return save_dir(data, legacy, Path("states/pc98/kyuhachi") / key, log)


def easyrpg_archive_saves(data, archive, log):
    # Reuse the original sidecar for any existing data, including game
    # extensions (.lgs, DynRPG data, and custom output) that are not .lsd.
    # Do not use the potentially shared parent directory as the game identity.
    if not archive.is_absolute() or not archive.is_file() or archive.suffix.lower() not in (".zip", ".easyrpg"):
        raise ValueError("Invalid EasyRPG archive")
    key = hashlib.sha256(os.fsencode(archive)).hexdigest()
    legacy = archive.with_name(archive.name + ".save")
    return save_dir(data, legacy, Path("saves/easyrpg") / key, log)


if __name__ == "__main__":
    log = lambda msg: print(msg, file=sys.stderr)
    try:
        kind, root, value = sys.argv[1:]
        if kind == "kyuhachi":
            print(kyuhachi_states(Path(root), value, log))
        elif kind == "easyrpg-archive":
            print(easyrpg_archive_saves(Path(root), Path(value), log))
        else:
            raise ValueError("Unknown standalone save format")
    except (OSError, ValueError) as error:
        log(str(error))
        sys.exit(1)
