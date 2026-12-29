#!/usr/bin/env python3
"""Seed the normal Banana Store GBA DS install once, without a network."""
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import stat
import shutil
import sys
import tempfile

VERSION = "1.9.6"
SHA256 = "5b13bb7c0f1548773a4deb2188f0ad5c201ce585d750d724aba516dbcea8f75a"
STORE = Path("/usr/share/banana/apps/store")
ZIP = Path(f"/usr/share/banana/offline-apps/gba-ds-v{VERSION}-linux-aarch64.zip")

# Immutable paths in the exact previously seeded official package (v1.9.1).
KNOWN_191 = {'README.md': '41ecffec693d1c2d304c07092f864c0db0edb13dd4a3f51d7f4fa8350ec4867e',
 'banana-play.sh': '816d9181b7b3fe468351cb6cf9b2b3b8909e3b1ed74a3467b7acf77aaec70767',
 'cheats/README.txt': '74288a6c3c1a29ae3a825dea1fe119a7e68c8f1bfcc86c87ea0cbb81d9475f2d',
 'es-play.sh': 'abf25ccedf47f7ddbc229051c9f742189cbd23072d2fbbf8dd7a4f9a335cca0a',
 'gamecontrollerdb.txt': '95514038ebe77ccd75924079d8078744f47e8f90e74ab7582b2b319989327ad7',
 'gba-ds': 'ad225a306a6c01d98884443355413200c282652253e0855587f4deca3ed1538d',
 'gba-ds.cfg': 'a148569b8b4897ca055532f0a39caf09cdcca2c579800c671f389c149ab02228',
 'images/icon.png': 'cf9b6caba4c932bff32e46931479dd503688ecdb3b47f1c872df8aa14ab390a7',
 'launch.sh': '857e2c230099201d609e301431fce992abe68c2c7d9f9f886c9806950211a60e',
 'licenses/GBA-DS-LICENSE.txt': '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986',
 'licenses/Jost-OFL.txt': '3cc70947dfb71a1afa639b26efa7939e792c9dbf32652332aab57c356697f77b',
 'licenses/README.txt': '760fb5bfe36195dab01a187f1f2885189f5a073e7f959139019ded05effa7f06',
 'licenses/UPSCALERS-LICENSE.txt': '3e2ca2f3e186f499862466fa692f4f7b531f8e32acfb69b7886510c6dee2e1ff',
 'licenses/libwebp-COPYING.txt': '5aec868f669e384a22372a4e8a1a6cd7d44c64cd451f960ca69cc170d1e13acf',
 'licenses/libwebp-PATENTS.txt': 'cc3273e0694ea5896145e0677699b53471b03ea43021ddc50e7923fbb9f5023c',
 'licenses/mGBA-LICENSE.txt': 'fab3dd6bdab226f1c08630b1dd917e11fcb4ec5e1e020e2c16f83a0a13863e85',
 'licenses/rcheevos-LICENSE.txt': 'bf820c034966a3b6be050bb85f94ec841a0b972bd5d477e362337d0574b5c219',
 'licenses/rzstd-LICENSE.txt': 'eafddeb09a00ae0314ee5e75865a209ee2a521af5a10d73fe6d9f97fa42e6d02',
 'licenses/wayland-COPYING.txt': '6eefcb023622a463168a5c20add95fd24a38c7482622a9254a23b99b7c153061',
 'licenses/wayland-protocols-COPYING.txt': 'f1a2b233e8a9a71c40f4aa885be08a0842ac85bb8588703c1dd7e6e6502e3124',
 'logos/README.txt': '0a45d55dd5f5e88ea15eb326d4fa5ebeff983fd896edf27d986f999a1ac86415',
 'overlays/README.txt': '5eaa8ec1b8fc4974b246009a85f9e7aaaf3cfc3a391eb7236fa2989d21d2e67a',
 'patches/README.txt': 'cc41368ff2ba9d766ff6f2d7d5a7f3c2c4fc664344ed05b16c8aae3b7e6de822',
 'screens.sh': '72b71416eb7072b1dad5e8085792b2c47e2837a2a04c1af38388ae8a9454f16c'}
KEEP = {"states", "gba-ds.cfg", "cheats", "logos", "overlays", "bug-reports", "patches"}


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stock191(dest):
    return dest.is_dir() and not dest.is_symlink() and all(
        (dest / rel).is_file() and not (dest / rel).is_symlink() and
        digest(dest / rel) == KNOWN_191[rel]
        for rel in ("gba-ds", "launch.sh", "licenses/README.txt"))


def preserve_old(dest, src):
    """Stage all user data first. Refuse collisions with a modified/custom runtime."""
    entries = sorted(dest.rglob("*"), key=lambda p: len(p.parts))
    for old in entries:
        rel = old.relative_to(dest)
        new = src / rel
        if old.is_symlink() or not (old.is_dir() or old.is_file()):
            return False
        if old.is_dir():
            if new.exists() and not new.is_dir():
                return False
            new.mkdir(parents=True, exist_ok=True)
        else:
            if new.exists() and not new.is_file():
                return False
            if new.exists() and rel.parts[0] not in KEEP:
                if KNOWN_191.get(rel.as_posix()) != digest(old):
                    return False
                # This unmodified stock file is replaced by the new release.
                continue
            new.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old, new)
    return True


def seed(root="", package=ZIP, store_dir=STORE):
    if not package.is_file():
        return "missing package"
    base = Path(root + "/data/store")
    data = base / "data"
    data.mkdir(parents=True, exist_ok=True)
    marker = data / ".banana-gbads-seeded"
    dest = base / "apps/gbads"
    os.environ["RNDS_STORE_PLATFORM"] = "banana"
    os.environ["RNDS_STORE_ROOT"] = root
    os.environ["RNDS_STORE_DATA"] = str(data)
    with (data / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # Upgrade only the untouched old Store release, and keep its full prior directory.
        # A pending marker distinguishes an interrupted swap from a later user uninstall.
        backup = data / ".gbads-before-1.9.6"
        pending = data / ".gbads-upgrade-pending"
        if pending.is_file() and not pending.is_symlink():
            if not dest.exists() and not dest.is_symlink() and backup.is_dir() and not backup.is_symlink():
                os.replace(backup, dest)
            if dest.is_dir() and not dest.is_symlink():
                pending.unlink()
            else:
                return "interrupted GBA DS update preserved"
        upgrade = stock191(dest) and not backup.exists() and not backup.is_symlink()
        if not upgrade:
            if marker.exists():
                return "already seeded"
            if dest.exists() or dest.is_symlink():
                marker.touch()
                return "existing GBA DS preserved"
        with package.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != SHA256:
                raise ValueError("GBA DS seed checksum mismatch")
        loader = importlib.machinery.SourceFileLoader("banana_store", str(store_dir/"rocknixds-store"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        store = importlib.util.module_from_spec(spec)
        loader.exec_module(store)
        catalog = json.loads((store_dir/"catalog.json").read_text())
        app = next(a for a in catalog["apps"] if a["id"] == "gbads")
        lay = store.layout(app)
        if Path(store.P(lay["dest"])) != dest or lay["root"] != "gba-ds":
            raise ValueError("Unexpected GBA DS Store layout")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".banana-gbads-", dir=dest.parent) as work:
            store.extract(str(package), work)
            src = Path(work) / "gba-ds"
            if store.own_version(str(src), lay) != VERSION:
                raise ValueError("Unexpected GBA DS package version")
            for p in src.rglob("*"):
                if p.is_symlink() or not (p.is_file() or p.is_dir()):
                    raise ValueError("Unexpected GBA DS package entry")
                if p.is_file() and (p.suffix == ".sh" or p.name == "gba-ds"):
                    p.chmod(stat.S_IMODE(p.stat().st_mode) | 0o111)
            for name in ("gba-ds", "launch.sh", "gba-ds.cfg"):
                if not (src / name).is_file():
                    raise ValueError("Incomplete GBA DS package")
            # Native preferences are higher precedence, including existing saves and patches.
            if upgrade:
                if not preserve_old(dest, src):
                    return "custom GBA DS preserved"
                if not stock191(dest):
                    return "changed GBA DS preserved"
                # The boot seeder runs before the UI; do not move a running Store app.
                if not root:
                    store.check_idle(lay)
                pending.touch(exist_ok=False)
                os.sync()
                os.replace(dest, backup)
                try:
                    os.replace(src, dest)
                except OSError:
                    os.replace(backup, dest)
                    pending.unlink()
                    raise
                os.sync()
                pending.unlink()
            else:
                states = src / "states"
                states.mkdir(exist_ok=True)
                (states/"prefs.cfg").write_text("language = ko\nlanguage_asked = 1\n", encoding="ascii")
                os.rename(src, dest)
        # Register the same Apps entry a normal Store install creates. The Store
        # finds the version from licenses/README.txt, just as for an online install.
        store.list_in_menu(app, lay)
        marker.touch()
        return ("updated GBA DS " if upgrade else "installed GBA DS ") + VERSION

if __name__ == "__main__":
    try:
        print(seed())
    except (OSError, KeyError, ValueError, StopIteration) as error:
        print("GBA DS seed:", error, file=sys.stderr)
        sys.exit(1)
