from pathlib import Path
import json,subprocess,shutil,hashlib,tarfile,time
home=Path('/home/banana-builder'); repo=home/'banana-v97-work'; stage=home/'banana-v97-stage'
assets=Path('/mnt/d/GPT/3ds skull/BananaOS-v97-OTA/release-assets')
baseline='161136a31e9eacf781d2de5c188f584c9be11dd3'
def git(*argv): return subprocess.check_output(['git','-C',str(repo),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*argv],text=True)
def h(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert git('rev-parse','HEAD').strip()==baseline
# Run release preparation only after the final runtime passes cross-version state QA.
for _ in range(180):
 if (stage/'3DS-APPROVED').is_file():break
 time.sleep(5)
else:raise RuntimeError('Final 3DS save-state compatibility confirmation is pending')
rootpath=repo/'system/rootfs'
manifest=json.loads((rootpath/'usr/share/banana/nintendo-3ds/runtime.json').read_text())
assert h(assets/'banana-nintendo-3ds-r19.tar.gz')==manifest['sha256']==(stage/'3DS-APPROVED').read_text().strip()
assert h(stage/'banana-dscore-v91')=='82a3934826b72f8f4aa452811e7253a486e892439c11418c833136f471bd166e'
assert (repo/'build/ra-settings/banana-ui-arm64').is_file()
for n in ('native-ui-check-arm-640x480.log','native-ui-check-arm-1024x768.log'):
 assert 'PASS native core settings' in (repo/'build/ra-settings'/n).read_text(),n
(repo/'VERSION').write_text('0.5.3.6.97\n')
shutil.copyfile(repo/'docs/releases/v0.5.3.6.97.md',assets/'RELEASE-NOTES.md')
git('diff','--check')
git('add','-A','--','VERSION','작업일지.md','ui/Makefile','ui/assets/lang/ko.tsv','ui/src','system/rootfs/usr/libexec/banana','system/rootfs/usr/share/banana/nintendo-3ds','system/rootfs/usr/lib/banana/nintendo-3ds/BUILD-INFO.txt','system/nintendo-3ds','system/tests','buildroot/package/banana-dscore','docs/V97-WORK.md','docs/releases/v0.5.3.6.97.md','tools/v97')
git('diff','--cached','--check','--','.',':(exclude,glob)**/*.patch',':(exclude,glob)**/*.patch.disabled')
git('commit','-m','Fix 3DS graphics lifetime and game settings; restore DSCore fast-forward in v97')
revision=git('rev-parse','HEAD').strip()
(stage/'SOURCE-COMMIT').write_text(revision+'\n')
for a,b,n in [(baseline,revision,'v97-changes.patch'),(revision,baseline,'v97-reverse.patch')]:
 (assets/n).write_text(git('diff','--binary',a,b))
subprocess.run(['git','-C',str(repo),'apply','--check',str(assets/'v97-reverse.patch')],check=True)
git('archive','--format=tar.gz','--prefix=BananaLinux-v97/','--output='+str(assets/'BananaLinux-v97-source.tar.gz'),revision)
names=['etc/banana/version','usr/lib/os-release','usr/bin/banana-ui','usr/bin/banana-dscore','usr/share/banana/lang/ko.tsv','usr/libexec/banana/ra-settings.py','usr/share/banana/nintendo-3ds/runtime.json','usr/lib/banana/nintendo-3ds/BUILD-INFO.txt','usr/share/banana/offline-runtimes/banana-nintendo-3ds-r19.tar.gz']
with tarfile.open(assets/'baseline-v96-root-files.tar.gz','w:gz') as tf:
 for board in ('rgds','rgds-plus'):
  root=home/'dscore-ff2/stage96'/board/'root'
  for n in names:tf.add(root/n,arcname=board+'/'+n,recursive=False)
print('V97_PREPARED',revision,flush=True)
