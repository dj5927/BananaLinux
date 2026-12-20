#!/usr/bin/env python3
import importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parent.parent/'rootfs/usr/libexec/banana/game-settings-reset.py'
spec=importlib.util.spec_from_file_location('reset_settings',P);M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
class ResetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.data=self.root/'banana';self.data.mkdir()
        self.game=str(self.root/'roms/snes/action/한글 same.sfc');self.key='snes/action/한글 same.sfc'
        self.put('banana/emulator-defaults.conf',b'snes.audio_latency = 32\n')
        self.put('banana/game-titles.tsv',b'keep title\n');self.put('saves/keep.sav',b'keep save')
    def tearDown(self):self.temp.cleanup()
    def put(self,n,data=b'original'):
        p=self.root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p
    def reset(self,system='snes',game=None,key=None):return M.Reset(self.data,system,game or self.game,key or self.key).commit()
    def test_corrupt_profiles_missing_cores_and_other_game_isolation(self):
        ident=M.digest(self.game);others=[]
        for c in ['snes9x','missing-core']:
            self.put('banana/ra-settings/games/snes/'+c+'/'+ident+'.json',b'{broken')
            for n in ['banana/ra-settings/games/gb/'+c+'/'+ident+'.json','banana/ra-settings/defaults/snes/'+c+'.json','banana/ra-settings/games/snes/'+c+'/'+M.digest('/other/same.sfc')+'.json']:others.append(self.put(n))
        native=self.put('retroarch/config/Snes9x/한글 same.opt');default=self.put('retroarch/config/Snes9x/Snes9x.opt')
        r=self.reset();self.assertEqual(r['changed'],3);self.assertFalse(native.exists())
        for p in others+[default]:self.assertEqual(p.read_bytes(),b'original')
        self.assertEqual(len(json.loads((Path(r['backup'])/'manifest.json').read_text())['files']),3)
        self.assertEqual((self.root/'saves/keep.sav').read_bytes(),b'keep save')
        self.assertEqual((self.data/'game-titles.tsv').read_bytes(),b'keep title\n')
    def test_nds_all_engine_overrides_and_dscore_title_ini(self):
        game=self.put('roms/nds/same.nds',b'\0'*12+b'ABCD'+b'\0'*20)
        for suffix in ['','-shader','-3d','-res','-mic','-timing','-cpu']:self.put('banana/nds-per-game'+suffix+'.conf',b'# comment\nsame.nds = bad\nother.nds = keep\n')
        g='banana/emulators/dscore/config/dsperate/'
        for n in ['same.ini','ABCD.ini']:self.put(g+'games/'+n)
        global_ini=self.put(g+'dsperate.ini')
        self.assertEqual(self.reset('nds',str(game),'nds/same.nds')['changed'],9)
        self.assertEqual(global_ini.read_bytes(),b'original')
        self.assertEqual((self.data/'nds-per-game.conf').read_bytes(),b'# comment\nother.nds = keep\n')
    def test_sa_3ds_profile_and_section_keep_nand_and_defaults(self):
        game=str(self.root/'roms/3ds/if.3ds');ident=M.fnv(game);base='saves/3ds/SkullAzaharSA-b2/'
        toggle=self.put(base+'profiles/'+ident+'.list-reuse.conf',b'list_reuse = 0\n')
        own=self.put(base+'profiles/'+ident+'.conf');other=self.put(base+'profiles/other.conf');nand=self.put(base+'Azahar/nand/keep.sav')
        stability=self.put(base+'stability.ini',('[graphics]\nasync_shader_compilation=true\n[rom:'+ident+']\ndisk_shader_cache=false\n[rom:other]\nkeep=true\n').encode())
        self.reset('n3ds',game,'3ds/if.3ds');self.assertFalse(own.exists());self.assertFalse(toggle.exists())
        self.assertEqual(other.read_bytes(),b'original');self.assertEqual(nand.read_bytes(),b'original')
        self.assertEqual(stability.read_text(),'[graphics]\nasync_shader_compilation=true\n[rom:other]\nkeep=true\n')
    def test_split_azahar_reset_leaves_guest_storage_intact(self):
        game = str(self.root/'roms/3ds/split.3ds')
        own = self.put('banana/emulators/azahar/profiles/'+M.fnv(game)+'.conf')
        keep = self.put('saves/3ds/azahar/sdmc/save.dat', b'save')
        installed = self.put('saves/3ds/azahar/nand/dbs/ticket.db/keep.tik', b'ticket')
        self.assertEqual(self.reset('n3ds', game, '3ds/split.3ds')['changed'], 1)
        self.assertFalse(own.exists())
        self.assertEqual(keep.read_bytes(), b'save')
        self.assertEqual(installed.read_bytes(), b'ticket')

    def test_all_platform_x_overrides_keep_global_and_other_games(self):
        for system in ['psp','dreamcast','mkxp','easyrpg','ports','psx','3ds_native','pico-8']:
            key=system+'/same';prefix=key.encode().hex()+'.'
            f=self.put('banana/rpg-per-game.conf',(prefix+'resolution = 9\nother.keep = yes\n').encode())
            self.reset(system,str(self.root/'roms'/system/'same'),key);self.assertEqual(f.read_bytes(),b'other.keep = yes\n')
        self.assertEqual((self.data/'emulator-defaults.conf').read_bytes(),b'snes.audio_latency = 32\n')
    def test_nds_duplicate_basename_leaves_shared_rows_but_resets_exact_profile(self):
        game=self.put('roms/nds/first/same.nds',b'\0'*12+b'ABCD')
        self.put('roms/nds/second/same.nds',b'\0'*12+b'EFGH')
        shared=self.put('banana/nds-per-game.conf',b'same.nds = dscore\n')
        stem_ini=self.put('banana/emulators/dscore/config/dsperate/games/same.ini')
        unique=self.put('banana/emulators/dscore/config/dsperate/games/ABCD.ini')
        exact=self.put('banana/ra-settings/games/nds/missing/'+M.digest(str(game))+'.json',b'{broken')
        result=self.reset('nds',str(game),'nds/first/same.nds')
        self.assertTrue(result['shared']);self.assertEqual(result['changed'],2)
        self.assertTrue(shared.exists());self.assertTrue(stem_ini.exists())
        self.assertFalse(unique.exists());self.assertFalse(exact.exists())
    def test_latest_dscore_reset_leaves_same_title_and_global(self):
        prefix='banana/emulators/dscore-0942/profiles/'
        game=self.put('roms/nds/first/Same.nds',b'\0'*12+b'ABCD')
        other=self.put('roms/nds/second/Same.nds',b'\0'*12+b'EFGH')
        one=self.put(prefix+M.digest(str(game))+'.json',b'{"banana.scale3d":"4"}')
        two=self.put(prefix+M.digest(str(other))+'.json',b'{"banana.scale3d":"2"}')
        common=self.put(prefix+'global.json',b'{"banana.scale3d":"3"}')
        result=self.reset('nds',str(game),'nds/first/Same.nds')
        self.assertEqual(result['changed'],1)
        self.assertFalse(one.exists())
        self.assertEqual(two.read_bytes(),b'{"banana.scale3d":"2"}')
        self.assertEqual(common.read_bytes(),b'{"banana.scale3d":"3"}')
    def test_nds_shared_code_not_removed(self):
        game=self.put('roms/nds/first/left.nds',b'\0'*12+b'ABCD')
        self.put('roms/nds/second/right.nds',b'\0'*12+b'ABCD')
        global_code=self.put('banana/emulators/dscore/config/dsperate/games/ABCD.ini')
        game_ini=self.put('banana/emulators/dscore/config/dsperate/games/left.ini')
        result=self.reset('nds',str(game),'nds/first/left.nds')
        self.assertTrue(result['shared']);self.assertTrue(global_code.exists());self.assertFalse(game_ini.exists())
    def test_retroarch_other_core_and_same_stem_are_preserved(self):
        game=self.put('roms/snes/first/same.sfc')
        other=self.put('retroarch/config/Gambatte/same.opt')
        matching=self.put('retroarch/config/Snes9x/same.opt')
        self.put('roms/snes/second/same.smc')
        result=self.reset('snes',str(game),'snes/first/same.sfc')
        self.assertTrue(result['shared']);self.assertEqual(result['changed'],0)
        self.assertTrue(matching.exists());self.assertTrue(other.exists())
    def test_retroarch_only_matching_core_is_reset(self):
        game=self.put('roms/snes/first/same.sfc')
        other=self.put('retroarch/config/Gambatte/same.opt')
        matching=self.put('retroarch/config/Snes9x/same.opt')
        result=self.reset('snes',str(game),'snes/first/same.sfc')
        self.assertFalse(result['shared']);self.assertEqual(result['changed'],1)
        self.assertFalse(matching.exists());self.assertTrue(other.exists())
    def test_duckstation_profile_reset_is_game_scoped(self):
        game=str(self.root/'roms/psx/Test.cue')
        exact=self.put('banana/duckstation-games/'+M.digest(game)+'.conf', b'panel = off\n')
        other=self.put('banana/duckstation-games/'+M.digest(str(self.root/'roms/psx/_other/Test.cue'))+'.conf')
        settings=self.put('banana/duckstation.conf',b'panel = on\n')
        self.reset('psx',game,'psx/Test.cue')
        self.assertFalse(exact.exists())
        self.assertEqual(other.read_bytes(),b'original')
        self.assertEqual(settings.read_bytes(),b'panel = on\n')
        self.assertEqual((self.root/'saves/keep.sav').read_bytes(),b'keep save')
    def test_settings_directory_alias_is_not_reset(self):
        game=self.put('roms/nds/same.nds',b'\0'*12+b'ABCD')
        target=self.put('saves/user/same.ini',b'keep')
        p=self.data/'emulators/dscore/config/dsperate/games';p.parent.mkdir(parents=True)
        p.symlink_to(target.parent,target_is_directory=True)
        with self.assertRaises(ValueError):self.reset('nds',str(game),'nds/same.nds')
        self.assertEqual(target.read_bytes(),b'keep')
    def test_mid_reset_failure_restores_all_originals(self):
        a=self.put('banana/nds-per-game.conf',b'same.nds = dscore\nother.nds = keep\n');b=self.put('banana/nds-per-game-shader.conf',b'same.nds = lcd\n')
        before={p:p.read_bytes() for p in [a,b]};real=M.Reset.replace;calls=[]
        def fail(p,data,mode):
            calls.append(p)
            if len(calls)==2:raise OSError('simulated write failure')
            return real(p,data,mode)
        with patch.object(M.Reset,'replace',side_effect=fail):
            with self.assertRaises(OSError):self.reset('nds',str(self.root/'roms/nds/same.nds'),'nds/same.nds')
        for p,content in before.items():self.assertEqual(p.read_bytes(),content)
    def test_symlink_target_is_not_reset(self):
        target=self.put('shared.ini',b'keep');p=self.data/'emulators/dscore/config/dsperate/games/same.ini';p.parent.mkdir(parents=True);p.symlink_to(target)
        with self.assertRaises(ValueError):self.reset('nds',str(self.root/'roms/nds/same.nds'),'nds/same.nds')
        self.assertEqual(target.read_bytes(),b'keep')
if __name__=='__main__':unittest.main(verbosity=2)
