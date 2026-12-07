#!/usr/bin/env python3
"""Run removable media reconciliation with fake mounts, not real disks."""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).with_name('sd2')
PATHS = re.compile(r'/(?:sys/class|proc/mounts|run/(?:banana|sd2)|data/(?:banana|roms)|etc/banana|usr/libexec/banana|dev/(?!null))')
MOCK = r'''#!/bin/sh
s=$FIX/run/banana/sd2
m=$FIX/run/sd2
mounts=$FIX/proc/mounts
case "$0" in
*/mount)
    printf 'mount %s %s\n' "$2" "$5" >> "$FIX/events"
    [ "$2" = "${FS:-exfat}" ] || exit 1
    printf '%s %s %s rw 0 0\n' "$5" "$6" "$2" >> "$mounts"
    [ -z "$MID" ] || echo "$MID" > "$FIX/sys/class/block/mmcblk1/diskseq"
    ;;
*/umount)
    echo "umount $*" >> "$FIX/events"
    [ -z "$BUSY" ] || [ "$1" = -l ] || exit 1
    awk -v p="$m" '$2 != p' "$mounts" > "$FIX/next"; mv "$FIX/next" "$mounts"
    ;;
*/mountpoint) awk -v p="$2" '$2 == p {hit=1} END {exit !hit}' "$mounts" ;;
*/ntfs-mount)
    [ "$FS" = ntfs ] || exit 1
    printf '%s %s fuseblk rw 0 0\n' "$1" "$2" >> "$mounts"
    ;;
*/media-layout)
    [ -z "$LAYOUTFAIL" ] || exit 1
    mkdir -p "$m/roms"
    ;;
*/emmc-media)
    echo "emmc $1" >> "$FIX/events"
    if [ "$1" = detach ]; then
        [ -z "$DETACHFAIL" ] || exit 1
        rm -f "$s/emmc-media"
        awk -v p="$FIX/data/roms" '$2 != p' "$mounts" > "$FIX/next"; mv "$FIX/next" "$mounts"
    elif [ -z "$BINDFAIL" ]; then
        printf '%s %s none bind 0 0\n' "$m/roms" "$FIX/data/roms" >> "$mounts"
        echo "$FIX/data/roms" > "$s/roms"
        : > "$s/emmc-media"
    else
        exit 1
    fi
    ;;
*/share)
    if [ -n "$SHARE_ON" ] && [ "$1" = restart ]; then
        if [ -f "$s/roms" ]; then echo "share after roms" >> "$FIX/events"
        else echo "share before roms" >> "$FIX/events"; fi
    fi
    ;;
*/logger) : ;;
*/pidof) exit 1 ;;
*/flock) while [ "${1#-}" != "$1" ]; do shift; done; shift; exec "$@" ;;
*/sleep)
    [ "$1" = 4 ] || exit 0
    n=$(cat "$FIX/tick" 2>/dev/null || echo 0); n=$((n + 1)); echo "$n" > "$FIX/tick"
    if [ -n "$LATE" ] && [ "$n" = 2 ]; then echo SD > "$FIX/sys/class/block/mmcblk1/device/type"; fi
    [ "$n" -le "${TICKS:-0}" ]
    ;;
*) exit 99 ;;
esac
'''

class SlotTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='slot-hotplug-test-')
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.put('run/banana/disk', '/dev/mmcblk0\n')
        self.put('proc/mounts', '')
        self.put('events', '')
        self.put('etc/banana/settings.conf', 'sd2_roms = on\n')
        self.card(0)
        self.put('etc/banana/board', 'rgds\n')
        for n in ('mount', 'umount', 'mountpoint', 'sleep', 'flock', 'pidof', 'logger'):
            self.put('bin/'+n, MOCK).chmod(0o755)
        for n in ('emmc-media', 'media-layout', 'share', 'ntfs-mount'):
            self.put('usr/libexec/banana/'+n, MOCK).chmod(0o755)
        source = PATHS.sub(lambda m: str(self.root)+m.group(), SOURCE.read_text())
        self.script = self.put('scan', source.replace('[ -b $part ]', '[ -e $part ]'))
        self.script.chmod(0o755)

    def put(self, n, value):
        path = self.root / n
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value)
        return path

    def card(self, n, kind='SD', seq=10, partition=True):
        d = f'sys/class/block/mmcblk{n}'
        for k,v in {'device/type':kind, 'device/cid':f'cid{n}', 'dev':f'179:{n*8}', 'diskseq':seq}.items():
            self.put(d+'/'+k, f'{v}\n')
        self.put(f'dev/mmcblk{n}', '')
        if partition:
            self.put(f'dev/mmcblk{n}p1', '')

    def scan(self, mode='scan', status=0, **kw):
        env = {'FIX':str(self.root), 'PATH':str(self.root/'bin')+':/usr/bin:/bin', **kw}
        result = subprocess.run([self.script, mode], env=env, text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode,status,result.stdout+result.stderr)
        p=self.root/'run/banana/sd2/busy'
        self.assertFalse(p.exists())
        events=(self.root/'events').read_text().replace(str(self.root),'').splitlines()
        self.put('events','')
        return events

    def state(self,n):
        p=self.root/'run/banana/sd2'/n
        return p.read_text().strip().replace(str(self.root),'') if p.exists() else None

    def test_plus_boot_sd_excluded_then_late_card(self):
        self.assertFalse(any(x.startswith('mount') for x in self.scan()))
        self.card(1,'MMC')
        self.assertIn('mount exfat /dev/mmcblk1p1',self.scan('watch',TICKS='3',LATE='1'))
        self.assertEqual(self.state('roms'),'/run/sd2/roms')

    def test_same_device_remount_and_no_duplicate(self):
        self.card(1)
        self.scan()
        self.assertFalse(any(x.startswith(('mount','umount')) for x in self.scan()))
        self.card(1,seq=12)
        self.assertEqual([x for x in self.scan('watch',TICKS='2',BUSY='1') if x.startswith(('mount','umount'))],
                         ['umount /run/sd2','umount -l /run/sd2','mount exfat /dev/mmcblk1p1'])
        self.assertEqual(self.state('card-generation'),'mmcblk1:12:179:8:cid1')
        self.put('data/banana/settings.conf','sd2_roms = off\n')
        self.assertEqual(self.scan(),[])
        self.assertIsNone(self.state('roms'))
        self.put('data/banana/settings.conf','sd2_roms = on\n')
        self.assertEqual(self.scan(),[])
        self.assertEqual(self.state('roms'),'/run/sd2/roms')

    def test_boot_mount_without_roms_announcement_is_repaired(self):
        self.card(1)
        self.scan()
        (self.root / 'run/banana/sd2/roms').unlink()
        self.assertEqual(self.scan('watch', TICKS='2'), [])
        self.assertEqual(self.state('roms'), '/run/sd2/roms')

    def test_watch_respects_off_with_crlf_settings(self):
        self.card(1)
        self.put('data/banana/settings.conf', '  sd2_roms = off\r\n')
        self.scan()
        self.assertIsNone(self.state('roms'))
        self.assertEqual(self.scan('watch', TICKS='3'), [])
        self.assertIsNone(self.state('roms'))

    def test_partitionless_exfat_publishes_roms_before_smb_restart(self):
        self.card(1, partition=False)
        events = self.scan(SHARE_ON='1')
        self.assertIn('mount exfat /dev/mmcblk1', events)
        self.assertIn('share after roms', events)
        self.assertEqual(self.state('roms'), '/run/sd2/roms')

    def test_plus_ignores_emmc_receipt_on_boot_sd(self):
        self.card(1)
        self.put('data/banana/emmc-install.conf', 'fixture')
        events = self.scan(DETACHFAIL='1', BINDFAIL='1')
        self.assertEqual(events, ['mount exfat /dev/mmcblk1p1'])
        self.assertEqual(self.state('roms'), '/run/sd2/roms')
        self.assertEqual(self.scan('watch', TICKS='3'), [])
        self.assertIsNone(self.state('emmc-media'))
        self.put('data/banana/settings.conf', 'sd2_roms = off\n')
        self.scan()
        self.assertIsNone(self.state('roms'))

    def test_plus_keeps_existing_roms_if_optional_folders_fail(self):
        self.card(1)
        self.put('run/sd2/roms/nds/Game.nds', '')
        self.scan(LAYOUTFAIL='1')
        self.assertEqual(self.state('roms'), '/run/sd2/roms')
        self.assertIsNone(self.state('error'))

    def test_plus_skips_tf1_if_numbering_changes(self):
        self.card(1)
        self.put('run/banana/disk', '/dev/mmcblk1\n')
        self.assertEqual(self.scan(), ['mount exfat /dev/mmcblk0p1'] if
                         (self.root/'dev/mmcblk0p1').exists()
                         else ['mount exfat /dev/mmcblk0'])
        self.assertEqual(self.state('roms'), '/run/sd2/roms')

    def test_plus_never_uses_internal_branch(self):
        self.put('etc/banana/board', 'rgds-plus\n')
        self.put('data/banana/emmc-install.conf', 'stale')
        self.card(0, 'MMC')
        self.card(1, 'SD')
        self.assertEqual(self.scan(DETACHFAIL='1', BINDFAIL='1'),
                         ['mount exfat /dev/mmcblk1p1'])
        self.assertEqual(self.state('roms'), '/run/sd2/roms')

    def test_emmc_remove_and_reinsert_rebind(self):
        self.card(0,'MMC')
        self.card(1)
        self.put('data/banana/emmc-install.conf','fixture')
        self.assertIn('emmc attach',self.scan())
        self.assertEqual(self.state('roms'),'/data/roms')
        self.card(1,'MMC')
        self.assertEqual(self.scan(),['emmc detach','umount /run/sd2'])
        self.assertIsNone(self.state('roms'))
        self.card(1,seq=12)
        self.assertIn('emmc attach',self.scan())
        self.assertEqual(self.state('roms'),'/data/roms')

    def test_failed_mount_backs_off_and_vfat_recovers(self):
        self.card(1,partition=False)
        events=self.scan('watch',TICKS='10',FS='invalid')
        self.assertEqual(events.count('mount exfat /dev/mmcblk1'),5)
        self.assertIsNone(self.state('roms'))
        self.assertIn('mount vfat /dev/mmcblk1',self.scan(FS='vfat'))
        self.assertIsNone(self.state('error'))

    def test_change_during_mount_not_exposed(self):
        self.card(1)
        self.assertIn('umount /run/sd2',self.scan(status=1,MID='12'))
        self.assertIsNone(self.state('roms'))
        self.assertIsNone(self.state('card-generation'))
        self.scan(FS='ntfs')
        self.assertEqual(self.state('card-generation'),'mmcblk1:12:179:8:cid1')

    def test_detach_failure_hides_old_card_and_does_not_mix(self):
        self.card(0,'MMC')
        self.card(1)
        self.put('data/banana/emmc-install.conf','fixture')
        self.scan()
        self.card(1,seq=12)
        self.assertEqual(self.scan(status=1,DETACHFAIL='1'),['emmc detach'])
        self.assertIsNone(self.state('roms'))
        self.assertIsNotNone(self.state('emmc-media'))
        self.assertIn('emmc attach',self.scan())
        self.assertEqual(self.state('roms'),'/data/roms')

    def test_emmc_retries_failed_layout_and_bind(self):
        self.card(0,'MMC')
        self.card(1)
        self.put('data/banana/emmc-install.conf','fixture')
        self.scan(status=1,LAYOUTFAIL='1')
        self.scan(status=1,BINDFAIL='1')
        self.assertIsNone(self.state('roms'))
        self.assertIn('emmc attach',self.scan('watch',TICKS='2'))
        self.assertEqual(self.state('roms'),'/data/roms')

if __name__ == '__main__':
    unittest.main()

