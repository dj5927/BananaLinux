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
    integrated_beta = tag in {'v0.6.0', 'v0.6.0.1', 'v0.6.0.2', 'v0.6.0.3', 'v0.6.0.4', 'v0.6.0.5', 'v0.6.0.6', 'v0.6.0.7', 'v0.6.0.8', 'v0.6.0.9', 'v0.6.0.10', 'v0.6.0.12', 'v0.6.0.13', 'v0.6.0.14', 'v0.6.0.15', 'v0.6.0.16', 'v0.6.0.17', 'v0.6.0.18', 'v0.6.0.19', 'v0.6.0.20', 'v0.6.0.21', 'v0.6.0.22', 'v0.6.0.23', 'v0.6.0.25', 'v0.6.0.27', 'v0.6.0.28', 'v0.6.0.28.2'} and r.get('prerelease') is True
    if r.get('draft', True) or (not integrated_beta and (not version or int(version[1]) < 83)):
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
    if offered and (not integrated_beta or len(offered) == 4):
        result.append({'tag_name':tag,'draft':False,'prerelease':r['prerelease'],'body':r.get('body') or '', 'assets':offered})
ordered = sorted(result, key=lambda r: tuple(map(int, r['tag_name'][1:].split('.'))), reverse=True)
selected = ordered[:20]
# Keep the stable channel discoverable even after twenty newer test releases.
stable = next((r for r in ordered if not r['prerelease']), None)
if stable is not None and stable not in selected:
    selected[-1] = stable
json.dump(selected, sys.stdout, ensure_ascii=False, indent=2)
print()
