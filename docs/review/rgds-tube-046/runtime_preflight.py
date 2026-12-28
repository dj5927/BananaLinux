"""Read-only owner preflight contract, not a mount implementation.

Observations must come from the future trusted kernel-side supervisor, never
from SD metadata or app input. The pin must be immutable in firmware.
"""
import re

POINT = "/run/banana/tube-runtime"
HEX = re.compile(r"[a-f0-9]{64}\Z")
DEVICE = re.compile(r"[0-9]+:[0-9]+\Z")

def decode(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), value)

def parse_mountinfo(text):
    records, ids = [], set()
    for line in text.splitlines():
        if not line:
            continue
        lead, sep, tail = line.partition(" - ")
        p, f = lead.split(), tail.split()
        if not sep or len(p) < 6 or len(f) != 3:
            raise ValueError("invalid mountinfo")
        mid, parent, dev, root, point, opts = p[:6]
        if not mid.isdecimal() or not parent.isdecimal() or not DEVICE.fullmatch(dev):
            raise ValueError("invalid mount identity")
        mid = int(mid)
        if mid in ids:
            raise ValueError("duplicate mount id")
        ids.add(mid)
        records.append((mid, dev, decode(root), decode(point), set(opts.split(",")),
                        f[0], set(f[2].split(","))))
    return records

def verify(text, pin, observed):
    """Compare independently observed mapping parameters and mount identity.

    The trusted caller must obtain actual kernel mapping parameters and hold
    the mount through the session; a matching string supplied by an app is
    not proof. This does not perform any device operations.
    """
    keys = ("root_hash", "salt", "format", "algorithm", "data_block_size",
            "hash_block_size", "superblock", "data_blocks")
    if any(not isinstance(pin.get(k), str) or not HEX.fullmatch(pin[k])
           for k in keys[:2]):
        raise ValueError("invalid immutable digest")
    if tuple(pin.get(k) for k in keys[2:7]) != (1, "sha256", 4096, 4096, False):
        raise ValueError("invalid format")
    if type(pin.get("data_blocks")) is not int or pin["data_blocks"] <= 0:
        raise ValueError("invalid block count")
    if observed.get("mapping_readonly") is not True or observed.get("verity_target") is not True:
        raise ValueError("wrong mapping target")
    if any(observed.get(k) != pin[k] for k in keys):
        raise ValueError("mapping pin mismatch")
    rows = parse_mountinfo(text)
    matches = [r for r in rows if r[3] == POINT]
    if len(matches) != 1 or any(r[3].startswith(POINT + "/") for r in rows):
        raise ValueError("missing, stacked or nested runtime mount")
    mid, dev, root, point, opts, fs, superopts = matches[0]
    if mid != observed.get("mount_id") or dev != observed.get("device"):
        raise ValueError("mount identity mismatch")
    if root != "/" or fs != "squashfs":
        raise ValueError("wrong runtime filesystem")
    if not {"ro","nosuid","nodev"} <= opts or {"rw","noexec"} & opts:
        raise ValueError("missing runtime mount restrictions")
    if "ro" not in superopts or "rw" in superopts:
        raise ValueError("runtime superblock writable")
    return mid, dev
