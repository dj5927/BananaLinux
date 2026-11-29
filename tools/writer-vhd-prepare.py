from pathlib import Path
import hashlib,json,shutil,struct,sys,time,uuid
o=Path(__file__).parent
src=Path(sys.argv[1]).resolve()

import importlib.util
spec=importlib.util.spec_from_file_location('p',o/'image-protect-boot.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
folder=Path(sys.argv[2]).resolve();folder.mkdir(parents=True,exist_ok=False)
for mode in ('old','canonical'):
 raw=folder/(mode+'.img');shutil.copyfile(src,raw)
 if mode=='canonical':m.protect(raw)
 vhd=folder/(mode+'.vhd');raw.replace(vhd)
 size=1024**3
 footer=bytearray(512);footer[:8]=b'conectix'
 struct.pack_into('>IIQI',footer,8,2,0x10000,0xffffffffffffffff,int(time.time()-946684800))
 footer[28:32]=b'BANA';struct.pack_into('>I',footer,32,0x10000);footer[36:40]=b'Wi2k'
 struct.pack_into('>QQ',footer,40,size,size)
 sectors=size//512;heads=16;spt=63;cyl=min(65535,sectors//heads//spt)
 struct.pack_into('>HBBI',footer,56,cyl,heads,spt,2)
 footer[68:84]=uuid.uuid4().bytes
 struct.pack_into('>I',footer,64,(~sum(footer))&0xffffffff)
 with vhd.open('r+b') as f:f.truncate(size);f.seek(size);f.write(footer)
 with vhd.open('rb') as f:f.seek(32768);digest=hashlib.sha256(f.read(16777216-32768)).hexdigest()
 (folder/(mode+'-before.json')).write_text(json.dumps(dict(loader_sha256=digest)))
 print('DISPOSABLE_VHD_PREPARED',vhd)
