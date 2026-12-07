#!/usr/bin/env python3
"""Target Python tests; fixture paths only, never real storage writes."""
import importlib.util
import io
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import tempfile
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('repair',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory(prefix='banana-reinstall-',dir='/tmp') as tmp:
 t=Path(tmp);m.RUN=t/'run';m.DATA=t/'data/banana';m.ETC=t/'etc';m.SYS=t/'sys';m.BOOT=t/'boot';m.MOUNTS=t/'mountinfo'
 for p in (m.RUN,m.DATA,m.ETC,m.BOOT/'extlinux',m.SYS/'dev/block'):p.mkdir(parents=True)
 def put(p,s):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
 put(m.ETC/'board','rgds');put(m.ETC/'version','0.5.3.6.49');put(m.RUN/'disk','/dev/mmcblk0');put(m.RUN/'slot','a')
 block=m.SYS/'class/block/mmcblk0'
 for name,text in {'device/type':'MMC','device/cid':'CID','dev':'179:0','diskseq':'1','size':'32000000','ro':'0'}.items():put(block/name,text)
 for n,dev in ((1,'179:1'),(2,'179:2'),(3,'179:3'),(4,'179:4')):
  p=m.SYS/('class/block/mmcblk0p'+str(n));put(p/'size','524288');(m.SYS/'dev/block'/dev).symlink_to(p)
 rows=['1 0 179:2 / / ro - squashfs /dev/mmcblk0p2 ro','2 0 179:4 / /data rw - exfat /dev/mmcblk0p4 rw','3 0 179:1 / /boot ro - vfat /dev/mmcblk0p1 ro']
 m.MOUNTS.write_text('\n'.join(rows));put(m.DATA/'emmc-install.conf','installed=1');put(m.BOOT/'extlinux/extlinux.conf','DEFAULT a\nLABEL a\n APPEND root=PARTUUID=one\nLABEL b\n APPEND root=PARTUUID=two\n')
 plan=m.preflight();assert plan['disk']=='/dev/mmcblk0' and plan['slot']=='a'
 def reject_preflight():
  try:m.preflight();raise AssertionError('unsafe target accepted')
  except RuntimeError:pass
 put(m.ETC/'board','rgds-plus');reject_preflight();put(m.ETC/'board','rgds')
 put(block/'device/type','SD');reject_preflight();put(block/'device/type','MMC')
 put(m.RUN/'slot','b');reject_preflight();put(m.RUN/'slot','a')
 put(m.BOOT/'extlinux/extlinux.conf','DEFAULT b\nLABEL a\nLABEL b\n');reject_preflight();put(m.BOOT/'extlinux/extlinux.conf','DEFAULT a\nLABEL a\nLABEL b\n')
 m.MOUNTS.write_text('\n'.join(rows+['4 0 179:3 / /mnt rw - squashfs /dev/mmcblk0p3 ro']));reject_preflight();m.MOUNTS.write_text('\n'.join(rows))
 plan=m.preflight()
 path=m.package_path(plan);path.parent.mkdir()
 contents={'board':b'rgds\n','VERSION':b'0.5.3.6.49\n','Image':b'kernel','board.dtb':b'dtb','rootfs.squashfs':b'filesystem'}
 contents['sha256sums']=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in contents.items() if k not in ('board','VERSION')).encode()
 def archive(values,extra=None):
  with tarfile.open(path,'w') as tf:
   for name,raw in values.items():
    ti=tarfile.TarInfo(path.name[:-4]+'/'+name);ti.size=len(raw);tf.addfile(ti,io.BytesIO(raw))
   if extra:tf.addfile(extra)
 archive(contents);digest=m.validate_package(path,plan);assert len(digest)==64
 def reject_package():
  try:m.validate_package(path,plan);raise AssertionError('invalid package accepted')
  except RuntimeError:pass
 for field,value in (('board',b'rgds-plus'),('VERSION',b'0.5.3.6.48'),('Image',b'corrupt')):
  archive(contents|{field:value});reject_package()
 archive(contents|{'sha256sums':b''});reject_package()
 archive(contents|{'../../escape':b'x'});reject_package()
 ti=tarfile.TarInfo(path.name[:-4]+'/link');ti.type=tarfile.SYMTYPE;ti.linkname='/etc/passwd';archive(contents,ti);reject_package()
 archive(contents);m.main(['probe']);token=(m.RUN/'emmc-reinstall-token').read_text().strip()
 assert (m.RUN/'emmc-reinstall-status').read_text().startswith('ready ')
 # Invalid or replaced target confirmation cannot start any updater or download.
 with patch.object(m,'start',side_effect=AssertionError('unexpected child')):
  try:m.main(['run','REINSTALL-EMMC-OS','wrong-token']);raise AssertionError('bad token accepted')
  except RuntimeError:pass
  put(block/'diskseq','2')
  try:m.main(['run','REINSTALL-EMMC-OS',token]);raise AssertionError('replaced disk accepted')
  except RuntimeError:pass
  put(block/'diskseq','1')
 receipt=dict(token=token,plan=plan,sha256=m.sha(path))
 m.atomic(m.RUN/'emmc-reinstall-prepared.json',json.dumps(receipt))
 m.verify_prepared(token,str(path));assert not (m.RUN/'emmc-reinstall-prepared.json').exists()
 m.atomic(m.RUN/'emmc-reinstall-prepared.json',json.dumps(receipt));archive(contents|{'Image':b'corrupt'})
 try:m.verify_prepared(token,str(path));raise AssertionError('modified prepared package accepted')
 except RuntimeError:pass
 archive(contents)
 # Exercise the complete cached workflow and require explicit success from updater.
 m.main(['probe']);token=(m.RUN/'emmc-reinstall-token').read_text().strip()
 class Child:
  def __enter__(self):return self
  def __exit__(self,*a):pass
  def wait(self):return 0
 def apply(args,**kw):
  assert args==[m.UPDATE,'reinstall',str(path),token]
  assert not any(k.startswith('BANANA_') for k in kw['env'])
  m.verify_prepared(token,str(path));m.status('done '+plan['version']);return Child()
 with patch.object(m,'start',side_effect=apply),patch.object(m,'fetch_package',side_effect=AssertionError('network forbidden')):
  m.main(['run','REINSTALL-EMMC-OS',token])
 assert (m.RUN/'emmc-reinstall-result').read_text().strip()=='done '+plan['version']
 assert not (m.RUN/'awake.pid').exists()
 print('EMMC_REINSTALL_REAL_PREFLIGHT_BOTH_ROLES_TOKEN_IDENTITY_ARCHIVE_BOARD_VERSION_CHECKSUM_AND_CACHED_WORKFLOW_PASS')
