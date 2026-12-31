#!/usr/bin/env python3
"""Synthetic-only regression tests for the scoped RG DS upstream backports."""
import os, pathlib, re, subprocess, tempfile, unittest, hashlib
ROOT=pathlib.Path(__file__).resolve().parents[2]
def src(name): return (ROOT/name).read_text()
def shell(s, env, cwd): return subprocess.run(["dash","-c",s], cwd=cwd, env={**os.environ,**env}, capture_output=True, text=True)
class Backports(unittest.TestCase):
 def test_dirty_exfat(self):
  code=src("system/rootfs/etc/init.d/rcS").split("check_data() {",1)[1].split("\n}\ncheck_data",1)[0]
  with tempfile.TemporaryDirectory() as d:
   d=pathlib.Path(d); dev=d/"cardp4"
   for sig,flag,expected in [(b"EXFAT   ",2,True),(b"EXFAT   ",0,False),(b"FAT32   ",2,False),(b"EXFAT   ",None,False)]:
    data=bytearray(512 if flag is not None else 32); data[3:11]=sig
    if flag is not None: data[106]=flag
    dev.write_bytes(data)
    r=shell("fake_fsck() { echo called > \"$MARKER\"; } \nmark() { :; }\ncheck_data() {"+code.replace("fsck.exfat", "fake_fsck")+"\n}\ncheck_data",{"DISK":str(d/"card"),"MARKER":str(d/"marker")},d)
    self.assertEqual((d/"marker").exists(),expected,(sig,flag,r.stdout,r.stderr))
    if (d/"marker").exists(): (d/"marker").unlink()
 def test_boot_publish(self):
  update=src("system/rootfs/usr/libexec/banana/update")
  code=update.split("put_slot_file() {",1)[1].split("\n}\nboot_rw()",1)[0]
  with tempfile.TemporaryDirectory() as d:
   d=pathlib.Path(d); (d/"pkg").mkdir(); (d/"boot/b").mkdir(parents=True)
   (d/"pkg/Image").write_bytes(b"kernel"); (d/"pkg/test.dtb").write_bytes(b"tree")
   code=code.replace("/boot/",str(d/"boot")+"/")
   pre="fail() { exit 9; }\nuncache() { :; }\nhash_of() { sha256sum \"$1\" | cut -d' ' -f1; }\nput_slot_file() {"+code+"\n}\n"
   env={"DIR":str(d/"pkg"),"TO":"b"}
   bad=shell(pre+"cp() { command cp \"$@\"; printf corrupt > \"$2\"; }\nput_slot_file test.dtb && put_slot_file Image",env,d)
   self.assertNotEqual(bad.returncode,0); self.assertFalse((d/"boot/b/Image").exists()); self.assertFalse((d/"boot/b/test.dtb").exists())
   ok=shell(pre+"put_slot_file test.dtb && put_slot_file Image",env,d)
   self.assertEqual(ok.returncode,0,ok.stderr)
   self.assertEqual((d/"boot/b/Image").read_bytes(),b"kernel")
   self.assertEqual((d/"boot/b/test.dtb").read_bytes(),b"tree")
   self.assertIn('for f in $(cd "$DIR" && ls *.dtb) Image; do put_slot_file "$f"; done',update)
 def test_game_pid_guard(self):
  code=src("system/bananad/bananad.c")
  block=code[code.index("static pid_t pid_of("):code.index("/* banana-ui's pid",code.index("static pid_t pid_of("))]
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)
   c=p/"test.c"
   c.write_text('#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <unistd.h>\n#include <signal.h>\n#include <sys/types.h>\n#include <sys/wait.h>\n'+block+'''
int main(void) {
 FILE *f=fopen("pid","w"); fprintf(f,"1\\n"); fclose(f);
 if (pid_of("pid")) return 1;
 f=fopen("pid","w"); fprintf(f,"%d\\n",getpid()); fclose(f);
 if (pid_of("pid") || game_pgrp(getpid())) return 2;
 pid_t child=fork(); if (!child) { setsid(); sleep(5); _exit(0); }
 usleep(100000);
 f=fopen("pid","w"); fprintf(f,"%d\\n",child); fclose(f);
 int ok = pid_of("pid")==child && game_pgrp(child)==child;
 kill(child,SIGTERM); waitpid(child,NULL,0);
 return ok?0:3;
}
''')
   subprocess.run(["cc",str(c),"-o",str(p/"test")],check=True)
   subprocess.run([str(p/"test")],cwd=d,check=True)
 def test_catalog_version(self):
  import json
  c=json.loads(src("store/catalog.json"))
  checked=0
  for a in c["apps"]:
   v=a.get("package",{}).get("version_match")
   if v=="([0-9]+(?:[.][0-9]+)*)":
    self.assertEqual(re.search(v,"1.2.3.4").group(1),"1.2.3.4")
    checked+=1
  self.assertGreaterEqual(checked,8)
if __name__=="__main__": unittest.main(verbosity=2)
