"""Merge pre-0.7.4 EasyPSP data without replacing either profile's originals."""
import errno
import filecmp
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TRIAL = "banana/easyemu/userdata/psp-2.0-trial/config/ppsspp/PSP"
OLD = "banana/easyemu/userdata/psp/config/ppsspp/PSP"
DIRS = (
    "SAVEDATA", "PPSSPP_STATE", "Cheats", "NAND", "GAME", "TEXTURES", "SCREENSHOT",
    "PLUGINS", "VIDEO", "AUDIO", "MUSIC", "PICTURE", "PHOTO", "SHADERS", "THEMES", "OVERLAYS",
)
ATOMIC_TREES = {"SAVEDATA", "NAND", "GAME"}


def present(path):
    return path.exists() or path.is_symlink()


def copy_missing(src, dst):
    """Do not expose a partially copied save after power loss or ENOSPC."""
    with tempfile.TemporaryDirectory(prefix=".easypsp-copy-", dir=dst.parent) as tmp:
        ready = Path(tmp) / "ready"
        if src.is_dir():
            shutil.copytree(src, ready, ignore=lambda p, names: [
                n for n in names if (Path(p) / n).is_symlink() or
                not ((Path(p) / n).is_dir() or (Path(p) / n).is_file())
            ], copy_function=shutil.copyfile)
        else:
            shutil.copyfile(src, ready)
        if not present(dst):
            os.rename(ready, dst)


def share(data, log=print):
    """Caller serializes migration with the same lock used for PSP launches."""
    old = data / OLD
    shared = data / TRIAL
    shared.mkdir(parents=True, exist_ok=True)
    marker = shared.parent / ".banana-shared-v1"
    if not marker.exists():
        conflicts = []

        def merge(src, dst, rel):
            if src.is_symlink() or not (src.is_file() or src.is_dir()):
                return
            if not present(dst):
                copy_missing(src, dst)
            elif dst.is_symlink():
                conflicts.append(str(rel))
            elif src.is_dir() and dst.is_dir() and not any(dst.iterdir()):
                # PPSSPP may already have made an empty placeholder directory.
                dst.rmdir()
                copy_missing(src, dst)
            elif src.is_dir() and dst.is_dir() and not (
                (len(rel.parts) > 1 and rel.parts[0] in ATOMIC_TREES) or rel.parts[0] == "NAND"
            ):
                names = {p.name.casefold(): p for p in dst.iterdir()}
                for child in sorted(src.iterdir()):
                    merge(child, names.get(child.name.casefold(), dst / child.name), rel / child.name)
            elif not (src.is_file() and dst.is_file() and filecmp.cmp(src, dst, shallow=False)):
                conflicts.append(str(rel))

        names = {p.name.casefold(): p for p in shared.iterdir()}
        if old.is_dir() and not old.is_symlink():
            for child in sorted(old.iterdir()):
                if child.name.casefold() != "system":
                    merge(child, names.get(child.name.casefold(), shared / child.name), Path(child.name))
        if conflicts:
            log("EasyPSP: keeping existing 2.0 files; Old originals remain at " + str(old))
            log("Conflicts: " + ", ".join(conflicts))
        tmp = marker.with_suffix(".new")
        tmp.write_text("1\n", encoding="ascii")
        os.replace(tmp, marker)
    for name in DIRS:
        # Keep the filesystem's original case for existing optional PSP folders.
        if not any(p.name.casefold() == name.casefold() for p in shared.iterdir()):
            (shared / name).mkdir()
    return shared


def bios_link(data, log=print, mount=subprocess.run, bind_marker=None):
    """A real link on Unix filesystems; a device-only bind alias on exFAT."""
    shared = data / TRIAL
    shared.mkdir(parents=True, exist_ok=True)
    psp_bios = data / "bios/psp"
    psp_bios.mkdir(parents=True, exist_ok=True)
    alias = psp_bios / "PSP"
    if present(alias):
        if alias.exists() and os.path.samefile(alias, shared):
            return True
        if alias.is_symlink() or not alias.is_dir() or any(alias.iterdir()):
            log(f"EasyPSP: leaving existing {alias} untouched")
            return False
    else:
        try:
            alias.symlink_to(os.path.relpath(shared, alias.parent), target_is_directory=True)
            return True
        except OSError as e:
            if e.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EINVAL):
                raise
        alias.mkdir(exist_ok=True)
    if mount(["mount", "--bind", str(shared), str(alias)], check=False).returncode != 0:
        return False
    if bind_marker is not None:
        bind_marker.touch()
    return True


if __name__ == "__main__":
    try:
        sys.exit(0 if bios_link(Path(sys.argv[1]), bind_marker=Path("/run/banana/psp-bios-bind")) else 1)
    except OSError as e:
        print(f"EasyPSP BIOS shortcut: {e}", file=sys.stderr)
        sys.exit(1)
