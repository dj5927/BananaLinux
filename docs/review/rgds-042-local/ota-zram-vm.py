#!/usr/bin/env python3
"""Run one OTA kernel/root on private virtual SD; no loop, mounts, sudo, or network."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import tarfile
import tempfile
import time

M = 1024 * 1024
assert M % 512 == 0
DTBS = {"rgds": "rk3568-anbernic-rg-ds.dtb",
        "rgds-plus": "rk3568-anbernic-rg-ds-plus.dtb"}

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("ota", type=Path)
p.add_argument("sha256", help="Trusted outer OTA digest")
p.add_argument("scratch", type=Path, help="Existing ext4 scratch directory; a new private subdirectory is created")
p.add_argument("--prepare-only", action="store_true", help="Write/verify virtual GPT only; don't start QEMU")
p.add_argument("--timeout", type=int, default=180)
a = p.parse_args()
if not re.fullmatch("[0-9a-fA-F]{64}", a.sha256):
    p.error("trusted outer SHA-256 is required")
if not stat.S_ISREG(a.ota.lstat().st_mode):
    p.error("OTA input must be a regular file (no device or symlink)")
tools = ["sfdisk", "mformat", "mmd", "mcopy", "lz4"]
if not a.prepare_only:
    tools.append("qemu-system-aarch64")
for x in tools:
    if not shutil.which(x):
        p.error(f"missing command: {x}")
with a.ota.open("rb") as f:
    if hashlib.file_digest(f, "sha256").hexdigest() != a.sha256.lower():
        p.error("outer OTA digest mismatch")
    f.seek(0)
    t = tarfile.open(fileobj=f, mode="r:")
    prefix = a.ota.name.removesuffix(".tar")
    members = {}
    for ent in t:
        if ent.isdir() and ent.name.rstrip("/") == prefix:
            continue
        parent, sep, name = ent.name.partition("/")
        if parent != prefix or not sep or not re.fullmatch(r"[A-Za-z0-9._-]+", name) or name in (".", "..") or name in members or not ent.isfile():
            p.error(f"unsafe/unexpected OTA member: {ent.name!r}")
        members[name] = ent
    def small(n, limit=65536):
        en = members[n]
        if en.size > limit:
            p.error(f"{n}: invalid size")
        return t.extractfile(en).read()
    board = small("board").decode().strip()
    version = small("VERSION").decode().strip()
    if board not in DTBS or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version) or prefix != f"banana-{board}-{version}.update":
        p.error("board/version/OTA filename mismatch")
    dtb = DTBS[board]
    sums = {}
    for line in small("sha256sums").decode().splitlines():
        digest, name = line.split(None, 1)
        if name in sums or not re.fullmatch("[a-fA-F0-9]{64}", digest):
            p.error("invalid OTA checksum manifest")
        sums[name] = digest.lower()
    take = ("Image", dtb, "rootfs.squashfs")
    if not set(take) <= set(sums) & set(members):
        p.error("missing kernel, board DTB, rootfs or checksum")
    if not (0 < members["rootfs.squashfs"].size <= 512*M and 0 < members["Image"].size < 60*M and 0 < members[dtb].size < M):
        p.error("firmware member does not fit virtual card")
    work = Path(tempfile.mkdtemp(prefix="ota-qemu-smoke-", dir=a.scratch.resolve(strict=True)))
    print(f"QEMU scratch (not flashable): {work}", flush=True)
    def run(*cmd, **kw):
        return subprocess.run(cmd, cwd=work, check=True, **kw)
    card = work/"card.img"
    with card.open("xb") as c:
        c.truncate(2 * 1024 * M)
    def sector(mib):
        return mib*M//512
    run("sfdisk", "--no-reread", "--no-tell-kernel", str(card), text=True, input=
        f'label: gpt\nunit: sectors\n'
        f'start={sector(16)}, size={sector(64)}, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="boot"\n'
        f'start={sector(80)}, size={sector(512)}, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name="banana-root-a"\n'
        f'start={sector(592)}, size={sector(512)}, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name="banana-root-b"\n',
        stdout=subprocess.DEVNULL)
    gpt = json.loads(run("sfdisk", "--json", str(card), stdout=subprocess.PIPE).stdout)["partitiontable"]["partitions"]
    if [(x["start"], x["size"], x["name"]) for x in gpt] != [(sector(i), sector(n), label)
            for i,n,label in [(16,64,"boot"),(80,512,"banana-root-a"),(592,512,"banana-root-b")]]:
        p.error("unexpected GPT")
    def copy_checked(n, out):
        h = hashlib.sha256()
        with t.extractfile(members[n]) as src:
            for buf in iter(lambda: src.read(M), b""):
                h.update(buf)
                out.write(buf)
        if h.hexdigest() != sums[n]:
            p.error(f"inner checksum mismatch: {n}")
    for n in take[:2]:
        with (work/n).open("xb") as f:
            copy_checked(n, f)
    with card.open("r+b") as c:
        c.seek(80*M)
        copy_checked("rootfs.squashfs", c)
        c.seek(80*M)
        if c.read(4) != b"hsqs":
            p.error("rootfs lacks little-endian squashfs magic")

ext = work/"extlinux.conf"
ext.write_text("DEFAULT a\nTIMEOUT 0\nPROMPT 0\n" + "".join(
    f"LABEL {slot}\n  LINUX /{slot}/Image\n  FDT /{slot}/{dtb}\n"
    f"  APPEND root=PARTUUID={gpt[i]['uuid']} rootfstype=squashfs ro rootwait quiet loglevel=3 "
    "console=ttyS2,1500000 init=/sbin/init rcupdate.rcu_expedited=1 cpufreq.default_governor=performance "
    "driver_async_probe=Goodix-TS\n" for i,slot in [(1,"a"),(2,"b")]), encoding="ascii")
with (work/"boot.fat").open("xb") as f:
    f.truncate(64*M)
run("mformat","-i","boot.fat","-F","-T",str(sector(64)),"-v","BANANA-BOOT","::")
run("mmd","-i","boot.fat","::/a","::/extlinux")
run("mcopy","-i","boot.fat","Image",dtb,"::/a/")
run("mcopy","-i","boot.fat","extlinux.conf","::/extlinux/extlinux.conf")
with (work/"boot.fat").open("rb") as src, card.open("r+b") as dst:
    dst.seek(16*M)
    shutil.copyfileobj(src,dst,M)
(work/"boot.fat").unlink()
# Pick files from FAT, not the temporary copies used to populate it.
fat = f"card.img@@{16*M}"
run("mcopy","-i",fat,"::/extlinux/extlinux.conf","verified-extlinux.conf")
if ext.read_bytes() != (work/"verified-extlinux.conf").read_bytes():
    p.error("extlinux round trip mismatch")
root = re.search(r"^  APPEND (root=PARTUUID=\S+)", ext.read_text(), re.M)[1]
run("mcopy","-i",fat,"::/a/Image","selected.Image")
with (work/"selected.Image").open("rb") as f:
    magic = f.read(4)
if magic in (bytes.fromhex("04224d18"), bytes.fromhex("02214c18")):
    run("lz4","-d","-q","selected.Image","kernel.raw")
else:
    (work/"selected.Image").rename(work/"kernel.raw")
with (work/"kernel.raw").open("rb") as f:
    f.seek(0x38)
    if f.read(4) != b"ARM\x64":
        p.error("not a raw ARM64 kernel image")
print(f"Verified {board} {version}: slot a, {root}", flush=True)
if a.prepare_only:
    raise SystemExit(0)

# Run exact packaged helper inside QEMU's private guest; no host swap or devices.
append = f"{root} rootfstype=squashfs ro rootwait console=ttyAMA0 loglevel=3 init=/bin/sh"
qemu = ["qemu-system-aarch64","-machine","virt,accel=tcg,acpi=off","-cpu","cortex-a55",
        "-smp","2","-m","1024","-display","none","-nic","none","-no-reboot",
        "-kernel","kernel.raw","-append",append,"-device","sdhci-pci",
        "-drive","if=none,id=sd,file=card.img,format=raw,cache=writeback","-device","sd-card,drive=sd",
        "-serial","stdio","-monitor","none"]
import select
cmd = """mount -t proc proc /proc; mount -t sysfs sysfs /sys; mount -t devtmpfs devtmpfs /dev; mount -t tmpfs tmpfs /run; mount -t tmpfs tmpfs /tmp; if /usr/libexec/banana/zram up && grep -q /dev/zram0 /proc/swaps && grep -q '\\[lz4\\]' /sys/block/zram0/comp_algorithm && test "$(cat /sys/block/zram0/disksize)" -gt 0 && /usr/libexec/banana/zram down && ! grep -q /dev/zram /proc/swaps; then printf '\\nZRAM_%s\\n' VERIFIED; else printf '\\nZRAM_%s\\n' FAILED; fi; poweroff -f
"""
process=subprocess.Popen(qemu,cwd=work,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
buf=b"";sent=False;deadline=time.monotonic()+a.timeout
try:
    with (work/"zram-serial.log").open("wb") as log:
        while time.monotonic()<deadline:
            if select.select([process.stdout],[],[],0.5)[0]:
                import os
                chunk=os.read(process.stdout.fileno(),65536)
                if not chunk: break
                log.write(chunk);log.flush();buf+=chunk
                if not sent and (b"/ #" in buf or b"# " in buf):
                    process.stdin.write(cmd.encode());process.stdin.flush();sent=True
                if b"\nZRAM_VERIFIED\r\n" in buf or b"\nZRAM_VERIFIED\n" in buf:
                    print("PASS: real packaged zram up/LZ4/swap/down inside guest",flush=True);break
                if b"\nZRAM_FAILED\r\n" in buf or b"\nZRAM_FAILED\n" in buf: raise RuntimeError("guest zram test failed")
            if process.poll() is not None:break
        else: raise RuntimeError("guest zram test timed out")
    if b"\nZRAM_VERIFIED" not in buf:raise RuntimeError("guest zram test failed; see zram-serial.log")
finally:
    if process.poll() is None:
        process.terminate()
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill();process.wait()
