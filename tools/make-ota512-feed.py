#!/usr/bin/env python3
"""Filter authenticated GitHub release JSON (gh api --paginate --slurp) for the 512 MiB OTA channel."""
import json
import re
import sys

base = 'https://github.com/dj5927/BananaLinux/releases/download/'
incoming = json.load(sys.stdin)
releases = [r for page in incoming for r in page] if incoming and isinstance(incoming[0], list) else incoming
result = []
for r in releases:
    tag = r.get('tag_name', '')
    version = re.fullmatch(r'v0\.5\.3\.6\.(\d+)', tag)
    if not version or int(version[1]) < 83 or r.get('draft', True):
        continue
    assets = {a['name']: a for a in r['assets'] if a.get('state') == 'uploaded'}
    offered = []
    for board in ('rgds', 'rgds-plus'):
        names = (f'banana-{board}-{tag[1:]}.update.tar', f'SHA256SUMS-512-{board}.txt')
        if not all(n in assets for n in names):
            continue
        for name in names:
            asset = assets[name]
            url = f'{base}{tag}/{name}'
            if asset['browser_download_url'] != url or asset['size'] <= 0:
                raise ValueError('invalid OTA asset: '+name)
            offered.append({'size': asset['size'], 'browser_download_url': url})
    if offered:
        result.append({'tag_name':tag,'draft':False,'prerelease':r['prerelease'],'body':r.get('body') or '', 'assets':offered})
ordered = sorted(result, key=lambda r: int(r['tag_name'].rsplit('.', 1)[1]), reverse=True)
selected = ordered[:20]
# Keep the stable channel discoverable even after twenty newer test releases.
stable = next((r for r in ordered if not r['prerelease']), None)
if stable is not None and stable not in selected:
    selected[-1] = stable
json.dump(selected, sys.stdout, ensure_ascii=False, indent=2)
print()
