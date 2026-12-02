from pathlib import Path
import subprocess,os,json,time,urllib.request,hashlib,concurrent.futures,threading
HOME=Path('/home/banana-builder');OUT=Path('/mnt/d/GPT/3ds skull/BananaOS-v102-OTA');STAGE=HOME/'banana-v102-stage'
FEED='https://raw.githubusercontent.com/dj5927/BananaLinux/refs/heads/feature/dscore-rga/ota/512/releases.json'
state={'phase':'waiting-feed','started':time.time(),'completed':[]};lock=threading.Lock()
def update():
 with lock:
  tmp=OUT/'LIVE-STATUS.tmp';tmp.write_text(json.dumps(state,indent=2));os.replace(tmp,OUT/'LIVE-STATUS.json')
def field(s):return dict(line.split('=',1) for line in s.splitlines() if '=' in line)
def verify(item):
 board=item['board'];folder=STAGE/'live-verify'/board;folder.mkdir(parents=True,exist_ok=True)
 data=folder/'data';run=folder/'run';data.mkdir(exist_ok=True);run.mkdir(exist_ok=True)
 updater=HOME/f'banana-v101-stage/{board}/root/usr/libexec/banana/update'
 assert FEED in updater.read_text()
 env={**os.environ,'BANANA_DATA':str(data),'BANANA_RUN':str(run),'BANANA_BOARD':board,'BANANA_VERSION':'0.5.3.6.101','BANANA_UPDATE_FEED':FEED,'BANANA_UPDATE_REUSE':'0','BANANA_UPDATE_FREE_KB':'10000000'}
 (data/'settings.conf').write_text('update_prerelease = off\n')
 stable=subprocess.check_output(['sh',str(updater),'check'],env=env,text=True);s=field(stable)
 assert s['latest']=='0.5.3.6.83' and s['state']=='current',s
 (data/'settings.conf').write_text('update_prerelease = on\n')
 for attempt in range(40):
  current=subprocess.check_output(['sh',str(updater),'check'],env=env,text=True);f=field(current)
  if f.get('latest')=='0.5.3.6.102':break
  print('Waiting actual updater feed',board,f.get('latest'),attempt,flush=True);time.sleep(5)
 else:raise RuntimeError('actual101 updater did not expose102 '+board)
 assert f['state']=='newer',f
 (folder/'check.log').write_text(stable+'\n'+current)
 print('REAL101_UPDATER_FOUND102_STABLE83_RETAINED',board,flush=True)
 with (folder/'download.log').open('w') as log:subprocess.run(['sh',str(updater),'download'],env=env,stdout=log,stderr=log,check=True,timeout=900)
 package=data/'updates'/f['file'];assert package.stat().st_size==item['size']
 with package.open('rb') as inp:assert hashlib.file_digest(inp,'sha256').hexdigest()==item['sha256']
 assert (run/'update-download').read_text().startswith('ready ')
 env['BANANA_VERSION']='0.5.3.6.102';again=field(subprocess.check_output(['sh',str(updater),'check'],env=env,text=True));assert again['state']=='current' and again['latest']=='0.5.3.6.102'
 result={'board':board,'version':'0.5.3.6.102','size':item['size'],'sha256':item['sha256'],'stable':'0.5.3.6.83','state':'ready'}
 with lock:state['completed'].append(result)
 update();print('PUBLIC_DOWNLOAD_HASH_VERIFIED',json.dumps(result),flush=True);return result
update()
try:
 assert (STAGE/'PUBLISHED.json').exists()
 for attempt in range(45):
  try:
   with urllib.request.urlopen(FEED,timeout=20) as f:feed=json.load(f)
   if feed[0]['tag_name']=='v0.5.3.6.102':break
  except Exception as e:print('Feed check retry',type(e).__name__,flush=True)
  print('Waiting public102 feed',attempt,flush=True);time.sleep(5)
 else:raise RuntimeError('public feed did not expose102')
 state['phase']='downloading';update()
 ready=json.loads((STAGE/'READY.json').read_text())
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(verify,ready))
 (STAGE/'LIVE-VERIFIED.json').write_text(json.dumps(results,indent=2));state.update(phase='passed',finished=time.time());update();print('OTA102_LIVE_VERIFIED',flush=True)
except Exception as e:state.update(phase='failed',error=str(e));update();raise
