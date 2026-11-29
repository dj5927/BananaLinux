from pathlib import Path
import importlib.util, json, os, signal, struct, subprocess, sys, tempfile, time, unittest
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('native_launcher',root/'rootfs/usr/libexec/banana/native3ds_launcher.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(tempfile.mkdtemp(prefix='native-launcher-'))
        self.platform=self.root/'3DS_NATIVE';self.game=self.platform/'한글 게임 $(echo BAD)'
        self.game.mkdir(parents=True)
        (self.game/'game.3ds').write_bytes(bytes(0x400))
        # ARM64 ET_DYN with one PT_LOAD and one PT_DYNAMIC, no dependency strings.
        h=bytearray(0x200);h[:7]=b'\x7fELF\x02\x01\x01'
        struct.pack_into('<HHIQQQIHHHHHH',h,16,3,183,1,0,64,0,0,64,56,2,0,0,0)
        struct.pack_into('<IIQQQQQQ',h,64,1,5,0,0x10000,0,len(h),len(h),0x1000)
        struct.pack_into('<IIQQQQQQ',h,120,2,4,0x180,0x10180,0,16,16,8)
        (self.game/'title.so').write_bytes(h)
        self.runtime=self.root/'runtime';self.runtime.mkdir()
        binary=self.runtime/'pocket-native'
        binary.write_text('''#!/usr/bin/python3
import os,json,pathlib,sys
data=pathlib.Path(os.environ['ZAKURO_DATA'])
state=data/'test-run-count';count=int(state.read_text()) if state.exists() else 0
state.write_text(str(count+1))
(data/'test-env.json').write_text(json.dumps(dict(os.environ)))
print('MOCK_NATIVE_OK',flush=True)
sys.exit(3 if os.environ.get('TEST_RESTART')=='1' and count==0 else 0)
''')
        binary.chmod(0o755)
        self.env=os.environ|{'BANANA_NATIVE_RUNTIME':str(self.runtime),'BANANA_NATIVE_RUN':str(self.root/'run')}
    def run_launcher(self,extra=None):
        return subprocess.run([sys.executable,str(root/'rootfs/usr/libexec/banana/native3ds_launcher.py'),str(self.game)],env=self.env|(extra or {}),capture_output=True,text=True,timeout=12)
    def test_valid_execution_sd_paths_and_save_preserved(self):
        data=self.game/'data';data.mkdir();save=data/'save.bin';save.write_bytes(b'UNCHANGED')
        result=self.run_launcher();self.assertEqual(result.returncode,0,result.stderr)
        env=json.loads((data/'test-env.json').read_text())
        self.assertEqual(env['ZAKURO_RECOMPILED'],str(self.game/'title.so'))
        self.assertEqual(env['POCKET_NATIVE_CONFIG'],str(self.platform/'.banana/config'))
        self.assertEqual(save.read_bytes(),b'UNCHANGED')
        self.assertIn('MOCK_NATIVE_OK',(data/'log.txt').read_text())
        self.assertFalse((self.root/'BAD').exists())
    def test_restart_uses_same_data(self):
        result=self.run_launcher({'TEST_RESTART':'1'});self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual((self.game/'data/test-run-count').read_text(),'2')
    def test_wrong_architecture_shows_korean_error(self):
        p=self.game/'title.so';b=bytearray(p.read_bytes());struct.pack_into('<H',b,18,62);p.write_bytes(b)
        r=self.run_launcher();self.assertNotEqual(r.returncode,0)
        error=(self.root/'run/3ds-native.error').read_text();self.assertIn('ARM64',error)
        self.assertFalse((self.game/'data').exists())
    def test_case_and_ambiguous_case(self):
        (self.game/'game.3ds').rename(self.game/'GAME.3DS')
        self.assertEqual(module.inspect(self.game)[2].name,'GAME.3DS')
        (self.game/'game.3ds').write_bytes(bytes(0x400))
        with self.assertRaises(module.LaunchError):module.inspect(self.game)
    def test_incomplete_library(self):
        p=self.game/'title.so';p.write_bytes(p.read_bytes()[:130])
        with self.assertRaises(module.LaunchError):module.inspect(self.game)
    def test_no_shell_for_names(self):
        r=self.run_launcher();self.assertEqual(r.returncode,0,r.stderr)
        env=json.loads((self.game/'data/test-env.json').read_text())
        self.assertEqual(env['BANANA_NATIVE_TITLE'],self.game.name)
    def test_signal_forwarding_no_child_survives(self):
        binary=self.runtime/'pocket-native'
        binary.write_text("#!/usr/bin/python3\nimport os,pathlib,time\npathlib.Path(os.environ['ZAKURO_DATA'],'child.pid').write_text(str(os.getpid()))\ntime.sleep(20)\n")
        p=subprocess.Popen([sys.executable,str(root/'rootfs/usr/libexec/banana/native3ds_launcher.py'),str(self.game)],env=self.env)
        marker=self.game/'data/child.pid';until=time.monotonic()+5
        while not marker.exists() and time.monotonic()<until:time.sleep(.02)
        self.assertTrue(marker.exists());child=int(marker.read_text());p.terminate()
        self.assertEqual(p.wait(timeout=5),128+signal.SIGTERM)
        with self.assertRaises(ProcessLookupError):os.kill(child,0)

if __name__=='__main__':unittest.main(verbosity=2)
