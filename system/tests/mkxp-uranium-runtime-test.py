"""Auto runtime priority for the loose Korean Uranium family only."""
from pathlib import Path
import runpy
import tempfile

sup = runpy.run_path(str(Path(__file__).resolve().parents[2] /
    'system/rootfs/usr/libexec/banana/mkxp-supervisor.py'))
modes = sup['MODES']
clues = [b'Scene_Intro.new([_INTL("PU-Intro1")])', b'LANGUAGES = [["Korean", "intl_koreantest.dat"]]']
with tempfile.TemporaryDirectory(prefix='uranium-runtime-') as tmp:
    root = Path(tmp)
    data = root / 'Data'
    data.mkdir()
    (data / 'Scripts.rxdata').write_bytes(b'scripts entrypoint')
    assert not sup['uranium_loose_compat'](root, clues)
    (data / 'intl_koreantest.dat').write_bytes(b'custom language')
    assert not sup['uranium_loose_compat'](root, [clues[1]])
    assert not sup['uranium_loose_compat'](root, [clues[0]])
    assert sup['uranium_loose_compat'](root, clues)
    (data / 'Scripts.rxdata').unlink()
    assert not sup['uranium_loose_compat'](root, clues)

score = dict.fromkeys(modes, 0)
probe = {'ruby19': 'pass', 'ruby18': 'pass', 'ruby32': 'fail', 'ruby31': 'fail'}
rank = sup['rank_auto_runtimes']
assert rank(modes, probe, 'ruby19', 'ruby19', score)[0] == 'ruby19'
assert rank(modes, probe, 'ruby19', 'ruby19', score, True)[:2] == ['ruby32', 'ruby31']
assert rank(['ruby19', 'ruby31'], probe, 'ruby19', 'ruby19', score, True) == ['ruby31', 'ruby19']
assert rank(['ruby19'], probe, 'ruby19', 'ruby19', score, True) == ['ruby19']
print('PASS concrete loose Uranium markers and guarded modern auto preference')
