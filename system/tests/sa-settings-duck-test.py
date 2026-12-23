#!/usr/bin/env python3
"""Integration tests for the categorized DuckStation SA settings backend."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / "rootfs/usr"
LIBEXEC = ROOT / "libexec/banana"
CLI = LIBEXEC / "sa-settings-duck.py"
SCHEMA = ROOT / "share/banana/duckstation-options.tsv"
sys.path.insert(0, str(LIBEXEC))
spec = importlib.util.spec_from_file_location("duck", LIBEXEC / "duckstation-supervisor.py")
duck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(duck)


class DuckSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        self.banana = self.data / "banana"
        self.banana.mkdir()
        self.game = str(self.data / "roms/psx/A/드퀘.chd")
        self.other = str(self.data / "roms/psx/B/드퀘.chd")
        self.cfg = self.banana / "duckstation.conf"

    def cmd(self, command="view", game="", edits=None, extra=(), ok=True):
        args = [sys.executable, str(CLI), command, "--system", "psx",
                "--schema", str(SCHEMA), "--data", str(self.banana)]
        if game:
            args.extend(("--game", game))
        if edits is not None:
            args.extend(("--edits", json.dumps(edits)))
        res = subprocess.run(args + list(extra), capture_output=True, text=True)
        self.assertEqual(res.returncode, 0 if ok else 1, res.stderr or res.stdout)
        if command == "get" or "--output" in extra:
            return res.stdout.strip()
        result = json.loads(res.stdout)
        self.assertEqual(result["ok"], ok)
        if ok:
            result["rows"] = {r["key"]: r for r in result["options"]}
        return result

    def test_all_native_rows_are_exposed_in_categories(self):
        got = self.cmd()
        self.assertEqual(got["frontend"], "duckstation_sa")
        self.assertEqual(set(got["rows"]), set(duck.options(SCHEMA)))
        self.assertEqual({row["category"] for row in got["options"]},
                         {"screen", "audio", "advanced", "system", "run", "input"})
        self.assertEqual(got["rows"]["GPU.Renderer"]["current"], "Vulkan")
        self.assertFalse(self.cfg.exists())

    def test_batch_is_atomic_and_preserves_unmanaged_lines(self):
        initial = b'\xef\xbb\xbf# saved comment\r\nodd = byte\xff\r\nGPU.Renderer = "Vulkan"\r\n'
        self.cfg.write_bytes(initial)
        self.cmd("batch", edits={"values": {"GPU.Renderer": "OpenGL", "Audio.OutputVolume": "105"}}, ok=False)
        self.assertEqual(self.cfg.read_bytes(), initial)
        now = self.cmd("batch", edits={"values": {"GPU.Renderer": "OpenGL", "Audio.OutputVolume": "60"}})
        self.assertEqual(now["modified"], 2)
        self.assertIn(b'# saved comment\r\nodd = byte\xff\r\n', self.cfg.read_bytes())
        out = self.data / "duck-view.json"
        self.cmd(extra=("--output", str(out)))
        self.assertEqual(json.loads(out.read_bytes())["modified"], 2)
        now = self.cmd("batch", edits={"reset": True})
        self.assertEqual(now["modified"], 0)
        self.assertEqual(self.cfg.read_bytes(), b'\xef\xbb\xbf# saved comment\r\nodd = byte\xff\r\n')

    def test_overrides_are_path_scoped_and_unset_inherits(self):
        self.cmd("batch", edits={"values": {"panel": "off", "GPU.ResolutionScale": "3"}})
        state = self.cmd("batch", self.game, {"values": {"panel": "on", "GPU.ResolutionScale": "1"}})
        self.assertEqual(state["rows"]["GPU.ResolutionScale"]["base"], "3")
        self.assertTrue(state["rows"]["GPU.ResolutionScale"]["own"])
        self.assertEqual(self.cmd("get", self.game, extra=("--key", "panel")), "on")
        self.assertEqual(self.cmd("get", self.other, extra=("--key", "panel")), "off")
        self.assertEqual(self.cmd("get", self.game.replace("/A/", "/A/./"), extra=("--key", "panel")), "on")
        state = self.cmd("batch", self.game, {"values": {"GPU.ResolutionScale": None}})
        self.assertEqual(state["rows"]["GPU.ResolutionScale"]["current"], "3")
        self.assertFalse(state["rows"]["GPU.ResolutionScale"]["own"])

    def test_native_launch_uses_game_options_without_promoting_to_global(self):
        self.cmd("batch", edits={"values": {"GPU.Renderer": "OpenGL", "Audio.OutputVolume": "90"}})
        self.cmd("batch", self.game, {"values": {"GPU.Renderer": "Software", "Audio.OutputVolume": "60"}})
        opts = duck.duck_settings.game_overrides(self.banana, self.game, duck.duck_settings.schema_rows(SCHEMA))
        user, ini, cfg, schema, selected = duck.prepare(self.data, SCHEMA, game_options=opts)
        self.assertEqual(selected["GPU.Renderer"], "Software")
        native = duck.read_values(ini, True)
        self.assertEqual(native["GPU.Renderer"], "Software")
        self.assertEqual(native["Audio.OutputVolume"], "60")
        duck.update_ini(ini, {"GPU.Renderer": "Vulkan", "Audio.OutputVolume": "20", "Display.ShowSpeed": "false",
                              "Display.VSync": "false"})
        self.cmd("batch", edits={"values": {"Display.VSync": "false"}})
        duck.sync_native(ini, cfg, schema, selected, opts)
        values = self.cmd()["rows"]
        self.assertEqual(values["GPU.Renderer"]["current"], "OpenGL")
        self.assertEqual(values["Audio.OutputVolume"]["current"], "90")
        self.assertEqual(values["Display.ShowSpeed"]["current"], "false")
        self.assertEqual(values["Display.VSync"]["current"], "false")
        _, ini, _, _, selected = duck.prepare(self.data, SCHEMA)
        self.assertEqual(selected["GPU.Renderer"], "OpenGL")
        self.assertEqual(duck.read_values(ini, True)["Audio.OutputVolume"], "90")
        native = duck.read_values(ini, True)
        self.assertEqual(native["MemoryCards.Directory"], str(self.data / "saves/psx/duckstation"))
        self.assertEqual(native["Folders.SaveStates"], str(self.data / "states/psx/duckstation"))

    def test_game_pad_profile_changes_only_p1_and_preserves_original_file(self):
        self.cmd("batch", edits={"values": {"Pad1.Type":"DigitalController", "banana_pad_a":"Cross"}})
        edited = self.cmd("batch", self.game, {"values": {"Pad1.Type":"AnalogController",
            "Pad1.ForceAnalogOnReset":"true", "Pad1.AnalogDPadInDigitalMode":"false",
            "banana_pad_a":"Cross", "banana_pad_b":"Circle", "banana_pad_up":"none"}})
        self.assertEqual(edited["rows"]["Pad1.Type"]["base"], "DigitalController")
        self.assertNotIn("Pad1.ForceAnalogOnReset", self.cmd("view", self.other)["rows"])
        self.assertEqual(self.cmd("batch", self.game, {"values": {"Hotkeys.OpenPauseMenu":"bad"}}, ok=False)["ok"], False)
        opts = duck.duck_settings.game_overrides(self.banana, self.game, duck.duck_settings.schema_rows(SCHEMA))
        _, ini, cfg, schema, selected = duck.prepare(self.data, SCHEMA, game_options=opts)
        with ini.open("a", encoding="utf-8") as f:
            f.write("[Pad1]\nCircle = Keyboard/E\n[Pad2]\nCross = SDL-0/A\n")
        baseline = ini.read_bytes()
        session = self.data / "session.ini"
        session.write_bytes(baseline)
        self.assertTrue(duck.pad_profile_active(selected))
        duck.write_pad_profile(session, selected)
        result = duck.read_values(session, True)
        self.assertEqual(result["Pad1.Type"], "AnalogController")
        self.assertEqual(result["Pad1.ForceAnalogOnReset"], "true")
        self.assertEqual(result["Pad1.AnalogDPadInDigitalMode"], "false")
        self.assertEqual(result["Pad1.Cross"], "SDL-0/A")
        self.assertEqual(result["Pad1.Circle"], "SDL-0/B")
        self.assertIn("Circle = Keyboard/E", session.read_text())
        self.assertNotIn("Up = SDL-0/DPadUp", session.read_text())
        self.assertEqual(result["Pad2.Cross"], "SDL-0/A")
        self.assertEqual(result["Hotkeys.OpenPauseMenu"], "")
        duck.sync_native(session, cfg, schema, selected, opts)
        self.assertEqual(ini.read_bytes(), baseline)
        xbox = self.data / "xbox.ini"
        xbox.write_bytes(baseline)
        duck.write_pad_profile(xbox, selected, "xbox")
        physical = duck.read_values(xbox, True)
        self.assertEqual(physical["Pad1.Cross"], "SDL-0/B")
        self.assertEqual(physical["Pad1.Circle"], "SDL-0/A")
        self.assertEqual(self.cmd()["rows"]["Pad1.Type"]["current"], "DigitalController")

    def test_rejects_non_absolute_and_aliased_profiles(self):
        self.cmd(game="relative.chd", ok=False)
        profile = duck.duck_settings.game_profile(self.banana, self.game)
        profile.parent.mkdir()
        unrelated = self.data / "untouched.conf"
        unrelated.write_text("panel = on\n")
        profile.symlink_to(unrelated)
        self.cmd("batch", self.game, {"values": {"panel": "off"}}, ok=False)
        self.assertEqual(unrelated.read_text(), "panel = on\n")


if __name__ == "__main__":
    unittest.main()
