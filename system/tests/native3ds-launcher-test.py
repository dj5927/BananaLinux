from pathlib import Path
import importlib.util, json, os, signal, struct, subprocess, sys, tempfile, time, unittest
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('native_launcher',root/'rootfs/usr/libexec/banana/native3ds_launcher.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='native-launcher-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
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
    def run_launcher(self,extra=None,path=None):
        return subprocess.run([sys.executable,str(root/'rootfs/usr/libexec/banana/native3ds_launcher.py'),str(path or self.game)],env=self.env|(extra or {}),capture_output=True,text=True,timeout=12)

    def test_070_game_fonts_are_title_specific_and_default_clears_inherited_flags(self):
        fake_data = self.root/'data'
        trusted = fake_data/'emulator-font.bin'
        trusted.parent.mkdir(parents=True)
        trusted.write_bytes(b"TEST, not a distributed font")
        helper = self.root/'trusted-helpers'
        helper.mkdir()
        (helper/'sa-settings-lizahar.py').write_text(
            'def peel_font_choice(settings, rom):\n'
            '    return "uxbx" if rom.name == "한글 타이틀.sh" else "default"\n')
        (helper/'peel-3ds').write_text(
            'def installed_uxbx(data):\n'
            '    return data/"emulator-font.bin"\n')
        shelf = self.root/'roms'/'3ds'/'Pocket Native'
        game = shelf/'games'/'sample'
        game.mkdir(parents=True)
        code = game/'title.so'
        rom = game/'game.3ds'
        (game/'sentinel.save').write_bytes(b'SAVE')
        real = module.game_font_for_launch
        def select(launcher, env):
            return real(launcher, env, data_root=fake_data, helper_dir=helper)
        with patch.object(module,'game_font_for_launch',select), patch.dict(os.environ,{
            'BANANA_3DS_UXBX':'1','BANANA_3DS_SHARED_FONT':'/unexpected/inherited.bin',
        }):
            for title, name in (('A','한글 타이틀.sh'), ('B','Other.sh')):
                self.assertEqual(module.run070((shelf,title,game,code,rom),shelf/name,
                                               self.runtime,lambda proc: None,[]),0)
            aa=json.loads((shelf/'saves/A/test-env.json').read_text())
            bb=json.loads((shelf/'saves/B/test-env.json').read_text())
            self.assertEqual(aa['BANANA_3DS_UXBX'],'1')
            self.assertEqual(aa['BANANA_3DS_SHARED_FONT'],str(trusted))
            self.assertNotIn('BANANA_3DS_UXBX',bb)
            self.assertNotIn('BANANA_3DS_SHARED_FONT',bb)
            self.assertEqual((game/'sentinel.save').read_bytes(),b'SAVE')
            self.assertEqual(list(game.iterdir()),[game/'sentinel.save'])

    def test_kit_and_legacy_choose_separate_defaults(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(module.runtime_for(self.platform),Path('/usr/lib/banana/3ds-native'))
            self.assertEqual(module.runtime_for(self.root/'POCKET-NATIVE'),Path('/usr/share/pocket-native-banana-menu'))

    def test_legacy_config_and_precaches_unchanged(self):
        config=self.platform/'.banana/config'
        config.mkdir(parents=True)
        (config/'settings.toml').write_text('identity = "legacy"')
        vertex=self.game/'vertex'
        vertex.mkdir()
        (vertex/'precache.txt').write_text('active original')
        (vertex/'precache.txt.off').write_text('old alternate')
        result=self.run_launcher()
        self.assertEqual(result.returncode,0,result.stderr)
        log=(self.game/'data/log.txt').read_text()
        self.assertIn('0.6.5 (legacy Korean)',log)
        self.assertIn('runtime='+str(self.runtime),log)
        self.assertEqual((config/'settings.toml').read_text(),'identity = "legacy"')
        self.assertEqual((vertex/'precache.txt').read_text(),'active original')
        self.assertEqual((vertex/'precache.txt.off').read_text(),'old alternate')
        with patch.dict(os.environ,{},clear=True):
            env=module.environment(self.game,self.platform,self.game/'game.3ds',self.game/'title.so',module.LEGACY_RUNTIME)
        self.assertNotIn('ZAKURO_KMS_TOP',env)
        self.assertNotIn('MESA_SHADER_CACHE_DIR',env)
        self.assertEqual(env['POCKET_NATIVE_POWER'],'/usr/lib/banana/3ds-native/power.sh')

    def test_official_kit_keeps_its_own_config_and_data(self):
        kit_shelf=self.root/'roms'/'3ds'/'Pocket Native'
        kit=kit_shelf/'pocket-native'
        title='0004000000123400'
        game=kit/'games'/title
        game.parent.mkdir(parents=True)
        self.game.rename(game)
        launcher=kit_shelf/'한글 변환 게임.sh'
        launcher.write_text(
            '#!/bin/sh' + chr(10) + 'exec "$(dirname "$0")/pocket-native/run.sh" "' + title + '"' + chr(10)
        )
        data=game/'data'
        data.mkdir()
        save=data/'save.bin'
        save.write_bytes(b'KIT-SAVE')
        result=self.run_launcher({'BANANA_TOP':'DSI-2'},path=launcher)
        self.assertEqual(result.returncode,0,result.stderr)
        env=json.loads((data/'test-env.json').read_text())
        self.assertEqual(env['POCKET_NATIVE_CONFIG'],str(kit/'config'))
        self.assertEqual(env['ZAKURO_DATA'],str(data))
        self.assertEqual(env['ZAKURO_KMS_TOP'],'DSI-2')
        self.assertEqual(env['BANANA_NATIVE_TITLE'],launcher.stem)
        self.assertEqual(save.read_bytes(),b'KIT-SAVE')
        self.assertIn('0.6.1 (kit)',(data/'log.txt').read_text())
    def test_070_entrypoint_never_runs_launcher_or_migrates_old_layout(self):
        shelf=self.root/'roms'/'3ds'/'Pocket Native'
        title='0004000000123400'
        game=shelf/'games'/title
        roms=shelf/'roms'
        old=shelf/'pocket-native'/'games'/title/'data'
        config=shelf/'config'
        saves=shelf/'saves'/title
        for d in (game,roms,old,config,saves):d.mkdir(parents=True)
        code=game/'title.so'
        def fixture_abi(abi):
            h=bytearray((self.game/'title.so').read_bytes())
            h.extend(bytes(0x300-len(h)))
            strings=b'\0recomp_abi\0'
            h[0x198:0x198+len(strings)]=strings
            struct.pack_into('<IBBHQQ',h,0x1b0+24,1,17,0,1,0x10100,4)
            struct.pack_into('<I',h,0x100,abi)
            struct.pack_into('<Q',h,40,0x200)
            struct.pack_into('<HH',h,58,64,4)
            for i,section in enumerate(((1,0x10100,0x100,4,0,0),(3,0,0x198,len(strings),0,0),(11,0,0x1b0,48,2,24)),1):
                kind,addr,off,count,link,width=section
                struct.pack_into('<IIQQQQIIQQ',h,0x200+64*i,0,kind,0,addr,off,count,link,0,0,width)
            code.write_bytes(h)
            self.assertEqual(module.recomp_abi(code),abi)
        fixture_abi(9)
        (roms/(title+'.3ds')).write_bytes(bytes(512))
        (old/'save.bin').write_text('old save')
        (saves/'save.bin').write_text('new save')
        (config/'settings.toml').write_text('existing settings')
        entry=shelf/'새 게임.sh'
        entry.write_text('#!/bin/bash\ntouch BAD\nexec "$d/engine/run" '+title+'\n')
        env={'BANANA_NATIVE_RUNTIME_070':str(self.runtime),'TEST_RESTART':'1','BANANA_TOP':'DSI-A'}
        r=self.run_launcher(env,path=entry)
        self.assertEqual(r.returncode,0,r.stderr)
        z=json.loads((saves/'test-env.json').read_text())
        self.assertEqual(z['ZAKURO_RECOMPILED'],str(game/'title.so'))
        self.assertEqual(z['ZAKURO_ROOT'],str(shelf))
        self.assertEqual(z['POCKET_NATIVE_CONFIG'],str(config))
        self.assertEqual(z['ZAKURO_KMS_TOP'],'DSI-A')
        self.assertEqual((saves/'test-run-count').read_text(),'2')
        self.assertEqual((old/'save.bin').read_text(),'old save')
        self.assertEqual((saves/'save.bin').read_text(),'new save')
        self.assertEqual((config/'settings.toml').read_text(),'existing settings')
        self.assertEqual(list(old.iterdir()),[old/'save.bin'])
        fixture_abi(77)
        self.assertNotEqual(self.run_launcher(env,path=entry).returncode,0)
        self.assertIn('0.7.0', (self.root/'run/3ds-native.error').read_text())
        self.assertEqual((saves/'test-run-count').read_text(),'2')
        fixture_abi(9)
        entry.write_text('exec "$d/engine/run" '+title+'\n'+'exec "$d/engine/run" '+title+'\n')
        self.assertNotEqual(self.run_launcher(env,path=entry).returncode,0)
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
