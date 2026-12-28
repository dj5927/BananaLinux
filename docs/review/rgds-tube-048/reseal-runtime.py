#!/usr/bin/env python3
"""Incrementally reseal the exact released .46 runtime, no unrelated changes."""
import hashlib,json,os,re,shutil,stat,subprocess,sys
from pathlib import Path
P=Path('/root/tube48-audio-20261229');OLD=Path('/root/tube47-finish-20261229/banana-rgds-0.8.0.47.update');BASE_IMG=OLD/'tube-rgds-runtime-candidate.squashfs';BASE_TREE=OLD/'tube-rgds-runtime-candidate.verity'
def h(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*c,**kw):return subprocess.run(list(map(str,c)),check=True,**kw)
def inventory(root):
 result={}
 for p in root.rglob('*'):
  st=p.lstat();m=stat.S_IMODE(st.st_mode);key=p.relative_to(root).as_posix()
  if p.is_symlink():result[key]=('link',m,os.readlink(p),st.st_uid,st.st_gid)
  elif p.is_dir():result[key]=('dir',m,st.st_uid,st.st_gid)
  elif p.is_file():result[key]=('file',m,h(p),st.st_uid,st.st_gid)
  else:raise RuntimeError(p)
 return result
def diff(a,b):return {k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)}
assert os.geteuid()==0 and len(sys.argv)==2
assert h(BASE_IMG)=='355664daf17ef042a81741b2c2c258800f4a2fd44007994881adb239c1e51e9d' and h(BASE_TREE)=='e61d9497de3065631643a80fae27d3077f7b097c23b5c6ef84d46b12430b5819'
pin=json.loads(Path('/root/tube47-finish-20261229/readback-rgds/etc/banana/tube-runtime-pin.json').read_text())
assert pin['image']['sha256']==h(BASE_IMG) and pin['tree']['sha256']==h(BASE_TREE)
run('veritysetup','verify','--no-superblock','--format=1','--hash=sha256','--data-block-size=4096','--hash-block-size=4096','--salt='+pin['salt'],'--data-blocks='+str(pin['data_blocks']),BASE_IMG,BASE_TREE,pin['root_hash'])
root=P/'runtime-stage';reread=P/'runtime-readback';img=P/'playback.squashfs';tree=P/'playback.verity';assert not any(x.exists() for x in (root,reread,img,tree))
run('unsquashfs','-processors','2','-no-progress','-d',root,BASE_IMG,umask=0)
before=inventory(root);mfile=root/'runtime-manifest.json';m=json.loads(mfile.read_text());files=m['files'];assert set(m)=={'aliases','directories','files'}
for name,rec in files.items():
 f=root/name;assert f.is_file() and not f.is_symlink() and h(f)==rec['sha256'] and f.stat().st_size==rec['bytes'] and stat.S_IMODE(f.stat().st_mode)==rec['mode'],name
mods=json.loads(Path(sys.argv[1]).read_text());assert mods
for name,rec in mods.items():
 target=Path(name); assert not target.is_absolute() and '..' not in target.parts
 assert name.startswith(('app/bin/','app/web/','app/rgds/','metadata/jars/tube-playback.jar','metadata/notice/PlaybackSource.java','metadata/notice/PlaybackQuality.java','app/preview.py','app/host_control.py')),name
 src=Path(rec['file']);assert src.is_file() and h(src)==rec['after'];dst=root/target;assert not dst.is_symlink() and dst.parent.is_dir()
 if rec['before'] is None:
  assert not dst.exists() and name not in files
  shutil.copyfile(src,dst);os.chmod(dst,rec['mode']);os.chown(dst,0,0)
 else:
  assert dst.is_file() and h(dst)==rec['before'] and files[name]['sha256']==rec['before'];shutil.copyfile(src,dst)
 files[name]={'bytes':dst.stat().st_size,'mode':stat.S_IMODE(dst.stat().st_mode),'sha256':h(dst)}
mfile.write_text(json.dumps(m,sort_keys=True,indent=2)+'\n')
expected=inventory(root);changes=diff(before,expected);assert changes==set(mods)|{'runtime-manifest.json'},changes
run('nice','-n','10','mksquashfs',root,img,'-noappend','-comp','zstd','-b','131072','-no-xattrs','-all-root','-no-progress','-processors','3')
assert img.stat().st_size%4096==0
newhash=h(img)
meta=run('veritysetup','format','--no-superblock','--format=1','--hash=sha256','--data-block-size=4096','--hash-block-size=4096','--salt='+newhash,img,tree,capture_output=True,text=True).stdout
(P/'verity.txt').write_text(meta);root_hash=re.search(r'Root hash:\s*([0-9a-f]{64})',meta).group(1)
pin.update(data_blocks=img.stat().st_size//4096,root_hash=root_hash,salt=newhash,image={'bytes':img.stat().st_size,'sha256':newhash},tree={'bytes':tree.stat().st_size,'sha256':h(tree)},scope='RG DS and Plus 0.8.0.48')
run('veritysetup','verify','--no-superblock','--format=1','--hash=sha256','--data-block-size=4096','--hash-block-size=4096','--salt='+newhash,'--data-blocks='+str(pin['data_blocks']),img,tree,root_hash)
run('unsquashfs','-processors','2','-no-progress','-d',reread,img,umask=0);assert inventory(reread)==expected
(P/'tube-runtime-pin.json').write_text(json.dumps(pin,indent=2)+'\n')
(P/'runtime-receipt.json').write_text(json.dumps({'version':'0.8.0.48','base_image_sha256':h(BASE_IMG),'modified_paths':sorted(changes),'pin':pin},indent=2)+'\n')
print('RUNTIME_VERIFIED',pin['image'],pin['tree'],root_hash,flush=True)
