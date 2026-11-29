"""NTFS driver failures and invalid formats must abort before unmount/erase."""
import importlib.util,sys
from pathlib import Path
from unittest.mock import patch
p=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana/sd-format.py'
spec=importlib.util.spec_from_file_location('fmt',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
calls=[]
def no_driver(*args,**kwargs):
 calls.append(args)
 raise RuntimeError('fixture NTFS driver unavailable')
with patch.object(m,'require_same'),patch.object(m,'cmd',no_driver),patch.object(m,'reset_layout',side_effect=AssertionError('erasure after missing driver')):
 try:m.format_card({},'ntfs')
 except RuntimeError as e:assert 'driver unavailable' in str(e)
 else:raise AssertionError('missing driver accepted')
 assert calls==[(str(m.TOOLS/'ntfs-mount'),'--check')]
 calls.clear()
 try:m.format_card({},'invalid')
 except RuntimeError as e:assert 'unsupported' in str(e)
 else:raise AssertionError('unknown filesystem accepted')
 assert not calls
def no_formatter(*args,**kwargs):
 calls.append(args)
 if args==('mkntfs','--version'):
  raise m.subprocess.CalledProcessError(127,args)
 if args==(str(m.TOOLS/'ntfs-mount'),'--check'):return ''
 raise AssertionError('storage command ran after formatter startup failed')
with patch.object(m,'require_same'),patch.object(m,'cmd',no_formatter),patch.object(m,'reset_layout',side_effect=AssertionError('erasure after missing formatter')):
 try:m.format_card({},'ntfs')
 except RuntimeError as e:assert 'no data was erased' in str(e)
 else:raise AssertionError('broken formatter accepted')
 assert calls==[(str(m.TOOLS/'ntfs-mount'),'--check'),('mkntfs','--version')]
with patch.object(m.os,'open',side_effect=AssertionError('unknown filesystem opened disk')):
 try:m.reset_layout({},'invalid')
 except RuntimeError as e:assert 'unsupported' in str(e)
 else:raise AssertionError('unknown filesystem accepted by core')
print('NTFS_MISSING_DRIVER_FORMATTER_AND_INVALID_FS_ABORT_BEFORE_UNMOUNT_OR_ERASURE_PASS')

# The marker must remain readable after dismount and a new mount. A stale
# page-cache read cannot make the formatter report successful completion.
from tempfile import TemporaryDirectory
plan={'card':{'name':'mmcblk1'}}
marker_name='.banana-format-check'
part='/dev/mmcblk1p1'
for keep_data in (True,False):
 with TemporaryDirectory() as t:
  media=Path(t)
  trace=[]
  def command(*args,**kwargs):
   trace.append(args)
   if args==('umount',t) and not keep_data:
    (media/marker_name).unlink()
   return ''
  with patch.object(m,'MEDIA',media),patch.object(m,'require_same'),patch.object(m,'cmd',command),patch.object(m,'mounts',return_value=[]),patch.object(m,'reset_layout',return_value=part),patch.object(m,'status') as status:
   try:m.format_card(plan,'ntfs')
   except OSError:
    if keep_data:raise
    assert not any(call.args==('done ntfs',) for call in status.call_args_list)
   else:
    assert keep_data
    assert status.call_args.args==('done ntfs',)
   mount_cmd=(str(m.TOOLS/'ntfs-mount'),part,t)
   assert trace.count(mount_cmd)==2
   u=trace.index(('umount',t))
   assert trace[u-1]==('sync',) and trace[u+1]==mount_cmd
   assert (str(m.TOOLS/'emmc-media'),'attach') in trace if keep_data else (str(m.TOOLS/'emmc-media'),'attach') not in trace
print('NTFS_ONLY_REPORTS_DONE_AFTER_REMOUNT_READBACK_PASS')
