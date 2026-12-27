from pathlib import Path
import hashlib, subprocess, json
r=Path('/root/rgds042');p=Path('/mnt/g/RGDS-042-20261227');k=r/'kernel-v7.2.7';new=r/'kernel-modules/lib/modules/7.2.7-banana';old=r/'base/rgds/lib/modules/7.2.7-banana'
def h(p):return hashlib.file_digest(p.open('rb'),'sha256').hexdigest()
def mods(p):return {x.relative_to(p).as_posix():x for x in p.rglob('*.ko')}
o=mods(old);n=mods(new);missing=o.keys()-n.keys();added=n.keys()-o.keys()
print('modules old',len(o),'new',len(n),'missing',sorted(missing),'added',sorted(added))
assert not missing,missing
assert any(x.endswith('/zram.ko') for x in added) and any(x.endswith('/zsmalloc.ko') for x in added)
allowed={'zram.ko','zsmalloc.ko','lz4_compress.ko','lz4_decompress.ko','lz4hc_compress.ko'}
assert all(Path(x).name in allowed for x in added),added
def modinfo(p,key):return subprocess.check_output(['modinfo','-F',key,str(p)],text=True).strip()
vm={modinfo(x,'vermagic') for x in o.values()};vn={modinfo(x,'vermagic') for x in n.values()}
print('base vermagic',vm,'new',vn)
assert vm==vn and len(vm)==1
print('zram depends',[(x,modinfo(n[x],'depends')) for x in added])
assert set(q.name for q in old.iterdir() if q.is_file())<=set(q.name for q in new.iterdir() if q.is_file())
for board in ['rgds','rgds-plus']:
 dt='rk3568-anbernic-rg-ds'+('-plus' if board=='rgds-plus' else '')+'.dtb'
 b=r/f'base/banana-{board}-0.8.0.41.update'/dt
 a=k/'arch/arm64/boot/dts/rockchip'/dt
 print(board,'DTB equal',h(b)==h(a),'original',h(b),'compiled',h(a))
 if h(b)!=h(a):
  btxt=subprocess.check_output(['dtc','-I','dtb','-O','dts',str(b)],text=True,stderr=subprocess.DEVNULL)
  atxt=subprocess.check_output(['dtc','-I','dtb','-O','dts',str(a)],text=True,stderr=subprocess.DEVNULL)
  assert btxt==atxt,'DTB semantic mismatch'
print('Both original board DTBs preserved (compiled comparison passed)')
out=r/'kernel-zram.Image'
assert not out.exists()
subprocess.run(['lz4','-9','-f','-q',str(k/'arch/arm64/boot/Image'),str(out)],check=True)
data=subprocess.check_output(['lz4','-d','-c',str(out)])
assert hashlib.sha256(data).hexdigest()==h(k/'arch/arm64/boot/Image')
assert data[0x38:0x3c]==b'ARM\x64'
receipt={'kernel':'7.2.7-banana','image_sha256':h(out),'image_size':out.stat().st_size,'modules_before':len(o),'modules_after':len(n),'added':sorted(added),'vermagic':sorted(vn),'dtbs':'original preserved, rebuilt source compared'}
(p/'kernel-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
