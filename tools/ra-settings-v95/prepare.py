from pathlib import Path
import subprocess,json,hashlib,shutil,tarfile,time
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-RA-v95-OTA');REPO=HOME/'banana-ra-settings-work'
STAGE=HOME/'banana-ra-v95-stage';ASSETS=OUT/'release-assets';BASE='c2e25cda7974707028a9aceb126a2cac93dcd8ed'
def git(*args):return subprocess.check_output(['git','-C',str(REPO),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
STAGE.mkdir(exist_ok=True);ASSETS.mkdir(parents=True,exist_ok=True)
assert git('rev-parse','HEAD').strip()==BASE
assert 'PASS native core settings' in (REPO/'build/ra-settings/native-ui-check-arm-640x480.log').read_text()
assert 'PASS native core settings' in (REPO/'build/ra-settings/native-ui-check-arm-1024x768.log').read_text()
notes='- 레아 코어를 사용하는 게임의 X 메뉴에 게임별 설정을 추가했습니다.\n- 기타 게임기 → 에뮬레이터 설정에서 플랫폼·코어 기본값을 조절할 수 있습니다.\n- 코어 옵션과 화면·소리·입력·실행 설정을 분류하고, 기본값 상속과 게임별 초기화를 지원합니다.\n- 기존 X 메뉴와 94의 3DS 개선·DLC 설치 기능을 유지합니다.\n'
(ASSETS/'RELEASE-NOTES.md').write_text(notes);(REPO/'docs/releases/v0.5.3.6.95.md').write_text(notes)
(REPO/'VERSION').write_text('0.5.3.6.95\n')
doc='''# BananaOS native libretro settings v95

Game-list X retains existing rows and adds game-specific settings for libretro engines. Other systems > Emulators exposes the same native page for platform/core defaults. Standalone DuckStation and official PICO-8 keep their existing settings. No RetroArch menu is started.

The six tabs cover picture, sound, controls, startup, installed-core options, and reset. Core categories/values come from the installed library (V0/V1/V2 and localized variants). Older FCEUmm/FBNeo require a private synthetic/empty content metadata load; no user game is loaded and no frame is executed. Metadata runs in a time-limited child and is cached by core build/language.

Defaults use /data/banana/ra-settings/defaults/<system>/<core>.json; game overrides use the normalized full ROM path hash under games/<system>/<core>/. Explicit game values win over defaults. Existing platform frontend defaults remain synchronized. Unedited scopes keep the original launch path. Launch overlays are private /run files; manual cfg/opt/rmp and save files remain intact. A failed multi-file default edit restores prior contents.

Validation: installed option catalogs from 21 ARM64 cores; backend behavior and real-launcher integration; native UI on host and ARM64 at 640x480 and 1024x768. Only the emulator/hardware boundary is stubbed in launcher integration. Physical handheld gameplay is not part of automated validation. Package validation covers exact v94 updater apply/switch on both slots and boards, compressed root hashes, userdata preservation, and ARM loader.

Rollback: v94 full OTA and baseline sources are retained. This release includes a reverse source patch and baseline-root-files.tar.gz for the changed preexisting root files. To publish a forward rollback, restore those six files from the chosen board baseline, omit the three new helper/build-info files, set a higher version, and repack through the existing OTA pipeline. Existing native profiles can remain in /data; v94 launchers ignore them. The v94 3DS runtime, DLC helper, DSCore, kernel/DTBs, and RPG addon are unchanged.
'''
(REPO/'docs/RETROARCH-SETTINGS-V95.md').write_text(doc)
(REPO/'docs/RA-SETTINGS-WORK.md').write_text(doc+'\n[88%] Implementation and final native builds validated. Preparing v95 OTA from exact v94 assets; publication/live checks remain.\n')
tools=REPO/'tools/ra-settings-v95';tools.mkdir(parents=True,exist_ok=True)
for n in ('prepare.py','build-ota.py','qa-ota.py','publish.py','verify-live.py'):
 compile((OUT/n).read_text(),n,'exec');(tools/n).write_bytes((OUT/n).read_bytes())
for n in ('ra-settings.py','ra-settings-launch'):(REPO/'system/rootfs/usr/libexec/banana'/n).chmod(0o755)
with (REPO/'작업일지.md').open('a') as f:f.write('\n\n[88%] 2026-12-02 Native libretro settings v95: user authorized OTA; preserved X menu plus game scope, platform/core defaults, six categories, installed-core metadata, private launch overlays and multi-file edit rollback. Final ARM64 build/UI and 21 core catalogs verified. Two-board v95 package/upload/live verification continuing; v94 baseline retained.\n')
git('diff','--check')
paths=['VERSION','docs/RA-SETTINGS-WORK.md','docs/RETROARCH-SETTINGS-V95.md','docs/releases/v0.5.3.6.95.md','작업일지.md','ui/Makefile','ui/assets/lang/ko.tsv','ui/src/main.cpp','ui/src/settings.cpp','ui/src/settings.h','ui/src/settings_retroarch.cpp','system/rootfs/usr/libexec/banana/ra-settings.py','system/rootfs/usr/libexec/banana/ra-settings-launch','system/rootfs/usr/libexec/banana/run-retroarch','system/rootfs/usr/libexec/banana/run-bananafront','system/tests/ra-settings-test.py','system/tests/ra-settings-launch-test.sh','tools/ra-build-arm.py','tools/ra-build-host.py','tools/ra-regression-check.py','tools/ra-ui-check.py','tools/ra-arm-probe-check.py','tools/ra-settings-v95']
git('add','--',*paths);git('commit','-m','Add native game and core default settings for libretro in v95')
commit=git('rev-parse','HEAD').strip();(STAGE/'SOURCE-COMMIT').write_text(commit+'\n');(ASSETS/'SOURCE-COMMIT.txt').write_text(commit+'\n')
shutil.copyfile(REPO/'build/ra-settings/banana-ui-arm64',ASSETS/'banana-ui-ra-v95-aarch64')
for args,name in [(['diff','--binary',BASE,commit],'v95-native-settings.patch'),(['diff','--binary',commit,BASE],'v95-native-settings-reverse.patch')]:
 (ASSETS/name).write_text(git(*args))
subprocess.run(['git','-C',str(REPO),'archive','--format=tar.gz','--prefix=BananaLinux-v95/','--output='+str(ASSETS/'BananaLinux-v95-source.tar.gz'),commit],check=True)
subprocess.run(['git','-C',str(REPO),'apply','--check',str(ASSETS/'v95-native-settings-reverse.patch')],check=True)
baseline=ASSETS/'baseline-v94-root-files.tar.gz'
names=['etc/banana/version','usr/lib/os-release','usr/bin/banana-ui','usr/share/banana/lang/ko.tsv','usr/libexec/banana/run-retroarch','usr/libexec/banana/run-bananafront']
with tarfile.open(baseline,'w:gz') as tf:
 for board in ('rgds','rgds-plus'):
  root=HOME/'banana-3ds-v94-stage'/board/'root'
  for n in names:tf.add(root/n,arcname=board+'/'+n,recursive=False)
result={'source_commit':commit,'baseline':BASE,'ui_sha256':sha(ASSETS/'banana-ui-ra-v95-aarch64'),'prepared_at':time.time()}
(STAGE/'PREPARED.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)
