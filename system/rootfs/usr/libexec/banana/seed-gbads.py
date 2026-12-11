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
import sys
import tempfile

VERSION = "1.9.1"
SHA256 = "3ed05edf9716d6bb07de45d3f81b45f4ff97259bc5b97c1cc9563ee93bc98917"
STORE = Path("/usr/share/banana/apps/store")
ZIP = Path(f"/usr/share/banana/offline-apps/gba-ds-v{VERSION}-linux-aarch64.zip")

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
        if marker.exists():
            return "already seeded"
        # Respect an existing Store install or retained preferences from a user uninstall.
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
            # Native preferences are higher precedence and the Store keeps states/.
            states = src / "states"
            states.mkdir()
            (states/"prefs.cfg").write_text("language = ko\nlanguage_asked = 1\n", encoding="ascii")
            os.rename(src, dest)
        # Register the same Apps entry a normal Store install creates. The Store
        # finds the version from licenses/README.txt, just as for an online install.
        store.list_in_menu(app, lay)
        marker.touch()
        return "installed GBA DS " + VERSION

if __name__ == "__main__":
    try:
        print(seed())
    except (OSError, KeyError, ValueError, StopIteration) as error:
        print("GBA DS seed:", error, file=sys.stderr)
        sys.exit(1)
