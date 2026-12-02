from pathlib import Path
import json,subprocess,shutil,stat
repo=Path(__file__).resolve().parents[2]
stage=Path('/home/banana-builder/banana-v99-stage')
assets=Path('/mnt/d/GPT/3ds skull/BananaOS-v99-OTA/release-assets')
base='01b737b5ade204f503fca31e76d365b0bf34dfc1'
def git(*args):return subprocess.check_output(['git','-C',str(repo),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True)
assert git('rev-parse','HEAD').strip()==base
(repo/'VERSION').write_text('0.5.3.6.99\n')
shutil.copyfile(repo/'docs/releases/v0.5.3.6.99.md',assets/'RELEASE-NOTES.md')
git('add','--','VERSION','ui/src/settings.cpp','ui/src/settings.h','ui/src/settings_retroarch.cpp','ui/src/main.cpp','ui/assets/lang/ko.tsv','system/rootfs','system/tests','docs/releases/v0.5.3.6.99.md','tools/v99','buildroot/package/banana-dscore','docs/DSCORE-FAST-FORWARD-COMPARISON.md',':(exclude,glob)**/__pycache__/**',':(exclude,glob)**/*.pyc')
git('diff','--cached','--check','--','.',':(exclude,glob)**/*.patch')
raw=git('diff','--cached','--no-renames','--name-status','--','system/rootfs')
rows=[]
for line in raw.splitlines():
 mode,name=line.split('\t',1)
 n=name.removeprefix('system/rootfs/')
 if not n.startswith(('usr/libexec/banana/','usr/lib/banana/nintendo-3ds/','usr/share/banana/','etc/banana/')) or mode not in ('M','A'):raise ValueError(line)
 rows.append((n,mode))
must=['usr/libexec/banana/sa-settings-duck.py','usr/libexec/banana/sa-settings-3ds.py','usr/lib/banana/nintendo-3ds/run-panvk.py']
assert all(x in dict(rows) for x in must),rows
(stage/'ROOT-OVERLAY.json').write_text(json.dumps(rows,indent=2)+'\n')
git('commit','-m','Unify Nintendo 3DS and DuckStation game and default settings')
revision=git('rev-parse','HEAD').strip()
git('archive','--format=tar.gz','--prefix=BananaLinux-v99/','--output='+str(assets/'BananaLinux-v99-source.tar.gz'),revision)
(assets/'v99-reverse.patch').write_text(git('diff','--binary',revision,base))
subprocess.run(['git','-C',str(repo),'apply','--check',str(assets/'v99-reverse.patch')],check=True)
(stage/'SOURCE-COMMIT').write_text(revision+'\n')
print('V99_PREPARED',revision,rows,flush=True)
