#!/usr/bin/env python3
"""Stage candidate root trees, exact .41 source/bytes match, never mutate base."""
from pathlib import Path
import hashlib,json,os,shutil,stat,subprocess,tarfile,sys
R=Path('/root/rgds042'); P=Path('/mnt/g/RGDS-042-20261227');S=R/'source-zram'; I=P/'inputs'
B=R/'base';OLD='0.8.0.41';NEW='0.8.0.42'
OLDPEEL='usr/share/banana/peel3ds/Peel-3DS-v0.3.0-rgds-opengl-offline-only.zip'
NEWPEEL='usr/share/banana/peel3ds/Peel-3DS-v0.3.3-rgds-opengl-offline-only.zip'
PLAYER='usr/share/banana/offline-apps/BananaPlayer_kr-0.9.12.2-Apps-SD.zip'
CHANGES={
 'etc/init.d/rcS':'system/rootfs/etc/init.d/rcS',
 'etc/banana/settings.conf':'system/rootfs/etc/banana/settings.conf',
 'etc/banana/README.txt':'system/rootfs/etc/banana/README.txt',
 'usr/libexec/banana/peel-3ds':'system/rootfs/usr/libexec/banana/peel-3ds',
 'usr/libexec/banana/run-pokedaisy':'system/rootfs/usr/libexec/banana/run-pokedaisy',
 'usr/libexec/banana/run-store-app':'system/rootfs/usr/libexec/banana/run-store-app',
 'usr/libexec/banana-noswap/dd':'system/rootfs/usr/libexec/banana-noswap/dd',
 'usr/libexec/banana-noswap/fallocate':'system/rootfs/usr/libexec/banana-noswap/fallocate',
 'usr/share/banana/apps/store/catalog.json':'store/catalog.json',
 'usr/share/banana/lang/ko.tsv':'ui/assets/lang/ko.tsv',
}
ADDED={
 'usr/libexec/banana/zram':'system/rootfs/usr/libexec/banana/zram',
 'usr/libexec/banana/seed-bananaplayer-kr.py':'system/rootfs/usr/libexec/banana/seed-bananaplayer-kr.py',
}
def h(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def normal(root,rel):
 p=root/rel;assert p.is_file() and not p.is_symlink() and p.resolve()==p,rel
 return p
board=sys.argv[1]; assert board in ('rgds','rgds-plus')
base=B/board; root=R/f'candidate-{board}'
assert not root.exists()
subprocess.run(['cp','-a',str(base),str(root)],check=True)
with tarfile.open(I/'rgds-041-source.tar') as t:
 for rel,src in CHANGES.items():
  assert h(normal(root,rel))==hashlib.sha256(t.extractfile(src).read()).hexdigest(),rel
  dest=root/rel; perm=stat.S_IMODE(dest.stat().st_mode); assert dest.stat().st_nlink==1
  shutil.copyfile(normal(S,src),dest); dest.chmod(perm)
 old=json.loads(t.extractfile('store/catalog.json').read())
new=json.loads((S/'store/catalog.json').read_text())
oldid={a['id'] for a in old['apps']};newid={a['id'] for a in new['apps']}
assert oldid<=newid and len(newid)==30
for rel,src in ADDED.items():
 d=root/rel;assert not d.exists() and not d.is_symlink();shutil.copyfile(normal(S,src),d);d.chmod(0o755)
added_art=[]
for a in new['apps']:
 if a['id'] in oldid:continue
 for art in [a['icon'],*a.get('screenshots',[])]:
  rel='usr/share/banana/apps/store/'+art
  d=root/rel;assert not d.exists() and not d.is_symlink()
  d.parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(normal(S,'store/'+art),d);d.chmod(0o644);added_art.append(rel)
assert h(normal(root,OLDPEEL))=='e939d57d941f164796292bbd3a03dfeb4d5c4167787f70469127b34d49fcae52'
assert h(normal(I,'peel-seed-review/'+Path(NEWPEEL).name))=='7407410a129a90b7f06e086786e32094a72a422697201ada84d03a34e215fab1'
assert h(normal(I,Path(PLAYER).name))=='596c62b9ab2ce448ae4df3197bfe89e67ae59c2658b12b82745e11656285496b'
for rel,src in [(NEWPEEL,I/'peel-seed-review'/Path(NEWPEEL).name),(PLAYER,I/Path(PLAYER).name)]:
 assert not (root/rel).exists();shutil.copyfile(src,root/rel);(root/rel).chmod(0o644)
(root/OLDPEEL).unlink() # stage copy only; .41 baseline and previous installed runtime untouched.
v=normal(root,'etc/banana/version');assert v.read_text().strip()==OLD;v.write_text(NEW+'\n')
# Keep base UI/kernel until final matching build is ready; this is a size-probe only.
assert h(normal(root,'usr/bin/banana-ui'))==h(normal(base,'usr/bin/banana-ui'))
receipt={'board':board,'old':OLD,'candidate':NEW,'changed':sorted(list(CHANGES)+['etc/banana/version']),'added':sorted(list(ADDED)+added_art+[NEWPEEL,PLAYER]),'removed':[OLDPEEL],'note':'Stage only, no UI/kernel build artifacts yet. Not for release.'}
(R/f'stage-{board}.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
