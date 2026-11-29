#!/usr/bin/env python3
"""Check actual old images against the loader-overlap relocation condition."""
import importlib.util
import hashlib
from pathlib import Path
import shutil
import struct
import sys
import tempfile

spec=importlib.util.spec_from_file_location('protect',Path(__file__).with_name('image-protect-boot.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for file in sys.argv[1:]:
 old=Path(file)
 with old.open('rb') as f:
  h,entries,start,es=m.header(f,1)
  first=struct.unpack_from('<Q',h,40)[0]
  relocate=first-(len(entries)+511)//512
  f.seek(relocate*512);overwritten=f.read(len(entries))
  assert first>34 and relocate*512>=32768
  assert any(overwritten) and overwritten!=entries
  f.seek(32768);loader=hashlib.sha256(f.read(16777216-32768)).hexdigest()
 with tempfile.TemporaryDirectory(prefix='banana-gpt-') as tmp:
  image=Path(tmp)/'candidate.img';shutil.copyfile(old,image)
  result=m.protect(image)
  with image.open('rb') as f:
   a,e,a_lba,_=m.header(f,1);b,be,_,_=m.header(f,struct.unpack_from('<Q',a,32)[0])
   assert e==be and e==entries
   assert struct.unpack_from('<Q',a,40)[0]==34==struct.unpack_from('<Q',b,40)[0]
   assert 34-(len(e)+511)//512==a_lba==2
   f.seek(32768);assert hashlib.sha256(f.read(16777216-32768)).hexdigest()==loader
  # Only both header CRCs and FirstUsableLBA may change from a protected v48.
  allowed=set(range(512+16,512+20))|set(range(512+40,512+48))
  backup=struct.unpack_from('<Q',h,32)[0]*512
  allowed|=set(range(backup+16,backup+20))|set(range(backup+40,backup+48))
  with old.open('rb') as a,image.open('rb') as b:
   offset=0
   while True:
    x=a.read(1024**2);y=b.read(1024**2)
    assert len(x)==len(y)
    if not x:break
    if x!=y:assert all(offset+i in allowed for i,(v,w) in enumerate(zip(x,y)) if v!=w)
    offset+=len(x)
  assert m.protect(image)==result
 print('GPT_WINDOWS_RELOCATION_OVERLAP_REMOVED_BOTH_CRCS_LOADER_OFFSETS_PAYLOAD_PRESERVED_PASS',old.name,'old_first',first,'old_relocation_lba',relocate)
