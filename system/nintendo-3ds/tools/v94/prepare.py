from pathlib import Path
import subprocess,json,hashlib,shutil,tarfile,gzip,time,io
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-3DS-v94-OTA');PREV=OUT.parent/'BananaOS-3DS-v93-opt1'
REPO=HOME/'banana-3ds-v94-release';STAGE=HOME/'banana-3ds-v94-stage';ASSETS=OUT/'release-assets'
ENGINE=HOME/'banana-3ds-opt1/source';BIN=HOME/'banana-3ds-opt1/build-arm64/bin/Release/skull-sa'
state={'phase':'preparing','started':time.time()}
def status(phase,**kw):
 state.update(phase=phase,**kw);(OUT/'PREPARE-STATUS.json').write_text(json.dumps(state,indent=2));print(json.dumps(state),flush=True)
def run(args,cwd=None):return subprocess.check_output([str(x) for x in args],cwd=cwd,stderr=subprocess.STDOUT,text=True)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
status('verify-baseline')
try:
 pf=json.loads((OUT/'PREFLIGHT.json').read_text());baseline=json.loads((PREV/'baseline-v93/BASELINE.json').read_text())
 assert sha(BIN)=='2dbf862d88a2b741cb56837692edd5bdde68dfafa6089412c4ecf435c304144d'
 assert run(['git','-C',ENGINE,'rev-parse','HEAD']).strip()=='7bf9556fe26936d8f3be5e566da8e55af342ae2f'
 assert not run(['git','-C',ENGINE,'status','--porcelain']).strip()
 for filename,meta in baseline['files'].items():assert sha(PREV/'baseline-v93'/filename)==meta['sha256'],filename
 run(['git','-C',HOME/'banana-3ds-cia','merge-base','--is-ancestor',baseline['firmware_commit'],pf['remote_head']])
 assert not REPO.exists();assert not STAGE.exists()
 run(['git','-C',HOME/'banana-3ds-cia','worktree','add','-b','feature/3ds-opt1-v94',REPO,pf['remote_head']])
 STAGE.mkdir();ASSETS.mkdir(parents=True,exist_ok=True)
 status('source-and-runtime')
 (REPO/'VERSION').write_text('0.5.3.6.94\n')
 packer=REPO/'system/nintendo-3ds/tools/pack-cia-runtime.py'
 text=packer.read_text().replace('c7b4bfb7b3c2829d4316eb061ff7baa5ba56f29b405a4f3ea69131181bda80ad',baseline['runtime_sha256']).replace('v90 r20 payload','v93 r21 payload').replace('0.5.3.6.93','0.5.3.6.94')
 packer.write_text(text)
 run(['python3',packer,PREV/'baseline-v93/banana-nintendo-3ds-r19.tar.gz',BIN,ASSETS,'0.5.3.6.94'])
 manifest=json.loads((ASSETS/'runtime.json').read_text())
 shutil.copyfile(ASSETS/'runtime.json',REPO/'system/rootfs/usr/share/banana/nintendo-3ds/runtime.json')
 (REPO/'system/rootfs/usr/lib/banana/nintendo-3ds/BUILD-INFO.txt').write_text('Azahar SA r21 + BananaOS v94 opt1\nSHA256 '+sha(BIN)+'\nENGINE_COMMIT 7bf9556fe26936d8f3be5e566da8e55af342ae2f\nCST_COMPATIBILITY preserved v93 revision identity\n')
 patches=REPO/'system/nintendo-3ds/patches';patches.mkdir(exist_ok=True)
 shutil.copyfile(PREV/'engine-v93-opt1.patch',patches/'v94-opt1-from-assembled-v93.patch')
 reverse=subprocess.check_output(['git','diff','--binary','HEAD','v93-before-opt1'],cwd=ENGINE)
 (patches/'v94-opt1-revert-to-v93.patch').write_bytes(reverse)
 # Prove a later release can contain the original v93 engine without reverting the UI/DLC/DSCore.
 proof=STAGE/'rollback-proof'
 run(['python3',packer,PREV/'baseline-v93/banana-nintendo-3ds-r19.tar.gz',PREV/'baseline-v93/azahar-v93',proof,'0.5.3.6.95'])
 old=PREV/'baseline-v93/banana-nintendo-3ds-r19.tar.gz';new=ASSETS/'banana-nintendo-3ds-r19.tar.gz'
 with tarfile.open(old) as a,tarfile.open(new) as b,tarfile.open(proof/old.name) as c:
  assert [m.name for m in a]==[m.name for m in b]==[m.name for m in c]
  changed=[]
  for m in a.getmembers():
   aa=a.extractfile(m).read();bb=b.extractfile(m.name).read();cc=c.extractfile(m.name).read()
   assert aa==cc,m.name
   if aa!=bb:changed.append(m.name)
  assert changed==['azahar'],changed
 rollback={'baseline_runtime':baseline['runtime_sha256'],'baseline_binary':baseline['binary_sha256'],'v94_runtime':manifest['sha256'],'v94_binary':sha(BIN),'rollback_proof_runtime_sha256':sha(proof/old.name),'changed_runtime_members':changed,'stock_runtime_url':'https://github.com/dj5927/BananaLinux/releases/download/v0.5.3.6.93/'+old.name,'method':'Build a newer OTA using the preserved v93 engine/runtime while retaining current UI, DLC installer, DSCore and userdata. The OTA does not revert on reboot.'}
 (STAGE/'ROLLBACK-VERIFIED.json').write_text(json.dumps(rollback,indent=2)+'\n');(ASSETS/'ROLLBACK-3DS.json').write_text(json.dumps(rollback,indent=2)+'\n')
 notes='- 3DS 저장·로드의 불필요한 메모리 복사와 압축 부담을 줄였습니다.\n- 3DS 화면 출력 대기를 분리하고 중복 화면 처리를 줄였습니다.\n- 3DS 셰이더 생성·캐시, W-buffer와 반복 GPU 작업 처리를 개선했습니다.\n- 기존 업데이트·DLC 설치와 게임별 설정·세이브를 유지합니다.\n'
 (REPO/'docs/releases/v0.5.3.6.94.md').write_text(notes);(ASSETS/'RELEASE-NOTES.md').write_text(notes)
 doc='''# Nintendo 3DS v94 opt1

The exact tested ARM64 binary is used. The runtime differs from v93 only in azahar; drivers, fonts and title overrides are unchanged. The published corresponding-source archive contains the assembled RF source, local overlays, vendored dependencies, tests and SDL headers.

Engine source commit: 7bf9556fe26936d8f3be5e566da8e55af342ae2f. Baseline tag v93-before-opt1: 1f9a6d132e7962ceeeed0b91b2de5de166aa68be. Existing CST revision identity is retained for bidirectional v93 state compatibility; actual new provenance is stored in BUILD-INFO and release metadata.

Rollback is selective: use the preserved v93 azahar or the original v93 runtime with the current UI/DLC/DSCore and a newer firmware version. Do not overwrite user settings or saves. pack-cia-runtime.py verifies the baseline93 runtime. Supply azahar-v93 instead of the opt1 binary to build the replacement runtime; the rollback proof reproduces every original runtime member. The reverse source patch is beside the forward patch. Release93 remains available. Reboot alone does not undo an OTA.

Build source: use a matching Buildroot AArch64 Cortex-A55 SDK from this firmware. CMake flags and target-library dependencies are recorded in tests/banana-opt1/configure-build.py. Configure ENABLE_SKULL_SA with the corresponding SDL2/SDL2_ttf/libdrm target libraries and native-headers/SDL2; build target skull-sa with Ninja. Full source retains GIT-COMMIT archive metadata and licenses.

Runtime validation: eight QEMU cases with original93 cross-load in both directions, native CIA update/DLC regression,52 generated shader modules, sanitizer DRM/stream tests. Device FPS, physical panel presentation and game-specific visual behavior remain to be measured.
'''
 (REPO/'docs/NINTENDO-3DS-V94.md').write_text(doc)
 (STAGE/'BASE-COMMIT').write_text(pf['remote_head']+'\n')
 status('corresponding-source')
 archive=STAGE/'engine-source.tar';prefix='Nintendo-3DS-Azahar-SA-v94/'
 with archive.open('wb') as f:subprocess.run(['git','archive','--format=tar','--prefix='+prefix,'HEAD'],cwd=ENGINE,stdout=f,check=True)
 with tarfile.open(archive,'a') as tf:
  tf.add(HOME/'banana-3ds-opt1/native-headers',arcname=prefix+'native-headers')
  info=tarfile.TarInfo(prefix+'BANANA-V94-BUILD.md');data=doc.encode();info.size=len(data);tf.addfile(info,io.BytesIO(data))
 source=ASSETS/'banana-nintendo-3ds-v94-corresponding-source.tar.gz'
 with archive.open('rb') as a,source.open('wb') as b:
  with gzip.GzipFile(fileobj=b,mode='wb',mtime=0,filename='',compresslevel=6) as gz:shutil.copyfileobj(a,gz,1024*1024)
 with tarfile.open(source) as tf:
  for name in ('src/core/banana_state_io.h','src/common/banana_perf_options.h','src/banana_sa/cia-mode.h','native-headers/SDL2/SDL.h','LICENSE.txt'):assert tf.getmember(prefix+name).isfile(),name
 status('completed',repo=str(REPO),stage=str(STAGE),runtime_sha256=manifest['sha256'],source_bytes=source.stat().st_size,finished=time.time())
except Exception as e:status('failed',error=str(e));raise
