#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run real DS launch routing + real legacy converter with fake emulator writers."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / "rootfs"
LIB = ROOT / "usr/libexec/banana"
TABLE = ROOT / "usr/share/banana/nds-save-compat-v1.tsv"
A = b"a" * 8192
B = b"b" * 8192


def shell_fixture(path, body):
    path.write_text("#!/bin/sh\nset -eu\n" + body)
    path.chmod(0o755)


class Shared(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "data"
        self.sd2 = self.root / "sd2/roms"
        self.rom = self.data / "roms/nds/Fixture.nds"
        self.cart(self.rom)
        self.saves = self.data / "saves"
        self.saves.mkdir(parents=True)
        self.states = self.data / "states"
        self.states.mkdir()
        self.shared = self.saves / "nds/Fixture.sav"
        self.config = self.data / "banana"
        self.config.mkdir()
        self.share = self.root / "nano"
        self.share.mkdir()
        (self.share / "banana.ini").write_text("[emu]\n")
        self.run = self.root / "run"
        self.run.mkdir()
        self.lib = self.root / "lib"
        self.lib.mkdir()
        for name in ("run-nds", "run-nanods", "nanods-runtime", "nds-save-share.py",
                     "nds-saves", "sa-settings-nanods.py"):
            shutil.copy2(LIB / name, self.lib / name)
        self.writer = self.lib / "fake-engine"
        shell_fixture(self.writer, '''
save=; state=
while [ "$#" -gt 0 ]; do
  case "$1" in
    --save) save=$2; shift ;;
    --states-dir) state=$2; shift ;;
  esac
  shift
done
printf '%s\\n%s\\n' "$save" "$state" > "$TRACE"
if [ -n "${EXPECTED_PAYLOAD:-}" ]; then
    cmp "$save" "$EXPECTED_PAYLOAD" || exit 80
fi
if [ -n "${WRITE_PAYLOAD:-}" ]; then
    cp "$WRITE_PAYLOAD" "$save.tmp"
    mv "$save.tmp" "$save"
fi
''')
        shell_fixture(self.lib / "nanods-gpu.py", '''
engine=$1; shift 3
exec "$engine" "$@"
''')
        # Keep the production converter's behavior before the fake stock core.
        shell_fixture(self.lib / "run-bananads", '''
"$BANANA_NDS_LAUNCHERS/nds-saves" "$1"
name=${1##*/}; name=${name%.*}
exec "$BANANA_NANODS_BIN" --save "$BANANA_ROOT/saves/nds/$name.sav" --states-dir "$BANANA_ROOT/states/nds"
''')
        self.dsv = self.data / "drastic/backup/Fixture.dsv"
        self.env = dict(os.environ, BANANA_NDS_CONFIG_DIR=str(self.config),
                        BANANA_NDS_LAUNCHERS=str(self.lib), BANANA_NANODS_LAUNCHERS=str(self.lib),
                        BANANA_NANODS_BIN=str(self.writer), BANANA_NANODS_SHARE=str(self.share),
                        BANANA_NDS_SHARE_DATA=str(self.data), BANANA_NDS_SHARE_SD2=str(self.sd2),
                        BANANA_NDS_SHARE_RUN=str(self.run), BANANA_NDS_SHARE_TABLE=str(TABLE),
                        BANANA_ROOT=str(self.data), TRACE=str(self.root / "trace"))
        # Test compiled production default paths without touching real /data.
        code = (self.lib / "run-nanods").read_text().replace("/data/saves/nds/nanods", str(self.saves / "nds/nanods")).replace("/data/states/nds/nanods", str(self.states / "nds/nanods"))
        (self.lib / "run-nanods").write_text(code)

    @staticmethod
    def cart(path, code=b"ASME", payload=b"", size=16777216, unit=0):
        path.parent.mkdir(parents=True, exist_ok=True)
        header = bytearray(0x160)
        header[:4] = b"Mock"
        header[0x0C:0x10] = code
        header[0x12] = unit
        header[0x20:0x24] = (0x4000).to_bytes(4, "little")
        crc = 0xFFFF
        for value in header[:0x15E]:
            crc ^= value
            for _ in range(8):
                crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
        header[0x15E:0x160] = crc.to_bytes(2, "little")
        with path.open("wb") as file:
            file.write(header + payload)
            file.truncate(size)

    def save_file(self, path, payload):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        return path

    def legacy(self, family):
        key = hashlib.sha256(os.fsencode(self.rom)).hexdigest()
        return self.saves / "nds" / family / key / "game.sav"

    def launch(self, engine, read=None, write=None, rom=None):
        (self.config / "settings.conf").write_text(f"nds_emulator = {engine}\n")
        options = self.env.copy()
        for var, content in (("EXPECTED_PAYLOAD", read), ("WRITE_PAYLOAD", write)):
            if content is not None:
                options[var] = str(self.save_file(self.root / var, content))
        return subprocess.run(["sh", str(self.lib / "run-nds"), str(rom or self.rom)],
                              env=options, capture_output=True, text=True)

    def paths(self):
        return tuple(Path(p) for p in (self.root / "trace").read_text().splitlines())

    def clean_save(self, engine, read=None, write=None):
        proc = self.launch(engine, read=read, write=write)
        self.assertEqual(proc.returncode, 0, (proc.stdout, proc.stderr))

    def test_nano_writes_banana_reads_and_writes_nano_reads(self):
        self.clean_save("nanods", write=A)
        path, state = self.paths()
        self.assertEqual(path, self.shared)
        self.assertIn(self.states / "nds/nanods", state.parents)
        self.assertEqual(self.shared.read_bytes(), A)
        self.clean_save("bananads", read=A, write=B)
        self.assertEqual(self.paths(), (self.shared, self.states / "nds"))
        self.assertEqual(self.dsv.read_bytes(), A)  # original stock converter, not the share helper
        self.clean_save("nanods", read=B)
        self.assertEqual(self.shared.read_bytes(), B)
        self.assertFalse(self.legacy("nanods").exists())

    def test_banana_first_nano_reads_and_canonical_remains(self):
        self.clean_save("bananads", write=A)
        self.clean_save("nanods", read=A, write=B)
        self.assertEqual(self.paths()[0], self.shared)
        self.clean_save("bananads", read=B)
        self.assertEqual(self.dsv.read_bytes(), B)

    def test_unowned_existing_shared_save_never_promoted(self):
        self.save_file(self.shared, A)
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.shared.read_bytes(), A)
        self.assertEqual(self.legacy("nanods").read_bytes(), B)

    def test_old_dscore_progress_not_copied_replaced_or_removed(self):
        old = self.save_file(self.legacy("dscore-latest"), A)
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(old.read_bytes(), A)
        self.assertFalse(self.shared.exists())

    def test_existing_private_nano_remains_readable(self):
        old = self.save_file(self.legacy("nanods"), A)
        self.clean_save("nanods", read=A)
        self.assertEqual(old.read_bytes(), A)
        self.assertFalse(self.shared.exists())

    def test_second_card_archive_same_casefold_stem_declines_claim(self):
        self.save_file(self.sd2 / "nds/fIXTURE.zip", b"not inspected")
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertFalse(self.shared.exists())

    def test_newer_drastic_dsv_preserved_and_no_direct_conversion(self):
        self.clean_save("nanods", write=A)
        self.save_file(self.dsv, B)
        os.utime(self.dsv, ns=(self.shared.stat().st_mtime_ns + 1_000_000_000,) * 2)
        self.clean_save("nanods")
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.dsv.read_bytes(), B)
        self.assertEqual(self.shared.read_bytes(), A)
        self.clean_save("bananads", read=B)  # unchanged converter still works
        self.assertEqual(self.shared.read_bytes(), B)

    def test_unowned_existing_save_skips_library_scan_and_rom_hash(self):
        self.save_file(self.shared, A)
        spec = importlib.util.spec_from_file_location("nds_save_share", LIB / "nds-save-share.py")
        route = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(route)
        for kind in ("stock", "nano"):
            with patch.object(route, "unique_cartridge", side_effect=AssertionError("scanned library")),                     patch.object(route, "structural_record", side_effect=AssertionError("hashed ROM")):
                with self.assertRaisesRegex(route.Unproven, "unproven|no proven owner"):
                    route.select(self.rom, self.data, self.sd2, TABLE, kind)
        self.assertEqual(self.shared.read_bytes(), A)

    def test_unverified_mask_rom_size_stays_private(self):
        self.cart(self.rom, size=8 * 1024 * 1024)
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertFalse(self.shared.exists())

    def test_unknown_game_code_stays_private(self):
        self.cart(self.rom, code=b"ZZZZ")
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertFalse(self.shared.exists())

    def test_edited_rom_even_same_name_chip_size_and_header_does_not_get_old_save(self):
        self.clean_save("bananads", write=A)
        self.cart(self.rom, payload=b"replace")
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.shared.read_bytes(), A)
        proc = self.launch("bananads", write=B)
        self.assertEqual(proc.returncode, 42, proc.stderr)
        self.assertEqual(self.shared.read_bytes(), A)

    def test_existing_bad_canonical_size_not_rewritten(self):
        self.clean_save("bananads", write=A)
        original = b"x" * 512
        self.save_file(self.shared, original)
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.shared.read_bytes(), original)

    def test_recoverable_temporary_file_not_destroyed(self):
        self.clean_save("nanods", write=A)
        partial = self.save_file(self.shared.with_suffix(".sav.tmp"), B)
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.shared.read_bytes(), A)
        self.assertEqual(partial.read_bytes(), B)

    def test_symlink_never_followed_to_share_data(self):
        other = self.save_file(self.root / "outside", A)
        self.shared.parent.mkdir()
        self.shared.symlink_to(other)
        self.clean_save("nanods", write=B)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertTrue(self.shared.is_symlink())
        self.assertEqual(other.read_bytes(), A)

    def test_archive_cannot_reuse_an_existing_owned_save(self):
        self.clean_save("nanods", write=A)
        archive = self.save_file(self.sd2 / "nds/fixture.7z", b"archive")
        proc = self.launch("bananads", write=B, rom=archive)
        self.assertEqual(proc.returncode, 42, proc.stderr)
        self.assertEqual(self.shared.read_bytes(), A)
        self.assertFalse(self.dsv.exists())

    def test_newer_drastic_wrong_chip_is_never_imported_for_owned_slot(self):
        self.clean_save("nanods", write=A)
        wrong = b"d" * 512
        self.save_file(self.dsv, wrong)
        os.utime(self.dsv, ns=(self.shared.stat().st_mtime_ns + 1_000_000_000,) * 2)
        proc = self.launch("bananads", write=B)
        self.assertEqual(proc.returncode, 42, proc.stderr)
        self.assertEqual(self.shared.read_bytes(), A)
        self.assertEqual(self.dsv.read_bytes(), wrong)

    def test_explicit_bananads_folder_override_keeps_nano_private(self):
        self.save_file(self.data / "bananads/bananads.conf", b"save.per_game_folder = on\n")
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.legacy("nanods").read_bytes(), A)
        self.assertFalse(self.shared.exists())

    def test_explicit_bananads_environment_override_keeps_nano_private(self):
        self.save_file(self.config / "bananads.env", b"BANANADS_SAVE_DIR=/other\n")
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertEqual(self.legacy("nanods").read_bytes(), A)
        self.assertFalse(self.shared.exists())

    def test_data_failure_does_not_claim_temporary_volume(self):
        (self.run / "data-failed").touch()
        self.clean_save("nanods", write=A)
        self.assertEqual(self.paths()[0], self.legacy("nanods"))
        self.assertFalse(self.shared.exists())
        self.assertFalse((self.shared.parent / ".banana-nds-rom-owners-v1").exists())


if __name__ == "__main__":
    unittest.main()
