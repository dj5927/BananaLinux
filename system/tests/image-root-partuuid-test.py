"""Exercise both slot mappings and reject configuration errors before writing."""
import importlib.util
from pathlib import Path

tool = Path(__file__).resolve().parents[2] / 'tools/image-root-partuuid.py'
spec = importlib.util.spec_from_file_location('bind', tool)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
roots = dict(a='07042e6e-eebd-482e-8b4b-58556258ccbf', b='83e8b1fd-7385-4ff1-a1e6-7f8445dee59e')
template = (tool.parents[1] / 'buildroot/board/rgds/extlinux.conf.in').read_text()
fixed = m.rewrite(template, roots)
for slot in ('a','b'):
    label = 'root=PARTLABEL=banana-root-'+slot
    uuid = 'root=PARTUUID='+roots[slot]
    assert fixed.count(uuid) == 1 and label not in fixed
    assert m.rewrite(fixed.replace(uuid, label), roots) == fixed
assert m.rewrite(fixed, roots) == fixed
for bad in (
    template.replace('root=PARTLABEL=banana-root-b','root=PARTLABEL=banana-root-a'),
    template.split('LABEL b')[0],
    template.replace('rootfstype=squashfs','root=/dev/mmcblk0p2 rootfstype=squashfs'),
    fixed.replace(roots['a'], roots['b']),
):
    try:
        m.rewrite(bad, roots)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid extlinux accepted')
print('ROOT_PARTUUID_A_B_AND_REJECT_INVALID_PASS')
