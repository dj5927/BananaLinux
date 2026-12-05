#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nintendo 3DS SA settings in Azahar's own defaults and ROM option files."""

import argparse
import fcntl
import json
import os
import runpy
from pathlib import Path
import stat
import sys
import tempfile


SYSTEM = 'n3ds'
STORAGE = runpy.run_path(str(Path(__file__).with_name('azahar-storage.py')))
OFF_ON = (('0', '꺼짐'), ('1', '켜짐'))
AUTO = (('-1', '자동'),) + OFF_ON
RUNTIME_DEFAULT = (('-1', '런타임 기본값'),) + OFF_ON
# Current production runtime's title-overrides.ini, verified in unit tests.
TITLE_LOCKS = {
    **{int(i, 16): {'new_3ds': '1'} for i in
       ('000400000F700000', '000400000F700100', '000400000F700200',
        '000400000F70C100', '000400000F70CC00', '000400000F70CD00')},
    0x0004000000179800: {'right_skip': '0'},
    0x0004000000188E00: {'right_skip': '0'},
}


# This prior crash workaround is the title's default, not an immutable lock.
REUSE_OFF_TITLE = 0x0004000000188E00
# A distinct persisted key ensures an old unsafe setting that was previously
# deliberately ignored cannot become active just by installing this update.
REUSE_OVERRIDE = 'list_reuse_override'
REUSE_WARNING = '파이어 엠블렘 IF는 기본 꺼짐입니다. 켜면 새 게임 시작 시 튕길 수 있습니다. 변경 후 게임을 다시 시작하세요.'

def numbers(start, labels):
    return tuple((str(i), name) for i, name in enumerate(labels, start))


PAD_SOURCES = ('a','b','x','y','up','down','left','right','l1','r1',
               'start','select','l2','r2','l3','r3')
PAD_NAMES = ('A','B','X','Y','위','아래','왼쪽','오른쪽','L1','R1',
             'START','SELECT','L2','R2','L3','R3')
PAD_TARGETS = numbers(-1, ('사용 안 함', *PAD_NAMES[:8], 'L','R','START','SELECT','ZL','ZR'))
PAD_FIELDS = tuple(
    ('pad_'+name, label+' 버튼', 'input', str(i if i<14 else -1), PAD_TARGETS,
     '게임에 전달할 버튼입니다. 바나나 메뉴와 F 핫키는 바뀌지 않습니다.')
    for i, (name,label) in enumerate(zip(PAD_SOURCES,PAD_NAMES))
)

# Values correspond to Options::LoadValues in src/banana_sa/main.cpp.
# In-session fast-forward and presets are actions, not saved options.
FIELDS = (
    ('scale', '내부 해상도', 'screen', '1', tuple((k, k+'배') for k in ('1', '1.25', '1.5', '2', '3', '4')),
     '3D 렌더링 해상도 배율. 저메모리 기기에서는 1배로 실행됩니다.'),
    ('frame_pacing', '프레임 페이싱', 'screen', '0', OFF_ON,
     '지원되는 패널 주사율에 게임 프레임 간격을 맞춥니다. 켜거나 끈 뒤 게임을 다시 시작하세요.'),
    ('texture_filter', '텍스처 필터', 'screen', '0',
     numbers(0, ('꺼짐', 'Anime4K', 'Bicubic', 'ScaleForce', 'xBRZ', 'MMPX')),
     '게임의 텍스처 확대 방식을 바꿉니다.'),
    ('texture_sampling', '텍스처 샘플링', 'screen', '0', numbers(0, ('게임 기본', '최근접', '선형')),
     '게임이 텍스처를 읽는 방식에 적용합니다.'),
    ('show_fps', '프레임 표시', 'screen', '0', OFF_ON, '게임 화면에 프레임 수를 표시합니다.'),
    ('audio_stretch', '오디오 늘이기', 'audio', '0', OFF_ON, '속도를 유지하기 힘든 장면의 오디오 끊김을 줄입니다.'),
    *PAD_FIELDS,
    ('skip_present', '프레임 스킵', 'run', '0', numbers(0, ('꺼짐', '1', '2')),
     '일부 프레임의 화면 출력을 생략합니다.'),
    ('dup', '중복 프레임 생략', 'run', '-1', RUNTIME_DEFAULT, '이전과 같은 프레임의 화면 출력을 생략합니다.'),
    ('region', '기기 지역', 'system', '-1',
     numbers(-1, ('자동', '일본', '북미', '유럽', '호주', '중국', '한국', '대만')),
     '게임에 알려 줄 3DS 기기의 지역입니다.'),
    ('language', '기기 언어', 'system', '-1',
     numbers(-1, ('시스템 기본', '일본어', '영어', '프랑스어', '독일어', '이탈리아어', '스페인어',
                  '중국어(간체)', '한국어', '네덜란드어', '포르투갈어', '러시아어', '중국어(번체)')),
     '게임에 알려 줄 3DS 기기의 언어입니다.'),
    ('font_mode', '게임 폰트', 'system', '0', numbers(0, ('기본', '게임 전용', 'BX/UX 전용')),
     '한글 패치에 별도 폰트가 필요한 게임은 BX/UX를 선택합니다.'),
    ('new_3ds', 'New 3DS 모드', 'system', '0', OFF_ON, 'New Nintendo 3DS로 실행합니다.'),
    ('clock', '3DS CPU 클럭', 'advanced', '100',
     tuple((str(x), f'{x}%') for x in (100, 80, 70, 60)), '에뮬레이션하는 3DS의 CPU 속도입니다. 실제 기기의 CPU 속도 설정은 아닙니다.'),
    ('cpu_jit', 'ARM CPU JIT', 'advanced', '1', OFF_ON, '3DS CPU 코드를 실행 중에 변환해 성능을 높입니다.'),
    ('apk', 'APK 빠른 셰이더', 'advanced', '1', OFF_ON, '셰이더 변환 비용을 줄입니다. 켜면 정확한 셰이더 곱셈을 적용하지 않습니다.'),
    ('hardware', '하드웨어 셰이더', 'advanced', '1', OFF_ON, '셰이더 처리를 GPU에 맡깁니다.'),
    ('jit', 'CPU 정점 셰이더 JIT', 'advanced', '1', OFF_ON, 'CPU에서 처리하는 정점 셰이더를 가속합니다.'),
    ('accurate', '정확한 셰이더 곱셈', 'advanced', '1', OFF_ON, 'APK 빠른 셰이더가 꺼져 있을 때 적용됩니다.'),
    ('async', '비동기 셰이더', 'advanced', '-1', RUNTIME_DEFAULT, '셰이더 컴파일을 비동기로 처리합니다.'),
    ('disk', '디스크 셰이더 캐시', 'advanced', '-1', RUNTIME_DEFAULT, '만들어 둔 셰이더를 다음 실행에서 재사용합니다.'),
    ('right_skip', '입체 우안 렌더 생략', 'advanced', '1', OFF_ON,
     '입체 화면의 우안 렌더링을 생략합니다. 일부 타이틀은 호환성 설정으로 고정됩니다.'),
    ('stream_cache', 'Mali 버퍼 캐시', 'advanced', '-1', AUTO, 'GPU 버퍼 캐싱 설정을 다음 실행부터 바꿉니다.'),
    ('gpu_timing', '3DS GPU 타이밍', 'advanced', '0', OFF_ON, '3DS GPU의 처리 타이밍을 재현합니다.'),
    ('custom_textures', '커스텀 텍스처', 'advanced', '0', OFF_ON, '설치된 커스텀 텍스처를 사용합니다. 저메모리 기기에는 적용하지 않습니다.'),
    ('list_reuse', '그리기 명령 재사용', 'advanced', '1', OFF_ON,
     '같은 그리기 명령을 다시 사용합니다. 호환성 설정이 우선 적용됩니다.'),
    ('host_memory', '메모리 최적화', 'advanced', '1', OFF_ON,
     'RG DS 3GB에서 사용합니다. ARM CPU JIT가 켜져 있어야 하며 다음 실행부터 반영됩니다.'),
    ('fe_ghosting', '파엠 잔상 제거', 'core/patches', '0', OFF_ON, '파이어 엠블렘 타이틀용 잔상 제거 패치입니다.'),
)
CHOICES = {row[0]: dict(row[4]) for row in FIELDS}


def rom_profile(rom):
    h = 14695981039346656037
    for byte in os.fsencode(rom):
        h = ((h ^ byte) * 1099511628211) & 0xffffffffffffffff
    return f'{h:016x}'


def rom_title(rom):
    """Read the same NCCH program_id (not filename nor NCSD media ID) as Azahar."""
    try:
        with open(rom, 'rb') as f:
            header = f.read(0x200)
            if len(header) != 0x200:
                return None
            if header[0x100:0x104] == b'NCSD':
                offset = int.from_bytes(header[0x120:0x124], 'little') * 0x200
                size = int.from_bytes(header[0x124:0x128], 'little') * 0x200
                if offset < 0x200 or not size or offset + 0x200 > os.fstat(f.fileno()).st_size:
                    return None
                f.seek(offset)
                header = f.read(0x200)
            if header[0x100:0x104] == b'NCCH':
                return int.from_bytes(header[0x118:0x120], 'little')
    except OSError:
        pass
    return None


def read_lines(path):
    # Byte-preserving for unknown fields and comments.
    try:
        with path.open('rb') as f:
            raw = f.read(1024 * 1024 + 1)
    except FileNotFoundError:
        return []
    if len(raw) > 1024 * 1024:
        raise ValueError('Settings file is too large')
    return raw.decode('utf-8', errors='surrogateescape').splitlines(keepends=True)


def split(line, relaxed=False):
    line = line.rstrip('\n')
    if relaxed:
        line = line.split('#', 1)[0].split(';', 1)[0].strip(' \t\r')
    key, eq, val = line.partition('=')
    if not eq:
        return '', ''
    return (key.strip(' \t\r'), val.strip(' \t\r')) if relaxed else (key, val)


def options_at(path, prefix=''):
    values = {}
    for line in read_lines(path):
        key, val = split(line, bool(prefix))
        if not key.startswith(prefix):
            continue
        key = key[len(prefix):]
        if key == 'font_mode' and val == '3':
            val = '2'
        if val in CHOICES.get(key, ()):
            values[key] = val
        elif key == REUSE_OVERRIDE and not prefix and val in ('0','1'):
            values[key] = val
        elif key == 'list_reuse' and not prefix and val == 'inherit':
            values[key] = val
    return values


def legacy_reuse(profile, game):
    path = profile/'profiles'/(rom_profile(game)+'.list-reuse.conf')
    result = None
    try:
        if path.stat().st_size < 4096:
            for line in read_lines(path):
                key, val = split(line, True)
                if key == 'list_reuse' and val in OFF_ON_VALUES:
                    result = val
    except FileNotFoundError:
        pass
    return result


OFF_ON_VALUES = dict(OFF_ON)


def game_options(path, profile, game):
    own = options_at(path)
    if 'list_reuse' not in own:
        legacy = legacy_reuse(profile, game)
        if legacy is not None:
            own['list_reuse'] = legacy
    elif own['list_reuse'] == 'inherit':
        del own['list_reuse']
    return own


def host_memory_supported():
    try:
        with open('/proc/meminfo', encoding='ascii') as f:
            total = next(int(line.split()[1]) for line in f if line.startswith('MemTotal:'))
        return total >= 2048 * 1024 and os.sysconf('SC_PAGE_SIZE') == 4096
    except (OSError, ValueError, IndexError, StopIteration):
        return False


def host_memory(rom, profile, defaults):
    if not host_memory_supported():
        return '0'
    own = options_at(profile/'profiles'/(rom_profile(rom)+'.conf'))
    return own.get('host_memory', options_at(defaults, 'n3ds.').get('host_memory', '1'))


def frame_pacing(rom, profile, defaults):
    own = game_options(profile/'profiles'/(rom_profile(rom)+'.conf'), profile, rom)
    return own.get('frame_pacing', options_at(defaults, 'n3ds.').get('frame_pacing', '0'))

def draw_reuse(rom, profile, defaults):
    """Return (effective choice, safety default in effect). None preserves launcher default."""
    own = game_options(profile/'profiles'/(rom_profile(rom)+'.conf'), profile, rom)
    if rom_title(rom) == REUSE_OFF_TITLE:
        return own.get(REUSE_OVERRIDE, '0'), REUSE_OVERRIDE not in own
    return own.get('list_reuse', options_at(defaults, 'n3ds.').get('list_reuse')), False


def atomic_write(path, lines, updates, prefix):
    # Match the relaxed names only for replacement, but preserve all unrelated bytes.
    out = [line for line in lines if split(line, True)[0] not in updates]
    new = []
    for key, value in updates.items():
        if value is not None:
            new.append(f'{key}{" = " if prefix else "="}{value}\n')
    if new and out and not out[-1].endswith('\n'):
        out.append('\n')
    with tempfile.NamedTemporaryFile('wb', prefix='.sa-settings-', dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            try:
                temp.chmod(stat.S_IMODE(path.stat().st_mode))
            except FileNotFoundError:
                pass
            stream.write(''.join(out+new).encode('utf-8', errors='surrogateescape'))
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()


def settings(args):
    if args.system != SYSTEM:
        raise ValueError('Invalid Nintendo 3DS settings scope')
    if args.game and (not os.path.isabs(args.game) or not Path(args.game).is_file()):
        raise ValueError('A Nintendo 3DS ROM is required')
    data = Path(args.data)
    profile = STORAGE['settings_root'](data.parent)
    default_path = data/'emulator-defaults.conf'
    scope = profile/'profiles'/(rom_profile(args.game)+'.conf') if args.game else default_path
    prefix = '' if args.game else 'n3ds.'
    title = rom_title(args.game) if args.game else None
    locked = dict(TITLE_LOCKS.get(title, {}))
    if not host_memory_supported():
        locked['host_memory'] = '0'
    compatibility_default = title == REUSE_OFF_TITLE
    if args.command == 'batch':
        batch = json.loads(args.edits)
        if (not isinstance(batch, dict) or set(batch) - {'values', 'reset'}
                or not isinstance(batch.get('values', {}), dict)
                or not isinstance(batch.get('reset', False), bool)):
            raise ValueError('Invalid Nintendo 3DS settings batch')
        changes = batch.get('values', {})
        for key, value in changes.items():
            if key not in CHOICES or (value is not None and (not isinstance(value, str) or value not in CHOICES[key])):
                raise ValueError(f'Invalid Nintendo 3DS setting: {key}')
        if batch.get('reset') or changes:
            scope.parent.mkdir(parents=True, exist_ok=True)
            with (scope.parent/'.sa-3ds-settings.lock').open('ab') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                updates = {key: None for key in CHOICES if key not in locked} if batch.get('reset') else {}
                updates.update({k: v for k, v in changes.items() if k not in locked})
                # Explicitly suppress v98's sidecar when the user clears an existing
                # draw option; one atomic write, and no deletion of legacy files.
                if compatibility_default and 'list_reuse' in updates:
                    updates[REUSE_OVERRIDE] = updates.pop('list_reuse')
                if args.game and 'list_reuse' in updates and updates['list_reuse'] is None:
                    if legacy_reuse(profile, args.game) is not None:
                        updates['list_reuse'] = 'inherit'
                if updates:
                    atomic_write(scope, read_lines(scope), {prefix+k:v for k,v in updates.items()}, prefix)

    defaults = options_at(default_path, 'n3ds.')
    own = game_options(scope, profile, args.game) if args.game else defaults
    rows = []
    for key, label, category, default, choices, help_text in FIELDS:
        base = defaults.get(key, default) if args.game else default
        if key == 'host_memory' and key in locked:
            default = base = '0'
        applied_key = key
        if compatibility_default and key == 'list_reuse':
            default = base = '0'
            applied_key = REUSE_OVERRIDE
            help_text = REUSE_WARNING
        current = locked.get(key, own.get(applied_key, base))
        rows.append({'key': key, 'label': label, 'help': help_text, 'category': category,
                     'default': default, 'base': locked.get(key, base), 'current': current,
                     'own': applied_key in own and key not in locked, 'locked': key in locked,
                     'values': [list(x) for x in choices]})
    return {'ok': True, 'system': SYSTEM, 'core': 'azahar-sa', 'core_name': 'Azahar',
            'name': 'Nintendo 3DS', 'frontend': 'standalone', 'scope': str(scope), 'game': args.game,
            'options': rows, 'categories': {'patches': '게임 패치'},
            'modified': sum(row['own'] for row in rows)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=('view', 'batch'))
    p.add_argument('--data', default='/data/banana')
    p.add_argument('--system', default=SYSTEM)
    p.add_argument('--game', default='')
    p.add_argument('--edits', default='{}')
    p.add_argument('--language', default='ko')  # shared settings CLI compatibility
    p.add_argument('--output', default='')
    args = p.parse_args()
    try:
        result = settings(args)
    except (OSError, ValueError) as exc:
        result = {'ok': False, 'error': str(exc)}
    result_json = json.dumps(result, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(result_json, encoding='utf-8')
    else:
        print(result_json)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
