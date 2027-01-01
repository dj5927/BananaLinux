#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the product launcher with a clean and an existing /data for both boards."""
import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch
import zipfile

w=Path(__file__).resolve().parent
tree=Path(sys.argv[3]).resolve(strict=True) if len(sys.argv)>3 else w/"tree"
seed=Path(sys.argv[1]).resolve(strict=True)
official=Path(sys.argv[2]).resolve(strict=True)
launcher=tree/"system/rootfs/usr/libexec/banana/peel-3ds"
app=runpy.run_path(str(launcher))
app["verify_offline"](seed)
assert "curl" not in launcher.read_text() and "https://" not in launcher.read_text()
with zipfile.ZipFile(seed) as z, zipfile.ZipFile(official) as src:
 names=z.namelist()
 assert len(names)==52 and len(set(names))==52
 assert all(x.startswith("store/apps/peel3ds/") and "vulkan" not in x.lower() and not x.endswith("/peel-cia") and "/store/tiles/" not in x for x in names)
 for n in ("icon.png","logo.png","tile.png"):
    p="store/apps/peel3ds/"+n
    assert z.read(p).startswith(b"\x89PNG\r\n\x1a\n") and z.read(p)!=src.read(p)
 for n in ("runtime/peel","runtime/azahar_libretro.so","runtime/mesa/libgallium-26.3.1.so","NotoSansKR-600.ttf"):
    p="store/apps/peel3ds/"+n; assert z.read(p)==src.read(p)
def no_network(*args,**kwargs):
    raise AssertionError("subprocess/network attempted during verified offline install")
for board in ("rgds","rgds-plus"):
 with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()),prefix="peel036-fixture-") as tmp:
  t=Path(tmp); fs=t/"root"; etc=fs/"etc/banana"; etc.mkdir(parents=True)
  (etc/"board").write_text(board+"\n")
  lib=fs/"usr/libexec/banana";lib.mkdir(parents=True)
  shutil.copy2(launcher,lib/launcher.name);shutil.copy2(launcher.with_name("azahar-storage.py"),lib/"azahar-storage.py")
  stage=tree/"tools/stage-peel-offline.py"
  cmd=[sys.executable,str(stage),str(fs)]
  bad=subprocess.run([*cmd,str(official)],capture_output=True)
  assert bad.returncode!=0 and b"offline checksum" in bad.stderr
  bundled=Path(subprocess.check_output([*cmd,str(seed)],text=True).strip())
  assert bundled.is_file() and bundled.name==app["OFFLINE_FILE"]
  assert hashlib.sha256(bundled.read_bytes()).hexdigest()==app["OFFLINE_SHA"]
  (etc/"board").write_text("duolite\n")
  bad=subprocess.run([*cmd,str(seed)],capture_output=True)
  assert bad.returncode!=0 and b"may only be staged" in bad.stderr
  data=t/"fresh";run=t/"run";run.mkdir()
  with patch.object(subprocess,"run",side_effect=no_network):
   out=app["provision"](data,run,board,bundled)
   assert app["installed"](out) and app["provision"](data,run,board,bundled)==out
   assert (out/"VERSION").read_text().strip()=="0.3.6"
   assert not (out/"runtime/vulkan").exists() and "requested_renderer=opengl # integrated RG DS OpenGL-only" in (out/"run-peel.banana-pinned").read_text()
   assert "managed-by-bananaos-ota" in (out/"update.py").read_text()
   # The integrated seed is OpenGL-only, so the alternative renderer action
   # must stop before running the game or modifying its temporary profile.
   script=(out/"play.sh").read_text()
   guard=script.split('        case "${PEEL_RETRY_RENDERER:-}" in',1)[1].split('        esac',1)[0]
   guard='case "${PEEL_RETRY_RENDERER:-}" in'+guard+'esac'
   # Run a shell-only fixture without launching Peel or touching its data.
   assert 'alternative renderer not included' in guard and 'return 76' in guard

  for api,code in (("vulkan",76),("opengl",0)):
   result=subprocess.run(["sh","-c","attempt() { "+guard+"; }; attempt"],env={"PEEL_RETRY_RENDERER":api},capture_output=True)
   assert result.returncode==code
  data=t/"older";save=data/"saves/3ds/azahar/nand/save.bin";save.parent.mkdir(parents=True);save.write_bytes(b"untouched prior use")
  prior=data/app["BIN_DIR"]/"runtime-v0.3.4";prior.mkdir(parents=True)
  (prior/".banana-ready").write_text(app["V034_OFFLINE_SHA"]+"\n"+app["RG_OPENGL_RECEIPT"]+"\n")
  for n in app["OFFLINE_REQUIRED"]|{"run-peel.banana-pinned"}:
   f=prior/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b"prior runtime sentinel")
  corrupt=t/"corrupt.zip";corrupt.write_bytes(b"wrong bundled bytes")
  with patch.object(subprocess,"run",side_effect=no_network):
   assert app["provision"](data,run,board,corrupt)==prior
   out=app["provision"](data,run,board,bundled)
   assert app["installed"](out) and save.read_bytes()==b"untouched prior use"
   assert (prior/"runtime/peel").read_bytes()==b"prior runtime sentinel"
  # Missing seed plus an original user-side raw ZIP: do not install it,
  # fetch anything, or write files in the old app or save tree.
  blank=t/"blank"; blank_base=blank/app["BIN_DIR"];blank_base.mkdir(parents=True)
  raw=blank_base/official.name
  import os
  os.link(official,raw)
  with patch.object(subprocess,"run",side_effect=no_network):
   try: app["provision"](blank,run,board,t/"missing.zip")
   except app["OfflineSeedUnavailable"]: pass
   else: raise AssertionError("accepted missing seed or manually supplied official ZIP")
   assert raw.samefile(official) and not app["app_path"](blank).exists()
   assert app["provision"](t/"fresh",run,board,t/"missing.zip").samefile(t/"fresh"/app["BIN_DIR"]/"runtime-v0.3.6")
  # An already valid origin-installed .39 runtime is reused without rewrite.
  legacy=t/"already-.39"; legacy_path=app["app_path"](legacy);legacy_path.mkdir(parents=True)
  (legacy_path/".banana-ready").write_text(app["UPSTREAM_RECEIPT_SHA"]+"\n"+app["RG_OPENGL_RECEIPT"]+"\n")
  for n in app["PACKAGE_REQUIRED"]|{"run-peel.banana-pinned"}:
   f=legacy_path/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b"prior .39 valid receipt fixture")
  with patch.object(subprocess,"run",side_effect=no_network):
   assert app["provision"](legacy,run,board,t/"missing.zip")==legacy_path
   assert (legacy_path/"runtime/peel").read_bytes()==b"prior .39 valid receipt fixture"
  print(board,"real cleaned seed via product staging and launch installer; zero subprocess/network; saves and prior install preserved")
print("Both board staging checks, deliberate corrupt seed, official ZIP refusal, art exclusions and file identity checks passed.")

# Home-menu dispatch must preserve the private session and fallback profile.
import os
from unittest.mock import Mock
module=app["mounted_launch"].__globals__
with tempfile.TemporaryDirectory(prefix="peel036-dispatch-") as td:
 t=Path(td); prior=Path.cwd()
 for tag,profile,expected in (("v0.3.6",None,True),("v0.3.6","old-profile",False),("v0.3.4",None,False)):
  runtime=t/("runtime-"+tag);runtime.mkdir(exist_ok=True)
  with patch.dict(os.environ,({"PEEL_GAME_SETTINGS":profile} if profile else {}),clear=True):
   with patch.dict(module,{"installed_app":lambda data,path:Path(path),"mounted_save_view":Mock(),"mount_standard_hotkeys":Mock(),"launch_game":Mock()}),patch.object(os,"execve") as ex:
    try:
     app["mounted_launch"]("direct","/data/roms/3ds/example.3ds",42,3,runtime,t)
     assert ex.called==expected
     if expected:
      assert ex.call_args.args[1][1:]==["--start","/data/roms/3ds/example.3ds"]
      env=ex.call_args.args[2];assert env["PEEL_BANANA_LOCK_FD"]=="3" and env["PEEL_BANANA_RUNTIME"]==str(runtime)
     else:assert module["launch_game"].called
    finally:os.chdir(prior)
print("Current direct library --start and explicit/older profile fallback passed.")
