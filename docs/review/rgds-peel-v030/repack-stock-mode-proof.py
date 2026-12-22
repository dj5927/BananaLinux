"""Exercise the actual exact published RG root inode modes without a large copy."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

image=Path(sys.argv[1]).resolve(strict=True)
script=Path(sys.argv[2]).resolve(strict=True)
m=runpy.run_path(str(script))
targets=(*m["RG_STOCK_SUID"],"tmp")
orig=m["squash_metadata"](image)
with tempfile.TemporaryDirectory(dir=script.parent,prefix="exact-rg-mode-") as directory:
 root=Path(directory)/"stock"; rebuilt=Path(directory)/"mode.sqsh"
 subprocess.run(["unsquashfs","-d",root,"-no-progress","-processors","2",image,*targets],check=True)
 assert all((root/path).stat().st_mode & 0o4000 == 0 for path in m["RG_STOCK_SUID"]), os.getuid()
 m["restore_exact_stock_suid"](root,orig,image)
 subprocess.run(["mksquashfs",root,rebuilt,"-noappend","-all-root","-b","262144","-comp","zstd","-no-progress","-processors","2"],check=True)
 final=m["squash_metadata"](rebuilt)
 expected={f"squashfs-root/{target}":orig[f"squashfs-root/{target}"] for target in targets}
 observed={path:final[path] for path in expected}
 m["require_metadata_equal"](observed,expected)
 for path in m["RG_STOCK_SUID"]:
  assert subprocess.check_output(["unsquashfs","-cat",image,path])==subprocess.check_output(["unsquashfs","-cat",rebuilt,path])
 # Must fail closed when the original revision/mode/provenance is not known.
 tampered=dict(orig)
 entry=tampered["squashfs-root/bin/busybox"]
 tampered["squashfs-root/bin/busybox"]=("-rwxr-xr-x",*entry[1:])
 try: m["restore_exact_stock_suid"](root,tampered,image)
 except AssertionError: pass
 else: raise AssertionError("accepted unexpected baseline mode")
 # Reject a changed executable even when its type, mode and size look correct.
 edited=root/"bin/busybox"
 original=edited.read_bytes()
 edited.write_bytes(bytes([original[0]^1])+original[1:])
 try: m["restore_exact_stock_suid"](root,orig,image)
 except AssertionError: pass
 else: raise AssertionError("accepted changed executable bytes")
print("Exact published stock: only recorded 4755/4750 restored; sticky 1777 unchanged; bytes exact; unrecorded privilege denied.")
