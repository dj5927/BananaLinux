from pathlib import Path
import subprocess,shutil,hashlib,json,tarfile,time
HOME=Path('/home/banana-builder');W=HOME/'dscore-ff2';FW=W/'firmware';SRC=W/'source';O=Path('/mnt/d/GPT/3ds skull/BananaOS-DSCore-FF2');A=O/'release-assets';ST=W/'stage96';A.mkdir(exist_ok=True);ST.mkdir(exist_ok=True)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True,stderr=subprocess.STDOUT)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for n in ('AUDIO-PASSED','SCHEDULING-PASSED','SANITIZERS-PASSED'):assert (W/'qa'/n).is_file(),n
assert len(json.loads((W/'qa/SMOKE-PASSED.json').read_text()))==7
assert json.loads((W/'baseline/BUILD-BASELINE.json').read_text())['same']
assert sha(W/'banana-dscore')==json.loads((W/'BUILD-PASSED.json').read_text())['sha256']
names=['audio.cpp','audio.h','banana_ff_clock.h','banana_ff_scheduling.h','pacer.h','main.cpp'];paths=['dscore/src/frontend/sdl/'+n for n in names]
base=git(SRC,'rev-parse','HEAD').strip();git(SRC,'add','--',*paths)
patch=git(SRC,'diff','--cached','--binary');assert len(patch)>1000
(A/'dscore-ff2.patch').write_text(patch);(FW/'buildroot/package/banana-dscore/0018-BananaOS-fair-FF-and-continuous-audio.patch').write_text(patch)
git(SRC,'diff','--cached','--check');git(SRC,'commit','-m','Keep fast-forward input responsive and audio continuous under varying load')
engine=git(SRC,'rev-parse','HEAD').strip();(A/'dscore-ff2-reverse.patch').write_text(git(SRC,'diff','--binary',engine,base,'--',*paths))
subprocess.run(['git','-C',str(SRC),'apply','--check',str(A/'dscore-ff2-reverse.patch')],check=True)
notes='- DSCore 배속 중 메인 실행 우선순위와 CPU 양보 처리를 개선했습니다.\n- 무제한 배속도 소리를 연속 처리하고, 부하 변화에 따른 오디오 끊김을 줄였습니다.\n- 기존 95의 게임별 레아 설정과 사용자 설정·세이브를 유지합니다.\n'
(A/'RELEASE-NOTES.md').write_text(notes);(FW/'docs/releases/v0.5.3.6.96.md').write_text(notes);(FW/'VERSION').write_text('0.5.3.6.96\n')
doc='''# DSCore fast-forward follow-up (v96 test OTA)

User reports all games and all fast-forward caps, including unlimited, have abnormal sound and delayed controls; there is no exposed mute option. v95 contains v92 DSCore unchanged. Preserved binary306a714e... matches the stripped original build exactly.

Confirmed baseline defects: unlimited audio discards whole PCM frames; capped audio keeps a stale500-ms estimate and a slow per-frame slew; unlimited bypasses pacer RT relief, while the default main thread is RR/5. Hardware causality of the reported input delay is not directly measured. An early suspected begin_frame wait was excluded because normal GPU/RGA output returns before sync.

Changes: only during FF, demote the main thread to SCHED_OTHER and restore the saved policy on exit; keep worker priorities. Suspend obsolete RT-relief accounting while demoted and retain an unlimited-mode fallback guard if demotion fails. Use continuous PCM for capped and unlimited FF with a fixed16-frame cadence window. Fade unavoidable FF underrun edges. No core, GPU, renderer/filter, input binding, settings path or save format changes.

Validation: actual audio.cpp, normal12-second PCM byte-identical; stable2x, jittered2x,1.35x under2x cap and unlimited3x pass. Unlimited old1434 dropped blocks vs new0; sample jump23843 vs3103. Variable0.8x/1.9x under2x: zero fraction2.619% vs0.213%, jump17983 vs1977, drops19 vs0. These are synthetic waveform metrics, not recordings from the handheld. Host/ARM64 policy-transition and failure mocks, unlimited fallback protection, paired-present and SPSC queue regressions, ASan/UBSan pass. Full ARM64 program under QEMU on both v95 userspaces:2x/3x/unlimited, press/release during260-ms stalled audio callback, FF-off policy restoration, recorded input, autosave and shutdown pass. Policy mocks validate wiring, not real kernel scheduling latency. Physical gameplay/audio confirmation remains required.

Delivery scope: v95 UI, native RetroArch settings,3DS/DLC/DSCore config and user saves retained. Build v96 packages from exact public v95 assets; only DSCore and two firmware-version files change. No /data files in OTA. Both-board v95 updater apply/switch, userdata and public-download checks are recorded separately.

Rollback: baseline v95 binary and full v95 OTA/source remain. Reverse engine patch provided. A later forward rollback OTA can restore only /usr/bin/banana-dscore using the baseline while retaining v95/v96 settings and all other features. Reboot alone does not reverse an installed OTA.

Work tree: /home/banana-builder/dscore-ff2. Full engine archive includes generated SPIR-V. Firmware archive includes all prior patches, new0018, pinned upstream revision and the existing install_spirv.py manifest hook. Original engine tree is unchanged.
'''
(FW/'docs/DSCORE-FF2-WORK.md').write_text(doc);(A/'DSCORE-FF2-WORK.md').write_text(doc)
tools=FW/'system/tests/dscore-ff2';tools.mkdir(exist_ok=True)
for n in ('qa-audio.py','qa-scheduling.cpp','qa-scheduling.py','qa-sanitizers.py','smoke.py','baseline-check.py','build.py'):(tools/n).write_bytes((W/n).read_bytes())
deploy=FW/'tools/dscore-v96';deploy.mkdir(exist_ok=True)
for n in ('prepare-release.py','make-release-tools.py','build-ota.py','qa-ota.py','publish.py','verify-live.py'):(deploy/n).write_bytes((O/n).read_bytes())
with (FW/'작업일지.md').open('a') as f:f.write('\n\n[75%] 2026-12-02 DSCore FF2: all games/all caps including unlimited reported broken sound/delayed input. Preserved exact95 binary/source; implemented FF-only fair main-thread scheduling and normal restoration, unlimited RT fallback, all-mode continuous PCM, shorter cadence tracking and underrun fades. Synthetic audio, policy mocks on host/ARM64, queue/present regressions, sanitizers,7 full-loop cases across both95 userspaces passed. Preparing reversible96 test OTA; physical improvement remains unconfirmed. Details docs/DSCORE-FF2-WORK.md.\n')
git(FW,'diff','--check');git(FW,'add','VERSION','docs/DSCORE-FF2-WORK.md','docs/releases/v0.5.3.6.96.md','작업일지.md','buildroot/package/banana-dscore/0018-BananaOS-fair-FF-and-continuous-audio.patch','system/tests/dscore-ff2','tools/dscore-v96');git(FW,'commit','-m','Ship DSCore fast-forward audio and scheduling follow-up in v96')
commit=git(FW,'rev-parse','HEAD').strip();(ST/'SOURCE-COMMIT').write_text(commit+'\n');(A/'SOURCE-COMMIT.txt').write_text(commit+'\n');(A/'ENGINE-COMMIT.txt').write_text(engine+'\n')
shutil.copy2(W/'banana-dscore',A/'banana-dscore-ff2-aarch64');shutil.copy2(W/'baseline/published95',A/'banana-dscore-v95-baseline-aarch64')
with tarfile.open(A/'DSCore-ff2-full-source.tar.gz','w:gz') as tf:
 for p in SRC.iterdir():
  if p.name!='.git':tf.add(p,arcname='DSCore-ff2/'+p.name)
subprocess.run(['git','-C',str(FW),'archive','--format=tar.gz','--prefix=BananaLinux-v96/','--output='+str(A/'BananaLinux-v96-source.tar.gz'),commit],check=True)
evidence={'source_commit':commit,'engine_commit':engine,'binary':json.loads((W/'BUILD-PASSED.json').read_text()),'audio':json.loads((W/'qa/AUDIO-RESULTS.json').read_text()),'smoke':json.loads((W/'qa/SMOKE-PASSED.json').read_text()),'hardware_confirmed':False};(A/'VALIDATION-ENGINE.json').write_text(json.dumps(evidence,indent=2)+'\n');(ST/'PREPARED.json').write_text(json.dumps(evidence,indent=2)+'\n');print(json.dumps({'source':commit,'engine':engine,'assets_ready':True}),flush=True)
