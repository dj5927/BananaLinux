import importlib.util
import tempfile
import unittest
from pathlib import Path

root=Path(__file__).resolve().parents[1]
launcher=root/'rootfs/usr/lib/banana/nintendo-3ds/run-panvk.py'
spec=importlib.util.spec_from_file_location('panvk_reuse_test',launcher)
mode=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mode)

class DrawReuse(unittest.TestCase):
    def test_default_on_and_other_game_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            data=Path(tmp)
            first='/data/roms/3ds/_a/파엠.3ds'
            second='/data/roms/3ds/_b/파엠.3ds'
            self.assertNotEqual(mode.rom_profile(first),mode.rom_profile(second))
            env={}
            mode.apply_stability(env,first,data)
            self.assertNotIn('BANANA_3DS_LIST_REUSE',env)
            profiles=data/'profiles'
            profiles.mkdir()
            toggle=profiles/(mode.rom_profile(first)+'.list-reuse.conf')
            toggle.write_text('list_reuse = 0\n')
            mode.apply_stability(env,first,data)
            self.assertEqual(env['BANANA_3DS_LIST_REUSE'],'0')
            env={}
            mode.apply_stability(env,second,data)
            self.assertNotIn('BANANA_3DS_LIST_REUSE',env)
            toggle.write_text('list_reuse = 1\n')
            mode.apply_stability(env,first,data)
            self.assertEqual(env['BANANA_3DS_LIST_REUSE'],'1')
            toggle.write_text('list_reuse = nope\n')
            env={}
            mode.apply_stability(env,first,data)
            self.assertNotIn('BANANA_3DS_LIST_REUSE',env)

if __name__=='__main__':
    unittest.main()
