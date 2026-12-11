#!/usr/bin/env python3
from pathlib import Path
import configparser
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest


LIB = Path(__file__).resolve().parents[1]/"rootfs/usr/libexec/banana"
sys.path.insert(0,str(LIB))
import sa_controller_profiles as S
spec = importlib.util.spec_from_file_location("easyemu", LIB/"easyemu-supervisor.py")
easy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(easy)


class ControllerProfiles(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.root = Path(self.work.name)
        self.data = self.root/"banana"
        self.data.mkdir()

    def tearDown(self):
        self.work.cleanup()

    def call(self, system, command, *args):
        return subprocess.run(
            [sys.executable, str(LIB/f"sa-settings-{system}.py"), command, "--system", system,
             "--data", str(self.data), *args], check=True, capture_output=True, text=True).stdout

    def test_menu_and_launcher_share_scoped_profiles(self):
        defaults = self.data/"emulator-defaults.conf"
        defaults.write_text("# retained\npsp.filter = nearest\ndreamcast.fps = on\n")
        self.call("psp","batch","--edits",json.dumps({"values":{"pad_a":"Circle","pad_b":"Cross"}}))
        key = "psp/폴더/동명.iso"
        self.call("psp","batch","--game", "/alternate/path/동명.iso","--profile-key",key,"--edits",
                  json.dumps({"values":{"pad_a":"Cross","pad_b":"Circle","frameskip":"1"}}))
        self.assertEqual(S.launch_options(self.data,"psp",key),({"a":"Cross","b":"Circle"},[]))
        self.assertEqual(S.launch_options(self.data,"psp","psp/다른/동명.iso"),({"a":"Circle","b":"Cross"},[]))
        self.assertEqual(easy.settings(self.root,"psp",key)["frameskip"],"1")
        self.assertEqual(easy.settings(self.root,"psp",key)["filter"],"nearest")
        before = defaults.read_bytes()
        self.call("psp", "batch","--profile-key",key,"--edits",'{"reset":true}')
        self.assertEqual(S.launch_options(self.data,"psp",key),({"a":"Circle","b":"Cross"},[]))
        self.assertEqual(defaults.read_bytes(),before)

    def test_invalid_emulator_hotkey_rejected_atomically(self):
        batch={"values":{"pad_a":"Circle","Pause":"none"}}
        with self.assertRaises(ValueError):
            S.batch(self.data,"psp","psp/test.iso",batch)
        with self.assertRaises(ValueError):
            S.batch(self.data,"dreamcast","dreamcast/test.chd",{"values":{"pad_select":"btn_menu"}})
        self.assertFalse((self.data/"rpg-per-game.conf").exists())

    def test_ppsspp_control_only_overlay_with_persistent_saves(self):
        user=self.root/"psp"
        controls=user/"config/ppsspp/PSP/SYSTEM"
        controls.mkdir(parents=True)
        raw=b"# native\n[ControlMapping]\nCircle = 10-190,1-99\nCross = 10-189\nPause = 1-111,10-4\nFast-forward = 10-193\nUp = 10-19\n"
        path=controls/"controls.ini"
        path.write_bytes(raw)
        (controls/"ULUS12345_ppsspp.ini").write_text("[ControlMapping]\nCross = 10-189\n\n[Graphics]\nFrameSkip = 2\n")
        session=self.root/"session"
        target=S.stage_easy_pad(user,"psp",{"a":"Circle","b":"Cross","up":"disabled"},session,easy.ini_set)
        config=target/"ppsspp/PSP/SYSTEM/controls.ini"
        parser=configparser.ConfigParser();parser.read(config)
        self.assertEqual(parser["ControlMapping"]["Circle"],"1-99,10-189")
        self.assertEqual(parser["ControlMapping"]["Cross"],"10-190")
        self.assertEqual(parser["ControlMapping"]["Pause"],"1-111,10-4")
        self.assertEqual(parser["ControlMapping"]["Fast-forward"],"10-193")
        self.assertEqual(parser["ControlMapping"]["Up"],"")
        self.assertEqual(path.read_bytes(),raw)
        per_title=target/"ppsspp/PSP/SYSTEM/ULUS12345_ppsspp.ini"
        native_per_title=controls/"ULUS12345_ppsspp.ini"
        self.assertIn("Circle = 10-189",per_title.read_text())
        self.assertNotIn("Circle =",native_per_title.read_text())
        saved = target/"ppsspp/PSP/SAVEDATA/game.sav"
        saved.write_bytes(b"persistent")
        self.assertEqual((controls.parent/"SAVEDATA/game.sav").read_bytes(),b"persistent")

    def test_psp_native_profile_survives_controller_overlay_relaunch(self):
        import shutil
        for version in ("psp", "psp-2.0-trial"):
            for name, mapping in (("nintendo", {"a": "Circle", "b": "Cross"}),
                                  ("manual_override", {"a": "Cross"})):
                user = self.root / (version + name)
                native = user / "config/ppsspp/PSP/SYSTEM"
                native.mkdir(parents=True)
                ctrl = native / "controls.ini"
                ctrl.write_text("[ControlMapping]\nCircle = 1-99,10-190\nCross = 10-189\nPause = 1-111\n")
                pristine = ctrl.read_bytes()
                profile = "ULUS12345_ppsspp.ini"
                regular = "ULUS00000_ppsspp.ini"
                (native / regular).write_text("[Graphics]\nInternalResolution = 1\n")
                untouched = (native / regular).read_bytes()
                overlay = self.root / ("overlay-" + version + name)
                path = S.stage_easy_pad(user, "psp", mapping, overlay, easy.ini_set)
                session = path / "ppsspp/PSP/SYSTEM"
                before, originals = S.psp_profile_snapshot(session), S.psp_profile_snapshot(native)
                self.assertNotIn(profile, before)
                ini = "[Graphics]\nInternalResolution = 3\n[ControlMapping]\nCircle = 10-189\nCross = 10-190,1-77\nPause = 1-111\n[General]\nEnableCheats = True\n"
                (session / profile).write_text(ini, encoding="utf-8-sig")
                S.persist_psp_profiles(native, session, before, originals, mapping, self.fail)
                output = (native / profile).read_text(encoding="utf-8-sig")
                self.assertIn("InternalResolution = 3", output)
                self.assertIn("EnableCheats = True", output)
                self.assertIn("1-77", output)
                if name == "nintendo":
                    self.assertIn("Circle = 10-190", output)
                    self.assertIn("Cross = 1-77,10-189", output)
                self.assertEqual(ctrl.read_bytes(), pristine)
                shutil.rmtree(overlay)
                path = S.stage_easy_pad(user, "psp", mapping, overlay, easy.ini_set)
                session = path / "ppsspp/PSP/SYSTEM"
                self.assertIn("InternalResolution = 3", (session / profile).read_text(encoding="utf-8-sig"))
                before, originals = S.psp_profile_snapshot(session), S.psp_profile_snapshot(native)
                (session / profile).unlink()
                S.persist_psp_profiles(native, session, before, originals, mapping, self.fail)
                self.assertFalse((native / profile).exists())
                self.assertEqual((native / regular).read_bytes(), untouched)
                self.assertEqual(ctrl.read_bytes(), pristine)

    def test_flycast_gameplay_and_device_type(self):
        user=self.root/"dreamcast"
        native=user/"config/flycast/mappings"
        native.mkdir(parents=True)
        cfg=native/"SDL_retrogame_joypad.cfg"
        original="[emulator]\nversion = 4\n\n[digital]\nbind0 = 0:btn_a\nbind1 = 1:btn_b\nbind2 = 13:btn_dpad1_up\nbind3 = 8:emu_menu\n\n[combo]\nbind0 = 4,5:emu_menu\n[analog]\nbind0 = 0-:axis_left\n"
        cfg.write_text(original)
        S.batch(self.data,"dreamcast","",{"values":{"pad_type":"4"}})
        S.batch(self.data,"dreamcast","dreamcast/game.chd",{"values":{"pad_a":"btn_a","pad_b":"btn_b","pad_up":"disabled","pad_select":"btn_x"}})
        mapping, args=S.launch_options(self.data,"dreamcast","dreamcast/game.chd")
        self.assertEqual(args,["-config","input:device1=4"])
        target=S.stage_easy_pad(user,"dreamcast",mapping,self.root/"session",easy.ini_set)
        live=(target/"flycast/mappings/SDL_retrogame_joypad.cfg").read_text()
        self.assertIn("1:btn_a",live)
        self.assertIn("0:btn_b",live)
        self.assertNotIn("13:btn_dpad1_up",live)
        self.assertIn("8:emu_menu",live)
        self.assertNotIn("8:btn_x",live)
        self.assertIn("[combo]\nbind0 = 4,5:emu_menu",live)
        self.assertIn("[analog]\nbind0 = 0-:axis_left",live)
        self.assertEqual(cfg.read_text(),original)

    def test_easypsp_ui_scale_defaults_only_when_unset(self):
        import configparser
        for suffix, previous, expected in (("fresh", None, "-5"), ("custom", "3", "3")):
            ini = self.root / suffix / "ppsspp.ini"
            ctrl = ini.with_name("controls.ini")
            ini.parent.mkdir()
            if previous is not None:
                ini.write_text("[General]\nUIScaleFactor = " + previous + "\n")
            easy.psp_korean_defaults(ini, ctrl, fresh_ini=previous is None)
            cfg = configparser.ConfigParser()
            cfg.read(ini)
            self.assertEqual(cfg.get("General", "UIScaleFactor"), expected)
            self.assertEqual(cfg.get("General", "Language"), "ko_KR")
            easy.ini_set(ini, {"General": {"UIScaleFactor": "1"}})
            easy.psp_korean_defaults(ini, ctrl)
            cfg.read(ini)
            self.assertEqual(cfg.get("General", "UIScaleFactor"), "1")

    def test_easyemu_reconfigure_retains_lease_and_does_not_accumulate_argv(self):
        runtime = self.root/"runtime"
        (runtime/"psp").mkdir(parents=True)
        (runtime/"psp/controls.ini").write_text("[ControlMapping]\nPause = 1-111\n")
        (runtime/"dreamcast/defaults").mkdir(parents=True)
        (runtime/"dreamcast/defaults/emu.cfg").write_text("[config]\npvr.rend = 4\n")
        (runtime/"dreamcast/defaults/SDL_retrogame_joypad.cfg").write_text("[emulator]\nversion = 4\n[digital]\nbind0 = 0:btn_a\n")
        os.environ["BANANA_DRM_LEASE_FD"]="7"
        try:
            for system in ("psp","dreamcast"):
                opts = {"resolution":"1","frameskip":"0","fast_loading":"off","vsync":"auto","filter":"nearest","sound":"on","fps":"off"}
                user = self.root/("u-"+system)
                env,argv,cwd=easy.configure(runtime,user,system,opts,True)
                opts["resolution"]="2"
                next_env,next_argv,next_cwd=easy.configure(runtime,user,system,opts,True)
                self.assertEqual((argv,cwd),(next_argv,next_cwd))
                self.assertEqual(next_env["BANANA_DRM_LEASE_FD"],"7")
                self.assertEqual(next_env["EASYPSP_DRM"],"1")
                self.assertEqual(next_env["EASYCAST_KEEP_OTHER_SCREEN"],"1")
                self.assertEqual(next_env["BANANA_EASY_RESOLUTION"],"2")
                self.assertEqual(next_env["BANANA_EASY_SOUND"],"on")
        finally:
            del os.environ["BANANA_DRM_LEASE_FD"]

    def test_scummvm_real_launcher_reads_same_game_profile(self):
        descriptor=self.root/"roms/scummvm/_games/title/game.scummvm"
        descriptor.parent.mkdir(parents=True)
        descriptor.write_text("scumm:monkey\n")
        key="scummvm/_games/title/game.scummvm"
        S.batch(self.data,"scummvm","",{"values":{"aspect":"off"}})
        S.batch(self.data,"scummvm",key,{"values":{"aspect":"on","filtering":"off","subtitles":"on"}})
        stub=self.root/"test-scummvm"
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        stub.chmod(0o755)
        env={**os.environ,"BANANA_SCUMMVM_BIN":str(stub),"BANANA_SCUMMVM_DATA":str(self.root),
             "BANANA_DRM_LEASE_FD":"7","BANANA_GAME_KEY":key}
        subprocess.run(["sh",str(LIB/"run-scummvm"),str(descriptor)],env=env,check=True)
        log=(self.data/"logs/scummvm.log").read_text()
        for flag in ("--aspect-ratio","--no-filtering","--subtitles"):
            self.assertIn(flag+"\n",log)
        self.assertFalse(any(row["category"]=="input" for row in S.view(self.data,"scummvm",key)["options"]))


if __name__ == "__main__":
    unittest.main()
