from pathlib import Path
import importlib.util, os, struct, sys, tempfile
root=Path(sys.argv[1])
spec=importlib.util.spec_from_file_location('native',root/'usr/libexec/banana/native3ds_launcher.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
q=Path(tempfile.mkdtemp(prefix='native-target-python-'))
p=q/'3DS_NATIVE'/'한글 폴더';p.mkdir(parents=True)
(p/'game.3ds').write_bytes(bytes(0x400))
h=bytearray(0x200);h[:7]=b'\x7fELF\x02\x01\x01'
struct.pack_into('<HHIQQQIHHHHHH',h,16,3,183,1,0,64,0,0,64,56,2,0,0,0)
struct.pack_into('<IIQQQQQQ',h,64,1,5,0,0x10000,0,len(h),len(h),0x1000)
struct.pack_into('<IIQQQQQQ',h,120,2,4,0x180,0x10180,0,16,16,8)
(p/'title.so').write_bytes(h)
folder,platform,rom,code,needed=mod.inspect(p)
assert folder==p and platform==q/'3DS_NATIVE' and needed==[]
env=mod.environment(folder,platform,rom,code,root/'usr/lib/banana/3ds-native')
assert Path(env['ZAKURO_DATA']).parent==p
assert Path(env['POCKET_NATIVE_CONFIG']).parent.parent==platform
assert 'ZAKURO_KMS_SINGLE' not in env
os.environ['BANANA_NATIVE_RUN']=str(q/'run')
mod.report_error('컴파일된 게임 폴더 확인')
assert (q/'run/3ds-native.error').read_text().strip()=='컴파일된 게임 폴더 확인'
print('TARGET_PYTHON_NATIVE_VALIDATION_ENVIRONMENT_AND_KOREAN_ERROR_PASS')
