#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
import configparser
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
USR = ROOT/'rootfs/usr'
HELPER = USR/'libexec/banana/sa-settings-3ds.py'
LAUNCHER = USR/'lib/banana/nintendo-3ds/run-panvk.py'
AZ = runpy.run_path(str(HELPER))
LAUNCH = runpy.run_path(str(LAUNCHER))
FE = 0x0004000000188E00
FATES = 0x0004000000179800
OTHER = 0x0004000000127900


def rom(path, ident, ncsd=False):
    p = bytearray(0x400 if ncsd else 0x200)
    at = 0x200 if ncsd else 0
    p[at+0x100:at+0x104] = b'NCCH'
    p[at+0x118:at+0x120] = ident.to_bytes(8, 'little')
    if ncsd:
        p[0x100:0x104] = b'NCSD'
        p[0x108:0x110] = FATES.to_bytes(8, 'little')  # NCSD media ID is NOT the title ID.
        p[0x120:0x128] = bytes((1, 0, 0, 0, 1, 0, 0, 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(p)
    return str(path)


class TestSettings(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/'banana'
        self.data.mkdir()
        self.p = self.root/AZ['PROFILE']/'profiles'
        self.p.mkdir(parents=True)
        self.global_file = self.data/'emulator-defaults.conf'
        self.game = rom(self.root/'roms/_a/게임.3ds', OTHER, True)
        self.same_basename = rom(self.root/'roms/_b/게임.3ds', OTHER)
        self.fe = rom(self.root/'roms/unrelated filename.3ds', FE, True)
        self.profile = self.p/(AZ['rom_profile'](self.game)+'.conf')
        self.legacy = self.p/(AZ['rom_profile'](self.game)+'.list-reuse.conf')

    def call(self, game='', **edits):
        a = argparse.Namespace(system='n3ds', data=str(self.data), game=game,
                               command='batch' if edits else 'view', edits=json.dumps(edits))
        view = AZ['settings'](a)
        self.assertTrue(view['ok'])
        self.assertEqual(view['frontend'], 'standalone')
        self.assertEqual(len(view['options']), 43)
        return {row['key']:row for row in view['options']}

    def launch_env(self, game, **kwargs):
        kwargs['SKULL_SA_DEFAULTS'] = str(self.global_file)
        LAUNCH['apply_stability'](kwargs, game, self.p.parent)
        return kwargs

    def test_pad_mapping_is_game_scoped_and_inherits(self):
        self.assertEqual(self.call()['pad_a']['current'], '0')
        self.assertEqual(self.call()['pad_l3']['current'], '-1')
        self.call(values={'pad_a':'1','pad_b':'0','pad_up':'5'})
        game = self.call(self.game, values={'pad_a':'-1','pad_l3':'8'})
        self.assertEqual((game['pad_a']['base'],game['pad_a']['current']),('1','-1'))
        self.assertEqual(game['pad_l3']['current'],'8')
        self.assertEqual(game['pad_up']['current'],'5')
        self.assertEqual(self.call(self.same_basename)['pad_a']['current'],'1')
        self.call(self.game, values={'pad_a':None})
        self.assertEqual(self.call(self.game)['pad_a']['current'],'1')

    def test_host_memory_defaults_overrides_and_plus_lock(self):
        common = AZ['host_memory'].__globals__
        runner = LAUNCH['apply_stability'].__globals__['_sa_options']['host_memory'].__globals__
        with patch.dict(common, {'host_memory_supported': lambda: True}), patch.dict(runner, {'host_memory_supported': lambda: True}):
            self.assertEqual(self.call()['host_memory']['current'], '1')
            self.assertEqual(self.launch_env(self.game)['SKULL_SA_EXPERIMENT_HOST_MMU'], '1')
            self.call(values={'host_memory':'0'})
            self.assertEqual(self.launch_env(self.game)['SKULL_SA_EXPERIMENT_HOST_MMU'], '0')
            self.call(self.game, values={'host_memory':'1'})
            self.assertEqual(self.launch_env(self.game)['SKULL_SA_EXPERIMENT_HOST_MMU'], '1')
            self.assertEqual(self.launch_env(self.same_basename)['SKULL_SA_EXPERIMENT_HOST_MMU'], '0')
            self.assertEqual(self.launch_env(self.game, SKULL_SA_LOW_RAM='1')['SKULL_SA_EXPERIMENT_HOST_MMU'], '0')
            self.call(self.game, values={'host_memory':None})
            self.assertEqual(self.launch_env(self.game)['SKULL_SA_EXPERIMENT_HOST_MMU'], '0')
        with patch.dict(common, {'host_memory_supported': lambda: False}), patch.dict(runner, {'host_memory_supported': lambda: False}):
            self.assertTrue(self.call(self.game, values={'host_memory':'1'})['host_memory']['locked'])
            self.assertEqual(self.call()['host_memory']['current'], '0')
            self.assertEqual(self.launch_env(self.game, SKULL_SA_EXPERIMENT_HOST_MMU='1')['SKULL_SA_EXPERIMENT_HOST_MMU'], '0')

    def test_fractional_scale_and_pacing_inheritance(self):
        self.assertEqual(self.launch_env(self.game)['SKULL_SA_FRAME_PACING'], '0')
        self.call(values={'scale':'1.25','frame_pacing':'1'})
        inherited=self.call(self.game)
        self.assertEqual(inherited['scale']['current'], '1.25')
        self.assertEqual(inherited['frame_pacing']['current'], '1')
        override=self.call(self.game, values={'scale':'1.5','frame_pacing':'0'})
        self.assertEqual(override['scale']['current'], '1.5')
        self.assertEqual(self.launch_env(self.game)['SKULL_SA_FRAME_PACING'], '0')
        self.assertEqual(self.launch_env(self.same_basename)['SKULL_SA_FRAME_PACING'], '1')
        self.call(self.game, values={'scale':None,'frame_pacing':None})
        self.assertEqual(self.call(self.game)['scale']['current'], '1.25')
        self.assertEqual(self.launch_env(self.game)['SKULL_SA_FRAME_PACING'], '1')

    def test_reads_do_not_write_and_distinguish_same_basename(self):
        self.assertEqual(self.call(self.game)['scale']['current'], '1')
        self.assertFalse(self.global_file.exists())
        self.assertFalse(self.profile.exists())
        self.assertFalse(list(self.p.iterdir()))
        self.call(self.game, values={'scale':'4'})
        self.assertEqual(self.call(self.game)['scale']['current'], '4')
        self.assertEqual(self.call(self.same_basename)['scale']['current'], '1')

    def test_global_and_rom_batch_with_only_one_atomic_write(self):
        self.global_file.write_bytes(b'# global\nnds.renderer = software\nn3ds.scale = 2 # preferred\nlegacy-data=\xff\n')
        self.profile.write_text('scale=4\nfont_mode=3\nother=abc\n')
        val = self.call(self.game)['scale']
        self.assertEqual((val['base'],val['current'],val['own']), ('2','4',True))
        self.assertEqual(self.call(self.game)['font_mode']['current'], '2')
        with patch.object(os, 'replace', wraps=os.replace) as write:
            val = self.call(self.game, values={'scale': None, 'audio_stretch': '1', 'language': '7'})
            self.assertEqual(write.call_count, 1)
        self.assertEqual(val['scale']['current'], '2')
        self.assertEqual(val['language']['current'], '7')
        self.assertIn('other=abc', self.profile.read_text())
        self.assertEqual(self.call(self.game, reset=True)['audio_stretch']['current'], '0')
        self.assertEqual(self.profile.read_text(), 'other=abc\n')
        self.call(values={'scale':'3'})
        self.assertEqual(self.call(self.game)['scale']['current'], '3')
        self.assertIn(b'nds.renderer = software\n', self.global_file.read_bytes())
        self.assertIn(b'legacy-data=\xff\n', self.global_file.read_bytes())

    def test_kr_title_safe_default_and_explicit_advanced_override(self):
        self.assertEqual(AZ['rom_title'](self.fe), FE)
        self.assertEqual(AZ['rom_title'](self.game), OTHER)
        fepath = self.p/(AZ['rom_profile'](self.fe)+'.conf')
        fepath.write_text('list_reuse=1\nright_skip=1\n')
        self.call(values={'list_reuse':'1'})
        self.assertEqual(self.call(self.fe)['list_reuse']['current'], '0')
        self.assertEqual(self.launch_env(self.fe, BANANA_3DS_LIST_REUSE='1')['BANANA_3DS_LIST_REUSE'], '0')
        rows = self.call(self.fe, values={'list_reuse':'1','right_skip':'1','scale':'3'})
        self.assertEqual(rows['list_reuse']['category'], 'advanced')
        self.assertEqual(rows['list_reuse']['base'], '0')
        self.assertEqual(rows['list_reuse']['current'], '1')
        self.assertFalse(rows['list_reuse']['locked'])
        self.assertTrue(rows['list_reuse']['own'])
        self.assertEqual(rows['right_skip']['current'], '0')
        self.assertTrue(rows['right_skip']['locked'])
        self.assertFalse(rows['right_skip']['own'])
        self.assertEqual(self.launch_env(self.fe)['BANANA_3DS_LIST_REUSE'], '1')
        self.assertEqual(self.call(self.fe, values={'list_reuse':'0'})['list_reuse']['current'], '0')
        self.assertEqual(self.launch_env(self.fe)['BANANA_3DS_LIST_REUSE'], '0')
        reset = self.call(self.fe, values={'list_reuse':None})['list_reuse']
        self.assertFalse(reset['own'])
        self.assertEqual(reset['current'], '0')
        self.assertEqual(self.launch_env(self.game)['BANANA_3DS_LIST_REUSE'], '1')
        self.assertIn('list_reuse=1\n', fepath.read_text())
        self.assertNotIn('list_reuse_override=', fepath.read_text())

    def test_legacy_precedence_migration_and_inherit(self):
        self.legacy.write_text('list_reuse = 0\n')
        self.call(values={'list_reuse':'1'})
        self.assertEqual(self.call(self.game)['list_reuse']['current'], '0')
        self.assertEqual(self.launch_env(self.game)['BANANA_3DS_LIST_REUSE'], '0')
        self.assertEqual(self.call(self.game, values={'list_reuse':'1'})['list_reuse']['current'], '1')
        self.assertEqual(self.launch_env(self.game)['BANANA_3DS_LIST_REUSE'], '1')
        self.call(values={'list_reuse':'0'})
        self.call(self.game, reset=True)
        self.assertEqual(self.profile.read_text(), 'list_reuse=inherit\n')
        self.assertFalse(self.call(self.game)['list_reuse']['own'])
        self.call(values={'list_reuse':'1'})
        self.assertEqual(self.launch_env(self.game)['BANANA_3DS_LIST_REUSE'], '1')
        self.assertEqual(self.legacy.read_text(), 'list_reuse = 0\n')

    def test_invalid_batch_does_not_partially_save(self):
        with self.assertRaisesRegex(ValueError, 'Invalid Nintendo 3DS setting'):
            self.call(self.game, values={'scale':'3','clock':'9000'})
        self.assertFalse(self.profile.exists())
        with self.assertRaisesRegex(ValueError, 'Invalid Nintendo 3DS settings batch'):
            self.call(self.game, reset=1)
        self.assertFalse(self.profile.exists())

    def test_cli_shape_and_known_title_rules_match_runtime_source(self):
        p = subprocess.run([os.sys.executable, str(HELPER), 'view', '--system', 'n3ds',
                            '--data', str(self.data), '--game', self.fe], capture_output=True, check=True)
        self.assertTrue(json.loads(p.stdout)['ok'])
        shipped = configparser.ConfigParser()
        self.assertTrue(shipped.read(ROOT/'nintendo-3ds/title-overrides.ini'))
        rules = {i:{k:v for k,v in bits.items() if k != 'list_reuse'}
                 for i,bits in AZ['TITLE_LOCKS'].items()}
        self.assertEqual(rules, {int(s,16):dict(shipped[s]) for s in shipped.sections()})

    def test_invalid_ncch_ncsd_headers_do_not_inherit_title_lock(self):
        self.assertIsNone(AZ['rom_title'](self.root/'missing'))
        truncated = self.root/'bad.cxi'
        truncated.write_bytes(b'\0'*0x100+b'NCCH')
        self.assertIsNone(AZ['rom_title'](truncated))
        invalid = self.root/'invalid.3ds'
        p = bytearray(Path(self.fe).read_bytes())
        p[0x120:0x124] = (1000).to_bytes(4, 'little')
        invalid.write_bytes(p)
        self.assertIsNone(AZ['rom_title'](invalid))


if __name__ == '__main__':
    unittest.main()
