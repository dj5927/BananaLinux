from pathlib import Path
import json,subprocess,time,shutil
HOME=Path('/home/banana-builder');W=HOME/'dscore-ff2';O=Path('/mnt/d/GPT/3ds skull/BananaOS-DSCore-FF2');ST=W/'stage96';FW=W/'firmware'
pub=json.loads((ST/'PUBLISHED.json').read_text());live=json.loads((ST/'LIVE-VERIFIED.json').read_text());qa=json.loads((O/'QA-OTA-STATUS.json').read_text())
prepared=json.loads((ST/'PREPARED.json').read_text());engine=prepared['engine_commit'];candidate=prepared['binary']['sha256']
assert qa['phase']=='passed' and len(live)==2 and json.loads((O/'LIVE-STATUS.json').read_text())['phase']=='passed'
state_compat=json.loads((W/'qa/STATE-COMPAT-PASSED.json').read_text())
source_patch=json.loads((W/'qa/SOURCE-PATCH-PASSED.json').read_text())
assert len(state_compat)==2 and all(x['95_to_96'] and x['96_to_95'] for x in state_compat)
assert source_patch['engine']==engine and source_patch['forward_bytes_exact'] and source_patch['reverse_bytes_exact']
entry='\n\n[100%] 2026-12-02 DSCore FF2 / v0.5.3.6.96 test OTA published: '+pub['url']+'\n'
entry+='User correction: audio wavering is shared, input delay is seen in Dragon Quest IV and Dragon Ball DS2;1x raises FF speed but does not remove the lag. Engine '+engine+'; firmware source '+pub['source_commit']+'; feed '+pub['feed_commit']+'. Fix: FF-only SCHED_OTHER on main AND Band/Line/EngineA workers, per-thread exact normal restoration and safe live-worker registration, audio/driver priorities kept; unlimited fallback relief, all-mode continuous PCM,16-frame cadence and underrun fades. Guest CPU/GPU algorithms, input binding and config/save format unchanged. Baseline95 binary306a714e retained, candidate '+candidate+'. Normal PCM byte-identical; unlimited drops1434->0, variable-load zero fraction2.619%->0.213%, drops19->0. Host/ARM scheduling mocks, worker lifecycle/late creation/50 exit/reuse cycles and Aux isolation, queue/present regressions, ASan/UBSan,7 full ARM loop cases passed. Four3D tests:96 quads+native capture+16 voices, timed key observed by guest14-17ms during260ms output stall; these are QEMU results and do not establish real-device RT latency. Main-only draft never published; replaced after user feedback. A test ROM CMD_NOW return-register mistake was corrected and rerun. Physical improvement of the commercial games remains NOT confirmed. Earlier begin_frame suspicion excluded for normal GPU/RGA.\n'
entry+='Both packages root comparison changed only banana-dscore and two version files; all other files and metadata, kernel/DTBs/addon preserved. Real95 updater both slots apply/switch with userdata retention, compressed-root bytes and UI loader passed. Public96 whole downloads matched size/SHA and updater ready/current; test channel96, stable83.95 UI/native RetroArch/3DS/DLC preserved. Full source, new0018 patch and reverse patch, baseline binary retained. Work /home/banana-builder/dscore-ff2; D:/GPT/3ds skull/BananaOS-DSCore-FF2. No device installation or direct user-data edit. All owned jobs completed.\n'
entry+='Additional checks: actual3D/native-capture save states passed95->96 and96->95 on both userspaces. Cumulative patch0018 reproduces all8 modified source files exactly from the preserved baseline; reverse patch restores original bytes and removes the added header. Auxiliary full-worktree checkout exceeded its command timeout; replaced with bounded8-file roundtrip. Initial validator assumed every changed file existed in the baseline; corrected its added-file handling and reran, with no emulator changes.\n'
testdir=FW/'system/tests/dscore-ff2'
for n in ('qa-source-patch.py','qa-state-compat.py'):shutil.copyfile(W/n,testdir/n)
for n in ('SOURCE-PATCH-PASSED.json','STATE-COMPAT-PASSED.json'):shutil.copyfile(W/'qa'/n,testdir/n)
shutil.copyfile(O/'finish-history.py',FW/'tools/dscore-v96/finish-history.py')
for p in [FW/'작업일지.md',O.parent/'작업일지.md',FW/'docs/DSCORE-FF2-WORK.md']:
 with p.open('a',encoding='utf-8') as f:f.write(entry)
(O/'WORK-STATUS.md').write_text('# DSCore FF2 / v96 test OTA\n\n'+entry.strip()+'\n')
(W/'WORK-STATUS.md').write_text((O/'WORK-STATUS.md').read_text())
def git(*args):return subprocess.check_output(['git','-C',str(FW),'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args],text=True,stderr=subprocess.STDOUT)
git('diff','--check','--','.',':!*.patch')
git('add','작업일지.md','docs/DSCORE-FF2-WORK.md','system/tests/dscore-ff2','tools/dscore-v96/finish-history.py');git('commit','-m','Record verified v96 DSCore test OTA and hardware validation limits')
auth='!"/mnt/c/Program Files/GitHub CLI/gh.exe" auth git-credential';git('-c','credential.helper='+auth,'push','origin','HEAD:refs/heads/feature/dscore-rga')
result={'phase':'completed','history_commit':git('rev-parse','HEAD').strip(),'published':pub,'live':live,'hardware_confirmed':False,'finished':time.time()};(O/'COMPLETED.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
