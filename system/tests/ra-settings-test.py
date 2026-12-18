#!/usr/bin/env python3
"""Behavioral tests for native libretro settings. No game or RetroArch needed."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import argparse

HERE=Path(__file__).resolve().parent
HELPER=Path(os.environ.get('RA_SETTINGS_HELPER',str(HERE.parent/'rootfs/usr/libexec/banana/ra-settings.py')))
spec=importlib.util.spec_from_file_location('ra_settings',HELPER)
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)
CORE=r'''
#include <stdbool.h>
typedef bool (*env_t)(unsigned,void*);
struct value {const char *value,*label;};
struct option {const char *key,*desc,*desc_cat,*info,*info_cat,*category;struct value values[128];const char *def;};
struct category {const char *key,*desc,*info;};
struct options {struct category *cats;struct option *defs;};
struct sys {const char *name,*version,*exts;bool full,block;};
struct ctrl {const char *desc;unsigned id;};
struct ports {const struct ctrl *types;unsigned count;};
static const struct ctrl types[]={{"Gamepad",1},{"DualShock",261}};
static const struct ports pads[]={{types,2},{0,0}};
static struct category cats[]={{"video","Video",""},{0}};
static struct option defs[]={
 {"test_filter","Filter",0,"Image filter",0,"video",{{"off","Off"},{"on","On"}},"off"},
 {"test_cpu","CPU clock",0,"Emulated clock",0,0,{{"100","100%"},{"200","200%"}},"100"},
 {"swanstation_Controller1_ForceAnalog","Controller 1 Force Analog Mode",0,"Analog",0,0,{{"false","Off"},{"true","On"}},"false"},
 {0}};
void retro_set_environment(env_t cb) { struct options x={cats,defs};unsigned v=0;cb(52,&v);if(v>=2)cb(67,&x);cb(35,(void*)pads);}
void retro_get_system_info(struct sys *s) {*s=(struct sys){"TestCore","1.0","test",false,false};}
void retro_init(void) {}
void retro_deinit(void) {}
'''

class NativeSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.libtmp=tempfile.TemporaryDirectory()
        d=Path(cls.libtmp.name);(d/'core.c').write_text(CORE)
        subprocess.run(['cc','-shared','-fPIC',str(d/'core.c'),'-o',str(d/'test.so')],check=True)
        cls.lib=d/'test.so'

    @classmethod
    def tearDownClass(cls): cls.libtmp.cleanup()

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        M.ROOT=self.root
        self.data=self.root/'data/banana';self.data.mkdir(parents=True)
        self.ra=self.root/'data/retroarch';self.ra.mkdir()
        self.cores=self.root/'usr/lib/libretro';self.cores.mkdir(parents=True)
        for name in ['snes9x','gambatte','mgba','swanstation','mednafen_pce_fast','np2kai']:
            shutil.copyfile(self.lib,self.cores/(name+'_libretro.so'))
        self.env=patch.dict(os.environ,{'BANANA_RA_ROOT':str(self.root),'BANANA_RA_CORE_DIRS':str(self.cores)})
        self.env.start()
        (self.root/'etc/banana').mkdir(parents=True)
        (self.root/'etc/banana/settings.conf').write_text('ra_frontend = retroarch\nra_audio_latency = 64\nra_shader = off\n')
        (self.data/'emulator-defaults.conf').write_text('# preserve this comment\nsnes.ra_audio_latency = 128\nunknown.keep = example\n')
        (self.ra/'retroarch.cfg').write_text('audio_volume = "0"\nvideo_scale_integer = "false"\n')
        self.game='/data/roms/snes/action/same.sfc'

    def tearDown(self): self.env.stop();self.tmp.cleanup()

    def settings(self,game='',system='snes',core=''):
        return M.Settings(argparse.Namespace(data=str(self.data),system=system,core=core,game=game,
            systems=str(self.root/'run/banana/systems.conf'),language='ko'))

    @staticmethod
    def option(view,key):return next(x for x in view['options'] if x['key']==key)

    def test_swan_launch_uses_one_menu_without_overwriting_old_overrides(self):
        rom='/data/roms/psx/Old game.cue'
        for kind in ('TestCore','psx','Old game'):
            dest=self.ra/'config/TestCore'/f'{kind}.cfg'
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text('menu_driver = "ozone"\ninput_menu_toggle_btn = "2"\n')
        originals={p:p.read_bytes() for p in (self.ra/'config/TestCore').iterdir()}
        for native in (True,False):
            with patch.dict(os.environ, {'BANANA_SWAN_MENU':'1' if native else '',
                                         'BANANA_DRM_LEASE_FD':'9' if native else ''}):
                env=subprocess.check_output([
                    os.sys.executable,str(HELPER),'prepare','--shell','--data',str(self.data),
                    '--system','psx','--core','swanstation','--game',rom,'--frontend','retroarch',
                    '--run',str(self.root/'launch')],text=True).strip()
            self.assertTrue(env)
            stage=Path(env).parent
            append=M.read_cfg(stage/'frontend.cfg')
            final=M.read_cfg(stage/'config/TestCore/Old game.cfg')
            self.assertEqual(append['menu_driver'],'rgui')
            self.assertEqual(final['menu_driver'],'rgui')
            self.assertEqual(final['input_menu_toggle_btn'],'31' if native else '2')
            if native:
                self.assertEqual(final['input_menu_toggle_gamepad_combo'],'0')
                self.assertEqual(final['input_desktop_menu_toggle'],'nul')
                self.assertEqual(final['stdin_cmd_enable'],'true')
        self.assertEqual({p:p.read_bytes() for p in originals},originals)
        self.assertFalse((self.data/'ra-settings').exists())

    def test_pc98_font_profiles(self):
        system='pc98'
        game='/data/roms/pc98/shared.hdi'
        s=self.settings(game,system)
        stock=self.data.parent/'bios/np2kai'
        profile=stock/'한글 폰트'
        profile.mkdir(parents=True)
        (stock/'font.bmp').write_bytes(b'stock bitmap')
        (stock/'bios.rom').write_bytes(b'stock bios')
        (stock/'font.tmp').write_bytes(b'generated')
        (profile/'FONT.ROM').write_bytes(b'korean rom')
        (profile/'np2kai.cfg').write_text('should not be used')
        (stock/'link').symlink_to(profile,target_is_directory=True)
        choices=self.option(s.view(),M.PC98_BIOS)['values']
        self.assertEqual(len(choices),3)
        s.edit(changes={M.PC98_BIOS:choices[2][0]})
        for backend in ('bananafront','retroarch'):
            result=s.prepare(self.root/'launch',backend)
            stage=Path(result['stage'])
            bios=Path(M.read_cfg(stage/'frontend.cfg')['system_directory'])/'np2kai'
            self.assertEqual({p.name:p.read_bytes() for p in bios.iterdir()},
                             {'font.rom':b'korean rom','bios.rom':b'stock bios'})
            if backend=='bananafront':
                self.assertIn('BANANA_RA_PROFILE_BIOS=',(stage/'env').read_text())
        self.assertEqual((stock/'font.bmp').read_bytes(),b'stock bitmap')
        self.assertEqual(self.option(self.settings('/run/sd2/roms/pc98/shared.hdi',system).view(),
                                     M.PC98_BIOS)['current'],'auto')
        (profile/'FONT.ROM').unlink()
        self.assertEqual(self.option(s.view(),M.PC98_BIOS)['current'],'auto')
        s.edit(changes={M.PC98_BIOS:'auto'})
        self.assertNotIn(M.PC98_BIOS,M.load_json(s.scope)['values'])

    def test_launch_cli_applies_pc98_auto_without_saved_settings(self):
        import wave
        game='/data/roms/pc98/한글 게임.hdi'
        stock=self.data.parent/'bios/np2kai'
        internal=stock/'한글 게임'
        removable=self.root/'run/sd2/bios/np2kai/한글 게임'
        samples=('bd','sd','top','hh','tom','rim')
        for label,folder in enumerate((internal,removable,stock),1):
            folder.mkdir(parents=True,exist_ok=True)
            (folder/'font.bmp').write_bytes((b'internal',b'removable',b'shared')[label-1])
            for instrument in samples:
                # Linux is case sensitive; the launch copy must use the core's lowercase names.
                with wave.open(str(folder/f'2608_{instrument.upper()}.WAV'),'wb') as sample:
                    sample.setparams((1,2,44100,0,'NONE','not compressed'))
                    sample.writeframes(bytes((label,0))*8)

        def prepare(system,core,rom,backend):
            return subprocess.check_output([
                os.sys.executable,str(HELPER),'prepare','--shell','--data',str(self.data),
                '--system',system,'--core',core,'--game',rom,'--frontend',backend,
                '--run',str(self.root/'launch')],text=True).strip()

        for backend in ('bananafront','retroarch'):
            for rom,expected in ((game,b'internal'),(game.replace('/data','/run/sd2'),b'removable'),
                                 ('/data/roms/pc98/no match.hdi',b'shared')):
                with self.subTest(backend=backend,rom=rom):
                    env_file=prepare('pc98','np2kai',rom,backend)
                    self.assertTrue(env_file,'PC-98 launcher did not stage its BIOS')
                    stage=Path(env_file).parent
                    bios=Path(M.read_cfg(stage/'frontend.cfg')['system_directory'])
                    self.assertEqual((bios/'np2kai/font.bmp').read_bytes(),expected)
                    source,sample_id={b'internal':(internal,1),b'removable':(removable,2),b'shared':(stock,3)}[expected]
                    for instrument in samples:
                        name=f'2608_{instrument}.wav'
                        staged=bios/'np2kai'/name
                        self.assertEqual(staged.read_bytes(),(source/f'2608_{instrument.upper()}.WAV').read_bytes())
                        with wave.open(str(staged),'rb') as sample:
                            self.assertEqual(sample.readframes(8),bytes((sample_id,0))*8)
                    if backend=='bananafront':
                        env=Path(env_file).read_text()
                        self.assertIn('BANANA_RA_PROFILE_BIOS='+str(bios),env)
        self.assertFalse((self.data/'ra-settings').exists())
        self.assertEqual(prepare('snes','snes9x',self.game,'bananafront'),'')

    def test_pc98_automatic_font_folder_priority(self):
        import unicodedata
        system='pc98'
        game='/data/roms/pc98/한글 게임.v2.HDI'
        s=self.settings(game,system)
        stock=self.data.parent/'bios/np2kai'
        stock.mkdir(parents=True)
        (stock/'font.bmp').write_bytes(b'shared')
        (stock/'bios.rom').write_bytes(b'common')
        auto=stock/unicodedata.normalize('NFD','한글 게임.V2')
        auto.mkdir()
        (auto/'FONT.ROM').write_bytes(b'automatic')
        manual=stock/'Manual'
        manual.mkdir()
        (manual/'font.bmp').write_bytes(b'manual')
        sd=self.root/'run/sd2/bios/np2kai/한글 게임.v2'
        sd.mkdir(parents=True)
        (sd/'font.rom').write_bytes(b'sd')

        def staged(setting,backend):
            result=setting.prepare(self.root/'launch',backend)
            folder=Path(result['stage'])/'pc98-bios/np2kai'
            return {p.name:p.read_bytes() for p in folder.iterdir()}

        choices=self.option(s.view(),M.PC98_BIOS)['values']
        self.assertIn(auto.name,choices[0][1])
        for backend in ('bananafront','retroarch'):
            self.assertEqual(staged(s,backend),{'font.rom':b'automatic','bios.rom':b'common'})
        self.assertFalse(s.scope.exists())
        s.edit(M.PC98_BIOS,next(key for key,label in choices if label=='Manual'))
        self.assertEqual(staged(s,'bananafront'),{'font.bmp':b'manual','bios.rom':b'common'})
        (manual/'font.bmp').unlink()
        self.assertEqual(staged(s,'bananafront'),{'font.rom':b'automatic','bios.rom':b'common'})
        s.edit(M.PC98_BIOS,M.PC98_SHARED)
        self.assertEqual(staged(s,'retroarch'),{'font.bmp':b'shared','bios.rom':b'common'})
        s.edit(M.PC98_BIOS,'auto')
        self.assertEqual(staged(s,'retroarch'),{'font.rom':b'automatic','bios.rom':b'common'})
        sd_game=self.settings(game.replace('/data','/run/sd2'),system)
        self.assertEqual(staged(sd_game,'bananafront'),{'font.rom':b'sd','bios.rom':b'common'})
        other=self.settings('/data/roms/pc98/다른 게임.hdi',system)
        self.assertEqual(staged(other,'bananafront'),{'font.bmp':b'shared','bios.rom':b'common'})

    def test_pc98_duplicate_bios_prefers_folder_with_font(self):
        game='/data/roms/pc98/EVE BURST ERROR.HDI'
        setting=self.settings(game,'pc98')
        primary=self.data.parent/'bios/np2kai'
        sdroot=self.root/'run/sd2/bios/np2kai'
        internal=primary/'EVE BURST ERROR'
        sd=sdroot/'EVE BURST ERROR'
        internal.mkdir(parents=True)
        (primary/'font.rom').write_bytes(b'shared stock font')
        (internal/'bios.rom').write_bytes(b'no custom font')
        old=self.option(setting.view(),M.PC98_BIOS)['values'][2][0]
        setting.edit(M.PC98_BIOS,old)
        sd.mkdir(parents=True)
        (sd/'FoNt.BmP').write_bytes(b'working patched-game font')
        (sd/'bios.rom').write_bytes(b'sd bios')

        def assert_staged(setting,backend,font,data):
            prepared=setting.prepare(self.root/'launch',backend)
            path=Path(prepared['stage'])/'pc98-bios/np2kai'
            self.assertEqual((path/font).read_bytes(),data)
            self.assertFalse((path/('font.rom' if font=='font.bmp' else 'font.bmp')).exists())
        option=self.option(setting.view(),M.PC98_BIOS)
        self.assertEqual([label for _,label in option['values'][2:]],['EVE BURST ERROR'])
        self.assertIn('EVE BURST ERROR',option['values'][0][1])
        self.assertNotEqual(option['current'],old)
        self.assertEqual(option['current'],option['values'][2][0])
        self.assertEqual(M.load_json(setting.scope)['values'][M.PC98_BIOS],old)
        for backend in ('bananafront','retroarch'):
            assert_staged(setting,backend,'font.bmp',b'working patched-game font')
        setting.edit(M.PC98_BIOS,'auto')
        for backend in ('bananafront','retroarch'):
            assert_staged(setting,backend,'font.bmp',b'working patched-game font')
        (internal/'FONT.ROM').write_bytes(b'fixed internal font')
        assert_staged(setting,'bananafront','font.rom',b'fixed internal font')
        sd_game=self.settings(game.replace('/data','/run/sd2',1),'pc98')
        assert_staged(sd_game,'retroarch','font.bmp',b'working patched-game font')
        (internal/'FONT.ROM').unlink()
        (sd/'FoNt.BmP').unlink()
        assert_staged(setting,'bananafront','font.rom',b'shared stock font')

    def test_installed_core_metadata_and_categories(self):
        s=self.settings();v=s.view()
        self.assertEqual(v['name'],'TestCore')
        self.assertEqual(self.option(v,'core.test_filter')['values'],[['off','Off'],['on','On']])
        self.assertEqual(self.option(v,'core.test_filter')['category'],'core/video')
        self.assertEqual(self.option(v,'core.test_cpu')['category'],'core/performance')

    def test_batch_validates_every_value_before_writing(self):
        s=self.settings(self.game)
        with self.assertRaises(ValueError):s.edit(changes={'core.test_filter':'on','core.test_cpu':'wrong'})
        self.assertFalse(s.scope.exists())
        s.edit(changes={'core.test_filter':'on','core.test_cpu':'200','ra.audio_latency':'32'})
        self.assertEqual(M.load_json(s.scope)['values'],{'core.test_filter':'on','core.test_cpu':'200','ra.audio_latency':'32'})
        s.edit(reset=True,changes={'core.test_cpu':'100'})
        self.assertEqual(M.load_json(s.scope)['values'],{'core.test_cpu':'100'})

    def test_batch_defaults_updates_legacy_and_preserves_other_platform(self):
        s=self.settings()
        s.edit(changes={'ra.audio_latency':'32','job.ra_btn_l2':'save','core.test_filter':'on'})
        self.assertEqual(M.read_cfg(self.data/'emulator-defaults.conf')['snes.ra_audio_latency'],'32')
        self.assertNotIn('ra_btn_l2.snes',M.read_cfg(self.data/'settings.conf'))
        self.assertEqual(self.option(self.settings(self.game).view(),'job.ra_btn_l2')['current'],'save')
        self.assertEqual(self.option(self.settings(self.game,core='mgba').view(),'job.ra_btn_l2')['current'],'game')
        self.assertEqual(self.option(self.settings(self.game).view(),'core.test_filter')['current'],'on')
        self.assertEqual(self.option(self.settings(self.game,system='gb').view(),'core.test_filter')['current'],'off')

    def pce_bios(self):
        bios=self.root/'data/bios'
        cards=bios/'pcenginecd';cards.mkdir(parents=True)
        name="악마성 패치 v3 - user's card"
        (cards/name).write_bytes(b'custom raw system card')
        (bios/'syscard3.pce').write_bytes(b'untouched shared BIOS')
        (bios/'another-bios.pce').write_bytes(b'other shared BIOS')
        return bios,cards,name

    def test_pce_card_lists_arbitrary_names_and_second_sd_without_links(self):
        bios,cards,name=self.pce_bios()
        other=self.root/'run/sd2/bios/pcenginecd';other.mkdir(parents=True)
        (other/name).write_bytes(b'distinct card on SD')
        (cards/'Bad link.pce').symlink_to(bios/'syscard3.pce')
        (cards/'subdirectory').mkdir()
        (cards/'archive.zip').write_bytes(b'not raw')
        (cards/'Empty.rom').touch()
        (cards/'oversized').write_bytes(b'X'*(M.PCE_CARD_LIMIT+1))
        s=self.settings('/data/roms/pcenginecd/game.cue',system='pcenginecd')
        opt=self.option(s.view(),M.PCE_CARD)
        self.assertEqual(opt['label'],'시스템카드')
        self.assertEqual(opt['category'],'run')
        self.assertEqual(opt['default'],M.PCE_CARD_AUTO)
        self.assertEqual([label for _,label in opt['values']],
                         ['자동','공용 BIOS만',name,name+' (SD / pcenginecd)'])
        self.assertNotEqual(opt['values'][2][0],opt['values'][3][0])
        for disabled in (
            self.settings(system='pcenginecd'),
            self.settings(self.game,system='pcengine'),
            self.settings(self.game,system='pcenginecd',core='gambatte'),
        ):
            self.assertFalse(any(o['key']==M.PCE_CARD for o in disabled.view()['options']))
        with self.assertRaisesRegex(ValueError,'Invalid option value'):
            s.edit(M.PCE_CARD,'../../another-bios.pce')

    def test_pce_card_uses_launch_local_alias_and_preserves_other_overrides(self):
        bios,cards,name=self.pce_bios()
        cfg=self.ra/'config/TestCore';cfg.mkdir(parents=True)
        prior=cfg/'TestCore.opt'
        prior.write_text('pce_fast_cdbios = "Games Express"\nother_option = "leave me"\n')
        s=self.settings('/data/roms/pcenginecd/game.cue',system='pcenginecd')
        token=self.option(s.view(),M.PCE_CARD)['values'][2][0]
        s.edit(changes={M.PCE_CARD:token,'core.test_filter':'on'})
        for backend in ('retroarch','bananafront'):
            result=s.prepare(self.root/'run/banana',backend)
            stage=Path(result['stage'])
            launch_bios=stage/'pce-cd-bios'
            self.assertEqual((launch_bios/'syscard3.pce').read_bytes(),(cards/name).read_bytes())
            self.assertFalse((launch_bios/'syscard3.pce').is_symlink())
            self.assertEqual((launch_bios/'another-bios.pce').read_bytes(),b'other shared BIOS')
            self.assertEqual(M.read_cfg(stage/'frontend.cfg')['system_directory'],str(launch_bios))
            options=M.read_cfg(stage/'config/TestCore/game.opt')
            self.assertEqual(options,{'pce_fast_cdbios':'System Card 3',
                                      'other_option':'leave me','test_filter':'on'})
            self.assertEqual('BANANA_RA_PROFILE_BIOS=' in (stage/'env').read_text(),backend=='bananafront')
            self.assertNotIn(M.PCE_CARD,(stage/'frontend.cfg').read_text())
        self.assertEqual((bios/'syscard3.pce').read_bytes(),b'untouched shared BIOS')
        self.assertEqual(M.read_cfg(prior)['pce_fast_cdbios'],'Games Express')

    def test_pce_card_default_missing_and_reset_do_not_affect_another_rom(self):
        _,cards,name=self.pce_bios()
        a=self.settings('/data/roms/pcenginecd/groupA/game.cue',system='pcenginecd')
        b=self.settings('/data/roms/pcenginecd/groupB/game.cue',system='pcenginecd')
        token=self.option(a.view(),M.PCE_CARD)['values'][2][0]
        a.edit(M.PCE_CARD,token)
        run=self.root/'run/banana'
        self.assertFalse(b.prepare(run,'bananafront')['active'])
        self.assertTrue(a.prepare(run,'retroarch')['active'])
        (cards/name).unlink()
        current=self.option(a.view(),M.PCE_CARD)
        self.assertEqual(current['current'],M.PCE_CARD_AUTO)
        self.assertFalse(a.prepare(run,'retroarch')['active'])
        a.edit(M.PCE_CARD,M.PCE_CARD_AUTO)
        self.assertNotIn(M.PCE_CARD,M.load_json(a.scope)['values'])
        (cards/name).write_bytes(b'restored')
        a.edit(M.PCE_CARD,token)
        b.edit(M.PCE_CARD,token)
        a.edit(reset=True)
        self.assertNotIn(M.PCE_CARD,M.load_json(a.scope)['values'])
        self.assertEqual(M.load_json(b.scope)['values'][M.PCE_CARD],token)

    def test_pce_card_automatic_matches_korean_stem_and_respects_overrides(self):
        import unicodedata
        bios,cards,manual=self.pce_bios()
        name='한글 게임.v2'
        filename=unicodedata.normalize('NFD','한글 게임.V2')+'.PCE'
        (cards/filename).write_bytes(b'automatic')
        sd=self.root/'run/sd2/bios/pcenginecd'
        sd.mkdir(parents=True)
        (sd/(name+'.bin')).write_bytes(b'sd')
        game='/data/roms/pcenginecd/'+name+'.chd'
        s=self.settings(game,system='pcenginecd')

        def staged(settings,backend):
            result=settings.prepare(self.root/'launch',backend)
            if result['active']:
                return (Path(result['stage'])/'pce-cd-bios/syscard3.pce').read_bytes()

        choices=self.option(s.view(),M.PCE_CARD)['values']
        self.assertEqual(choices[0],['auto','자동 · '+filename])
        for backend in ('bananafront','retroarch'):
            self.assertEqual(staged(s,backend),b'automatic')
        self.assertFalse(s.scope.exists())
        token=next(k for k,label in choices if label==manual)
        s.edit(M.PCE_CARD,token)
        self.assertEqual(staged(s,'bananafront'),b'custom raw system card')
        (cards/manual).unlink()
        self.assertEqual(staged(s,'bananafront'),b'automatic')
        s.edit(M.PCE_CARD,M.PCE_CARD_SHARED)
        self.assertIsNone(staged(s,'retroarch'))
        s.edit(M.PCE_CARD,'auto')
        self.assertEqual(staged(s,'retroarch'),b'automatic')
        other=self.settings(game.replace('/data/','/run/sd2/'),system='pcenginecd')
        self.assertEqual(staged(other,'bananafront'),b'sd')
        self.assertEqual((bios/'syscard3.pce').read_bytes(),b'untouched shared BIOS')

    def test_pce_launch_cli_applies_auto_without_saved_profile(self):
        bios=self.data.parent/'bios'
        cards=bios/'pcenginecd';cards.mkdir(parents=True)
        sd=self.root/'run/sd2/bios/pcecd';sd.mkdir(parents=True)
        stock=bios/'syscard3.pce'
        (cards/'seiya_kor.PCE').write_bytes(b'game card')
        (cards/'SysCard3.PCE').write_bytes(b'data folder system card')
        (sd/'syscard3.pce').write_bytes(b'SD folder system card')
        store=self.data/'ra-settings'

        def boot(game,frontend='bananafront'):
            env=subprocess.check_output([os.sys.executable,str(HELPER),'prepare','--shell',
                '--data',str(self.data),'--system','pcenginecd','--core','mednafen_pce_fast',
                '--game',game,'--frontend',frontend,'--run',str(self.root/'launch')],text=True).strip()
            if not env: return None
            stage=Path(env).parent
            path=stage/'pce-cd-bios/syscard3.pce'
            if frontend=='bananafront' and path.is_file():
                self.assertIn('BANANA_RA_PROFILE_BIOS=',Path(env).read_text())
            return path.read_bytes() if path.is_file() else None

        for frontend in ('bananafront','retroarch'):
            for ext in ('cue','chd'):
                self.assertEqual(boot('/data/roms/pcenginecd/seiya_kor.'+ext,frontend),b'game card')
            self.assertEqual(boot('/data/roms/pcenginecd/unmatched.cue',frontend),b'data folder system card')
            self.assertEqual(boot('/run/sd2/roms/pcenginecd/unmatched.chd',frontend),b'SD folder system card')
        self.assertFalse(store.exists())

        stock.write_bytes(b'keep existing shared card')
        game='/data/roms/pcenginecd/unmatched.cue'
        self.assertIsNone(boot(game))
        self.assertEqual(stock.read_bytes(),b'keep existing shared card')
        stock.unlink()

        rules=self.ra/'config/TestCore';rules.mkdir(parents=True)
        opts=rules/'unmatched.opt'
        opts.write_text('pce_fast_cdbios = "Games Express"\n')
        self.assertIsNone(boot(game))
        opts.unlink()

        s=self.settings(game,system='pcenginecd')
        s.edit(M.PCE_CARD,M.PCE_CARD_SHARED)
        self.assertIsNone(boot(game))
        token=next(k for k,label in self.option(s.view(),M.PCE_CARD)['values'] if label=='seiya_kor.PCE')
        s.edit(M.PCE_CARD,token)
        self.assertEqual(boot(game),b'game card')
        s.edit(M.PCE_CARD,M.PCE_CARD_AUTO)
        self.assertEqual(boot(game),b'data folder system card')

    def test_pce_card_automatic_does_not_guess_between_equal_filenames(self):
        _,cards,_=self.pce_bios()
        s=self.settings('/data/roms/pcenginecd/game.v2.cue',system='pcenginecd')
        for filename in ('game.v2.pce','game.v2.rom'):
            (cards/filename).write_bytes(filename.encode())
        self.assertFalse(s.prepare(self.root/'launch','bananafront')['active'])
        (cards/'game.v2').write_bytes(b'exact full filename')
        result=s.prepare(self.root/'launch','bananafront')
        self.assertEqual((Path(result['stage'])/'pce-cd-bios/syscard3.pce').read_bytes(),
                         b'exact full filename')

    def test_vulkan_core_does_not_offer_glsl_presets(self):
        s=self.settings(system='psx',core='swanstation')
        self.assertEqual(self.option(s.view(),'ra.ra_shader')['values'],[['off','Off']])
        with self.assertRaises(ValueError):s.edit('ra.ra_shader','lcd')

    def test_game_inherits_defaults_and_isolation(self):
        self.settings().edit('core.test_filter','on')
        a=self.settings(self.game);self.assertEqual(self.option(a.view(),'core.test_filter')['current'],'on')
        a.edit('core.test_filter','off')
        self.assertEqual(self.option(a.view(),'core.test_filter')['current'],'off')
        b=self.settings('/data/roms/snes/other/same.sfc')
        self.assertEqual(self.option(b.view(),'core.test_filter')['current'],'on')
        self.assertNotEqual(a.scope,b.scope)
        self.assertEqual(self.option(self.settings(self.game,core='mgba').view(),'core.test_filter')['current'],'off')
        self.assertEqual(self.option(self.settings(self.game,system='gb').view(),'core.test_filter')['current'],'off')

    def test_n64_core_global_settings_are_independent(self):
        for name in ('mupen64plus_next','parallel_n64'):
            shutil.copyfile(self.lib,self.cores/(name+'_libretro.so'))
        config=self.data/'settings.conf'
        config.write_text('core.n64 = mupen64plus_next\n')
        mupen=self.settings(system='n64',core='mupen64plus_next')
        parallel=self.settings(system='n64',core='parallel_n64')
        self.assertNotEqual(mupen.scope,parallel.scope)
        mupen.edit('core.test_filter','off')
        parallel.edit('core.test_filter','on')
        self.assertEqual(config.read_text(),'core.n64 = mupen64plus_next\n')
        game='/data/roms/n64/Fixture A.z64'
        other='/data/roms/n64/Fixture B.z64'
        p=self.settings(game,system='n64',core='parallel_n64')
        self.assertEqual(self.option(p.view(),'core.test_filter')['current'],'on')
        p.edit('core.test_filter','off')
        self.assertEqual(self.option(p.view(),'core.test_filter')['current'],'off')
        self.assertEqual(self.option(self.settings(game,system='n64',core='mupen64plus_next').view(),'core.test_filter')['current'],'off')
        self.assertEqual(self.option(self.settings(other,system='n64',core='parallel_n64').view(),'core.test_filter')['current'],'on')
        self.assertEqual(self.option(parallel.view(),'core.test_filter')['current'],'on')

    def test_frontend_defaults_share_legacy_controls(self):
        s=self.settings();v=s.view()
        self.assertTrue(self.option(v,'ra.audio_latency')['own'])
        s.edit('ra.audio_latency','32')
        self.assertEqual(M.read_cfg(self.data/'emulator-defaults.conf')['snes.ra_audio_latency'],'32')
        content=(self.data/'emulator-defaults.conf').read_text()
        self.assertIn('# preserve this comment\n',content);self.assertIn('unknown.keep = example\n',content)
        g=self.settings(self.game)
        self.assertEqual(self.option(g.view(),'ra.audio_latency')['current'],'32')
        g.edit('ra.audio_latency','128')
        self.assertEqual(M.read_cfg(self.data/'emulator-defaults.conf')['snes.ra_audio_latency'],'32')
        g.edit('ra.audio_latency',None)
        self.assertEqual(self.option(g.view(),'ra.audio_latency')['current'],'32')

    def test_validation_and_unknown_values_preserved(self):
        s=self.settings(self.game)
        with self.assertRaises(ValueError):s.edit('core.test_filter','shell;bad')
        with self.assertRaises(ValueError):s.edit('missing.option','on')
        s.edit('core.test_filter','on')
        d=M.load_json(s.scope);d['future_meta']={'keep':True};d['values']['future.setting']='unknown';M.atomic_json(s.scope,d)
        s.edit('core.test_cpu','200')
        d=M.load_json(s.scope);self.assertTrue(d['future_meta']['keep']);self.assertEqual(d['values']['future.setting'],'unknown')

    def test_reset_game_only_keeps_other_files(self):
        self.settings().edit('core.test_filter','on')
        a=self.settings(self.game);a.edit('core.test_filter','off')
        b=self.settings('/data/roms/snes/other.sfc');b.edit('core.test_cpu','200')
        before=b.scope.read_bytes();cfg=(self.data/'emulator-defaults.conf').read_bytes()
        a.edit(reset=True)
        self.assertEqual(self.option(a.view(),'core.test_filter')['current'],'on')
        self.assertEqual(b.scope.read_bytes(),before);self.assertEqual((self.data/'emulator-defaults.conf').read_bytes(),cfg)

    def test_launch_overlay_preserves_native_cfg_opt_rmp(self):
        c=self.ra/'config/TestCore';c.mkdir(parents=True)
        (c/'TestCore.opt').write_text('test_filter = "off"\nunknown = "keep"\n')
        (c/'same.opt').write_text('test_cpu = "200"\n')
        (c/'same.cfg').write_text('unknown_ui = "keep"\n')
        r=self.ra/'config/remaps/TestCore';r.mkdir(parents=True)
        (r/'TestCore.rmp').write_text('input_player1_btn_b = "0"\nunknown_map = "keep"\n')
        originals={str(p):p.read_bytes() for p in self.ra.rglob('*') if p.is_file()}
        s=self.settings(self.game);s.edit('core.test_filter','on');s.edit('map.input_player1_btn_b','8')
        prepared=s.prepare(self.root/'run/banana','retroarch')
        stage=Path(prepared['stage'])
        self.assertEqual(M.read_cfg(stage/'config/TestCore/same.opt'),{'test_filter':'on','test_cpu':'200','unknown':'keep'})
        self.assertEqual(M.read_cfg(stage/'config/remaps/TestCore/same.rmp')['unknown_map'],'keep')
        self.assertEqual(M.read_cfg(stage/'config/remaps/TestCore/same.rmp')['input_player1_btn_b'],'8')
        self.assertEqual(M.read_cfg(stage/'config/TestCore/same.cfg')['unknown_ui'],'keep')
        for p,before in originals.items(): self.assertEqual(Path(p).read_bytes(),before)

    def test_bananafront_supported_options_and_scale(self):
        (self.data/'settings.conf').write_text('ra_frontend = bananafront\n')
        s=self.settings(self.game)
        keys={o['key'] for o in s.view()['options']}
        self.assertNotIn('ra.video_vsync',keys)
        self.assertIn('map.input_player1_btn_b',keys)
        s.edit('ra.video_scale_integer','true')
        bf=self.root/'data/bananafront';bf.mkdir();(bf/'picture.conf').write_text('scale.snes = "stretch"\nscale.gb = "fit"\n')
        original=(bf/'picture.conf').read_bytes()
        stage=Path(s.prepare(self.root/'run/banana','bananafront')['stage'])
        self.assertEqual(M.read_cfg(stage/'bananafront/picture.conf')['scale.snes'],'integer')
        self.assertEqual(M.read_cfg(stage/'bananafront/picture.conf')['scale.gb'],'fit')
        self.assertEqual((bf/'picture.conf').read_bytes(),original)

    def test_bananafront_gamepad_profile_and_fallback(self):
        (self.data/'settings.conf').write_text('ra_frontend = bananafront\nra_btn_l2.snes = screenshot\n')
        game=self.settings(self.game)
        self.assertEqual(self.option(game.view(),'map.input_libretro_device_p1')['values'],[('1','Gamepad'),('261','DualShock')])
        self.assertEqual(self.option(game.view(),'core.swanstation_Controller1_ForceAnalog')['category'],'input')
        self.assertEqual(self.option(game.view(),'job.ra_btn_l2')['current'],'screenshot')
        default=self.settings()
        default.edit(changes={'map.input_player1_btn_b':'8','map.input_player1_btn_up':'7','map.input_libretro_device_p1':'261',
                              'job.ra_btn_l2':'save','map.input_player1_analog_dpad_mode':'3'})
        game.edit(changes={'map.input_player1_btn_a':'0','map.input_player1_btn_l3':'-1'})
        stage=Path(game.prepare(self.root/'run/banana','bananafront')['stage'])
        env=M.read_cfg(stage/'env')
        pairs=list(map(int,env['BANANA_RA_GAMEPAD_MAP'].split(',')))
        self.assertEqual((pairs[0],pairs[4],pairs[8],pairs[14]),(8,7,0,-1))
        self.assertEqual(env['BANANA_RA_GAMEPAD_TYPE'],'261')
        self.assertEqual(env['BANANA_RA_GAMEPAD_ANALOG'],'left_forced')
        self.assertEqual(env['BANANA_RA_RA_BTN_L2'],'save')
        ra=Path(game.prepare(self.root/'run/banana','retroarch')['stage'])
        remap=M.read_cfg(ra/'config/remaps/TestCore/same.rmp')
        self.assertEqual(remap['input_libretro_device_p1'],'261')
        self.assertEqual(remap['input_player1_analog_dpad_mode'],'3')
        self.assertEqual(remap['input_player1_btn_b'],'8')
        on_other=self.settings(self.game,core='mgba')
        self.assertEqual(self.option(on_other.view(),'map.input_player1_btn_b')['current'],'0')
        self.assertEqual(self.option(on_other.view(),'job.ra_btn_l2')['current'],'screenshot')
        for k in ['ra.input_enable_hotkey_btn','ra.input_menu_toggle_btn','map.input_player1_btn_f']:
            with self.assertRaises(ValueError): game.edit(k,'1')
        with self.assertRaises(ValueError): game.edit('map.input_libretro_device_p1','265')
        game.edit(reset=True)
        self.assertEqual(self.option(game.view(),'map.input_player1_btn_a')['current'],'8')
        self.assertEqual(self.option(game.view(),'map.input_player1_btn_b')['current'],'8')

    def test_failed_replace_does_not_truncate_profile(self):
        s=self.settings(self.game);s.edit('core.test_filter','on');before=s.scope.read_bytes()
        with patch.object(M.os,'replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):s.edit('core.test_filter','off')
        self.assertEqual(s.scope.read_bytes(),before)

    def test_failed_defaults_commit_rolls_back_legacy_file(self):
        s=self.settings()
        before=(self.data/'emulator-defaults.conf').read_bytes()
        replace=M.os.replace
        def fail_profile(src,dst):
            if Path(dst)==s.scope:raise OSError('profile commit failed')
            return replace(src,dst)
        with patch.object(M.os,'replace',side_effect=fail_profile):
            with self.assertRaises(OSError):s.edit('ra.audio_latency','32')
        self.assertEqual((self.data/'emulator-defaults.conf').read_bytes(),before)

    def test_unedited_other_platform_launch_does_not_probe(self):
        self.settings(self.game).edit('core.test_filter','on')
        env={**os.environ,'BANANA_RA_ROOT':str(self.root),'BANANA_RA_CORE_DIRS':'/nonexistent'}
        p=subprocess.run(['python3',str(HELPER),'prepare','--system','gba','--core','gpsp','--game','/data/roms/gba/untouched.gba','--data',str(self.data)],env=env,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertFalse(json.loads(p.stdout)['active'])

    def test_corrupt_profile_is_reported_without_rewriting(self):
        s=self.settings(self.game);s.scope.parent.mkdir(parents=True);s.scope.write_text('{broken')
        with self.assertRaises(ValueError):s.view()
        self.assertEqual(s.scope.read_text(),'{broken')

if __name__=='__main__':unittest.main(verbosity=2)
