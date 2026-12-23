#!/usr/bin/env python3
"""Host regression tests (no physical device needed); real evdev needs device QA."""
import contextlib
import importlib.machinery
import importlib.util
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'rootfs/usr/libexec/banana/gamepad-calibration'
loader = importlib.machinery.SourceFileLoader('cal', str(path))
spec = importlib.util.spec_from_loader('cal', loader)
cal = importlib.util.module_from_spec(spec)
loader.exec_module(cal)
example = '1 4 7 -720 0 720 -740 10 760 -755 -12 745 -701 5 731'
example_v2 = '2' + example[1:] + ' 1800 2545 1800 1272 1800 1272 1800 2545' + ' 0' * 8


class Calibration(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tmp = Path(self.directory.name)
        self.sysfs = self.tmp / 'sys/rocknix-singleadc-joypad'
        self.sysfs.mkdir(parents=True)
        self.driver = self.sysfs / 'joystick_profile'
        self.driver.write_text('0\n')
        self.profile = self.tmp / 'calibration.conf'
        self.marker = self.tmp / cal.RESET_MARKER
        self.backup = self.tmp / cal.RESET_BACKUP
        self.lock = self.tmp / 'lock'
        self.data_failed = self.tmp / 'data-failed'
        self.addCleanup(patch.stopall)
        patch.multiple(cal, SYSFS=self.sysfs.parent, PROFILE=self.profile, LOCK=self.lock,
                       DATA_FAILED=self.data_failed).start()

    def test_save_restore_reset(self):
        self.assertEqual(cal.main(['save', example]), 0)
        self.assertEqual(self.driver.read_text(), example + '\n')
        self.assertEqual(self.profile.read_text(), example + '\n')
        self.assertEqual(cal.main(['save', '0']), 0)
        self.assertEqual(self.driver.read_text(), '0\n')
        self.assertEqual(self.profile.read_text(), '0\n')
        self.profile.write_text(example + '\n')
        self.assertEqual(cal.main(['load']), 0)
        self.assertEqual(self.driver.read_text(), example + '\n')

    def test_v2_save_restore_and_legacy_reset(self):
        self.assertEqual(cal.main(['save', example_v2]), 0)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')
        self.driver.write_text('0\n')
        self.assertEqual(cal.main(['load']), 0)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        self.assertEqual(cal.main(['save', example]), 0)
        self.assertEqual(self.profile.read_text(), example + '\n')
        self.assertEqual(cal.main(['save', '0']), 0)
        self.assertEqual(self.driver.read_text(), '0\n')

    def test_v2_rollback_restores_full_directional_profile(self):
        self.profile.write_text(example_v2 + '\n')
        self.driver.write_text(example_v2 + '\n')
        with patch.object(cal.os, 'replace', side_effect=OSError('read-only')), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')

    def test_failed_replace_rolls_back(self):
        self.profile.write_text('0\n')
        with patch.object(cal.os, 'replace', side_effect=OSError('read-only')), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertEqual(self.driver.read_text(), '0\n')
        self.assertEqual(self.profile.read_text(), '0\n')
        self.assertFalse(list(self.tmp.glob('.gamepad-calibration.*')))

    def test_readonly_drive_fails_before_driver(self):
        self.profile.write_text('0\n')
        with patch.object(cal.os, 'fsync', side_effect=OSError('read-only')), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertEqual(self.driver.read_text(), '0\n')
        self.assertEqual(self.profile.read_text(), '0\n')
        self.assertFalse(list(self.tmp.glob('.gamepad-calibration.*')))

    def test_malformed_input_has_no_side_effects(self):
        with contextlib.redirect_stderr(StringIO()):
            for profile in ('', '1', '0\n0', '0\x00', example + ' 1', '0' * 300, example_v2[:-2], example_v2 + ' 0', example_v2[:-1] + '-1'):
                self.assertEqual(cal.main(['save', profile]), 1)
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.driver.read_text(), '0\n')

    def test_real_driver_rejection_keeps_old_file(self):
        self.profile.write_text('0\n')
        with patch.object(cal, 'write_profile', side_effect=OSError('driver rejects values')), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertEqual(self.profile.read_text(), '0\n')
        self.assertEqual(self.driver.read_text(), '0\n')

    def test_reject_ram_backed_profile(self):
        self.data_failed.touch()
        with contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertFalse(self.profile.exists())
        self.assertEqual(self.driver.read_text(), '0\n')

    def test_legacy_boot_no_support(self):
        self.driver.unlink()
        self.profile.write_text(example)
        self.assertEqual(cal.main(['load']), 0)
        with contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertEqual(self.profile.read_text(), example)

    def test_cold_boot_driver_present_after_first_attempt(self):
        self.marker.touch()  # exercise routine boot restore after the migration
        self.assertEqual(cal.main(['save', example_v2]), 0)
        self.driver.unlink()
        def late_driver(_):
            self.driver.write_text('0\n')
        with patch.object(cal.time, 'sleep', side_effect=late_driver) as sleep:
            self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(sleep.call_count, 1)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')

    def test_frontend_retry_after_boot_timeout_reapplies_existing_profile(self):
        self.marker.touch()  # exercise routine boot restore after the migration
        self.profile.write_text(example_v2 + '\n')
        self.driver.unlink()
        with patch.object(cal, 'BOOT_WAIT', 0), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['load', '--boot']), 1)
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')
        self.driver.write_text('0\n')
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        with patch.object(cal, 'write_profile', side_effect=AssertionError('already active')):
            self.assertEqual(cal.main(['load', '--boot']), 0)

    def test_ota_resets_once_and_preserves_other_data(self):
        original = ('  ' + example_v2 + '  \n').encode()
        self.profile.write_bytes(original)
        self.driver.write_text(example_v2 + '\n')
        unrelated = self.tmp / 'settings.conf'
        unrelated.write_text('core.psx = duckstation_sa\n')
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(self.backup.read_bytes(), original)
        self.assertEqual(self.driver.read_text(), '0\n')
        self.assertEqual(self.profile.read_text(), '0\n')
        self.assertTrue(self.marker.is_file())
        self.assertEqual(unrelated.read_text(), 'core.psx = duckstation_sa\n')
        self.assertEqual(cal.main(['save', example]), 0)
        self.driver.write_text('0\n')
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(self.driver.read_text(), example + '\n')
        self.assertEqual(self.profile.read_text(), example + '\n')
        self.assertEqual(self.backup.read_bytes(), original)

    def test_rcs_only_skips_already_initialized_boot_without_profile(self):
        rcs = (path.parents[3] / 'etc/init.d/rcS').read_text()
        start = rcs.index('# A first boot still records our one-time migration')
        end = rcs.index('\nfi', start) + len('\nfi')
        out = self.tmp / 'restore-log'
        user = self.tmp / 'userdata'
        user.mkdir()
        profile = user / 'gamepad-calibration.conf'
        marker = user / cal.RESET_MARKER
        shell = rcs[start:end].replace('/data/banana', str(user))
        shell = shell.replace('/usr/libexec/banana/gamepad-calibration load --boot', 'echo restore')
        shell = shell.replace('/run/banana/gamepad-restore.log', str(out))
        def calls_helper():
            out.unlink(missing_ok=True)
            subprocess.run(['sh', '-ec', shell], check=True)
            return out.exists()
        self.assertTrue(calls_helper(), 'uninitialized boot still goes through the migration')
        marker.touch()
        self.assertFalse(calls_helper(), 'no profile and a valid marker do not launch Python')
        profile.write_text(example + '\n')
        self.assertTrue(calls_helper(), 'existing profile still restored')
        profile.unlink()
        profile.symlink_to(user / 'absent')
        self.assertTrue(calls_helper(), 'a dangling profile link still goes through rejection')
        profile.unlink()
        marker.unlink()
        marker.symlink_to(user / 'absent')
        self.assertTrue(calls_helper(), 'a dangling migration link still goes through rejection')

    def test_fresh_boot_does_not_reset_later_calibration(self):
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertTrue(self.marker.is_file())
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.profile.exists())
        self.assertEqual(cal.main(['save', example_v2]), 0)
        self.driver.write_text('0\n')
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(self.driver.read_text(), example_v2 + '\n')
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')
        self.assertFalse(self.backup.exists())

    def test_migration_retries_without_dropping_original(self):
        self.profile.write_text(example_v2 + '\n')
        self.driver.unlink()
        with patch.object(cal, 'BOOT_WAIT', 0), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['load', '--boot']), 1)
        self.assertEqual(self.profile.read_text(), example_v2 + '\n')
        self.assertEqual(self.backup.read_text(), example_v2 + '\n')
        self.assertFalse(self.marker.exists())
        self.driver.write_text('0\n')
        self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertEqual(self.profile.read_text(), '0\n')
        self.assertTrue(self.marker.is_file())

    def test_failed_reset_backup_preserves_profile(self):
        self.profile.write_text(example + '\n')
        self.driver.write_text(example + '\n')
        with patch.object(cal, 'write_migration_file', side_effect=OSError('read-only')), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['load', '--boot']), 1)
        self.assertEqual(self.profile.read_text(), example + '\n')
        self.assertEqual(self.driver.read_text(), example + '\n')
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.marker.exists())

    def test_driver_not_writing_profile_is_reported(self):
        self.profile.write_text('0\n')
        with patch.object(cal, 'write_profile'), contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['save', example_v2]), 1)
        self.assertEqual(self.profile.read_text(), '0\n')

    def test_boot_with_failed_data_mount_does_not_touch_driver(self):
        self.profile.write_text(example_v2 + '\n')
        self.data_failed.touch()
        with patch.object(cal, 'apply_saved', side_effect=AssertionError('temporary data')):
            self.assertEqual(cal.main(['load', '--boot']), 0)
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.backup.exists())

    def test_symlink_not_replaced_or_read(self):
        target = self.tmp / 'rogue-target'
        target.write_text(example)
        self.profile.symlink_to(target)
        with contextlib.redirect_stderr(StringIO()):
            self.assertEqual(cal.main(['load']), 1)
            self.assertEqual(cal.main(['save', example]), 1)
        self.assertTrue(self.profile.is_symlink())
        self.assertEqual(self.driver.read_text(), '0\n')


if __name__ == '__main__':
    unittest.main()
