#!/usr/bin/env python3
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest

lib=Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana'
import sys
sys.path.insert(0,str(lib))
spec=importlib.util.spec_from_file_location('saturn',lib/'saturn-supervisor.py')
sat=importlib.util.module_from_spec(spec)
spec.loader.exec_module(sat)
from sa_controller_profiles import batch

class SaturnTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data=Path(self.tmp.name)
        self.rom=self.data/'새턴.iso'
        self.rom.touch()
        self.key='saturn/테스트/새턴.iso'

    def test_default_and_scoped_values(self):
        e,args=sat.prepare(self.data,self.data/'run',self.rom,self.key)
        c=json.loads(Path(e['BANANA_SATURN_CONFIG']).read_text())
        self.assertEqual(c['Resolution'],3)
        self.assertEqual(c['state path'],str(self.data/'states/saturn'))
        self.assertEqual(e['BANANA_SATURN_BACKUP'],str(self.data/'saves/saturn/backup.bin'))
        self.assertEqual(args,['-i',str(self.rom)])
        batch(self.data/'banana','saturn','',{'values':{'cdda':'75'}})
        batch(self.data/'banana','saturn',self.key,{'values':{'resolution':'2'}})
        e,_=sat.prepare(self.data,self.data/'run2',self.rom,self.key)
        c=json.loads(Path(e['BANANA_SATURN_CONFIG']).read_text())
        self.assertEqual((c['Resolution'],c['cd volume']),(2,75))
        e,_=sat.prepare(self.data,self.data/'run3',self.rom,'saturn/다른경로/새턴.iso')
        self.assertEqual(json.loads(Path(e['BANANA_SATURN_CONFIG']).read_text())['Resolution'],3)

    def test_bios_modes(self):
        path=self.data/'bios/saturn/saturn_bios.bin'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'\0'*524288)
        _,args=sat.prepare(self.data,self.data/'run',self.rom,self.key)
        self.assertEqual(args[:2],['-b',str(path)])
        batch(self.data/'banana','saturn',self.key,{'values':{'bios':'hle'}})
        _,args=sat.prepare(self.data,self.data/'run2',self.rom,self.key)
        self.assertEqual(args[0],'-i')
        path.unlink()
        batch(self.data/'banana','saturn',self.key,{'values':{'bios':'real'}})
        with self.assertRaisesRegex(ValueError,'BIOS'):
            sat.prepare(self.data,self.data/'run3',self.rom,self.key)

    def test_yabadabadoo_opt_in_never_changes_pirry_profiles(self):
        root=self.data/"armhf"
        (root/"lib").mkdir(parents=True)
        for f in ("bananafront","lib/ld-linux-armhf.so.3","yabadabadoo_libretro.so"):
            p=root/f
            p.write_text("fixture")
            p.chmod(0o755)
        self.assertEqual(sat.engine_choice(self.data,"",root),"pirry")
        self.assertEqual(sat.engine_choice(self.data,"yabadabadoo",root),"yabadabadoo")
        cfg=self.data/"banana/settings.conf"
        cfg.parent.mkdir()
        cfg.write_text("saturn_engine = yabadabadoo\n")
        self.assertEqual(sat.engine_choice(self.data,"",root),"yabadabadoo")
        self.assertEqual(sat.engine_choice(self.data,"pirry",root),"pirry")
        (root/"bananafront").unlink()
        self.assertEqual(sat.engine_choice(self.data,"",root),"pirry")
        work=self.data/"work"
        work.mkdir()
        with self.assertRaisesRegex(ValueError,"BIOS"):
            sat.prepare_yab(self.data,work,self.rom,self.key,root)
        b=self.data/"bios/saturn"
        b.mkdir(parents=True)
        (b/"sega_101.bin").write_bytes(bytes(524288))
        pirry=self.data/"saves/saturn/backup.bin"
        pirry.parent.mkdir(parents=True)
        pirry.write_bytes(b"old saved game")
        batch(self.data/"banana","saturn",self.key,{"values":{"bios":"hle"}})
        batch(self.data/"banana","yabadabadoo",self.key,{"values":{"bios":"japan","frameskip":"disabled"}})
        work=self.data/"work2"
        work.mkdir()
        env,args=sat.prepare_yab(self.data,work,self.rom,self.key,root)
        self.assertIn("yabadabadoo_bios = \"japan\"", (work/"config/Yabadabadoo/Yabadabadoo.opt").read_text())
        self.assertTrue((work/"bios/sega_101.bin").is_symlink())
        self.assertEqual(args[0],str(root/"lib/ld-linux-armhf.so.3"))
        self.assertIn("/yabadabadoo/",args[args.index("--save-dir")+1])
        self.assertIn("/yabadabadoo/",args[args.index("--states")+1])
        self.assertEqual(pirry.read_bytes(),b"old saved game")
        self.assertEqual(sat.resolved(self.data/"banana","saturn",self.key)["bios"],"hle")
        self.assertEqual(sat.yab_command(b"SAVE_STATE 3"),b"SAVE_STATE_SLOT 3\n")
        self.assertEqual(sat.yab_command(b"LOAD_STATE 2"),b"LOAD_STATE_SLOT 2\n")
        self.assertEqual(sat.yab_command(b"LOAD_STATE 1; anything"),b"")

    def test_launch_and_explicit_failure(self):
        runtime=self.data/'runtime'
        runtime.mkdir()
        engine=self.data/'engine'
        engine.write_text('#!/bin/sh\nprintf "boot\\n"; touch "$BANANA_SATURN_READY"; sleep 0.2\n')
        engine.chmod(0o755)
        self.assertEqual(sat.run(self.rom,self.data,runtime,str(engine)),0)
        self.assertIn('Game boot completed',(self.data/'banana/logs/saturn.log').read_text())
        self.assertEqual(sat.run(self.rom.with_suffix('.zip'),self.data,runtime,str(engine)),1)
        self.assertIn('Invalid disc path',(self.data/'banana/logs/saturn.log').read_text())

if __name__=='__main__':
    unittest.main()
