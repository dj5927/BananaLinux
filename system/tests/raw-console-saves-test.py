#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import tempfile
import unittest

repo = Path(__file__).resolve().parents[2]
src = repo / "system/rootfs/usr/libexec/banana/raw-console-saves.py"
spec = importlib.util.spec_from_file_location("raw", src)
raw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(raw)


class Saves(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.temp = Path(self.tmp.name)
        self.data = self.temp / "data"
        self.run = self.temp / "run/banana"
        for p in [self.data / "saves", self.data / "retroarch", self.data / "banana",
                  self.data / "roms", self.run / "sd2"]:
            p.mkdir(parents=True)
        self.cfg = self.data / "retroarch/retroarch.cfg"
        self.flat = self.data / "saves"
        self.save_line = f'savefile_directory = "{self.flat}"\n'
        self.cfg.write_text(self.save_line + 'savestate_directory = "/not/changing"\nsort_savefiles_enable = "false"\n')
        self.settings = self.data / "banana/settings.conf"
        self.settings.write_text("console_raw_saves = on\n")

    def rom(self, system, name="Test [1].nes", secondary=False, data=b"test"):
        root = self.data / "roms"
        if secondary:
            root = self.run.parent / "sd2/roms"
            (self.run / "sd2/roms").write_text(str(root) + "\n")
        out = root / system / name
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_bytes(data)
        return out

    def select(self, rom, system="nes", core="banananes", overrides=()):
        return raw.select(self.data, self.run, system, f"/usr/lib/libretro/{core}_libretro.so",
                          rom, self.cfg, overrides)

    def test_same_name_other_systems_separate(self):
        nes = self.rom("nes")
        snes = self.rom("snes", "Test [1].sfc")
        self.assertEqual(self.select(nes), self.flat / "nes")
        (self.flat / "nes/Test [1].srm").write_bytes(b"NES only")
        self.assertEqual(self.select(snes, "snes", "snes9x"), self.flat / "snes")
        self.assertFalse((self.flat / "Test [1].srm").exists())

    def test_sd2_duplicate_in_same_system_cannot_claim_group(self):
        nes = self.rom("nes")
        self.rom("nes", "test [1].NES", secondary=True)
        self.assertIsNone(self.select(nes))
        self.assertFalse((self.flat / "nes").exists())

    def test_disconnected_card_swap_cannot_claim_existing_group(self):
        first = self.rom("nes", secondary=True, data=b"ROM A")
        group = self.select(first)
        save = group / "Test [1].srm"
        save.write_bytes(b"ROM A data")
        first.write_bytes(b"ROM B")
        with self.assertRaisesRegex(raw.Unsafe, "different ROM bytes"):
            self.select(first)
        self.assertEqual(save.read_bytes(), b"ROM A data")

    def test_legacy_and_unowned_existing_saves_are_preserved(self):
        nes = self.rom("nes")
        folders = [self.flat, self.flat / "FCEUmm", self.flat / "nes"]
        for folder in folders:
            with self.subTest(folder=folder):
                folder.mkdir(exist_ok=True)
                save = folder / "test [1].SRM"
                save.write_bytes(b"legacy exact")
                if folder.name == "FCEUmm":
                    with self.assertRaises(raw.Unsafe):
                        self.select(nes)
                else:
                    self.assertIsNone(self.select(nes))
                self.assertEqual(save.read_bytes(), b"legacy exact")
                save.unlink()

    def test_scope_disabled_with_paired_or_unreadable_home_sync(self):
        nes = self.rom("nes")
        f = self.data / "banana/romsync.json"
        for v in ('{"backend":"romm","server":"https://local","token":"fixture"}',
                  '{"server":"https://local","token":"fixture"}', '{"backend":"sample"', '[]'):
            f.write_text(v)
            self.assertIsNone(self.select(nes))
        f.write_text('{"backend":"romm"}')
        self.assertEqual(self.select(nes), self.flat / "nes")

    def test_no_new_behavior_on_stock_targets_alternate_core_or_archive(self):
        for system, name, core in (("gba", "Test.gba", "gpsp"), ("gb", "Test.gb", "gambatte"),
                                    ("nds", "Test.nds", "bananads"),
                                    ("nes", "Test.zip", "banananes"), ("nes", "Test.nes", "fceumm")):
            self.assertIsNone(self.select(self.rom(system, name), system, core))
        self.assertEqual(list(self.flat.iterdir()), [])

    def test_off_and_config_overrides(self):
        rom = self.rom("nes")
        self.settings.write_text("")
        self.assertIsNone(self.select(rom))
        self.settings.write_text("console_raw_saves = on\n")
        before = self.cfg.read_bytes()
        profile = self.temp / "profile.cfg"
        for value in ('savefile_directory = "/chosen"\n',
                      'sort_savefiles_enable = "true"\n', '#include "User.cfg"\n',
                      'savefiles_in_content_dir = "true"\n'):
            profile.write_text(value)
            self.assertIsNone(self.select(rom, overrides=(profile,)))
        self.assertEqual(self.cfg.read_bytes(), before)
        self.cfg.write_text('savefile_directory = "/selected"\n')
        self.assertIsNone(self.select(rom))

    def test_symlink_writes_fail_closed_in_active_scoped_paths(self):
        rom = self.rom("nes")
        outside = self.temp / "protected"
        outside.write_bytes(b"intact")
        f = self.flat / "Test [1].srm"
        f.symlink_to(outside)
        with self.assertRaises(raw.Unsafe): self.select(rom)
        f.unlink()
        (self.flat / "nes").mkdir()
        f = self.flat / "nes/Test [1].rtc"
        f.symlink_to(outside)
        with self.assertRaises(raw.Unsafe): self.select(rom)
        self.assertEqual(outside.read_bytes(), b"intact")

    def test_owned_save_blocks_silent_blank_after_optout_pairing_or_collision(self):
        rom = self.rom("nes")
        group = self.select(rom)
        save = group / "Test [1].srm"
        save.write_bytes(b"owned progress")
        self.settings.write_text("")
        self.assertEqual(self.select(rom), group)
        self.assertIsNone(self.select(self.rom("nes", "Fresh.nes")))
        f = self.flat / "Test [1].srm"
        f.touch()
        with self.assertRaisesRegex(raw.Unsafe, "both flat and scoped"):
            self.select(rom)
        f.unlink()
        pairing = self.data / "banana/romsync.json"
        pairing.write_text('{"backend":"romm","server":"http://test","token":"fixture"}')
        with self.assertRaisesRegex(raw.Unsafe, "an unpaired card"):
            self.select(rom)
        pairing.unlink()
        self.rom("nes", "test [1].NES", secondary=True)
        with self.assertRaisesRegex(raw.Unsafe, "no longer unambiguous"):
            self.select(rom)
        self.assertEqual(save.read_bytes(), b"owned progress")
        self.assertFalse((self.flat / "Test [1].srm").exists())

    def test_recovery_keeps_state_and_exact_save_config_line(self):
        grouped = self.flat / "nes"
        before = self.cfg.read_bytes()
        raw.guard(self.data, self.cfg, grouped)
        self.cfg.write_bytes(before.replace(str(self.flat).encode(), str(grouped).encode()))
        self.assertNotEqual(self.cfg.read_bytes(), before)
        raw.guard(self.data, self.cfg)
        self.assertEqual(self.cfg.read_bytes(), before)
        self.assertFalse((self.cfg.parent / ".banana-console-save-dir.keep").exists())
        raw.guard(self.data, self.cfg)
        self.assertEqual(self.cfg.read_bytes(), before)

    def test_recovery_leaves_user_path_and_ignores_unjournaled_paths(self):
        grouped = self.flat / "nes"
        raw.guard(self.data, self.cfg, grouped)
        explicit = b'savefile_directory = "/manual-move"\nsavestate_directory = "/states"\n'
        self.cfg.write_bytes(explicit + f'savefile_directory = "{grouped}"\n'.encode())
        raw.guard(self.data, self.cfg)
        self.assertEqual(self.cfg.read_bytes(), explicit)
        self.cfg.write_text(f'savefile_directory = "{grouped}"\n')
        raw.guard(self.data, self.cfg)
        self.assertEqual(self.cfg.read_text(), f'savefile_directory = "{grouped}"\n')


if __name__ == "__main__":
    unittest.main(verbosity=2)
