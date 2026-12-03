from pathlib import Path
import gzip, hashlib, json, shutil, subprocess, tarfile
home=Path('/home/banana-builder')
repo=home/'banana-v103-work'
stage=home/'banana-v103-stage'
src=home/'banana-v103-cia-engine'
artifacts=Path('/mnt/d/GPT/3ds skull/BananaOS-v103-OTA/release-assets')
artifacts.mkdir(parents=True,exist_ok=True)
binary=stage/'azahar-v103'
base=home/'banana-v102-stage/rgds/root/usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz'
name=base.name
previous=json.loads((home/'banana-v102-stage/rgds/root/usr/share/banana/nintendo-3ds/runtime.json').read_text())
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(base)==previous['sha256'] and binary.stat().st_size>1000000
assert b'2050605feff91b039491ecf39b347a76ce8a80b5\x00' in binary.read_bytes()
with tarfile.open(base) as old,(artifacts/name).open('xb') as raw:
 with gzip.GzipFile(fileobj=raw,mode='wb',mtime=0,filename='') as gz,tarfile.open(fileobj=gz,mode='w|') as tar:
  count=0
  for m in old:
   assert m.isfile(),m.name
   if m.name=='azahar':
    count+=1
    with binary.open('rb') as f:
     m.size=binary.stat().st_size;tar.addfile(m,f)
   else:tar.addfile(m,old.extractfile(m))
  assert count==1
def contents(path):
 with tarfile.open(path) as tar:return {m.name:hashlib.file_digest(tar.extractfile(m),'sha256').hexdigest() for m in tar}
old,new=contents(base),contents(artifacts/name)
assert old['azahar']=='908fbbe37a6e73d8af9f59f8e8d48aba49b7763e87f1dd81019f128f951d9c1d'
assert new['azahar']==sha(binary) and [k for k in new if new[k]!=old[k]]==['azahar'] and new.keys()==old.keys()
manifest={'size':(artifacts/name).stat().st_size,'sha256':sha(artifacts/name),'ota_version':'0.5.3.6.103','url':'https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.103/'+name,'asset_version':'0.5.3.6.103'}
(root:=repo/'system/rootfs').joinpath('usr/share/banana/nintendo-3ds/runtime.json').write_text(json.dumps(manifest,indent=2)+'\n')
commit=subprocess.check_output(['git','-C',str(src),'rev-parse','HEAD'],text=True).strip()
root.joinpath('usr/lib/banana/nintendo-3ds/BUILD-INFO.txt').write_text(f'BananaOS 0.5.3.6.103\nAzahar SA {commit}\nLegacy CST identity retained\nSHA256 {sha(binary)}\n')
patch=subprocess.check_output(['git','-C',str(src),'diff','--binary','f5103175','HEAD'])
orig=home/'banana-3ds-v97-artifacts/legacy-cst/ready/banana-nintendo-3ds-v97-corresponding-source.tar.gz'
target=artifacts/'banana-nintendo-3ds-v103-corresponding-source.tar.gz'
changed=set(subprocess.check_output(['git','-C',str(src),'diff','--name-only','f5103175','HEAD'],text=True).splitlines())
prefix='Nintendo-3DS-Azahar-SA-v97'
with tarfile.open(orig) as inp,tarfile.open(target,'x:gz',compresslevel=3) as out:
 for m in inp:
  rel=m.name.removeprefix(prefix+'/')
  if rel not in changed:out.addfile(m,inp.extractfile(m) if m.isfile() else None)
 for rel in sorted(changed):out.add(src/rel,arcname=prefix+'/'+rel,recursive=False)
 patchpath=stage/'v103-display.patch';patchpath.write_bytes(patch)
 out.add(patchpath,arcname=prefix+'/v103-display.patch',recursive=False)
 out.add(stage/'relink.py',arcname=prefix+'/relink-v102-cst.py',recursive=False)
 out.add(stage/'build-cia.py',arcname=prefix+'/relink-v103-cia.py',recursive=False)
with tarfile.open(target) as f:
 for rel in changed:assert f.extractfile(prefix+'/'+rel).read()==(src/rel).read_bytes(),rel
print('V103_RUNTIME_CHANGED_ONLY_AZAHAR',manifest,'SOURCE',commit,flush=True)
