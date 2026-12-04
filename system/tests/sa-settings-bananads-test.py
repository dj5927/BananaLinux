#!/usr/bin/env python3
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'rootfs/usr/libexec/banana/sa-settings-bananads.py'


class PadSettings(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data=Path(self.temp.name)
        self.first=str(self.data/'roms/one/한글.zip')
        self.second=str(self.data/'roms/two/한글.zip')

    def call(self, cmd='view', game='', edits=None, rc=0):
        argv=[sys.executable,str(SCRIPT),cmd,'--data',str(self.data),'--game',game]
        if edits:argv+=['--edits',json.dumps(edits)]
        p=subprocess.run(argv,capture_output=True,text=True)
        self.assertEqual(p.returncode,rc,p.stderr or p.stdout)
        if cmd=='launch':return p.stdout.strip()
        result=json.loads(p.stdout)
        if rc:return result
        return {row['key']:row for row in result['options']}

    def test_default_inherit_game_override_and_unset(self):
        self.assertEqual(len(self.call()),17)
        self.assertEqual(self.call('launch',self.first),'')
        self.call('batch',edits={'values':{'a':'b','up':'down'}})
        self.call('batch',self.first,{'values':{'a':'none','up':'native','l3':'a'}})
        self.assertEqual(self.call('launch',self.first),'BANANADS_INPUT_A=none BANANADS_INPUT_L3=a')
        self.assertEqual(self.call('launch',self.second),'BANANADS_INPUT_A=b BANANADS_INPUT_UP=down')
        self.assertTrue(self.call('view',self.first)['a']['own'])
        self.call('batch',self.first,{'reset':True})
        self.assertEqual(self.call('launch',self.first),self.call('launch',self.second))

    def test_pitch_is_opt_in_and_game_specific(self):
        k='kms.ff_pitch'
        self.assertEqual(self.call()[k]['current'],'off')
        self.call('batch',edits={'values':{k:'on'}})
        self.assertEqual(self.call('launch',self.first),'BANANADS_KMS_FF_PITCH=on')
        self.call('batch',self.first,{'values':{k:'off'}})
        self.assertEqual(self.call('launch',self.first),'BANANADS_KMS_FF_PITCH=off')
        self.assertEqual(self.call('launch',self.second),'BANANADS_KMS_FF_PITCH=on')
        self.call('batch',self.first,{'reset':True})
        self.assertEqual(self.call('launch',self.first),'BANANADS_KMS_FF_PITCH=on')
        self.call('batch',edits={'values':{k:'off'}})
        self.assertEqual(self.call('launch',self.first),'BANANADS_KMS_FF_PITCH=off')
        self.call('batch',edits={'values':{k:'unsafe'}},rc=1)

    def test_cannot_change_hotkeys(self):
        self.call('batch',edits={'values':{'hotkey':'a'}},rc=1)
        self.call('batch',edits={'values':{'a':'menu'}},rc=1)
        self.call('batch',edits={'values':{'a':'ff'}},rc=1)
        self.call('batch',edits={'values':{'a':'bad cmd'}},rc=1)
        self.call('view','relative.zip',rc=1)
        self.assertEqual(self.call('launch',self.first),'')
        launch=(SCRIPT.parent/'run-bananads').read_text()
        self.assertLess(launch.index('kv_export '),launch.index('sa-settings-bananads.py launch'))
        self.assertLess(launch.index('sa-settings-bananads.py launch'),launch.index('ROM=$1'))


if __name__=='__main__':unittest.main()
