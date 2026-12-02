from pathlib import Path
import subprocess,shutil
repo=Path(__file__).resolve().parents[2]
stage=Path('/home/banana-builder/banana-v98-stage')
assets=Path('/mnt/d/GPT/3ds skull/BananaOS-v98-OTA/release-assets')
def git(*args):return subprocess.check_output(['git','-C',str(repo),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True)
assert git('rev-parse','--short','HEAD').strip()=='4f8eefa'
(repo/'VERSION').write_text('0.5.3.6.98\n')
shutil.copyfile(repo/'docs/releases/v0.5.3.6.98.md',assets/'RELEASE-NOTES.md')
git('add','--','VERSION','ui/src/settings.cpp','ui/src/settings.h','ui/assets/lang/ko.tsv','system/rootfs/usr/lib/banana/nintendo-3ds/run-panvk.py','system/rootfs/usr/libexec/banana/game-settings-reset.py','system/tests/game-settings-reset-test.py','system/tests/nintendo-3ds-draw-reuse-test.py','docs/releases/v0.5.3.6.98.md','tools/v98')
git('diff','--cached','--check')
git('commit','-m','Expose draw command reuse as a per-game Nintendo 3DS option')
revision=git('rev-parse','HEAD').strip()
git('archive','--format=tar.gz','--prefix=BananaLinux-v98/','--output='+str(assets/'BananaLinux-v98-source.tar.gz'),revision)
(stage/'SOURCE-COMMIT').write_text(revision+'\n')
print('V98_PREPARED',revision,flush=True)
