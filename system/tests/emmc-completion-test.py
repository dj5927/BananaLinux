"""Production install failure boundaries; all commands mocked, no block devices."""
import importlib.util,sys,tempfile,subprocess
from pathlib import Path
from unittest.mock import patch
tool=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana/emmc-install.py'
spec=importlib.util.spec_from_file_location('installer',tool);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for fault,expected in [('partition','eMMC readback mismatch'),('unmount','fixture unmount failed'),('loader','bootloader readback mismatch'),('none','')]:
 with tempfile.TemporaryDirectory(prefix='banana-emmc-complete-',dir='/tmp') as tmp:
  t=Path(tmp);m.DATA=t/'data';m.RUN=t/'run';m.WORK=t/'mount';m.DATA.mkdir();m.RUN.mkdir()
  src=t/'source';dst=t/'target'
  src.write_bytes(bytes(32768)+b'loader');dst.write_bytes(bytes(32768)+(b'broken' if fault=='loader' else b'loader'))
  Path(str(dst)+'p4').touch()
  p=dict(source=str(src),target=str(dst),capacity=65536,layout='fixture',guids=['u1','u2','u3','u4'],slot='a',settings=[])
  def command(*args,**kw):
   if args[:2]==('blockdev','--getsize64'):return '16'
   if args[0]=='umount' and fault=='unmount':raise RuntimeError('fixture unmount failed')
   if args[:3]==('mount','-t','vfat'):
    (m.WORK/'extlinux').mkdir(exist_ok=True)
    (m.WORK/'extlinux/extlinux.conf').write_text('DEFAULT a\nLABEL a\n APPEND root=PARTLABEL=banana-root-a\nLABEL b\n APPEND root=PARTLABEL=banana-root-b\n')
   return ''
  def digest(path,size=None):return 'bad' if fault=='partition' and str(path).startswith(str(dst)) else 'ok'
  with patch.object(m,'cmd',command),patch.object(m,'run_tool',return_value=subprocess.CompletedProcess([],0,'fixture table')),patch.object(m,'sha',digest):
   try:m.install(p)
   except RuntimeError as e:
    assert expected and expected in str(e),(fault,str(e))
    assert not (m.RUN/'emmc-result').exists()
    assert not (m.DATA/'banana/logs/emmc-last-install.json').exists()
    assert not list((m.DATA/'banana/backups').glob('*/INSTALL-COMPLETE.txt'))
   else:
    assert not expected,'verification failure accepted: '+fault
    assert (m.RUN/'emmc-result').read_text().startswith('done eMMC ')
print('EMMC_PARTITION_UNMOUNT_LOADER_FAILURES_NEVER_PUBLISH_SUCCESS_PASS')
