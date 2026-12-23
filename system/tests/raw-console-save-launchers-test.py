#!/usr/bin/env python3
"""Run the real RG DS launchers with card paths localized and emulator stubs."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

repo = Path(__file__).resolve().parents[2]
lib = repo / "system/rootfs/usr/libexec/banana"
template = repo / "system/rootfs/etc/banana/retroarch.cfg"


class LiveLaunchers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = Path(self.tmp.name)
        self.data = self.t / "data"
        self.saves = self.data / "saves"
        self.cfg = self.data / "retroarch/retroarch.cfg"
        for p in ["data/banana", "data/retroarch", "data/saves", "data/roms/nes", "data/roms/snes",
                  "data/roms/gba", "run/banana", "etc/banana", "bin", "lib", "cores"]:
            (self.t / p).mkdir(parents=True)
        self.settings = self.data / "banana/settings.conf"
        self.settings.write_text("ra_frontend = retroarch\nconsole_raw_saves = on\n")
        self.rom = self.data / "roms/nes/Name [1].nes"
        self.rom.write_bytes(b"NES fixture not loaded by an emulator")
        self.snes = self.data / "roms/snes/Name [1].sfc"
        self.snes.write_bytes(b"distinct system same title")
        self.gba = self.data / "roms/gba/GBA existing.gba"
        self.gba.write_bytes(b"old supported launcher")
        for core in ["banananes", "snes9x", "gpsp"]:
            (self.t / f"cores/{core}_libretro.so").touch()
        def localized(text):
            substitutions = {
                "/data": str(self.data), "/run/banana": str(self.t / "run/banana"),
                "/etc/banana": str(self.t / "etc/banana"), "/usr/libexec/banana": str(self.t / "lib"),
                "/usr/lib/libretro": str(self.t / "cores"), "/usr/bin/bananafront": str(self.t / "bin/bananafront"),
            }
            r = re.compile("|".join(re.escape(s) + r"(?![a-zA-Z0-9_-])" for s in substitutions))
            return r.sub(lambda m: substitutions[m.group()], text)
        for p in ["run-retroarch", "run-bananafront", "emulator-defaults", "raw-console-saves.py"]:
            self.put(f"lib/{p}", localized((lib / p).read_text()))
        self.put("etc/banana/retroarch.cfg", localized(template.read_text()))
        self.cfg.write_text(localized(template.read_text()))
        self.put("lib/one-panel", "one_panel_dark() { :; }\none_panel_restore() { :; }\n")
        self.put("lib/perfect-border.sh", "perfect_border() { return 1; }\n")
        for p in ["ra-secrets", "shader-look"]:
            self.put(f"lib/{p}", "#!/bin/sh\nexit 0\n")
        self.put("lib/board", "#!/bin/sh\necho rgds-plus\n")
        self.put("lib/saves-flat", '#!/bin/sh\necho migrate >> "$TEST_ROOT/migrator-called"\n')
        self.put("bin/sync", "#!/bin/sh\nexit 0\n")
        self.put("bin/retroarch", '''#!/bin/sh
while [ "$#" -ne 0 ]; do
  case "$1" in
    --config) CFG=$2; shift ;;
    --appendconfig) APP=$2; shift ;;
  esac
  shift
done
for x in $(printf '%s' "$APP" | tr '|' ' '); do
  [ ! -f "$x" ] || cat "$x"
done > "$TEST_ROOT/captured"
line=$(grep '^savefile_directory = ' "$TEST_ROOT/captured" | tail -n1)
# Emulate RetroArch making transient settings permanent when the game exits.
if [ -n "$line" ]; then
  sed -i '/^savefile_directory = /d' "$CFG"
  printf '%s\\n' "$line" >> "$CFG"
fi
''')
        self.put("bin/bananafront", '''#!/bin/sh
printf '%s\\n' "$@" > "$TEST_ROOT/captured"
''')
        self.env = dict(os.environ, PATH=str(self.t / "bin") + ":" + os.environ["PATH"],
                        TEST_ROOT=str(self.t), BANANAFRONT_BORDER="off", BANANAFRONT_SHADER="",
                        BANANAFRONT_BIN=str(self.t / "bin/bananafront"), BANANA_DRM_LEASE_FD="")

    def put(self, name, body):
        p = self.t / name
        p.write_text(body)
        p.chmod(0o755)

    def invoke(self, frontend, rom=None, system="nes", core="banananes", ok=True):
        cap = self.t / "captured"
        cap.unlink(missing_ok=True)
        r = subprocess.run([str(self.t / "lib" / frontend), core, str(rom or self.rom)],
                           env=dict(self.env, BANANA_SYSTEM=system),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return cap.read_text().splitlines()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(cap.exists())  # no actual emulator/stub ran
        return r.stderr

    def test_same_path_ra_bf_and_other_system_separate(self):
        g = self.saves / "nes"
        append = self.invoke("run-retroarch")
        self.assertIn(f'savefile_directory = "{g}"', append)
        self.assertFalse(any("savestate_directory" in line for line in append))
        self.assertIn(f'savefile_directory = "{self.saves}"', self.cfg.read_text())
        self.assertFalse((self.cfg.parent / ".banana-console-save-dir.keep").exists())
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(g))
        append = self.invoke("run-retroarch", self.snes, "snes", "snes9x")
        self.assertIn(f'savefile_directory = "{self.saves / "snes"}"', append)
        self.assertFalse((self.t / "migrator-called").exists())

    def test_legacy_flat_takes_precedence_and_no_migration_in_optin(self):
        f = self.saves / "Name [1].srm"
        f.write_bytes(b"existing user bytes")
        core = self.saves / "Banana NES"
        core.mkdir()
        old = core / f.name
        old.write_bytes(b"not a new copy over the flat")
        append = self.invoke("run-retroarch")
        self.assertFalse(any("savefile_directory" in line for line in append))
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(self.saves))
        self.assertEqual(f.read_bytes(), b"existing user bytes")
        self.assertEqual(old.read_bytes(), b"not a new copy over the flat")
        self.assertFalse((self.t / "migrator-called").exists())

    def test_ambiguous_sd2_uses_legacy_but_symlink_write_contained(self):
        sd2 = self.t / "run/sd2/roms"
        (sd2 / "nes").mkdir(parents=True)
        (sd2 / "nes/name [1].NES").write_bytes(b"other ROM cannot claim primary")
        marker = self.t / "run/banana/sd2/roms"
        marker.parent.mkdir()
        marker.write_text(str(sd2))
        append = self.invoke("run-retroarch")
        self.assertFalse(any("savefile_directory" in line for line in append))
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(self.saves))
        marker.unlink()
        outside = self.t / "unrelated-data"
        outside.write_bytes(b"intact")
        (self.saves / "Name [1].srm").symlink_to(outside)
        for frontend in ["run-retroarch", "run-bananafront"]:
            self.assertIn("not safe", self.invoke(frontend, ok=False))
            self.assertEqual(outside.read_bytes(), b"intact")

    def test_explicit_profile_and_gba_legacy_unchanged(self):
        raw = self.cfg.read_text().replace('sort_savefiles_enable = "false"', 'sort_savefiles_enable = "true"')
        self.cfg.write_text(raw)
        opts = self.invoke("run-retroarch")
        self.assertFalse(any("savefile_directory" in line for line in opts))
        self.assertIn('sort_savefiles_enable = "true"', self.cfg.read_text())
        opts = self.invoke("run-retroarch", self.gba, "gba", "gpsp")
        self.assertIn(f'savefile_directory = "{self.saves / "gba"}"', opts)
        self.assertTrue((self.t / "migrator-called").exists())

    def test_power_loss_recovery_when_next_frontend_is_bananafront(self):
        stage = self.saves / "nes"
        subprocess.run(["/usr/bin/python3", str(self.t / "lib/raw-console-saves.py"), "guard",
                        "--folder", str(stage)], check=True)
        self.cfg.write_text(self.cfg.read_text().replace(f'"{self.saves}"', f'"{stage}"'))
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(stage))
        self.assertIn(f'savefile_directory = "{self.saves}"', self.cfg.read_text())
        self.assertFalse((self.cfg.parent / ".banana-console-save-dir.keep").exists())

    def test_owned_save_no_blank_launch_after_pairing_or_optout(self):
        self.invoke("run-retroarch")
        save = self.saves / "nes/Name [1].srm"
        save.write_bytes(b"scoped play progress")
        self.settings.write_text("ra_frontend = retroarch\n")
        append = self.invoke("run-retroarch")
        self.assertIn(f'savefile_directory = "{self.saves / "nes"}"', append)
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(self.saves / "nes"))
        (self.data / "banana/romsync.json").write_text('{"backend":"romm","server":"http://test","token":"fixture"}')
        for frontend in ("run-retroarch", "run-bananafront"):
            self.assertIn("an unpaired card", self.invoke(frontend, ok=False))
        self.assertEqual(save.read_bytes(), b"scoped play progress")
        self.assertFalse((self.saves / save.name).exists())
        self.assertFalse((self.t / "migrator-called").exists())

    def test_first_bananafront_launch_before_ra_creates_config(self):
        self.cfg.unlink()
        bf = self.invoke("run-bananafront")
        self.assertEqual(bf[bf.index("--save-dir") + 1], str(self.saves / "nes"))
        self.assertFalse(self.cfg.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
