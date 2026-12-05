#!/usr/bin/env python3
"""Host tests and optional ARM64 native-path smoke (pass the runtime binary)."""
import hashlib
from pathlib import Path
import runpy
import shlex
import struct
import sys
import tempfile

script = Path(__file__).resolve().parents[1]/'rootfs/usr/libexec/banana/nintendo-3ds-cia.py'
h = runpy.run_path(str(script))
BASE, UPDATE, DLC, OTHER = 0x0004000000aaa100, 0x0004000e00aaa100, 0x0004008c00aaa100, 0x0004000e00aaa200

def ncch(title, index=0):
    buf = bytearray(0x400)
    buf[0x100:0x104] = b'NCCH'
    struct.pack_into('<I', buf, 0x104, len(buf)//0x200)
    struct.pack_into('<Q', buf, 0x108, title)
    struct.pack_into('<Q', buf, 0x118, title)
    buf[0x18f] = 4  # synthetic plaintext container
    struct.pack_into('<H', buf, 0x300, index)
    return bytes(buf)

def package(path, title, version, indic=(0,), *, entries=None):
    if entries is None:
        entries = tuple(range(max(indic) + 1))
    body = 0x140
    sig = 0x10004
    ti = bytearray(body+0x164+8)
    struct.pack_into('>I', ti, 0, sig)
    struct.pack_into('>Q', ti, body+0x90, 123)
    struct.pack_into('>Q', ti, body+0x9c, title)
    struct.pack_into('>I', ti, body+0x164+4, 8)
    td = bytearray(body+0x9c4+48*len(entries))
    struct.pack_into('>I', td, 0, sig)
    struct.pack_into('>Q', td, body+0x4c, title)
    struct.pack_into('>HH', td, body+0x9c, version, len(entries))
    contents = []
    for slot, i in enumerate(entries):
        nc = ncch(title, i)
        at = body+0x9c4+48*slot
        struct.pack_into('>IHHQ', td, at, i+3, i, 0x4000 if i and title == DLC else 0, len(nc))
        td[at+16:at+48] = hashlib.sha256(nc).digest()
        if i in indic:
            contents.append(nc)
    hdr = bytearray(0x2020)
    struct.pack_into('<IHHIIIIQ', hdr, 0, len(hdr), 0, 0, 0, len(ti), len(td), 0, sum(map(len,contents)))
    for i in indic:
        hdr[32+(i>>3)] |= 0x80 >> (i&7)
    def pad(v):
        return bytes(v).ljust(h['align'](len(v)), b'\0')
    path.write_bytes(pad(hdr)+pad(ti)+pad(td)+b''.join(contents))
    return bytes(td)

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    profile = d/'profile'
    profile.mkdir()
    inbox = d/'updata_dlc'
    inbox.mkdir()
    rom = d/"save's game.3ds"
    rom.write_bytes(ncch(BASE))
    update = inbox/'Do not trust this filename.cia'
    dlc = inbox/'addon.CIA'
    all_tmd = package(dlc, DLC, 10, (0,1))
    package(inbox/'wrong region.cia', OTHER, 500)
    (inbox/'broken.cia').write_bytes(b'\0'*0x2400)
    package(update, UPDATE, 54)
    assert h['cia'](update).title == UPDATE
    assert h['cia'](dlc).version == 10
    try:
        h['cia'](inbox/'broken.cia')
    except h['InstallError']:
        pass
    else:
        raise AssertionError('invalid CIA accepted')
    testbinary = d/'installer'
    if len(sys.argv) > 1:
        binary = shlex.quote(sys.argv[1])
        testbinary.write_text('#!/bin/sh\nexec qemu-aarch64 -cpu max '+binary+' "$@"\n')
    else:
        testbinary.write_text('#!/bin/sh\n[ "$1" = --banana-title-id ] || exit 65\nprintf "TITLE %016x\\n" '+str(BASE)+'\n')
    testbinary.chmod(0o755)
    events = []
    emit = lambda *args: events.append(args)
    h['perform'](testbinary, profile, rom, [inbox], 'scan', emit)
    assert events == [('update','available',54), ('dlc','available',10)], events
    if len(sys.argv) > 1:
        savedir = h['title_dir'](profile, UPDATE)/'data'
        savedir.mkdir(parents=True)
        (savedir/'must-stay').write_bytes(b'my save')
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('update','complete',54) in events and ('dlc','complete',10) in events, events
        assert any(event[1] == 'progress' for event in events)
        assert (savedir/'must-stay').read_bytes() == b'my save'
        assert update.exists() and dlc.exists()
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'scan', emit)
        assert events == [('update','installed',54), ('dlc','installed',10)], events
        good_update = h['title_dir'](profile, UPDATE)/'content'
        (good_update).rename(good_update.parent/'.banana-cia-previous')
        h['recover'](profile)
        assert h['installed'](good_update, UPDATE).version == 54
        # The existing native ARM installer uses PROFILE/Azahar, but commits
        # must go to the new physical saves volume, not the tmpfs profile.
        split = d/'split'
        run = split/'run'
        run.mkdir(parents=True)
        storage = h['STORAGE']
        with storage['engine_view'](split, run) as (app, savedata, view):
            marker = h['title_dir'](view, UPDATE, savedata=savedata)/'data'/'must-stay'
            marker.parent.mkdir(parents=True)
            marker.write_bytes(b'keep split save')
            events.clear()
            h['perform'](testbinary, view, rom, [inbox], 'install', emit, savedata=savedata)
            assert ('update','complete',54) in events and ('dlc','complete',10) in events, events
            assert marker.read_bytes() == b'keep split save'
            assert (savedata/'nand/dbs/ticket.db').is_dir()
            assert not (app/'engine/nand').exists()
            events.clear()
            h['perform'](testbinary, view, rom, [inbox], 'scan', emit, savedata=savedata)
            assert events == [('update','installed',54),('dlc','installed',10)], events
        # Invalid replacement ticket/content never damages the installed state.
        package(update, UPDATE, 55)
        with update.open('r+b') as f:
            f.seek(0x2040)
            f.write(bytes(4))
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('update','native-error',55) in events, events
        assert h['installed'](good_update, UPDATE).version == 54
        current_files = {p.relative_to(profile): p.read_bytes()
                         for p in profile.rglob('*') if p.is_file() and
                         ('content' in p.parts or p.suffix == '.tik' or p.name == 'must-stay')}
        package(update, UPDATE, 56)
        # Inject a failing return after native install has already written ticket, TMD and .app.
        testbinary.write_text('#!/bin/sh\nif [ "$1" = --banana-install-cia ]; then\n'
                              '  qemu-aarch64 -cpu max '+binary+' "$@" || exit $?\n  exit 65\nfi\n'
                              'exec qemu-aarch64 -cpu max '+binary+' "$@"\n')
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('update','native-error',56) in events and any(e[1]=='progress' for e in events), events
        assert current_files == {p.relative_to(profile): p.read_bytes()
                                 for p in profile.rglob('*') if p.is_file() and
                                 ('content' in p.parts or p.suffix == '.tik' or p.name == 'must-stay')}
        # In a sparse TMD the actual content indices are not the row numbers.
        # Include an unpurchased entry and keep a later index to exercise offset calculation.
        sparse = inbox/'sparse-addon.cia'
        package(sparse, DLC, 12, (0, 1, 33, 511), entries=(0, 1, 17, 33, 511))
        testbinary.write_text('#!/bin/sh\nexec qemu-aarch64 -cpu max '+binary+' "$@"\n')
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('dlc','complete',12) in events, events
        active = h['installed'](h['title_dir'](profile, DLC)/'content', DLC, strict=True)
        assert active == h['cia'](sparse) and active.contents.keys() == {0, 1, 33, 511}
        assert events.index(('dlc','finalizing',0)) < events.index(('dlc','complete',12))
        # Check bytes, not only presence or size, so misplaced payloads fail the test.
        for index, (cid, _, _) in active.contents.items():
            out = h['title_dir'](profile, DLC)/'content/00000000'/f'{cid:08x}.app'
            assert hashlib.sha256(out.read_bytes()).digest() == hashlib.sha256(ncch(DLC, index)).digest()
        def user_payload():
            return {p.relative_to(profile): p.read_bytes()
                    for p in profile.rglob('*') if p.is_file() and
                    ('content' in p.parts or p.suffix == '.tik' or p.name == 'must-stay')}
        stable = user_payload()
        # Distinct failures: structural size invalid at scan, wrong ticket at verification,
        # and an incomplete native output after a successful return. Never publish any of them.
        truncated = d/'truncated.cia'
        package(truncated, DLC, 13, (0, 1, 33, 511), entries=(0, 1, 17, 33, 511))
        truncated.write_bytes(truncated.read_bytes()[:-64])
        try:
            h['cia'](truncated)
        except h['InstallError']:
            pass
        else:
            raise AssertionError('truncated CIA passed the size check')
        package(sparse, DLC, 13, (0, 1, 33, 511), entries=(0, 1, 17, 33, 511))
        with sparse.open('r+b') as f:
            f.seek(0x2040+0x140+0x9c)  # valid ticket structure, wrong title
            f.write(struct.pack('>Q', OTHER))
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('dlc','ticket-check',13) in events, events
        assert stable == user_payload()
        package(sparse, DLC, 13, (0, 1, 33, 511), entries=(0, 1, 17, 33, 511))
        testbinary.write_text('#!/bin/sh\nif [ "$1" = --banana-install-cia ]; then\n'
                              '  qemu-aarch64 -cpu max '+binary+' "$@" || exit $?\n'
                              '  find "$3/Azahar/sdmc" -name 00000202.app -exec truncate -s 0 {} \\;\n'
                              '  exit 0\nfi\n'
                              'exec qemu-aarch64 -cpu max '+binary+' "$@"\n')
        events.clear()
        h['perform'](testbinary, profile, rom, [inbox], 'install', emit)
        assert ('dlc','content-check',13) in events, events
        assert stable == user_payload()
    print('PASS per-title CIA matching, wrong-region exclusion, invalid CIA handling' +
          (', native update and DLC install, duplicate detection and sparse DLC payloads and failure isolation' if len(sys.argv)>1 else ''))
