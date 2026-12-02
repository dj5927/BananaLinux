from pathlib import Path
import subprocess,shutil,hashlib,json,tarfile,time
HOME=Path('/home/banana-builder');W=HOME/'dscore-ff2';FW=W/'firmware';SRC=W/'source';O=Path('/mnt/d/GPT/3ds skull/BananaOS-DSCore-FF2');A=O/'release-assets';ST=W/'stage96';A.mkdir(exist_ok=True);ST.mkdir(exist_ok=True)
def git(root,*args):return subprocess.check_output(['git','-C',str(root),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True,stderr=subprocess.STDOUT)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for n in ('AUDIO-PASSED','SCHEDULING-PASSED','SANITIZERS-PASSED'):assert (W/'qa'/n).is_file(),n
assert len(json.loads((W/'qa/SMOKE-PASSED.json').read_text()))==7
assert (W/'qa/WORKERS-PASSED').exists()
assert len(json.loads((W/'qa/3D-PASSED.json').read_text()))==4
for n in ('SMOKE-PASSED.json','3D-PASSED.json'):
 assert all(x.get('binary_sha256')==sha(W/'banana-dscore') for x in json.loads((W/'qa'/n).read_text())),n
assert json.loads((W/'baseline/BUILD-BASELINE.json').read_text())['same']
assert sha(W/'banana-dscore')==json.loads((W/'BUILD-PASSED.json').read_text())['sha256']
names=['audio.cpp','audio.h','banana_ff_clock.h','banana_ff_scheduling.h','pacer.h','main.cpp'];paths=['dscore/src/frontend/sdl/'+n for n in names]+['dscore/src/core/host_cores.cpp','dscore/src/core/host_cores.h']
base=json.loads((W/'baseline/BASELINE.json').read_text())['baseline_engine'];git(SRC,'add','--',*paths)
patch=git(SRC,'diff','--cached','--binary',base,'--',*paths);assert len(patch)>1000
(A/'dscore-ff2.patch').write_text(patch);(FW/'buildroot/package/banana-dscore/0018-BananaOS-fair-FF-and-continuous-audio.patch').write_text(patch)
git(SRC,'diff','--cached','--check')
if git(SRC,'diff','--cached','--name-only').strip():git(SRC,'commit','-m','Keep fast-forward input responsive and audio continuous under varying load')
engine=git(SRC,'rev-parse','HEAD').strip();(A/'dscore-ff2-reverse.patch').write_text(git(SRC,'diff','--binary',engine,base,'--',*paths))
subprocess.run(['git','-C',str(SRC),'apply','--check',str(A/'dscore-ff2-reverse.patch')],check=True)
notes='- DSCore 배속 중 메인·3D 작업 스레드의 실행 우선순위와 CPU 양보 처리를 개선했습니다.\n- 무제한 배속도 소리를 연속 처리하고, 부하 변화에 따른 오디오 끊김을 줄였습니다.\n- 기존 95의 게임별 레아 설정과 사용자 설정·세이브를 유지합니다.\n'
(A/'RELEASE-NOTES.md').write_text(notes);(FW/'docs/releases/v0.5.3.6.96.md').write_text(notes);(FW/'VERSION').write_text('0.5.3.6.96\n')
doc='''# DSCore fast-forward follow-up (v96 test OTA)

User initially reported all games/all caps. Further testing narrowed input delay to3D titles Dragon Quest IV and Dragon Ball DS2. Lowering2x to1x increases FF speed but does not remove the input delay. Audio pitch/speed wavering is shared with other games. No exposed mute option. v95 contains v92 DSCore unchanged; preserved binary306a714e... matches the stripped original build exactly.

Confirmed baseline defects: unlimited audio discards whole PCM frames; capped audio keeps a stale500-ms estimate and a slow per-frame slew; unlimited bypasses pacer RT relief, while the default main thread is RR/5. Hardware causality of the reported input delay is not directly measured. An early suspected begin_frame wait was excluded because normal GPU/RGA output returns before sync.

Changes: during FF, main and our Band/Line/EngineA render workers use SCHED_OTHER. Restore each live thread's exact prior policy/priority afterwards; late-created workers follow the mode and exiting workers unregister before their handles expire. Audio, present and driver priorities are retained. This targets the3D band that shares the aux/audio CPU too. Suspend obsolete main RT-relief accounting while demoted and retain an unlimited fallback guard if demotion fails. Continuous PCM for all FF with a fixed16-frame cadence window and underrun fades. Guest CPU/GPU algorithms, filters, input binding, settings path and save format are unchanged.

Validation: actual audio.cpp, normal12-second PCM byte-identical; stable2x, jittered2x,1.35x under2x cap and unlimited3x pass. Unlimited old1434 dropped blocks vs new0; sample jump23843 vs3103. Variable0.8x/1.9x under2x: zero fraction2.619% vs0.213%, jump17983 vs1977, drops19 vs0. These are synthetic waveform metrics, not recordings from the handheld. Host/ARM64 policy-transition and failure mocks, unlimited fallback protection, paired-present and SPSC queue regressions, ASan/UBSan pass. Full ARM64 program under QEMU on both v95 userspaces:2x/3x/unlimited, press/release during260-ms stalled audio callback, FF-off policy restoration, recorded input, autosave and shutdown pass. Policy mocks validate wiring, not real kernel scheduling latency. Physical gameplay/audio confirmation remains required.

Additional3D validation: generated free homebrew with96 quads, native display capture and16 active sound channels. External timed key events are checked in the guest itself while an output callback stalls260ms, at2x/unlimited on both userspaces. Worker-policy mocks cover exact RR/FIFO restoration, Aux/main isolation, threads created during FF and50 exit/reuse cycles on host/ARM64 and ASan/UBSan. These do not reproduce a real handheld RT scheduler or establish that the two commercial games are fully fixed. An initial benchmark timestamp assertion read CMD_NOW's data buffer instead of its return register; corrected test ROM only and reran.

Delivery scope: v95 UI, native RetroArch settings,3DS/DLC/DSCore config and user saves retained. Build v96 packages from exact public v95 assets; only DSCore and two firmware-version files change. No /data files in OTA. Both-board v95 updater apply/switch, userdata and public-download checks are recorded separately. The earlier main-only draft packages were retained separately and were never published.

Rollback: baseline v95 binary and full v95 OTA/source remain. Reverse engine patch provided. A later forward rollback OTA can restore only /usr/bin/banana-dscore using the baseline while retaining v95/v96 settings and all other features. Reboot alone does not reverse an installed OTA.

Work tree: /home/banana-builder/dscore-ff2. Full engine archive includes generated SPIR-V. Firmware archive includes all prior patches, new0018, pinned upstream revision and the existing install_spirv.py manifest hook. Original engine tree is unchanged.
'''
(FW/'docs/DSCORE-FF2-WORK.md').write_text(doc);(A/'DSCORE-FF2-WORK.md').write_text(doc)
tools=FW/'system/tests/dscore-ff2';tools.mkdir(exist_ok=True)
for n in ('qa-audio.py','qa-scheduling.cpp','qa-scheduling.py','qa-sanitizers.py','smoke.py','baseline-check.py','build.py','qa-workers.cpp','qa-workers.py','three-d-probe.c','build-3d-probe.py','smoke-3d.py'):(tools/n).write_bytes((W/n).read_bytes())
deploy=FW/'tools/dscore-v96';deploy.mkdir(exist_ok=True)
for n in ('prepare-release.py','make-release-tools.py','build-ota.py','qa-ota.py','publish.py','verify-live.py'):(deploy/n).write_bytes((O/n).read_bytes())
with (FW/'작업일지.md').open('a') as f:f.write('\n\n[75%] 2026-12-02 DSCore FF2: all games/all caps including unlimited reported broken sound/delayed input. Preserved exact95 binary/source; implemented FF-only fair main-thread scheduling and normal restoration, unlimited RT fallback, all-mode continuous PCM, shorter cadence tracking and underrun fades. Synthetic audio, policy mocks on host/ARM64, queue/present regressions, sanitizers,7 full-loop cases across both95 userspaces passed. Preparing reversible96 test OTA; physical improvement remains unconfirmed. Details docs/DSCORE-FF2-WORK.md.\n')
git(FW,'diff','--check','--','.',':!*.patch');git(FW,'add','VERSION','docs/DSCORE-FF2-WORK.md','docs/releases/v0.5.3.6.96.md','작업일지.md','buildroot/package/banana-dscore/0018-BananaOS-fair-FF-and-continuous-audio.patch','system/tests/dscore-ff2','tools/dscore-v96');git(FW,'commit','-m','Ship DSCore fast-forward audio and scheduling follow-up in v96')
commit=git(FW,'rev-parse','HEAD').strip();(ST/'SOURCE-COMMIT').write_text(commit+'\n');(A/'SOURCE-COMMIT.txt').write_text(commit+'\n');(A/'ENGINE-COMMIT.txt').write_text(engine+'\n')
shutil.copy2(W/'banana-dscore',A/'banana-dscore-ff2-aarch64');shutil.copy2(W/'baseline/published95',A/'banana-dscore-v95-baseline-aarch64')
with tarfile.open(A/'DSCore-ff2-full-source.tar.gz','w:gz') as tf:
 for p in SRC.iterdir():
  if p.name!='.git':tf.add(p,arcname='DSCore-ff2/'+p.name)
subprocess.run(['git','-C',str(FW),'archive','--format=tar.gz','--prefix=BananaLinux-v96/','--output='+str(A/'BananaLinux-v96-source.tar.gz'),commit],check=True)
evidence={'source_commit':commit,'engine_commit':engine,'binary':json.loads((W/'BUILD-PASSED.json').read_text()),'audio':json.loads((W/'qa/AUDIO-RESULTS.json').read_text()),'smoke':json.loads((W/'qa/SMOKE-PASSED.json').read_text()),'three_d':json.loads((W/'qa/3D-PASSED.json').read_text()),'hardware_confirmed':False};(A/'VALIDATION-ENGINE.json').write_text(json.dumps(evidence,indent=2)+'\n');(ST/'PREPARED.json').write_text(json.dumps(evidence,indent=2)+'\n');print(json.dumps({'source':commit,'engine':engine,'assets_ready':True}),flush=True)
