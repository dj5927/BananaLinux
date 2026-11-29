"""Real lock/main flow with mocked storage: never opens a target device."""
import errno,fcntl,importlib.util,os,sys,tempfile,threading
from pathlib import Path
from unittest.mock import patch
tool=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana/emmc-install.py'
spec=importlib.util.spec_from_file_location('installer',tool);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
with tempfile.TemporaryDirectory(prefix='banana-emmc-operation-',dir='/tmp') as tmp:
 m.RUN=Path(tmp)/'run';m.DATA=Path(tmp)/'data';m.RUN.mkdir();m.DATA.mkdir()
 m.LOCK_WAIT=.35
 p={'target':'/dev/mmcblk0','capacity':8*1024**3}
 original_status=m.status
 def checked_status(text):
  if text.startswith('ready '):
   with open(m.RUN/'update-apply.lock','a') as free:fcntl.flock(free,fcntl.LOCK_EX|fcntl.LOCK_NB)
  original_status(text)
 with patch.object(m,'installed_info',return_value=''),patch.object(m,'probe',return_value=p),patch.object(m,'status',checked_status),patch.object(m.sys,'argv',['emmc-install','probe']):m.main()
 calls=[]
 def installed(plan):calls.append('install');m.status('done fixture')
 with patch.object(m,'probe',return_value=p),patch.object(m,'install',installed),patch.object(m.sys,'argv',['emmc-install','install','ERASE-INTERNAL-EMMC']):
  # A short-lived holder (e.g. finishing probe) must release before install runs.
  held=open(m.RUN/'update-apply.lock','a');fcntl.flock(held,fcntl.LOCK_EX)
  timer=threading.Timer(.12,held.close);timer.start()
  m.main();timer.join();assert calls==['install']
  assert not (m.RUN/'awake.pid').exists()
  # A genuine active writer must time out without reaching probe/install.
  with open(m.RUN/'update-apply.lock','a') as held:
   fcntl.flock(held,fcntl.LOCK_EX)
   try:m.main()
   except m.StorageBusy as e:m.report_failure(e)
   else:raise AssertionError('concurrent storage writer accepted')
  assert calls==['install'] and m.BUSY in (m.RUN/'emmc-status').read_text()
  # Preserve an already running install's status when rejecting its duplicate.
  m.status('writing 45%');(m.RUN/'awake.pid').write_text('999999')
  original=Path.read_bytes
  def read_cmd(path):
   if str(path)=='/proc/999999/cmdline':return b'/usr/bin/python3\0/usr/libexec/banana/emmc-install.py\0'
   return original(path)
  with patch.object(Path,'read_bytes',read_cmd):m.report_failure(m.StorageBusy(m.BUSY))
  assert (m.RUN/'emmc-status').read_text().strip()=='writing 45%'
  (m.RUN/'awake.pid').unlink()
  # Failure releases the lock and removes the sleep inhibitor.
  with patch.object(m,'install',side_effect=RuntimeError('fixture failure')):
   try:m.main()
   except RuntimeError:pass
   else:raise AssertionError('install failure missing')
  assert not (m.RUN/'awake.pid').exists()
  with open(m.RUN/'update-apply.lock','a') as held:fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
 # Simulate fork/Popen EAGAIN: retry only creation, never a tool that ran.
 starts=[];executed=[]
 class Child:
  returncode=0
  def __enter__(self):return self
  def __exit__(self,*args):return False
  def communicate(self,data):executed.append(data);return ('ok\n',None)
 def popen(*a,**kw):
  starts.append(1)
  if len(starts)<3:raise BlockingIOError(errno.EAGAIN,'fixture process pressure')
  return Child()
 with patch.object(m.subprocess,'Popen',popen):assert m.cmd('fixture-tool')=='ok'
 assert len(starts)==3 and len(executed)==1
 starts.clear();executed.clear()
 class Failed(Child):returncode=7
 with patch.object(m.subprocess,'Popen',side_effect=lambda *a,**kw: (starts.append(1) or Failed())):
  try:m.cmd('fixture-tool')
  except m.subprocess.CalledProcessError:pass
  else:raise AssertionError('failed tool accepted')
 assert len(starts)==1 and len(executed)==1
 # Optional persistent receipts cannot convert verified completion to failure.
 p.update(source='/dev/mmcblk1',slot='a',guids=['uuid1','uuid2','uuid3','uuid4'])
 backup=m.DATA/'backup';backup.mkdir()
 original_write=Path.write_text
 def full_data(path,*args,**kwargs):
  if str(path).startswith(str(m.DATA)):raise OSError(errno.ENOSPC,'fixture full SD')
  return original_write(path,*args,**kwargs)
 with patch.object(Path,'write_text',full_data):m.completed(p,backup)
 assert (m.RUN/'emmc-status').read_text().startswith('done eMMC ')
 assert (m.RUN/'emmc-result').read_text().startswith('done eMMC ')
 # A fresh install removes any previous receipt before doing work. Failed work
 # must not leave a stale successful result behind.
 with patch.object(m,'probe',return_value=p),patch.object(m,'install',side_effect=RuntimeError('fixture verification failure')),patch.object(m.sys,'argv',['emmc-install','install','ERASE-INTERNAL-EMMC']):
  try:m.main()
  except RuntimeError as e:m.report_failure(e)
  else:raise AssertionError('verification failure accepted')
 assert not (m.RUN/'emmc-result').exists()
 assert (m.RUN/'emmc-status').read_text().startswith('failed: ')
 assert (m.DATA/'banana/logs/emmc-install.log').is_file()
print('EMMC_TRANSIENT_LOCK_WAIT_BUSY_EXCLUSION_STATUS_PRESERVATION_CLEANUP_AND_SPAWN_RETRY_PASS')
