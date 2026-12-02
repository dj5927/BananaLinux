from pathlib import Path
import subprocess,json,hashlib,time,os
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-v97-OTA');ASSETS=OUT/'release-assets'
REPO=HOME/'banana-v97-work';STAGE=HOME/'banana-v97-stage';TAG='v0.5.3.6.97';REMOTE='dj5927/BananaLinux';BRANCH='feature/dscore-rga';GH='/mnt/c/Program Files/GitHub CLI/gh.exe'
state={'phase':'starting','started':time.time()}
def status(phase,**kw):
 state.update(phase=phase,**kw);(OUT/'PUBLISH-STATUS.json').write_text(json.dumps(state,indent=2));print(json.dumps(state),flush=True)
def run(args,**kw):return subprocess.check_output([str(x) for x in args],stderr=subprocess.STDOUT,text=True,**kw)
def git(*args):return run(['git','-C',REPO,'-c','user.name=BananaOS','-c','user.email=dj5927@users.noreply.github.com',*args])
def github(*args):return run([GH,*args])
def api(path):return json.loads(github('api',path))
release_id=None
def release():
 global release_id
 if release_id is not None:return api('repos/'+REMOTE+'/releases/'+str(release_id))
 info=next((r for r in api('repos/'+REMOTE+'/releases?per_page=100') if r['tag_name']==TAG),None)
 if info:release_id=info['id']
 return info
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def win(p):return run(['wslpath','-w',p]).strip()
try:
 assert (STAGE/'QA-PASSED').exists()
 for _ in range(72):
  if (STAGE/'3DS-SOURCE-APPROVED').is_file():break
  time.sleep(5)
 else:raise RuntimeError('Final 3DS corresponding source archive is not verified')
 source=ASSETS/'banana-nintendo-3ds-v97-corresponding-source.tar.gz'
 assert sha(source)==(STAGE/'3DS-SOURCE-APPROVED').read_text().strip()
 assert sha(ASSETS/'banana-nintendo-3ds-r19.tar.gz')==(STAGE/'3DS-APPROVED').read_text().strip()
 assert sha(ASSETS/'banana-dscore-v97-corresponding-source.tar.gz')=='76515f4ceab3f94814bf09ddc050681d3f47338121a61ce479f0f3b71a00aa80'
 assert api('repos/'+REMOTE+'/releases/latest')['tag_name']=='v0.5.3.6.83'
 sourcefile=STAGE/'SOURCE-COMMIT'
 assert sourcefile.exists()
 commit=sourcefile.read_text().strip();(ASSETS/'SOURCE-COMMIT.txt').write_text(commit+'\n')
 files=sorted(p for p in ASSETS.iterdir() if p.is_file() and p.name!='SHA256SUMS.txt')
 (ASSETS/'SHA256SUMS.txt').write_text(''.join(sha(p)+'  '+p.name+'\n' for p in files));files.append(ASSETS/'SHA256SUMS.txt')
 auth='!"'+GH+'" auth git-credential'
 status('push-source',source_commit=commit)
 git('-c','credential.helper='+auth,'push','origin','HEAD:refs/heads/'+BRANCH)
 info=release()
 if info:assert info['target_commitish']==commit,'existing97 has different source'
 else:
  github('release','create',TAG,'--repo',REMOTE,'--target',commit,'--title','BananaOS Korean 0.5.3.6.97 - 3DS 안정화 및 게임별 설정','--notes-file',win(ASSETS/'RELEASE-NOTES.md'),'--prerelease','--draft','--latest=false')
 for attempt in range(10):
  if release() is not None:break
  time.sleep(2)
 else:raise RuntimeError('Created draft is not visible in the release API yet; retry safely')
 for i,p in enumerate(files):
  info=release();existing={a['name']:a for a in info['assets']};expected='sha256:'+sha(p)
  if p.name in existing:assert existing[p.name]['size']==p.stat().st_size and existing[p.name].get('digest')==expected,p.name
  else:
   status('uploading',file=p.name,file_bytes=p.stat().st_size,asset_number=i+1,asset_count=len(files))
   try:github('release','upload',TAG,win(p),'--repo',REMOTE)
   except Exception:
    # A completed transfer may lose its response. Inspect it before deciding to retry.
    info=release();asset=next((a for a in info['assets'] if a['name']==p.name),None)
    if asset:assert asset['size']==p.stat().st_size and asset.get('digest')==expected,p.name
    else:raise
 info=release();byname={a['name']:a for a in info['assets']}
 for p in files:assert byname[p.name]['size']==p.stat().st_size and byname[p.name].get('digest')=='sha256:'+sha(p),p.name
 assert set(byname)=={p.name for p in files},'unexpected97 assets'
 (STAGE/'REMOTE-ASSETS-VERIFIED.json').write_text(json.dumps({n:{k:a[k] for k in ('id','size','digest')} for n,a in byname.items()},indent=2))
 status('publish-release',release_id=info['id'])
 if info['draft']:github('release','edit',TAG,'--repo',REMOTE,'--draft=false','--prerelease','--latest=false')
 assert api('repos/'+REMOTE+'/releases/latest')['tag_name']=='v0.5.3.6.83'
 status('publish-feed')
 raw=github('api','--paginate','--slurp','repos/'+REMOTE+'/releases?per_page=100')
 proc=subprocess.run(['python3',str(REPO/'tools/make-ota512-feed.py')],input=raw,text=True,capture_output=True,check=True);feed=proc.stdout
 parsed=json.loads(feed);assert parsed[0]['tag_name']==TAG and parsed[0]['prerelease']
 path=REPO/'ota/512/releases.json'
 if path.read_text()!=feed:
  path.write_text(feed);git('add','ota/512/releases.json');git('commit','-m','Publish v97 test OTA while retaining v83 stable')
 git('-c','credential.helper='+auth,'push','origin','HEAD:refs/heads/'+BRANCH)
 result={'tag':TAG,'release_id':info['id'],'source_commit':commit,'feed_commit':git('rev-parse','HEAD').strip(),'url':'https://github.com/'+REMOTE+'/releases/tag/'+TAG,'assets':len(files)}
 (STAGE/'PUBLISHED.json').write_text(json.dumps(result,indent=2));status('completed',**result,finished=time.time())
except Exception as e:status('failed',error=str(e));raise
