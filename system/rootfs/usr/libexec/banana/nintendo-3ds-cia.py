#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Install updates and DLC for one ROM using the firmware's Azahar SA binary."""
from dataclasses import dataclass
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
from threading import Timer

INBOX = 'updata_dlc'
PARTS = ((0x0004000e, 'update'), (0x0004008c, 'dlc'))
ZERO = '0' * 32
SD_TITLES = Path('Azahar/sdmc/Nintendo 3DS') / ZERO / ZERO / 'title'
TICKETS = Path('Azahar/nand/dbs/ticket.db')
TMD_LIMIT = 0x200000
TOOL = Path('/usr/libexec/banana')
STORAGE = runpy.run_path(str(Path(__file__).with_name('azahar-storage.py')))

class InstallError(Exception):
    pass

@dataclass
class Metadata:
    title: int
    version: int
    contents: dict

def align(value):
    return (value + 63) & ~63

def tmd(raw, bitmap=None):
    if len(raw) < 4:
        raise InstallError('invalid')
    sig = int.from_bytes(raw[:4], 'big')
    body = {0x10000: 0x240, 0x10001: 0x140, 0x10002: 0x80,
            0x10003: 0x240, 0x10004: 0x140, 0x10005: 0x80}.get(sig)
    if body is None or len(raw) < body + 0x9c4:
        raise InstallError('invalid')
    title = int.from_bytes(raw[body+0x4c:body+0x54], 'big')
    version, count = struct.unpack_from('>HH', raw, body+0x9c)
    if not count or count > 8192 or len(raw) < body + 0x9c4 + count * 48:
        raise InstallError('invalid')
    content = {}
    indices, ids = set(), set()
    for i in range(count):
        ident, index, kind, size = struct.unpack_from('>IHHQ', raw, body+0x9c4+i*48)
        if index in indices or ident in ids or not size:
            raise InstallError('invalid')
        indices.add(index)
        ids.add(ident)
        if bitmap is None or bitmap[index >> 3] & (0x80 >> (index & 7)):
            content[index] = (ident, size, kind)
    if bitmap is not None and (not content or sum(b.bit_count() for b in bitmap) != len(content)):
        raise InstallError('invalid')
    return Metadata(title, version, content)

def cia(path):
    if path.is_symlink() or not path.is_file():
        raise InstallError('invalid')
    with path.open('rb') as f:
        hdr = f.read(0x2020)
        if len(hdr) != 0x2020:
            raise InstallError('invalid')
        hs, typ, ver, cert, ticket, ts, meta, cs = struct.unpack_from('<IHHIIIIQ', hdr)
        if hs != 0x2020 or typ or ver or max(cert, ticket, ts, meta) > TMD_LIMIT or not ticket or not ts:
            raise InstallError('invalid')
        toff = align(align(align(hs) + cert) + ticket)
        end = align(toff + ts) + cs
        if (align(end) + meta if meta else end) > os.fstat(f.fileno()).st_size:
            raise InstallError('invalid')
        f.seek(toff)
        result = tmd(f.read(ts), hdr[32:])
        if sum(item[1] for item in result.contents.values()) != cs or not 0 < cs <= 0x100000000:
            raise InstallError('invalid')
        return result

def installed(content, title, strict=False):
    try:
        valid = []
        for f in sorted(content.glob('*.tmd')):
            if not re.fullmatch(r'[0-9a-fA-F]{8}\.tmd', f.name) or f.is_symlink():
                continue
            with f.open('rb') as stream:
                raw = stream.read(TMD_LIMIT + 1)
            if len(raw) > TMD_LIMIT:
                continue
            rec = tmd(raw)
            if rec.title != title:
                continue
            # The app path for add-on titles may include a content group directory.
            actual = {}
            for index, entry in rec.contents.items():
                app = f'{entry[0]:08x}.app'
                for p in (content / app, content / '00000000' / app):
                    if p.is_file() and not p.is_symlink() and p.stat().st_size == entry[1]:
                        actual[index] = entry
                        break
            if actual and (title >> 32 == PARTS[1][0] or len(actual) == len(rec.contents)):
                valid.append(Metadata(title, rec.version, actual))
        if strict and len(valid) != 1:
            raise InstallError('invalid')
        # Azahar loads the lowest-numbered TMD.
        return valid[0] if valid else None
    except (OSError, InstallError):
        if strict:
            raise
        return None

def contains(existing, candidate):
    return existing and existing.version >= candidate.version and (
        candidate.title >> 32 == PARTS[0][0] or
        candidate.contents.keys() <= existing.contents.keys())

def checked_path(root, relative):
    result = root
    for part in relative.parts:
        result = result/part
        if result.is_symlink():
            raise InstallError('storage')
    return result

def title_dir(profile, title, *, savedata=None):
    base, path = (profile, SD_TITLES) if savedata is None else (savedata, SD_TITLES.relative_to('Azahar'))
    return checked_path(base, path / f'{title >> 32:08x}' / f'{title & 0xffffffff:08x}')

def recover(profile, *, savedata=None):
    try:
        root = checked_path(profile, SD_TITLES) if savedata is None else checked_path(savedata, SD_TITLES.relative_to('Azahar'))
    except InstallError:
        return  # older custom installs may have symlinked storage; never follow it
    for group, _ in PARTS:
        group_dir = root/f'{group:08x}'
        if group_dir.is_symlink():
            continue
        for directory in group_dir.glob('[0-9a-f]' * 8):
            if directory.is_symlink():
                continue
            backup = directory/'.banana-cia-previous'
            target = directory/'content'
            if backup.is_dir() and not backup.is_symlink():
                if not target.exists():
                    backup.rename(target)
                elif installed(target, (group << 32) | int(directory.name, 16)):
                    shutil.rmtree(backup)
                else:
                    raise InstallError('storage')

def install_diagnostic(stage, rec, detail=''):
    print(f'CIA install: title={rec.title:016x} version={rec.version} '
          f'contents={len(rec.contents)} stage={stage} {detail}', file=sys.stderr, flush=True)

def print_native_tail(staging):
    lines = []
    try:
        file = staging/'Azahar/log/azahar_log.txt'
        with file.open('rb') as f:
            f.seek(max(0, f.seek(0, os.SEEK_END) - 8192))
            lines = f.read(8192).decode('utf-8', errors='replace').splitlines()[-25:]
        for line in lines:
            print('  Azahar:', line.replace(str(staging), '<temporary install>'), file=sys.stderr)
    except OSError:
        pass
    return lines

def indices_summary(values):
    values = sorted(values)
    suffix = ',…' if len(values) > 8 else ''
    return ','.join(f'{i:04x}' for i in values[:8]) + suffix or '-'

def verify_staged(source, rec):
    try:
        result = installed(source, rec.title, strict=True)
    except InstallError:
        install_diagnostic('staged-content-verification', rec, 'no unique valid title metadata')
        raise InstallError('content-check') from None
    if result == rec:
        return
    missing = rec.contents.keys() - result.contents.keys()
    unexpected = result.contents.keys() - rec.contents.keys()
    different = [i for i in rec.contents.keys() & result.contents.keys()
                 if rec.contents[i] != result.contents[i]]
    install_diagnostic('staged-content-verification', rec,
                       f'actual_version={result.version} actual_contents={len(result.contents)} '
                       f'missing_indices={indices_summary(missing)} '
                       f'unexpected_indices={indices_summary(unexpected)} '
                       f'different_indices={indices_summary(different)}')
    raise InstallError('content-check')

def run_install(binary, candidate, rec, profile, status, *, savedata=None):
    install_diagnostic('begin', rec)
    target = title_dir(profile, rec.title, savedata=savedata)/'content'
    old = installed(target, rec.title)
    if target.exists() and not old:
        raise InstallError('storage')
    if old and old.version > rec.version:
        raise InstallError('older')
    if old and rec.title >> 32 == PARTS[1][0] and not old.contents.keys() <= rec.contents.keys():
        raise InstallError('partial')
    if any(item[2] & 1 for item in rec.contents.values()):
        raise InstallError('encrypted')
    stage_root = profile if savedata is None else savedata
    if shutil.disk_usage(stage_root).free < sum(item[1] for item in rec.contents.values()) + 8*1024**2:
        raise InstallError('space')
    with tempfile.TemporaryDirectory(prefix='.azahar-cia-', dir=stage_root) as name:
        staging = Path(name)
        with subprocess.Popen([str(binary), '--banana-install-cia', str(candidate), name],
                              stdout=subprocess.PIPE, text=True, errors='replace') as proc:
            watchdog = Timer(900, proc.kill)
            watchdog.start()
            try:
                for line in proc.stdout:
                    match = re.fullmatch(r'PROGRESS (\d{1,2})\n', line)
                    if match:
                        status('progress', int(match[1]))
                rc = proc.wait()
            finally:
                watchdog.cancel()
        if rc:
            install_diagnostic('native-installer', rec, f'exit={rc}')
            lines = print_native_tail(staging)
            if rc == 66 or any('Blocked unauthorized encrypted CIA installation' in line for line in lines):
                raise InstallError('encrypted')
            raise InstallError('native-error')
        status('finalizing', 0)
        source = title_dir(staging, rec.title)/'content'
        try:
            verify_staged(source, rec)
        except InstallError:
            print_native_tail(staging)
            raise
        tickets = list((staging/TICKETS).glob(f'{rec.title:016X}.*.tik'))
        if len(tickets) != 1 or not re.fullmatch(r'[0-9A-F]{16}\.[0-9A-F]{16}\.tik', tickets[0].name):
            other = sorted({p.name.split('.', 1)[0] for p in (staging/TICKETS).glob('*.tik')
                            if re.fullmatch(r'[0-9A-F]{16}\.[0-9A-F]{16}\.tik', p.name)})
            ids = ','.join(other[:8]) or '-'
            install_diagnostic('staged-ticket-verification', rec, f'found={len(tickets)} ticket_titles={ids}')
            print_native_tail(staging)
            raise InstallError('ticket-check')
        target.parent.mkdir(parents=True, exist_ok=True)
        tikdir = checked_path(profile, TICKETS) if savedata is None else checked_path(savedata, TICKETS.relative_to('Azahar'))
        tikdir.mkdir(parents=True, exist_ok=True)
        ticket = tikdir/tickets[0].name
        old_ticket, backup = staging/'prior-ticket', target.parent/'.banana-cia-previous'
        if target.is_symlink() or ticket.is_symlink() or backup.exists():
            raise InstallError('storage')
        if ticket.exists():
            shutil.copyfile(ticket, old_ticket)
        if target.exists():
            target.rename(backup)
        try:
            source.rename(target)
            published = installed(target, rec.title, strict=True)
            if published != rec:
                raise InstallError('storage')
            os.replace(tickets[0], ticket)
        except (OSError, InstallError):
            if target.exists():
                target.rename(source)
            if backup.exists():
                backup.rename(target)
            if old_ticket.exists():
                os.replace(old_ticket, ticket)
            raise
        if hasattr(os, 'sync'):
            os.sync()
        if backup.exists():
            shutil.rmtree(backup)

def perform(binary, profile, rom, inboxes, mode, emit, *, savedata=None):
    try:
        probe = subprocess.run([str(binary), '--banana-title-id', str(rom), str(profile)],
                               capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        raise InstallError('runtime') from None
    match = re.fullmatch(r'TITLE ([0-9a-f]{16})\n?', probe.stdout)
    if probe.returncode or not match or int(match[1][:8], 16) != 0x00040000:
        raise InstallError('title')
    low = int(match[1][8:], 16)
    wanted = {(group << 32) | low: label for group, label in PARTS}
    chosen = {}
    for inbox in inboxes:
        if inbox.is_symlink() or not inbox.is_dir():
            continue
        for candidate in sorted(inbox.iterdir()):
            if candidate.suffix.lower() != '.cia':
                continue
            try:
                rec = cia(candidate)
            except (OSError, InstallError):
                continue
            if rec.title not in wanted:
                continue
            if rec.title not in chosen or (rec.version, len(rec.contents)) > (
                    chosen[rec.title][1].version, len(chosen[rec.title][1].contents)):
                chosen[rec.title] = (candidate, rec)
    for title, label in wanted.items():
        actual = installed(title_dir(profile, title, savedata=savedata)/'content', title)
        candidate, rec = chosen.get(title, (None, None))
        if rec is None:
            emit(label, 'installed' if actual else 'absent', actual.version if actual else 0)
        elif contains(actual, rec):
            emit(label, 'installed', actual.version)
        elif mode == 'scan':
            emit(label, 'available', rec.version)
        else:
            emit(label, 'progress', 0)
            try:
                run_install(binary, candidate, rec, profile, lambda state, n: emit(label, state, n), savedata=savedata)
            except InstallError as exc:
                install_diagnostic('failed', rec, str(exc))
                emit(label, str(exc), rec.version)
            except OSError as exc:
                install_diagnostic('storage-error', rec, f'errno={exc.errno}')
                emit(label, 'space' if exc.errno == errno.ENOSPC else 'storage', rec.version)
            else:
                install_diagnostic('complete', rec)
                emit(label, 'complete', rec.version)

def main(runtime, data, mode, rom, status_file):
    with open(status_file, 'w', encoding='ascii', buffering=1) as status:
        def emit(label, detail, value=0):
            print(label, detail, value, file=status, flush=True)
        try:
            with open('/run/banana/nintendo-3ds-session.lock', 'ab') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise InstallError('busy') from None
                with STORAGE['engine_view'](data) as (_, savedata, profile):
                    recover(profile, savedata=savedata)
                    metadata = json.loads(Path('/usr/share/banana/nintendo-3ds/runtime.json').read_text())
                    binary = runtime(data, metadata, local_only=True)/'azahar'
                    inboxes = [data/'roms/3ds'/INBOX]
                    try:
                        secondary = Path('/run/banana/sd2/roms').read_text().strip()
                        if secondary.startswith('/'):
                            inboxes.append(Path(secondary)/'3ds'/INBOX)
                    except OSError:
                        pass
                    perform(binary, profile, Path(rom), dict.fromkeys(inboxes), mode, emit, savedata=savedata)
            emit('job', 'done')
        except InstallError as exc:
            emit('job', str(exc))
        except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            print('Nintendo 3DS CIA:', exc, file=sys.stderr)
            emit('job', 'space' if getattr(exc, 'errno', None) == errno.ENOSPC else 'runtime')
    return 0
