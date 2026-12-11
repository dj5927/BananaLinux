"""Use PPSSPP's per-disc INI for settings shared by the two menus."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
import sys

FIELDS = {
    "resolution": ("Graphics", "InternalResolution", {str(i): str(i) for i in range(1, 11)} | {"auto": "0"}),
    "frameskip": ("Graphics", "FrameSkip", {str(i): str(i) for i in range(5)} | {"auto": "0"}),
    "filter": ("Graphics", "TextureFiltering", {"auto": "1", "nearest": "2", "linear": "3", "auto-max": "4"}),
    "vsync": ("Graphics", "VerticalSync", {"on": "True", "off": "False"}),
    "sound": ("Sound", "Enable", {"on": "True", "off": "False"}),
}
BOOL = {"true": "on", "1": "on", "false": "off", "0": "off"}
HEADER = re.compile(r"^\s*\[([^\]]+)\]")
ENTRY = re.compile(r"^\s*([^;#=][^=]*?)\s*=\s*(.*?)\s*$")
DISC = re.compile(r"[A-Za-z0-9_-]{1,32}")

def location(data, new, disc):
    if not DISC.fullmatch(disc):
        raise ValueError("Invalid PSP disc ID")
    return (data / "easyemu/userdata" / ("psp-2.0-trial" if new else "psp") /
            "config/ppsspp/PSP/SYSTEM" / (disc + "_ppsspp.ini"))

def values(path):
    if path.is_symlink():
        raise ValueError("Unexpected PSP profile symlink")
    try:
        with path.open(encoding="utf-8-sig") as f:
            rows = f.read(2_000_001)
    except FileNotFoundError:
        return {}
    if len(rows) > 2_000_000:
        raise ValueError("PSP profile is too large")
    out, section = {}, ""
    for line in rows.splitlines():
        if header := HEADER.match(line):
            section = header[1]
        elif entry := ENTRY.match(line):
            key, val = entry.groups()
            if not key.startswith(("#", ";")):
                out[section, key] = val.strip().split(";", 1)[0].strip()
    return out

def read_native(path, pending=True):
    src = values(path)
    out = {}
    for key, (section, field, choices) in FIELDS.items():
        if (section, field) not in src:
            continue
        raw = src[section, field]
        v = next((k for k, val in choices.items() if raw.lower() == val.lower()), None)
        if key in ("vsync", "sound"):
            v = BOOL.get(raw.lower())
        if key == "frameskip" and BOOL.get(src.get(("Graphics", "AutoFrameSkip"), "").lower()) == "on":
            v = "native-auto"
        # A native value outside the front-end's selectable range must still
        # suppress a global Banana override. Do not replace it on mere viewing.
        out[key] = v if v is not None else "native-custom"
    if pending:
        for k, v in read_pending(path).items():
            if v is None:
                out.pop(k, None)
            else:
                out[k] = v
    return out

def atomic(path, text):
    if path.is_symlink():
        raise ValueError("Unexpected PSP profile symlink")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                     prefix=".psp-native-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

def validate(key, value):
    if key not in FIELDS or (value is not None and
       value not in FIELDS[key][2] and (key, value) != ("frameskip", "native-auto")):
        raise ValueError("Invalid PSP profile option")

def edit(path, changes):
    for k, v in changes.items():
        validate(k, v)
    old = path.exists()
    values(path)  # validate size, encoding and ownership before writing
    if not old and all(v is None for v in changes.values()):
        return
    lines = path.read_text(encoding="utf-8-sig").splitlines() if old else []
    patches = {}
    for k, v in changes.items():
        section, option, choices = FIELDS[k]
        dest = patches.setdefault(section, {})
        if k == "frameskip":
            dest["AutoFrameSkip"] = None if v is None else "True" if v == "native-auto" else "False"
        dest[option] = None if v is None else "1" if v == "native-auto" else choices[v]
    remaining = list(lines)
    # Remove every overridden instance, then write the canonical key into its
    # last section. Other fields and comments are left exactly as they were.
    name = ""
    kept = []
    for row in remaining:
        if header := HEADER.match(row):
            name = header[1]
        elif (match := ENTRY.match(row)) and match[1] in patches.get(name, {}):
            continue
        kept.append(row)
    for section, params in patches.items():
        add = [f"{k} = {v}" for k, v in params.items() if v is not None]
        if not add:
            continue
        offsets = [i for i,r in enumerate(kept) if (m:=HEADER.match(r)) and m[1]==section]
        if not offsets:
            kept += ([""] if kept else []) + [f"[{section}]"] + add
        else:
            end = next((i for i in range(offsets[-1]+1,len(kept)) if HEADER.match(kept[i])), len(kept))
            kept[end:end] = add
    if not old:
        # Match creating the configuration from the current native profile.
        controls = values(path.with_name("controls.ini"))
        entries = [f"{k} = {v}" for (s,k),v in controls.items() if s=="ControlMapping"]
        if entries:
            kept += ["", "[ControlMapping]"] + entries
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic(path, "\ufeff" + "\n".join(kept) + "\n")

def pending_file(path):
    return path.with_suffix(".banana-pending.json")

def read_pending(path):
    sidecar = pending_file(path)
    if sidecar.is_symlink():
        raise ValueError("Unexpected PSP pending profile symlink")
    try:
        updates = json.loads(sidecar.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(updates, dict):
        raise ValueError("Invalid PSP pending profile")
    for k, v in updates.items():
        validate(k, v)
    return updates

def menu_choices(key, choices):
    if key == "resolution":
        return (("inherit", "As in Settings"), *choices, *((str(i),f"{i}x") for i in range(4,11)))
    if key == "filter":
        return (("inherit", "As in Settings"), *choices, ("auto-max", "Auto Max Quality"))
    rest = tuple((v,n) for v,n in choices if v!="auto")
    if key == "frameskip":
        rest += (("3","3"),("4","4"),("native-auto","Automatic frame skipping"))
    return (("inherit","As in Settings"), *rest)

def update(path, key, value, defer=False):
    update_many(path, {key: value}, defer)

def update_many(path, changes, defer=False):
    for key,value in changes.items():
        validate(key, value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / ".banana-psp-native.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_pending(path)
        state.update(changes)
        if defer:
            atomic(pending_file(path), json.dumps(state))
        else:
            edit(path, state)
            pending_file(path).unlink(missing_ok=True)

def apply_pending(path):
    if not path.parent.is_dir():
        return
    with (path.parent / ".banana-psp-native.lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_pending(path)
        if state:
            edit(path,state)
            pending_file(path).unlink(missing_ok=True)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=("view","set"))
    p.add_argument("data", type=Path)
    p.add_argument("version", choices=("old","new"))
    p.add_argument("disc")
    p.add_argument("key", nargs="?")
    p.add_argument("value", nargs="?")
    p.add_argument("--defer", action="store_true")
    a = p.parse_args()
    try:
        row = location(a.data, a.version=="new", a.disc)
        if a.action == "set":
            update(row, a.key, a.value or None, a.defer)
        else:
            for k,v in read_native(row).items():
                print(f"{k}={v}")
    except (OSError, ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0
