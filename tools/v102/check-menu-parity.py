#!/usr/bin/env python3
"""Check the persisted 3DS options presented by both BananaOS menus."""
import re
import runpy
import sys
from pathlib import Path

firmware = Path(__file__).resolve().parents[2]
source = Path(sys.argv[1])
native = source.read_text()
pad_header = source.with_name('banana-gamepad-map.h').read_text()
helper = firmware / 'system/rootfs/usr/libexec/banana/sa-settings-3ds.py'
fields = runpy.run_path(str(helper))['FIELDS']

def array(name):
    return re.search(rf'\b{name}\s*\{{([^}}]+)\}}', native).group(1)

def constants(match):
    return dict((k, int(v)) for k, v in re.findall(match, native))

def parse_names():
    rows = native.split('SettingsRows() const', 1)[1].split('void Adjust', 1)[0]
    value_text = rows.split(' rows{{{', 1)[1]
    value_text = '{{{' + value_text
    depth = 0
    for token in re.finditer(r'"(?:[^"\\]|\\.)*"|[{}]', value_text):
        if token[0] == '{':
            depth += 1
            if depth == 3:
                yield re.match(r'\s*"([^"]*)",', value_text[token.end():])[1]
        elif token[0] == '}':
            depth -= 1
            if not depth:
                break

names = list(parse_names())
pad_names = re.search(r'\bnames\{([^}]+)\}', pad_header).group(1)
names += [label+' 버튼' for label in re.findall(r'"([^"]+)"',pad_names)]
numbers = constants(r'\b(\w+_setting|setting_count)=(\d+)')
def number(value):
    return int(value) if value.isdigit() else numbers[value]

order = list(map(number, map(str.strip, array('setting_order').split(','))))
boundaries = list(map(number, map(str.strip, array('group_start').split(','))))
assert sorted(order) == list(range(len(names)))
categories = ('screen', 'audio', 'input', 'run', 'system', 'advanced', 'core/patches')
assert len(categories) + 1 == len(boundaries)
actions = {'빨리 감기', '최적화 프리셋'}
assert actions <= set(names)
for category, start, stop in zip(categories, boundaries, boundaries[1:]):
    native_rows = [names[i] for i in order[start:stop] if names[i] not in actions]
    list_rows = [f[1] for f in fields if f[2] == category]
    assert native_rows == list_rows, (category, native_rows, list_rows)
print(f'{len(fields)} shared 3DS options agree in names, category and order')

ko = (firmware / 'ui/assets/lang/ko.tsv').read_text()
def label(name):
    return re.search(rf'^settings\t\t{re.escape(name)}\t([^\n]+)', ko, re.M)[1]
assert re.findall(r'"([^"]+)"', array('group_label')) == list(map(label, (
    'Screen', 'Audio', 'Controls', 'Launch', 'System', 'Advanced', 'Game patches'
)))
print('Seven Korean tab labels agree')
