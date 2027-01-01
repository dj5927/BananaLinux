#!/usr/bin/env python3
"""Synthetic data partitions only: actual official ZIPs, no games or BIOS."""
import hashlib, os, runpy, subprocess, tempfile, zipfile, sys, types
from pathlib import Path
root=Path(__file__).resolve().parents[3]
app=runpy.run_path(str(root/"system/rootfs/usr/libexec/banana/rgds-offline-seed.py"))
old,new=map(lambda x:Path(x).resolve(strict=True),sys.argv[1:3])
assert hashlib.sha256(new.read_bytes()).hexdigest()=="3c516681de958235086adf90c7332fe3ebba567a28877aa94fbc2576cccd2140"
with tempfile.TemporaryDirectory(prefix="twist019-fixture-") as d:
 data=Path(d)/"fresh";data.mkdir()
 app["install_twist"](data,new)
 home=data/"2wist";assert (home/"VERSION").read_text().strip()=="0.1.9"
 assert (data/"roms/ps2/bios").is_dir()
 with zipfile.ZipFile(new) as z:
  for n in ("2wist/app/2wist","2wist/menu/2wist-menu","2wist/menu/2wist-id","store/tiles/2wist.sh","store/tiles/media/box/2wist.png"):
   assert (data/n).read_bytes()==z.read(n),n
 app["install_twist"](data,new)
 print("fresh installation byte identity and idempotence PASS",flush=True)
 data=Path(d)/"upgrade";data.mkdir()
 with zipfile.ZipFile(old) as z:z.extractall(data)
 home=data/"2wist";work=home/"updates";work.mkdir()
 sentinels=["save/card.bin","system/bios.bin","home/.config/core.cfg","options/game.cfg","mesa/cache","log/user.log"]
 for n in sentinels:
  p=home/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(n.encode())
 (work/"pending").write_text("v0.1.8\n")
 app["install_twist"](data,new)
 assert (home/"VERSION").read_text().strip()=="0.1.6" and (work/"pending").read_text().strip()=="v0.1.8"
 (work/"pending").unlink()
 # Old failed version and old automatic attempt must not block a later target.
 (work/"banana-offline-attempt-v0.1.8").write_text("v0.1.8\n")
 (work/"failed").mkdir()
 (work/"failed/VERSION").write_text("0.1.8\n")
 (work/"undone").touch()
 extra=home/"app"/"user-extra.txt";extra.write_text("preserve in rollback")
 app["install_twist"](data,new)
 assert (home/"VERSION").read_text().strip()=="0.1.9"
 assert (work/"previous/VERSION").read_text().strip()=="0.1.6"
 assert (work/"previous/app/user-extra.txt").read_text()=="preserve in rollback"
 assert (work/"pending").read_text().strip()=="v0.1.9" and (work/"ready").exists()
 for n in sentinels:assert (home/n).read_bytes()==n.encode()
 # Run the official tile's rollback body on this fixture; omit launching the menu.
 (work/"tried").touch()
 tile=data/"store/tiles/2wist.sh";script=tile.read_text()
 needle='exec sh "$H/menu/2wist.sh"'
 assert script.count(needle)==1
 subprocess.run(["sh","-c",script.replace(needle,"exit 0")],check=True,
                env=dict(os.environ,TWIST_HOME=str(home)))
 assert (home/"VERSION").read_text().strip()=="0.1.6" and not (work/"pending").exists()
 for n in sentinels:assert (home/n).read_bytes()==n.encode()
 assert (home/"app/user-extra.txt").read_text()=="preserve in rollback"
 # Two subsequent boots must preserve the rollback, even after the menu
 # dismisses the notification. An empty undone marker is not a version tag.
 attempt=work/"banana-offline-attempt-v0.1.9"
 assert attempt.read_text()=="v0.1.9\n" and (work/"failed/VERSION").read_text().strip()=="0.1.9"
 def tree(folder):
  return {p.relative_to(folder).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}
 original=tree(home)
 app["install_twist"](data,new)
 assert tree(home)==original
 (work/"undone").unlink()  # official update_seen()
 original=tree(home)
 app["install_twist"](data,new)
 assert tree(home)==original and (home/"VERSION").read_text().strip()=="0.1.6"
 # Earlier shipped firmware did not create the attempt marker. Its failed
 # payload still identifies the rejected target even after the notice was read.
 attempt.unlink()
 original=tree(home)
 for _ in range(2):
  app["install_twist"](data,new)
  assert tree(home)==original
 # Original app's explicit update transaction is not gated by the new marker.
 attempt.write_text("v0.1.9\n")
 with zipfile.ZipFile(new) as z:
  up=types.ModuleType("upstream");exec(compile(z.read("2wist/menu/update.py"),"upstream","exec"),up.__dict__)
 up.HOME,up.WORK=home,work
 with tempfile.TemporaryDirectory(prefix="explicit-retry-",dir=work) as td:
  candidate=Path(td)
  up.unpack(new,candidate);up.validate(candidate,"v0.1.9");up.switch(candidate)
 assert (home/"VERSION").read_text().strip()=="0.1.9" and (work/"pending").read_text().strip()=="v0.1.9"
 assert attempt.exists()
 for n in sentinels:assert (home/n).read_bytes()==n.encode()
 # Simulate upstream successful first picture, then a deliberate old-version
 # restore (which need not leave failed/VERSION or an undone marker).
 for n in ("pending","ready","tried"): (work/n).unlink(missing_ok=True)
 # This uses the same verified version switch as upstream's approved restore.
 previous=work/"previous"; candidate=work/"explicit-restore"
 previous.rename(candidate); up.validate(candidate,"v0.1.6",False); up.switch(candidate)
 for n in ("pending","ready","tried"): (work/n).unlink(missing_ok=True)
 assert (home/"VERSION").read_text().strip()=="0.1.6"
 (work/"failed").rename(work/"prior-failed-fixture")
 original=tree(home)
 app["install_twist"](data,new)
 assert tree(home)==original
 # A manually newer install stays untouched.
 (home/"VERSION").write_text("0.2.0\n")
 app["install_twist"](data,new)
 assert (home/"VERSION").read_text().strip()=="0.2.0"
 print("existing upgrade, pending guard, original rollback, two reboot guards, explicit retry/restore, user files, no downgrade PASS",flush=True)
print("2WIST_INTEGRATION_ALL_PASS",flush=True)
